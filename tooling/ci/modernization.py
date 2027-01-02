#!/usr/bin/env python3
"""Recognize a modernization, and move it on without waiting for a person (docs/modernization.md).

A modernization has one branch, `modernization/<NNN>-<slug>`. Each step, which is the understanding of the old code or
one module, is a pull request into that branch. One last pull request takes the branch to the default branch.

SDD gates (sdd_gates.py) asks `recognize` and `problems` before it accepts a modernization's ledger, which has no
approval. They run from the default branch and believe neither a label nor the ledger: the branch names a real issue
that a person with write access wrote with the Modernization form, and the pull request changes neither the old code
nor the harness. A check's result comes from the pull request's own workflow files, so `advance` and `merge` ask the
same questions again.

Commands:
  start --issue N [--local]     Check the issue and create the branch. Then start a Copilot session for the next step,
                                or with --local only name the branch. If GitHub holds the session's checks for
                                approval, tell a person. In a fork, only --local works.
  advance (--number N | --sha SHA)
                                Mark a finished step ready, merge a reviewed one, and start what comes next. If a check
                                failed, let the step's session go on. Whatever stops this is said to a person.
  watch                         The safety net, on a schedule: move every open step on, also if an event got lost, and
                                tell a person about a step that nothing moves.
  merge --number N [--local]    Merge one reviewed step. With --local, where no workflows run: run the same checks
                                here, on a clean checkout of the pull request's head.
  finish --issue N              Open the last pull request, into the default branch, or update its list. A person merges it.

Nothing here merges into another branch than `modernization/*`.

Environment: GH_TOKEN, GITHUB_REPOSITORY, optional AGENT_TOKEN (GH_AW_AGENT_TOKEN: it starts Copilot, and its events
start workflows), AGENTIC_WORKFLOWS, BLOCKED_USERS, DEFAULT_BRANCH (`advance` and `watch`), DRY_RUN=1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import NamedTuple
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_continue  # noqa: E402  (tooling/ci, next to this script)

CLI = (2, 48)  # the oldest GitHub CLI that knows `gh api --slurp`
NAME = r"\d{3,7}-[a-z0-9]+(?:-[a-z0-9]+)*"
BRANCH = re.compile(rf"modernization/({NAME})")
LABEL, READY, NEEDS_INFO = "modernize:app", "modernize:ready", "sdd:needs-info"
OLD_CODE, TARGET = "Old code", "Target language"
CONFIG = "modernization.toml"
CASES = "modernization/cases"
# What no modernization changes: the harness, which checks it, and the rules that its agents and reviewers follow.
PROTECTED = (".github", ".specify", "tooling", "REVIEW.md", "AGENTS.md", "CLAUDE.md", ".gitattributes")
COMMENT = re.compile(r"https://[\w.-]+/([\w.-]+/[\w.-]+)/(?:issues|pull)/[1-9]\d*#(issuecomment-|discussion_r)(\d+)")
# The two checks that a step needs, and the labels that hold it back.
CHECKS = ("SDD gates", "Project checks")
# What a session can repair. Other checks, such as the jobs of a review that broke, tell a person what to do.
REPAIRABLE = ("Project checks", "Dependency review")
HOLDING = ("sdd:needs-input", "sdd:review-triage", "sdd:re-triage", "sdd:re-review", "sdd:spec-changes-requested",
           "sdd:exempt")
SESSION_WAIT, SESSION_POLL = 1200, 30  # seconds: a session can run for minutes after its last push
FIRST_LOOKS, FIRST_POLL = 12, 10  # Copilot's first commit and its checks normally appear within seconds
QUIET = timedelta(hours=4)  # without any change, `watch` tells a person
REVIEW_DUE = "the next review is due"
WAITS = "nothing to do: it waits for an answer"
HELD = "nothing to do: GitHub holds its checks until someone approves them"
POINTS = ("<!-- modernization-points:start -->", "<!-- modernization-points:end -->")
BODY_LIMIT = 60000  # GitHub allows 65536 characters
AGENT, MODEL = "sdd-developer", "claude-opus-5.6"
COPILOT = "copilot-swe-agent[bot]"
REVIEW_FIELDS = re.compile(r"^(step|commit|verdict|reviewer):[ \t]*(\S.*?)[ \t]*$", re.M)
READY_MUTATION = ("mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) "
                  "{ pullRequest { isDraft } } }")


class Run(NamedTuple):
    """The modernization that a pull request belongs to."""
    name: str
    final: bool  # into the default branch, not one step into the modernization branch

    @property
    def issue(self) -> int:
        return int(self.name.partition("-")[0])

    @property
    def branch(self) -> str:
        return f"modernization/{self.name}"

    @property
    def directory(self) -> str:
        return f"specs/{self.name}"


class Stop(Exception):
    """Why nothing was done, in words for the person who reads it."""


# --- Recognition ------------------------------------------------------------------

def recognize(base: str, head: str, default: str, same_repo: bool) -> Run | None:
    """By the branches alone. `problems` then checks everything else. Another repository's branch never counts."""
    if not same_repo or not default:
        return None
    if into := BRANCH.fullmatch(base):
        return Run(into[1], False)
    out_of = BRANCH.fullmatch(head)
    return Run(out_of[1], True) if out_of and base == default else None


def form_fields(body: str) -> dict[str, str]:
    """The answers of an issue form, by label."""
    parts = re.split(r"(?m)^### +(.+?)[ \t]*\r?$", body or "")
    answers = {label: text.strip() for label, text in zip(parts[1::2], parts[2::2])}
    return {label: text for label, text in answers.items() if text and text != "_No response_"}


def old_code(body: str) -> str:
    """The folder of the old code, as the requester wrote it, or '' if that isn't one."""
    text = form_fields(body).get(OLD_CODE, "").strip("`").replace("\\", "/").strip()
    path = PurePosixPath(text.removeprefix("./"))
    return path.as_posix() if text and not path.is_absolute() and ".." not in path.parts and path.parts else ""


def issue_problems(issue: dict, has_write: Callable[[str], bool]) -> list[str]:
    """Why an issue doesn't ask for a modernization."""
    user, found = issue.get("user") or {}, []
    if "pull_request" in issue or issue.get("state") != "open":
        found.append("it isn't an open issue")
    if LABEL not in {label["name"] for label in issue.get("labels") or []}:
        found.append(f"it doesn't have the label `{LABEL}`")
    if user.get("type") != "User" or not has_write(user.get("login") or ""):
        found.append("no person with write access wrote it")
    if not old_code(issue.get("body") or ""):
        found.append(f"the field *{OLD_CODE}* doesn't name a folder of the repository")
    if not form_fields(issue.get("body") or "").get(TARGET):
        found.append(f"the field *{TARGET}* is empty")
    return found


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + "/")


def scope_problems(run: Run, old: str, changed: list[str]) -> list[str]:
    """What the pull request changes but must not. `changed` leaves out what came from the default branch."""
    found = []
    for folders, why in (([old], "the old code stays as it is, because the new code is compared with it"),
                         (PROTECTED, "the harness changes only in its own pull requests")):
        paths = [path for path in changed if any(_inside(path, folder) for folder in folders)]
        if paths:
            found.append(f"It changes {shown(paths)}: {why}.")
    others = [path for path in changed if path.startswith("specs/") and path.count("/") > 1
              and not _inside(path, run.directory)]
    if others:
        found.append(f"It changes {shown(others)}: a modernization owns only `{run.directory}/`.")
    return found


def shown(paths: list[str]) -> str:
    more = f" and {len(paths) - 5} more" if len(paths) > 5 else ""
    return ", ".join(f"`{path}`" for path in paths[:5]) + more


def config_problems(run: Run, old: str, root: Path) -> list[str]:
    """Whether the comparison with the requested old code is still switched on."""
    import tomllib

    try:
        config = tomllib.loads((root / CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [f"Can't read `{CONFIG}`: {error}."]
    source = config.get("source") if isinstance(config.get("source"), dict) else {}
    path = source.get("path")
    found = []
    if not isinstance(path, str) or PurePosixPath(path).as_posix() != old:
        found.append(f"`{CONFIG}` must compare the new code with the old code that the issue names: `[source] path` is "
                     f"{f'`{path}`' if path else 'missing'} instead of `{old}`.")
    if config.get("spec") != run.directory:
        found.append(f"`spec` in `{CONFIG}` must be `{run.directory}`.")
    return found


def decisions(root: Path) -> set[str]:
    """The link of every decision that lets a gap or a difference pass."""
    import tomllib

    def links(value: object) -> Iterator[str]:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "decision" and not isinstance(item, dict):
                    yield str(item)
                else:
                    yield from links(item)
        elif isinstance(value, list):
            for item in value:
                yield from links(item)

    found = set(links(tomllib.loads((root / CONFIG).read_text(encoding="utf-8"))))
    for path in sorted((root / CASES).rglob("*.json")):
        found |= set(links(json.loads(path.read_text(encoding="utf-8"))))
    return found


def decision_problems(repo: str, links: set[str], has_write: Callable[[str], bool]) -> list[str]:
    """Each link has to lead to a comment in this repository by a person with write access."""
    found = []
    for link in sorted(links):
        match = COMMENT.fullmatch(link)
        comment = {}
        if match and match[1].lower() == repo.lower():
            kind = "issues" if match[2] == "issuecomment-" else "pulls"
            try:
                comment = api(f"repos/{repo}/{kind}/comments/{match[3]}")
            except subprocess.CalledProcessError as error:
                if "HTTP 404" not in (error.stderr or ""):
                    raise
        user = comment.get("user") or {}
        # Automatic continuation posts with a person's token.
        automatic = auto_continue.RELAY_RE.search(comment.get("body") or "")
        if (comment.get("html_url", "").lower() != link.lower() or user.get("type") != "User" or automatic
                or not has_write(user["login"])):
            found.append(f"{link} isn't a decision by a person with write access.")
    return found


def review_problems(run: Run, root: Path, head: str) -> list[str]:
    """Where no review automation runs, another agent's review is in the modernization's directory. It names the
    commit that it covers. After that, only the ledger, the questions and the reviews may change."""
    def git(*args: str) -> int:
        return subprocess.run(["git", *args], cwd=root, capture_output=True).returncode

    ledger = auto_continue.parse_ledger((root / run.directory / "gates.md").read_text(encoding="utf-8"))["data"]
    path = f"{run.directory}/reviews/{ledger.get('step', '')}.md"
    try:
        text = (root / path).read_text(encoding="utf-8")
    except OSError:
        return [f"Nobody has reviewed this step yet: `{path}` is missing."]
    front = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
    fields = dict(REVIEW_FIELDS.findall(front[1])) if front else {}
    commit = fields.get("commit", "")
    if fields.get("step") != ledger.get("step") or not fields.get("reviewer") or not re.fullmatch("[0-9a-f]{40}", commit):
        return [f"`{path}` must name the `step`, the `commit`, the `reviewer` and the `verdict`."]
    # The reviewer's own words: "Conforms" or "Conforms with notes".
    if not re.match(r"\W*(?:conforms|pass)\b", fields.get("verdict", ""), re.I):
        return [f"The review in `{path}` asks for changes."]
    own = [f":(exclude){run.directory}/{name}" for name in ("gates.md", "questions.md", "reviews")]
    if git("merge-base", "--is-ancestor", commit, head) or git("diff", "--quiet", commit, head, "--", ".", *own):
        return [f"The review in `{path}` covers `{commit[:7]}`, but the code changed since. Review it again."]
    return []


def step_problems(run: Run, root: Path) -> list[str]:
    """A step has to move the modernization on. Otherwise an empty pull request would merge, and the same module would
    start again after each merge, without an end."""
    def before(name: str) -> str:
        shown_file = subprocess.run(["git", "show", f"refs/remotes/origin/{run.branch}:{run.directory}/{name}"], cwd=root,
                                    capture_output=True, text=True, encoding="utf-8")
        return shown_file.stdout if shown_file.returncode == 0 else ""

    def statuses(text: str) -> dict[str, str]:
        return {module["name"]: module.get("status", "") for module in (json.loads(text)["modules"] if text else [])}

    old = auto_continue.parse_ledger(before("gates.md"))
    new = auto_continue.parse_ledger((root / run.directory / "gates.md").read_text(encoding="utf-8"))
    if new["tasks_done"] <= old["tasks_done"]:
        return [f"No work is logged yet: the ledger's history has nothing new compared with `{run.branch}`."]
    plan, step = root / run.directory / "modules.json", new["data"].get("step", "")
    was, now = statuses(before("modules.json")), statuses(plan.read_text(encoding="utf-8") if plan.exists() else "")
    if undone := [name for name, status in was.items() if status == "done" and now.get(name) != "done"]:
        return [f"The module `{undone[0]}` was done before this step, so it has to stay done. Repair it here if it's wrong."]
    if step == "understand":
        moved, state = old["data"].get("understand") != "done", "this step was already done"
    else:
        # A module can leave the plan: nobody needs it, or its code is in another one now. `Project checks` wants each old
        # file in a module or under `not_ported`. Under a new name, it would only start again, so fewer have to be open.
        left = step in was and step not in now
        still_open = [sum(status != "done" for status in plan_.values()) for plan_ in (was, now)]
        # After the last module, a step can repair what the reviews of the whole find. Then no module starts again.
        moved = (still_open[1] < still_open[0] if left else was.get(step) != now.get(step)) or (
            bool(was) and set(was.values()) == {"done"})
        state = (f"the module `{step}` left it, but as many are open as before" if left else
                 f"the module `{step}` was already `{was[step]}`" if step in was else f"the module `{step}` isn't in the plan")
    return [] if moved else [f"This step changed nothing in the plan: {state}. Port the module that `modernize.py next` names, or "
                             "ask the question that blocks it and apply the answer. A step that takes a module out of the plan "
                             "has the name of that module."]


def problems(repo: str, run: Run, changed: list[str], draft: bool, root: Path, head: str) -> list[str]:
    """Why this pull request can't use what the constitution allows for modernizations."""
    has_write = auto_continue.write_checker(repo, os.environ.get("BLOCKED_USERS", ""), strict=True)
    issue = api(f"repos/{repo}/issues/{run.issue}")
    if wrong := issue_problems(issue, has_write):
        return [f"#{run.issue} doesn't ask for a modernization: {'; '.join(wrong)}."]
    old = old_code(issue["body"])
    found = scope_problems(run, old, changed)
    if draft:
        return found
    found += config_problems(run, old, root)
    if not found:
        found += decision_problems(repo, decisions(root), has_write)
    if not run.final:
        found += step_problems(run, root)
        if not automation(repo):
            found += review_problems(run, root, head)
    return found


def automation(repo: str) -> bool:
    """Whether this repository's workflows review pull requests. If not, a step brings its own review. Workflows pass
    the variable. A local session reads it, and can't go on if GitHub doesn't tell."""
    value = os.environ.get("AGENTIC_WORKFLOWS")
    for path in ("actions/variables/AGENTIC_WORKFLOWS", "actions/organization-variables?per_page=100"):
        if value is not None:
            break
        try:
            found = api(f"repos/{repo}/{path}")
        except subprocess.CalledProcessError as error:
            # A repository without an organization has no such variables: GitHub answers 422.
            if not re.search("HTTP (404|422)", error.stderr or ""):
                raise
            continue
        value = found.get("value") or next((item["value"] for item in found.get("variables", [])
                                            if item["name"] == "AGENTIC_WORKFLOWS"), None)
    return (value or "").lower() == "on"


# --- GitHub -------------------------------------------------------------------------

def api(path: str, method: str = "GET", token: str = "", **fields: object) -> dict:
    args = ["gh", "api", "--method", method, path] + (["--input", "-"] if fields else [])
    if method != "GET" and os.environ.get("DRY_RUN") in ("1", "true"):
        print(f"DRY RUN: {' '.join(args)} {json.dumps(fields)}")
        return {}
    env = {**os.environ, "GH_TOKEN": token} if token else None
    out = subprocess.run(args, check=True, capture_output=True, text=True, encoding="utf-8", env=env,
                         input=json.dumps(fields) if fields else None).stdout
    return json.loads(out) if out.strip() else {}


def agent_token() -> str:
    """The token of a person, so that what it does starts Copilot and workflows. Locally, gh has one anyway."""
    return os.environ.get("AGENT_TOKEN", "")


def pull(repo: str, number: int) -> tuple[dict, Run | None]:
    pr = api(f"repos/{repo}/pulls/{number}")
    default = pr["base"]["repo"]["default_branch"]
    same = ((pr["head"].get("repo") or {}).get("full_name") or "").lower() == repo.lower()
    return pr, recognize(pr["base"]["ref"], pr["head"]["ref"], default, same)


def request_of(repo: str, number: int) -> dict:
    """The issue, if it asks for a modernization."""
    issue = api(f"repos/{repo}/issues/{number}")
    has_write = auto_continue.write_checker(repo, os.environ.get("BLOCKED_USERS", ""), strict=True)
    if wrong := issue_problems(issue, has_write):
        raise Stop(f"#{number} doesn't ask for a modernization: {'; '.join(wrong)}")
    return issue


def branch_of(repo: str, number: int) -> str:
    found = [ref["ref"].removeprefix("refs/heads/")
             for ref in api(f"repos/{repo}/git/matching-refs/heads/modernization/{number:03d}-")]
    if len(found) > 1:
        raise Stop(f"#{number} has several branches: {', '.join(found)}. Delete all but one")
    return found[0] if found else ""


def open_pulls(repo: str, base: str) -> list[dict]:
    pages = auto_continue.gh_pages(f"repos/{repo}/pulls?state=open&base={quote(base, safe='')}&per_page=100")
    return [pr for page in pages for pr in page]


# --- Moving on --------------------------------------------------------------------------

def slug(title: str) -> str:
    words = re.findall(r"[a-z0-9]+", re.sub(r"^\[[^\]]*\]:?", "", title).lower())
    return "-".join(words[:4])[:40].strip("-") or "app"


def docs(repo: str, page: str) -> str:
    """An absolute link. A relative one in a comment starts at the page of the comment."""
    import notify

    return f"{notify.docs_base(repo)}docs/{page}"


def start(repo: str, number: int, local: bool) -> str:
    issue = request_of(repo, number)
    about, old = api(f"repos/{repo}"), old_code(issue["body"])
    default = about["default_branch"]
    if about["fork"] and not local:
        raise Stop("this repository is a fork. Review triage can't run there, so nothing would fix what the reviews find. Use a "
                   f"repository made from the template ([setup]({docs(repo, 'setup.md#use-this-baseline-in-a-new-repository')})). "
                   "Or turn the workflows off with `tooling/repo/enable-agentic-workflows.sh --off`, and run "
                   f"`/speckit-agentic-modernize {number}` in a local session")
    try:
        listed = api(f"repos/{repo}/contents/{quote(old)}?ref={quote(default, safe='')}")
    except subprocess.CalledProcessError as error:
        if "HTTP 404" not in (error.stderr or ""):
            raise
        listed = {}
    if not isinstance(listed, list):
        raise Stop(f"there's no folder `{old}` on `{default}`. Add the old code there first")
    branch = branch_of(repo, number)
    if not branch:
        branch = f"modernization/{number:03d}-{slug(issue['title'])}"
        tip = api(f"repos/{repo}/git/ref/heads/{quote(default, safe='/')}")["object"]["sha"]
        api(f"repos/{repo}/git/refs", "POST", ref=f"refs/heads/{branch}", sha=tip)
    if local:
        return f"the modernization branch is {branch}"
    return f"{branch}: {proceed(repo, Run(branch.partition('/')[2], False))}"


def proceed(repo: str, run: Run) -> str:
    """Start the next step of a modernization, unless one is open."""
    if step := next(iter(open_pulls(repo, run.branch)), None):
        return f"#{step['number']} is open. Comment `@copilot continue` there to go on"
    gates = auto_continue.read_file(repo, f"{run.directory}/gates.md", run.branch)
    if auto_continue.parse_ledger(gates)["data"].get("understand") != "done":
        return session(repo, run, "understand", "Start with the step `understand`.")
    step, modules = next_module(auto_continue.read_file(repo, f"{run.directory}/modules.json", run.branch))
    if step == "verify":
        return finish(repo, run)
    if step == "ask":
        first = modules.split(",")[0]
        return session(repo, run, first, f"Only blocked modules are left ({modules}). Ask all their questions in one round.")
    return session(repo, run, modules, f"The next module is `{modules}`.")


def next_module(text: str) -> tuple[str, str]:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "speckit/extensions/agentic/scripts/python"))
    import modernize

    try:
        return modernize.next_step(modernize.parse_modules(text))
    except modernize.Invalid as error:
        raise Stop(f"modules.json on the modernization branch is broken: {error}") from None


def session(repo: str, run: Run, step: str, what: str) -> str:
    """Assign Copilot with the modernization branch as its base. It starts only if it isn't assigned yet."""
    token = agent_token()
    if not token:
        raise Stop("GH_AW_AGENT_TOKEN isn't set, so Copilot can't be started. Run "
                   f"`/speckit-agentic-modernize {run.issue}` in a local session instead")
    path = f"repos/{repo}/issues/{run.issue}/assignees"
    left = api(path, "DELETE", token, assignees=[COPILOT])
    if any(user["login"] in ("Copilot", "copilot-swe-agent", COPILOT) for user in left.get("assignees") or []):
        raise Stop("Copilot is still assigned to the issue, so assigning it again starts nothing. Remove it there")
    api(path, "POST", token, assignees=[COPILOT], agent_assignment={
        "target_repo": repo, "base_branch": run.branch, "custom_agent": AGENT, "model": MODEL,
        "custom_instructions": f"Run /speckit-agentic-modernize #{run.issue}. {what} Your pull request goes into "
                               f"`{run.branch}`, never into the default branch. Follow *Modernizing an application* in "
                               ".github/copilot-instructions.md."})
    try:
        first_checks(repo, run)
    except Exception as error:  # Copilot has started. `advance` and `watch` look again.
        print(f"::warning::Can't tell whether GitHub holds its checks: {told(error)}")
    return f"started Copilot for the step `{step}`"


def first_checks(repo: str, run: Run) -> None:
    """Look whether GitHub holds the checks of Copilot's first commit. If it holds all of a commit, no run ends that could
    start this script, and the schedule would notice it only hours later."""
    for _ in range(FIRST_LOOKS):
        time.sleep(FIRST_POLL)
        step = next(iter(open_pulls(repo, run.branch)), None)
        if step and newest_runs(repo, step["head"]["sha"]):
            tell_held(repo, step, run)
            return


def newest_runs(repo: str, sha: str) -> list[dict]:
    """The newest run of each workflow on a commit of a pull request. A held one stays in the list after somebody started
    another. Copilot's reviews have another event: GitHub holds the runs that they start whatever the setting says."""
    runs = api(f"repos/{repo}/actions/runs?head_sha={sha}&event=pull_request&per_page=100")["workflow_runs"]
    return list({run["path"]: run for run in sorted(runs, key=lambda run: run["id"])}.values())


def tell_held(repo: str, pr: dict, run: Run) -> bool:
    """Whether GitHub holds checks of the last commit for approval. A person hears it once for each commit."""
    import notify

    sha = pr["head"]["sha"]
    held = [f"[{one['name']}]({one['html_url']})" for one in newest_runs(repo, sha) if one["conclusion"] == "action_required"]
    if held and sha not in {asked.get("head") for asked in notify.earlier(auto_continue.pr_comments(repo, pr["number"]), "held")}:
        alarm(repo, pr["number"], run, f"GitHub holds the checks of {sha[:7]} until someone approves them: {', '.join(held)}", sha,
              "1. Turn off **Require approval for workflow runs** under *Settings → Copilot → Cloud agent* "
              f"([setup]({docs(repo, 'setup.md#manual-steps')})). Otherwise, GitHub holds the checks of every push by "
              "Copilot.\n2. Select **Approve and run workflows** in the merge box of this pull request. Then it goes on by "
              f"itself.\n\n{notify.marker('held', head=sha)}")
    return bool(held)


def checks(repo: str, sha: str) -> dict[str, dict]:
    """The newest check run of each name on a commit."""
    pages = json.loads(auto_continue.gh_text(
        ["api", "--paginate", "--slurp", f"repos/{repo}/commits/{sha}/check-runs?per_page=100"]))
    newest: dict[str, dict] = {}
    for check in sorted((run for page in pages for run in page["check_runs"]), key=lambda run: run["id"]):
        newest[check["name"]] = check
    return newest


def check_blocker(found: dict[str, dict], needed: tuple[str, ...] = CHECKS) -> str:
    for name, check in found.items():
        if check["status"] != "completed":
            return f"`{name}` is still running"
        if check["conclusion"] not in ("success", "neutral", "skipped"):
            return f"`{name}` ended with {check['conclusion']}"
    # A skipped check proved nothing, and one from another app is only a name.
    passed = {name for name, check in found.items()
              if check["conclusion"] == "success" and (check.get("app") or {}).get("slug") == "github-actions"}
    left = [name for name in needed if name not in passed]
    return f"{' and '.join(f'`{name}`' for name in left)} didn't pass yet" if left else ""


def failed_check(found: dict[str, dict], draft: bool) -> str:
    """A check that only new work can repair. After the draft, SDD gates is also red while reviews and threads are open.
    A job that takes too long ends as cancelled."""
    return next((name for name, check in sorted(found.items())
                 if check["status"] == "completed" and name in (*REPAIRABLE, *(CHECKS if draft else ()))
                 and check["conclusion"] in ("failure", "timed_out", *(("cancelled",) if name in REPAIRABLE else ()))), "")


def review_blocker(repo: str, pr: dict) -> str:
    """What this repository's review automation still has to do. Nobody else looks at a step, so its reviews have to
    cover the last change, and all that they found has to be closed."""
    import code_review

    hub = code_review.GitHub(repo, code_review.sweep.gh_text)
    threads = code_review.sweep.fetch_threads(repo, pr["number"])
    if code_review.sweep.review_thread_counts(threads, code_review.sweep.decision_checker(repo))[0]:
        return "a review thread is open"
    steps, person, _, timeline = code_review.due(hub, pr["number"])
    if steps or person:
        return person or REVIEW_DUE
    reviews, since = hub.pages(f"pulls/{pr['number']}/reviews"), code_review.ready_at(timeline)
    if not code_review.spec_reviews(reviews, since):
        return "the spec-conformance review isn't there yet"
    if code_review.spec_running(code_review.sweep.spec_runs(repo, pr, since or pr["created_at"]), reviews):
        return "a spec-conformance review is still running"
    return ""


def merge_blocker(repo: str, pr: dict, run: Run | None, local: bool) -> str:
    """Why this pull request can't be merged now. Only a step can: a person merges into every other branch."""
    if run is None or run.final:
        return f"a person merges into `{pr['base']['ref']}`"
    if pr["state"] != "open" or pr["draft"]:
        return "it isn't ready for review"
    if held := [name for name in HOLDING if name in {label["name"] for label in pr["labels"]}]:
        return f"it has the label `{held[0]}`"
    reviews = automation(repo)
    if local and reviews:
        return "this repository's workflows review and merge it, so leave out --local"
    found = checks(repo, pr["head"]["sha"])
    if local:
        # Local checks add to what ran on GitHub. They never replace a failure there.
        if blocker := check_blocker(found, ()):
            return blocker
    elif not found:
        return "no check ran for it. If this repository runs no workflows, use --local"
    elif blocker := check_blocker(found):
        return blocker
    if reviews:
        fetch(run.branch, pr["head"]["ref"])
        if blocker := review_blocker(repo, pr):
            return blocker
    return behind(repo, pr, run)


def behind(repo: str, pr: dict, run: Run) -> str:
    compared = api(f"repos/{repo}/compare/{quote(run.branch, safe='')}...{pr['head']['sha']}?per_page=1")
    return f"it lacks commits of `{run.branch}`. Merge that branch into it" if compared["behind_by"] else ""


def merge(repo: str, number: int, local: bool) -> str:
    pr, run = pull(repo, number)
    if blocker := merge_blocker(repo, pr, run, local):
        raise Stop(f"#{number} can't be merged: {blocker}")
    request_of(repo, run.issue)
    if local:
        check_here(repo, pr, run)
    elif wrong := judged(repo, pr, run):
        raise Stop(f"#{number} can't be merged: {wrong[0]}")
    # All that takes time. What counts is what is there now.
    live, still = pull(repo, number)
    if still != run or live["head"]["sha"] != pr["head"]["sha"]:
        raise Stop(f"#{number} changed during the check. Try again")
    if blocker := merge_blocker(repo, live, still, local):
        raise Stop(f"#{number} can't be merged: {blocker}")
    title = f"{pr['title']} (#{number})"
    # GitHub holds the checks of what GITHUB_TOKEN pushes until somebody approves them. So while the last pull request is
    # open, the person's token merges into its branch.
    token = agent_token() if last_pull(repo, run, pr["base"]["repo"]["default_branch"]) else ""
    # `sha` makes GitHub refuse the merge if somebody pushed in the meantime.
    api(f"repos/{repo}/pulls/{number}/merge", "PUT", token, sha=pr["head"]["sha"], merge_method="squash", commit_title=title,
        commit_message=f"Refs #{run.issue}")
    return f"merged #{number} into {run.branch}"


def fetch(*branches: str) -> None:
    subprocess.run(["git", "fetch", "--quiet", "origin",
                    *(f"+refs/heads/{name}:refs/remotes/origin/{name}" for name in branches)], check=True)


@contextmanager
def checkout(commit: str) -> Iterator[Path]:
    """A clean checkout of a commit, apart from the one that somebody works in."""
    with tempfile.TemporaryDirectory(prefix="modernize-", ignore_cleanup_errors=True) as name:
        tree = Path(name).resolve() / "head"
        subprocess.run(["git", "worktree", "add", "--quiet", "--detach", str(tree), commit], check=True)
        try:
            yield tree
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(tree)], check=True)


def judged(repo: str, pr: dict, run: Run) -> list[str]:
    """`problems` of a finished step, from this script: a check on the pull request could come from files that it changed."""
    import sdd_gates

    default, head = pr["base"]["repo"]["default_branch"], pr["head"]["sha"]
    fetch(default, run.branch, pr["head"]["ref"])
    base = f"refs/remotes/origin/{run.branch}"
    changed = sdd_gates.still_different(sdd_gates.changed_files(base, head), base, head)
    gates = Path(__file__).resolve().parents[1] / "speckit/extensions/agentic/scripts/python/gates.py"
    with checkout(head) as tree:
        found = problems(repo, run, sdd_gates.still_different(changed, f"refs/remotes/origin/{default}", head), False, tree, head)
        ledger = subprocess.run([sys.executable, str(gates), "check", "--feature-dir", run.directory, "--require", "step"],
                                cwd=tree, capture_output=True, text=True, encoding="utf-8")
        return found + ([ledger.stdout.strip() or ledger.stderr.strip()[-500:]] if ledger.returncode else [])


def check_here(repo: str, pr: dict, run: Run) -> None:
    """What `SDD gates` and `Project checks` do, for a repository where no workflow runs."""
    import triage_sweep

    default, head = pr["base"]["repo"]["default_branch"], pr["head"]["sha"]
    fetch(default, run.branch, pr["head"]["ref"])
    decides = triage_sweep.decision_checker(repo)
    unresolved, escalated = triage_sweep.review_thread_counts(triage_sweep.fetch_threads(repo, pr["number"]), decides)
    environment = {**os.environ, "GITHUB_REPOSITORY": repo, "BASE_SHA": pr["base"]["sha"], "HEAD_SHA": head,
                   "BASE_REF": run.branch, "HEAD_REF": pr["head"]["ref"], "SAME_REPO": "true", "DEFAULT_BRANCH": default,
                   "IS_DRAFT": "false", "EXEMPT": "false", "TRIAGE_RUNNING": "false", "PR_BODY": pr["body"] or "",
                   "UNRESOLVED_THREADS": str(unresolved), "ESCALATED_THREADS": str(len(escalated)),
                   "AGENTIC_WORKFLOWS": "off"}
    with checkout(head) as tree:
        here = Path(__file__).resolve().parent
        for name, command in (
                ("SDD gates", [str(here / "sdd_gates.py")]),
                ("The comparison of old and new code",
                 [".specify/extensions/agentic/scripts/python/modernize.py", "check", "--main", f"origin/{default}"])):
            if subprocess.run([sys.executable, *command], cwd=tree, env=environment).returncode:
                raise Stop(f"#{pr['number']} can't be merged: {name} failed (see above)")


def running(repo: str, branch: str) -> bool:
    return any(run["status"] != "completed" for run in
               auto_continue.agent_sessions(auto_continue.branch_runs(repo, branch)))


def session_ended(repo: str, branch: str, wait: int) -> bool:
    """Wait for Copilot's session, because it can push again. Nothing starts this script when a session ends."""
    deadline = time.monotonic() + wait
    while running(repo, branch):
        if time.monotonic() >= deadline:
            return False
        time.sleep(SESSION_POLL)
    return True


def step_of(repo: str, sha: str) -> int:
    """The open pull request into or from a modernization branch with this head, or 0."""
    return next((pr["number"] for pr in api(f"repos/{repo}/commits/{sha}/pulls") if pr["state"] == "open"
                 and (BRANCH.fullmatch(pr["base"]["ref"]) or BRANCH.fullmatch(pr["head"]["ref"]))), 0)


def progress(repo: str, pr: dict, run: Run) -> str:
    """What the ledger says about the step: `done`, `waits` for an answer, `unasked` if it waits without a question,
    `working`, or `unlogged`. The first commit of a session is empty, and its ledger still says that the previous step
    is done."""
    ledger = auto_continue.read_ledger(repo, run.directory, pr["head"]["sha"])
    if ledger["data"].get("awaiting") == "human":
        return "waits" if ledger["questions_open"] else "unasked"
    if ledger["data"].get("step_state", "done") != "done":
        return "working"
    base = auto_continue.read_ledger(repo, run.directory, run.branch)
    return "done" if ledger["tasks_done"] > base["tasks_done"] else "unlogged"


def advance(repo: str, number: int, idle: bool = False) -> str:
    """Whatever this pull request needs next. Every run reads the live state, so an extra one does no harm. `idle`: the
    schedule asks, not an event. Then this run also does what the triage sweep does after an event."""
    pr, run = pull(repo, number)
    if run and run.final and pr["state"] == "open":
        return finish(repo, run)
    if run is None or run.final or pr["state"] != "open":
        return "nothing to do: it isn't an open step of a modernization"
    tell_held(repo, pr, run)
    if pr["draft"] and (state := progress(repo, pr, run)) != "done":
        if state == "waits":
            return WAITS
        if running(repo, pr["head"]["ref"]):
            return "waiting: Copilot still works on it"
        if state == "unasked":
            return repair(repo, pr, "The ledger waits for a person, but `questions.md` has no open question. Ask it there, "
                          "or go on")
        if state == "unlogged":
            return repair(repo, pr, "Nothing new is in the ledger, so nobody can tell that this step is done. Do it, or log "
                          "what is done")
        return repair(repo, pr, "") if idle else "waiting: the step isn't finished"
    if not session_ended(repo, pr["head"]["ref"], 0 if idle else SESSION_WAIT):
        return "waiting: Copilot still works on it"
    pr, run = pull(repo, number)  # The session may have pushed until now.
    if run is None or pr["state"] != "open" or pr["draft"] and progress(repo, pr, run) != "done":
        return "waiting: it changed in the meantime"
    held = tell_held(repo, pr, run)
    request_of(repo, run.issue)
    found = checks(repo, pr["head"]["sha"])
    if failed := failed_check(found, pr["draft"]):
        return repair(repo, pr, f"The check `{failed}` failed for {pr['head']['sha'][:7]}")
    if wrong := judged(repo, pr, run):
        return repair(repo, pr, wrong[0])
    if lacks := behind(repo, pr, run):
        return repair(repo, pr, f"This pull request can't merge: {lacks}")
    if not pr["draft"]:
        try:
            said = merge(repo, number, False)
        except Stop as stop:
            if idle or REVIEW_DUE in str(stop):
                # It starts the reviews and the triage, and clears what a cancelled round left behind.
                auto_continue.gh_text(["workflow", "run", "sdd-triage-sweep.yml", "--repo", repo, "--ref",
                                       os.environ["DEFAULT_BRANCH"], "-f", f"pr={number}"])
            if failed := failed_round(repo, pr):
                alarm(repo, number, run, f"[review triage]({failed}) failed, so nothing fixes what the reviews found", "round",
                      "Open that run to see why. Once it's fixed, add the label `sdd:re-triage` to this pull request.")
                return "nothing to do: review triage failed"
            return HELD if held else f"waiting: {stop}"
        return go_on(repo, run, pr, said)
    if blocker := check_blocker({name: check for name, check in found.items() if name in CHECKS}):
        return HELD if held else f"waiting: {blocker}"
    # With the person's token, so that the reviews start.
    api("graphql", "POST", agent_token(), query=READY_MUTATION, variables={"id": pr["node_id"]})
    return "marked it ready for review"


def repair(repo: str, pr: dict, problem: str) -> str:
    """Nobody works on the step, and it isn't finished. Let its session go on, with the limits that every continuation
    has, or tell a person that it stopped."""
    import notify

    problem = notify.one_line(problem, 500).rstrip(".")
    has_write = auto_continue.write_checker(repo, os.environ.get("BLOCKED_USERS", ""), strict=True)
    action, reason = auto_continue.check_pr(repo, pr, has_write, agent_token(), os.environ.get("DRY_RUN") in ("1", "true"),
                                            problem=problem)
    said = f"{problem}. {action}: {reason}" if problem else f"{action}: {reason}"
    return f"waiting: {said}" if action == "skip" else said


def open_threads(repo: str, number: int) -> tuple[int, list[str]]:
    """How many review threads block the merge, and which of them wait for a person."""
    import triage_sweep

    return triage_sweep.review_thread_counts(triage_sweep.fetch_threads(repo, number), triage_sweep.decision_checker(repo))


def escalated(repo: str, number: int) -> bool:
    """Whether a review thread waits for a person. That has its own notice."""
    return bool(open_threads(repo, number)[1])


def failed_round(repo: str, pr: dict) -> str:
    """The link to the last round of review triage if it failed and left findings that nobody else was asked about. The
    round starts this script from one of its last jobs, so what counts is its jobs, not only its result."""
    import triage_sweep

    rounds = [run for run in triage_sweep.fetch_recent_triage_runs(repo, pr["created_at"])
              if run["conclusion"] not in ("skipped", "action_required")]
    # Somebody can run an older round again.
    last = max(triage_sweep._runs_for(rounds, pr["number"]), key=lambda run: run["run_started_at"], default=None)
    if not last:
        return ""
    jobs = api(f"repos/{repo}/actions/runs/{last['id']}/jobs?per_page=100")["jobs"]
    if not {last["conclusion"], *(job["conclusion"] for job in jobs)} & triage_sweep.FAILED_CONCLUSIONS:
        return ""
    threads, asked = open_threads(repo, pr["number"])
    return f"{last['html_url']}/attempts/{last['run_attempt']}" if threads > len(asked) else ""


def answer_to(repo: str, pr: dict) -> int:
    """The latest comment that a person with write access wrote after the last commit, or 0. An answer that a session
    recorded is in a newer commit."""
    since = api(f"repos/{repo}/commits/{pr['head']['sha']}")["commit"]["committer"]["date"]
    has_write = auto_continue.write_checker(repo, os.environ.get("BLOCKED_USERS", ""), strict=True)
    # Automation can post with a person's token, and marks that.
    return max((comment["id"] for comment in auto_continue.pr_comments(repo, pr["number"])
                if comment["created_at"] > since and comment["user"].get("type") == "User" and "<!-- " not in comment["body"]
                and has_write(comment["user"]["login"])), default=0)


def quiet(item: dict) -> bool:
    return datetime.now(timezone.utc) - datetime.fromisoformat(item["updated_at"].replace("Z", "+00:00")) >= QUIET


def modernizations(repo: str) -> Iterator[tuple[Run, str, list[dict]]]:
    """Each modernization branch with its last commit and its open steps."""
    for ref in api(f"repos/{repo}/git/matching-refs/heads/modernization/"):
        if named := BRANCH.fullmatch(ref["ref"].removeprefix("refs/heads/")):
            run = Run(named[1], False)
            yield run, ref["object"]["sha"], open_pulls(repo, run.branch)


def watch(repo: str) -> str:
    said = []
    for run, tip, steps in modernizations(repo):
        try:
            for pr in steps:
                said.append(f"#{pr['number']}: {look_after(repo, run, pr)}")
            if not steps and (lost := no_step(repo, run)):
                alarm(repo, run.issue, run, lost, tip)
                said.append(f"#{run.issue}: {lost}")
        except Exception as error:  # One of them must not keep the others waiting.
            said.append(f"{run.branch}: {told(error)}")
    return "; ".join(said) or "no modernization waits for anything"


def look_after(repo: str, run: Run, pr: dict) -> str:
    number, head = pr["number"], pr["head"]["sha"]
    try:
        result = advance(repo, number, idle=True)
    except Exception as error:
        alarm(repo, number, run, told(error), head)
        return told(error)
    if result == WAITS and quiet(pr) and not running(repo, pr["head"]["ref"]):
        # SDD gates sets the label together with its notice.
        if "sdd:needs-input" not in {label["name"] for label in pr["labels"]}:
            alarm(repo, number, run, "a question is open, but nobody was told. See `questions.md`", head)
        elif comment := answer_to(repo, pr):
            alarm(repo, number, run, "somebody answered, but no session recorded it, so the question in `questions.md` is still "
                  "open", f"{head} {comment}")
    if result.startswith("waiting: ") and quiet(pr) and not escalated(repo, number):
        alarm(repo, number, run, result.removeprefix("waiting: "), head)
    return result


def no_step(repo: str, run: Run) -> str:
    """Why it's wrong that no step is open, or ''. Only Copilot's part: a local session starts its steps itself."""
    issue = api(f"repos/{repo}/issues/{run.issue}")
    assigned = {user["login"] for user in issue.get("assignees") or []}
    if issue["state"] != "open" or not assigned & {"Copilot", "copilot-swe-agent", COPILOT} or not quiet(issue):
        return ""
    if last_pull(repo, run, api(f"repos/{repo}")["default_branch"]):
        return ""
    return f"no step is open, although Copilot is assigned. Add `{READY}` to #{run.issue} to start the next one"


def go_on(repo: str, run: Run, pr: dict, said: str) -> str:
    """Start what comes after a merged step. If a local session works on this modernization, it goes on by itself."""
    if not pr["head"]["ref"].startswith("copilot/"):
        return f"{said}. The session that pushed it goes on"
    try:
        return f"{said}; {proceed(repo, run)}"
    except (Stop, subprocess.SubprocessError, ValueError, KeyError) as error:
        raise Stop(f"{said}, but the next step didn't start: {told(error)}. Add `{READY}` to #{run.issue} to go on") from None


def finish_issue(repo: str, number: int) -> str:
    branch = branch_of(repo, number)
    if not branch:
        raise Stop(f"#{number} has no modernization branch")
    run = Run(branch.partition("/")[2], False)
    if step := next(iter(open_pulls(repo, branch)), None):
        raise Stop(f"#{step['number']} is still open")
    waiting, modules = next_module(auto_continue.read_file(repo, f"{run.directory}/modules.json", branch))
    if waiting != "verify":
        raise Stop(f"not every module is ported: {modules}")
    return finish(repo, run)


def last_pull(repo: str, run: Run, default: str) -> dict | None:
    # GitHub's own filter by head finds nothing in a fork that belongs to the same owner as its parent.
    return next((pr for pr in open_pulls(repo, default) if pr["head"]["ref"] == run.branch
                 and ((pr["head"].get("repo") or {}).get("full_name") or "").lower() == repo.lower()), None)


def with_points(body: str, points: str) -> str:
    """The description with the current list. Whatever a person wrote around it stays."""
    before, start, rest = body.partition(POINTS[0])
    _, end, after = rest.partition(POINTS[1])
    block = f"{POINTS[0]}\n{points}\n{POINTS[1]}"
    return before + block + after if start and end else f"{body.rstrip()}\n\n### What no check can judge\n\n{block}"


def finish(repo: str, run: Run) -> str:
    """Open the last pull request. It lists everything that no check can judge, for the person who merges. If it's open
    already, bring the list up to date: the branch can change until then."""
    default = api(f"repos/{repo}")["default_branch"]
    fetch(default, run.branch)
    with checkout(f"origin/{run.branch}") as tree:
        points = open_points(tree, f"origin/{default}")
    if len(points) > BODY_LIMIT:
        points = points[:BODY_LIMIT].rpartition("\n- ")[0] + "\n- … and more: see the summary of `Project checks`."
    if last := last_pull(repo, run, default):
        old = (api(f"repos/{repo}/pulls/{last['number']}")["body"] or "").replace("\r\n", "\n")
        if (new := with_points(old, points)) != old:
            api(f"repos/{repo}/pulls/{last['number']}", "PATCH", body=new)
        return f"#{last['number']} takes the result to `{default}`, and the list in it is current"
    issue = request_of(repo, run.issue)
    subject = re.sub(r"^\[[^\]]*\]:?\s*", "", issue["title"]).strip()
    body = f"""Closes #{run.issue}

## Summary

{subject}: every module is ported. For the same input, the new code gives the same results as the old code, except where
this list says otherwise.

### What no check can judge

{POINTS[0]}
{points}
{POINTS[1]}

What the check counted is in the summary of `Project checks`: the cases per module, the lines and branches of both sides,
and lines that the coverage tool doesn't count.

Merging ends the modernization. Later changes to the new code are ordinary features
([what to do next](../blob/{default}/docs/modernization.md#after-the-merge)).

<!-- sdd-status:start -->
<!-- SDD gates keeps this block current from the ledger ({run.directory}/gates.md). -->
<!-- sdd-status:end -->

Refs #{run.issue}"""
    scope = run.name.partition("-")[2]
    pr = api(f"repos/{repo}/pulls", "POST", agent_token(), title=f"feat({scope}): {subject}"[:256], body=body, base=default,
             head=run.branch, draft=True)
    # As a draft first: only the change to ready starts the reviews.
    api("graphql", "POST", agent_token(), query=READY_MUTATION, variables={"id": pr.get("node_id", "")})
    return f"opened #{pr.get('number', '?')} into `{default}`. A person reviews and merges it"


def open_points(tree: Path, main: str) -> str:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "speckit/extensions/agentic/scripts/python"))
    import modernize

    try:
        config = modernize.load_config(tree)
        found = modernize.open_points(tree, config, modernize.load_modules(tree / config["spec"]),
                                      modernize.load_cases(tree), modernize.known_files(tree), main)
    except modernize.Invalid as error:
        raise Stop(f"the modernization branch is broken: {error}") from None
    return "\n".join(f"- {point}" for point in found).replace("<!--", "&lt;!--") or "Nothing."


def answer(repo: str, number: int, message: str) -> None:
    """Take the label off and tell the person who added it what happened."""
    subprocess.run(["gh", "issue", "edit", str(number), "--repo", repo, "--remove-label", READY], check=True)
    api(f"repos/{repo}/issues/{number}/comments", "POST", body=message)


def told(error: Exception) -> str:
    """The reason in one line, also when `gh` or `git` failed."""
    import notify

    return notify.one_line((getattr(error, "stderr", "") or "").strip() or str(error), 500).rstrip(".")


def alarm(repo: str, number: int, run: Run | None, reason: str, commit: str, how: str = "") -> None:
    """Say it where people look: nobody reads the log of a run that started by itself. Once for each commit is enough."""
    who = api(f"repos/{repo}/issues/{run.issue if run else number}")["user"]["login"]
    how = how or ("Once that's settled, run **Actions → Modernization → Run workflow** with the number of the step's pull request, "
                  "or comment `@copilot continue` there.")
    body = (f"🔔 @{who}: this modernization doesn't go on by itself: {reason.rstrip('.')}.\n\n{how}\n\n"
            f"<!-- modernization-stopped {commit} -->")
    if body not in {comment["body"] for comment in auto_continue.pr_comments(repo, number)}:
        api(f"repos/{repo}/issues/{number}/comments", "POST", body=body)


def stopped(repo: str, args: argparse.Namespace, error: Exception) -> None:
    reason = told(error)
    print(f"Stopped: {reason}.")
    if args.command == "start" and not args.local:
        answer(repo, args.issue, f"The modernization didn't start: {reason}. Add `{READY}` again once that's fixed.")
    elif args.command == "advance" and args.number:
        pr, run = pull(repo, args.number)
        # If somebody else merged or closed it meanwhile, a failed call means nothing.
        if pr["state"] == "open" or isinstance(error, Stop):
            alarm(repo, args.number, run, reason, pr["head"]["sha"])


def sentence(said: str) -> str:
    """With a capital letter, except for the name of a branch."""
    return said if BRANCH.match(said) else f"{said[0].upper()}{said[1:]}"


def cli_version() -> str:
    return subprocess.run(["gh", "--version"], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "finish"):
        command = commands.add_parser(name)
        command.add_argument("--issue", type=int, required=True)
    commands.choices["start"].add_argument("--local", action="store_true")
    step = commands.add_parser("merge")
    step.add_argument("--number", type=int, required=True)
    step.add_argument("--local", action="store_true")
    commands.add_parser("watch")
    target = commands.add_parser("advance").add_mutually_exclusive_group(required=True)
    target.add_argument("--number", type=int)
    target.add_argument("--sha")
    args = parser.parse_args(argv)
    version = re.search(r"(\d+)\.(\d+)\.\d+", cli_version())
    if version and (int(version[1]), int(version[2])) < CLI:
        print(f"Stopped: this needs the GitHub CLI {CLI[0]}.{CLI[1]} or later (https://cli.github.com), and here is {version[0]}.")
        return 1
    repo = os.environ["GITHUB_REPOSITORY"]
    try:
        if args.command == "start":
            said = start(repo, args.issue, args.local)
            if not args.local:
                answer(repo, args.issue, f"{sentence(said)}. From here on, it works without you and opens a pull "
                       "request for each step. If it finds something that only a person can decide, it asks there.")
        elif args.command == "finish":
            said = finish_issue(repo, args.issue)
        elif args.command == "merge":
            said = merge(repo, args.number, args.local)
        elif args.command == "watch":
            said = watch(repo)
        else:
            # This run can have replaced one that waited, so without a step of its own, it looks after the others.
            asked = args.number or step_of(repo, args.sha)
            numbers = [asked] if asked else [pr["number"] for _, _, steps in modernizations(repo) for pr in steps]
            results = []
            for args.number in numbers:
                results.append(f"#{args.number}: {advance(repo, args.number)}")
            said = "; ".join(results) or "no step is open"
    except Stop as stop:
        stopped(repo, args, stop)
        return 1
    except subprocess.SubprocessError as error:
        stopped(repo, args, error)
        return 1
    except Exception as error:
        stopped(repo, args, error)
        raise
    print(f"{sentence(said)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
