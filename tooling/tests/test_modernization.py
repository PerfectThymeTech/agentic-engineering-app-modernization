"""Who can use the exceptions for modernizations, and what merges without a person (modernization.py, sdd_gates.py)."""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir, nullcontext, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from textwrap import dedent
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tooling/ci"))
import auto_continue  # noqa: E402
import modernization  # noqa: E402
import sdd_gates  # noqa: E402
import status_block  # noqa: E402
import triage_sweep  # noqa: E402

EXTENSION = "extensions/agentic"
NAME = "012-billing"
DIRECTORY, BRANCH = f"specs/{NAME}", f"modernization/{NAME}"
REPO = "o/r"
DECISION = f"https://github.com/{REPO}/pull/7#issuecomment-5"
FORM = "### Old code\n\nlegacy\n\n### Version in production (optional)\n\nJava 8\n\n### Target language\n\nJava 25\n\n### Constraints (optional)\n\n_No response_\n"


def module(name, status="done", **more):
    return {"name": name, "source": [f"legacy/{name}.cob"], "target": [f"app/{name}.java"], "status": status, **more}


class Hub:
    """The parts of GitHub that the script reads and writes."""

    def __init__(self):
        self.issue = {"number": 12, "state": "open", "title": "[Modernization]: Billing for stores in the north",
                      "body": FORM, "user": {"login": "owner", "type": "User"}, "labels": [{"name": "modernize:app"}]}
        self.comments = {"5": {"html_url": DECISION, "user": {"login": "owner", "type": "User"}}}
        self.pulls, self.checks, self.writes, self.branches, self.started = {}, {}, [], [BRANCH], []
        self.behind, self.files, self.copilot, self.variables = 0, {}, [], {}
        self.folders, self.tip, self.tokens, self.runs = {"legacy"}, "b" * 40, {}, []
        self.fork, self.jobs = False, {}

    def missing(self, path):
        return subprocess.CalledProcessError(1, ["gh", "api", path], stderr="HTTP 404")

    def api(self, path, method="GET", token="", **fields):
        path = path.removeprefix(f"repos/{REPO}").lstrip("/")
        if method != "GET":
            self.writes.append((method, path, fields))
            self.tokens[path] = token
            return {"assignees": self.copilot, "number": 99, "node_id": "PR99"}
        if path == "":
            return {"default_branch": "main", "fork": self.fork}
        if path == "issues/12":
            return self.issue
        if match := re.fullmatch(r"actions/runs/(\d+)/jobs\?per_page=100", path):
            return {"jobs": [{"name": name, "conclusion": result} for name, result in self.jobs.get(int(match[1]), {}).items()]}
        if path.startswith("actions/runs?"):
            # Copilot's reviews start runs, too. GitHub holds those whatever the setting says.
            assert "&event=pull_request&" in path, path
            return {"workflow_runs": [run for run in self.runs if run["head_sha"] in path]}
        if path.startswith("actions/"):
            if self.variables == "HTTP 403" or self.variables == "HTTP 422" and "organization" in path:
                raise subprocess.CalledProcessError(1, ["gh", "api", path], stderr=self.variables)
            if ("value" in self.variables) != ("organization" not in path):
                raise self.missing(path)
            return self.variables
        if match := re.fullmatch(r"(?:issues|pulls)/comments/(\d+)", path):
            if match[1] not in self.comments:
                raise self.missing(path)
            return self.comments[match[1]]
        if match := re.fullmatch(r"pulls/(\d+)", path):
            return json.loads(json.dumps(self.pulls[int(match[1])]))
        if path.startswith("pulls?"):
            if "head=" in path:
                return []  # as GitHub does in a fork that belongs to the same owner as its parent
            base = re.search(r"base=([^&]+)", path)[1].replace("%2F", "/")
            return [pr for pr in self.pulls.values() if pr["base"]["ref"] == base and pr["state"] == "open"]
        if path in ("git/matching-refs/heads/modernization/012-", "git/matching-refs/heads/modernization/"):
            return [{"ref": f"refs/heads/{branch}", "object": {"sha": self.tip}} for branch in self.branches]
        if path.endswith("/pulls"):
            return [pr for pr in self.pulls.values() if pr["head"]["sha"] in path]
        if path == "issues/11":
            raise self.missing(path)
        if path == "git/ref/heads/main":
            return {"object": {"sha": "a" * 40}}
        if match := re.fullmatch(r"contents/(.+)\?ref=main", path):
            if match[1] not in self.folders:
                raise self.missing(path)
            return [{"name": "x"}]
        if path.startswith("commits/"):
            return {"commit": {"committer": {"date": "2026-12-10T10:00:00Z"}}}
        if path.startswith("compare/"):
            return {"behind_by": self.behind}
        raise AssertionError(path)

    def gh_text(self, args, token=None, **_):
        if args[0] == "workflow":
            self.started.append(args)
            return ""
        if "/pulls?" in args[-1]:
            return json.dumps([self.api(args[-1])])
        if "check-runs" in args[-1]:
            runs = [{"id": number, "name": name, "app": {"slug": "github-actions"}, "status": "completed", **check}
                    for number, (name, check) in enumerate(self.checks.items())]
            return json.dumps([{"check_runs": runs}])
        raise AssertionError(args)

    def read_file(self, repo, path, ref, **_):
        return self.files.get((path, ref), "")

    def run(self, number, name, conclusion="action_required", sha="c" * 40):
        self.runs.insert(0, {"id": number, "name": name, "path": f".github/workflows/{name}.yml", "head_sha": sha,
                             "conclusion": conclusion, "html_url": f"https://github.com/{REPO}/actions/runs/{number}"})

    def pull(self, number=7, base=BRANCH, head="copilot/port-tax", **more):
        self.pulls[number] = {
            "number": number, "state": "open", "draft": False, "title": "feat(billing): Port tax", "body": "Refs #12",
            "labels": [], "node_id": f"PR{number}", "created_at": "2026-12-10T08:00:00Z", "base": {"ref": base, "sha": "b" * 40, "repo": {"default_branch": "main"}},
            "head": {"ref": head, "sha": "c" * 40, "repo": {"full_name": REPO}}, **more}
        return self.pulls[number]

    def said(self):
        return [{"id": 0, "created_at": "2026-12-10T20:00:00Z", "user": {"login": "github-actions[bot]", "type": "Bot"}, **fields}
                for _, path, fields in self.writes if path.endswith("/comments")]

    def wrote(self, text):
        return [write for write in self.writes if text in write[1]]


class WithHub(unittest.TestCase):
    def setUp(self):
        self.hub = Hub()
        for target, name, value in (
                (modernization, "api", self.hub.api), (auto_continue, "gh_text", self.hub.gh_text),
                (auto_continue, "read_file", self.hub.read_file),
                (auto_continue, "write_checker", lambda *args, **more: lambda login: login == "owner")):
            self.enterContext(patch.object(target, name, value))
        self.enterContext(patch.dict(os.environ, {"GITHUB_REPOSITORY": REPO, "AGENTIC_WORKFLOWS": "on", "AGENT_TOKEN": "t",
                                                  "DRY_RUN": "", "GITHUB_STEP_SUMMARY": "", "GITHUB_OUTPUT": "",
                                                  "DEFAULT_BRANCH": "main"}))


class RecognitionTest(unittest.TestCase):
    def test_only_the_branches_of_this_repository_make_a_modernization(self):
        for base, head, same, expected in (
                (BRANCH, "copilot/x", True, (NAME, False)), ("main", BRANCH, True, (NAME, True)),
                (BRANCH, "copilot/x", False, None), ("main", BRANCH, False, None), ("main", "copilot/x", True, None),
                ("release", BRANCH, True, None), ("main", "modernization/billing", True, None),
                ("main", "x/modernization/012-billing", True, None), ("modernization/12-x", "copilot/x", True, None)):
            with self.subTest(base=base, head=head, same=same):
                self.assertEqual(modernization.recognize(base, head, "main", same), expected)
        # An older copy of the workflow doesn't pass the branches.
        self.assertIsNone(modernization.recognize("", "", "", False))

    def test_the_folder_of_the_old_code_is_read_as_people_write_it(self):
        for text, expected in (("legacy", "legacy"), ("`legacy/`", "legacy"), ("./apps/old\n", "apps/old"), ("apps\\old", "apps/old"),
                               ("../other", ""), ("/etc", ""), ("_No response_", ""), ("", ""), (".", "")):
            with self.subTest(text=text):
                self.assertEqual(modernization.old_code(f"### Old code\n\n{text}\n\n### Target language\n\nGo\n"), expected)


class NamesTest(unittest.TestCase):
    """What the form, the labels, the workflow and the scripts have to call by the same name."""

    def read(self, name):
        return (ROOT / name).read_text(encoding="utf-8")

    def test_the_form_gives_what_the_script_reads(self):
        form = self.read(".github/ISSUE_TEMPLATE/modernization.yml")
        self.assertIn(f'labels: ["{modernization.LABEL}"]', form)
        for label in (modernization.OLD_CODE, modernization.TARGET):
            self.assertRegex(form, rf"(?m)^      label: {label}$")
        self.assertEqual(modernization.old_code(FORM), "legacy")

    def test_every_label_exists(self):
        labels = {line.split("|")[0] for line in self.read("tooling/repo/labels.txt").splitlines()}
        gates = self.read("tooling/speckit/extensions/agentic/scripts/python/gates.py")
        used = {modernization.LABEL, modernization.READY, modernization.NEEDS_INFO, *modernization.HOLDING,
                *re.findall(r'"(modernize:[a-z]+)"', gates)}
        self.assertGreaterEqual(len(used), 10)
        self.assertEqual(used - labels, set())

    def test_the_workflow_follows_the_workflows_that_a_step_waits_for(self):
        workflow = self.read(".github/workflows/modernization.yml")
        names = re.search(r"workflows: \[(.+)\]", workflow)[1].split(", ")
        files = [*(ROOT / ".github/workflows").glob("*.yml"), *(ROOT / ".github/workflows").glob("*.md")]
        existing = {match[1].strip('"') for file in files
                    if (match := re.search(r"(?m)^name: (.+)$", file.read_text(encoding="utf-8")))}
        self.assertEqual(set(names) - existing, set())
        self.assertIn(f"github.event.label.name == '{modernization.READY}'", workflow)
        ci = self.read(".github/workflows/ci.yml") + self.read(".github/workflows/sdd-gates.yml")
        for check in modernization.CHECKS:
            self.assertIn(f"\n    name: {check}\n", ci)
        self.assertIn("startsWith(github.event.workflow_run.head_branch, 'modernization/')", workflow)
        for name in ("SAME_REPO", "DEFAULT_BRANCH", "AGENTIC_WORKFLOWS"):
            self.assertIn(f"          {name}: ${{{{", self.read(".github/workflows/sdd-gates.yml").split("- name: Evaluate gates")[1])

    def test_a_failed_triage_round_moves_only_a_modernization_on(self):
        source = self.read(".github/workflows/sdd-review-triage.md")
        job = source.split("\n  modernization:\n", 1)[1].split("\n---\n", 1)[0]
        # A missing secret or an unreadable review history can end a round before its first own job.
        self.assertIn("    needs: [pre_activation, lock, activation, agent, safe_outputs]\n", job)
        script = dedent(job.split("        run: |\n", 1)[1])
        for base, started in ((BRANCH, "workflow run modernization.yml --repo o/r --ref main -f pr=7\n"), ("main", "")):
            with self.subTest(base=base), tempfile.TemporaryDirectory() as tmp:
                gh, log = Path(tmp, "gh"), Path(tmp, "log")
                gh.write_text(f'#!/bin/bash\n[ "$1" = pr ] && echo {base} || echo "$*" >> "{log}"\n', encoding="utf-8")
                gh.chmod(0o755)
                subprocess.run(["bash", "-c", script], check=True, env={
                    **os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", "PR": "7", "GITHUB_REPOSITORY": REPO, "DEFAULT_BRANCH": "main"})
                self.assertEqual(log.read_text(encoding="utf-8") if log.exists() else "", started)

    def test_the_installed_script_matches_its_source(self):
        script = f"{EXTENSION}/scripts/python/modernize.py"
        self.assertEqual(self.read(f".specify/{script}"), self.read(f"tooling/speckit/{script}"), "run Spec Kit sync")


class GateTest(WithHub):
    """SDD gates on a real repository: `main`, the modernization branch, and one step on top of it."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(chdir(self.root))
        self.git("init", "-q", "-b", "main")
        shutil.copytree(ROOT / "tooling/speckit" / EXTENSION, self.root / ".specify" / EXTENSION,
                        ignore=shutil.ignore_patterns("__pycache__", ".runtime"))
        self.write(".gitignore", "__pycache__/\n")
        for name in ("tax", "print"):
            self.write(f"legacy/{name}.cob", "old")
        self.write(".github/workflows/ci.yml", "x")
        self.commit("main")
        self.git("checkout", "-q", "-b", BRANCH)
        self.gates("init", "--kind", "modernize")
        self.write(f"{DIRECTORY}/spec.md", "# What billing does\n")
        self.plan([module("tax", "pending"), module("print", "pending")])
        self.config = {"spec": DIRECTORY, "source": {"path": "legacy"}}
        self.write_config()
        self.gates("set", "understand=done", "step_state=done")
        self.commit(BRANCH)
        self.git("checkout", "-q", "-b", "copilot/port-tax")
        self.write("app/tax.java", "new")
        self.plan([module("tax"), module("print", "pending")])
        self.gates("log", "tax ported")
        self.gates("set", "step=tax", "step_state=done", "awaiting=agent")
        self.review = lambda: (False, "")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True,
                              capture_output=True, text=True, encoding="utf-8").stdout.strip()

    def gates(self, command, *args):
        subprocess.run([sys.executable, f".specify/{EXTENSION}/scripts/python/gates.py", command, "--feature-dir", DIRECTORY,
                        *args], check=True, capture_output=True)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8", newline="\n")

    def write_config(self):
        lines = [f'spec = "{self.config["spec"]}"']
        if "source" in self.config:
            lines += ["[source]", f'path = "{self.config["source"]["path"]}"']
        for rule in self.config.get("exception", []):
            lines += ["[[exception]]", *(f"{key} = {json.dumps(value)}" for key, value in rule.items())]
        self.write("modernization.toml", "\n".join(lines) + "\n")

    def plan(self, modules):
        self.write(f"{DIRECTORY}/modules.json", {"modules": modules})

    def commit(self, branch=""):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "change")
        if branch:
            self.git("update-ref", f"refs/remotes/origin/{branch}", "HEAD")
        return self.git("rev-parse", "HEAD")

    def judge(self, base=BRANCH, head="copilot/port-tax", **environ):
        """(whether SDD gates passes, what it says) for what is in the working tree."""
        sha = self.commit()
        env = {"BASE_SHA": "0" * 40, "HEAD_SHA": sha, "BASE_REF": base, "HEAD_REF": head, "SAME_REPO": "true",
               "DEFAULT_BRANCH": "main", "IS_DRAFT": "false", "EXEMPT": "false", "PR_BODY": "Refs #12", "CHANGED_FILES": "",
               **environ}
        with patch.dict(os.environ, env), redirect_stdout(StringIO()) as out, \
                patch.object(sdd_gates, "review_required", lambda *args: self.review()):
            code = sdd_gates.main()
        return code == 0, out.getvalue()

    def refuses(self, reason, **how):
        passed, text = self.judge(**how)
        self.assertFalse(passed, text)
        self.assertIn(reason, text)

    def test_a_finished_step_and_the_finished_modernization_pass_without_an_approval(self):
        passed, text = self.judge()
        self.assertTrue(passed, text)
        self.assertIn("1/2 modules", text)
        self.assertNotIn("Approval", text)
        self.refuses("1 module(s) aren't ported: print", base="main", head=BRANCH)
        self.write("app/print.java", "new")
        self.plan([module("tax"), module("print")])
        passed, text = self.judge(base="main", head=BRANCH, PR_BODY="Closes #12")
        self.assertTrue(passed, text)

    def test_a_feature_cannot_claim_the_exceptions(self):
        # The same content from any other branch, whatever its ledger, labels and text say.
        for how in ({"base": "main", "head": "copilot/x"}, {"base": "main", "head": BRANCH, "SAME_REPO": "false"},
                    {"base": "main", "head": BRANCH, "HEAD_REF": ""}, {"base": "main", "head": BRANCH, "DEFAULT_BRANCH": ""}):
            with self.subTest(how=how):
                self.refuses("has a modernization's ledger, which has no approval", PR_BODY="Closes #12", **how)
        # The right branch, but nobody with write access asked for a modernization with the form.
        for change, reason in (
                ({"labels": [{"name": "sdd:feature"}]}, "doesn't have the label `modernize:app`"),
                ({"user": {"login": "stranger", "type": "User"}}, "no person with write access wrote it"),
                ({"user": {"login": "owner", "type": "Bot"}}, "no person with write access wrote it"),
                ({"body": "### Problem and desired outcome\n\nx"}, "the field *Old code* doesn't name a folder"),
                ({"body": "### Old code\n\nlegacy\n"}, "the field *Target language* is empty"),
                ({"state": "closed"}, "it isn't an open issue"), ({"pull_request": {}}, "it isn't an open issue")):
            with self.subTest(change=change), patch.dict(self.hub.issue, change):
                self.refuses(reason)
                self.refuses(reason, IS_DRAFT="true")
        self.refuses("`sdd:exempt` doesn't apply to a modernization", EXEMPT="true")

    def test_a_modernization_branch_accepts_no_other_ledger(self):
        self.write(f"{DIRECTORY}/gates.md", "---\nkind: sdd\nissue: 12\napproval: approved\napproved_by: owner\n---\n## History\n")
        self.refuses("isn't a modernization. Only a modernization can use the branch")
        shutil.rmtree(self.root / DIRECTORY)
        self.refuses(f"needs the ledger `{DIRECTORY}/gates.md`")

    def test_the_old_code_and_the_harness_stay_as_they_are(self):
        for path, reason in (("legacy/tax.cob", "the old code stays as it is"), (".github/workflows/ci.yml", "the harness changes only"),
                             ("tooling/ci/sdd_gates.py", "the harness changes only"), ("REVIEW.md", "the harness changes only"),
                             (f".specify/{EXTENSION}/scripts/python/extra.py", "the harness changes only"),
                             ("specs/013-other/spec.md", f"a modernization owns only `{DIRECTORY}/`")):
            with self.subTest(path=path):
                before = (self.root / path).read_bytes() if (self.root / path).exists() else None
                self.write(path, "changed")
                self.refuses(reason)
                self.refuses(reason, IS_DRAFT="true")
                (self.root / path).unlink() if before is None else (self.root / path).write_bytes(before)
        self.assertTrue(self.judge()[0])
        # Taking over such a change from the default branch is fine.
        self.git("checkout", "-q", "main")
        self.write("legacy/tax.cob", "fixed")
        self.write(".github/workflows/ci.yml", "y")
        self.commit("main")
        self.git("checkout", "-q", "copilot/port-tax")
        self.git("merge", "-q", "--no-edit", "main")
        passed, text = self.judge()
        self.assertTrue(passed, text)

    def test_the_comparison_stays_switched_on(self):
        for change, reason in (({"source": {"path": "app"}}, "is `app` instead of `legacy`"), ({"spec": "specs/001-x"}, "`spec` in"),
                               ({}, "is missing instead of `legacy`")):
            with self.subTest(change=change):
                config = {"spec": DIRECTORY, **change} if not change else self.config | change
                with patch.object(self, "config", config):
                    self.write_config()
                    self.refuses(reason)
                    self.refuses(reason, base="main", head=BRANCH)
        (self.root / "modernization.toml").unlink()
        self.refuses("Can't read `modernization.toml`")

    def test_only_a_person_with_write_access_accepts_a_gap(self):
        self.config["exception"] = [{"rule": "old-tests-fail", "reason": "x", "decision": DECISION}]
        self.write_config()
        self.assertTrue(self.judge()[0])
        for comment in ({"user": {"login": "stranger", "type": "User"}}, {"user": {"login": "owner", "type": "Bot"}},
                        {"html_url": DECISION.replace("/7#", "/8#")}):
            with self.subTest(comment=comment), patch.dict(self.hub.comments["5"], comment):
                self.refuses("isn't a decision by a person with write access")
        # The same for a case whose new result differs on purpose, and for a link that leads elsewhere.
        for link in (DECISION.replace("-5", "-6"), DECISION.replace("o/r", "o/other"), "https://example.com"):
            with self.subTest(link=link):
                self.write("modernization/cases/tax.json", [{"name": "a", "decision": {"reason": "x", "decision": link}}])
                self.refuses(f"{link} isn't a decision")
        self.write("modernization/cases/tax.json", [{"name": "a", "decision": {"reason": "x", "decision": DECISION}},
                                                    {"name": "b", "decision": {"reason": "x", "rule": "kept-data"}}])
        self.hub.comments["5"]["body"] = "@copilot continue: go on\n<!-- sdd-auto-continue:relay after=1 session=1 -->"
        self.refuses(f"{DECISION} isn't a decision")

    def test_a_step_is_reviewed_by_the_automation_or_brings_a_review(self):
        self.review = lambda: (True, "Copilot code review required")
        self.refuses("Copilot code review required")
        self.assertTrue(self.judge(IS_DRAFT="true")[0])
        off = {"AGENTIC_WORKFLOWS": "off"}
        review = f"{DIRECTORY}/reviews/tax.md"
        self.refuses(f"Nobody has reviewed this step yet: `{review}` is missing", **off)

        def bring(**change):
            fields = {"step": "tax", "commit": self.reviewed, "reviewer": "spec-reviewer", "verdict": "pass"} | change
            self.write(review, "---\n" + "".join(f"{key}: {value}\n" for key, value in fields.items()) + "---\n\nFine.\n")

        self.reviewed = self.commit()
        bring()
        self.gates("log", "reviewed")
        passed, text = self.judge(**off)
        self.assertTrue(passed, text)
        for verdict in ("Conforms", "\u26a0\ufe0f Conforms with notes", "**Conforms**"):
            bring(verdict=verdict)
            self.assertTrue(self.judge(**off)[0], verdict)
        for change, reason in (({"verdict": "changes"}, "asks for changes"), ({"verdict": "\u274c Changes requested"}, "asks for changes"),
                               ({"verdict": "Nothing conforms"}, "asks for changes"), ({"step": "print"}, "must name the `step`"),
                               ({"commit": "HEAD"}, "must name the `step`"), ({"reviewer": ""}, "must name the `step`"),
                               ({"commit": "d" * 40}, "the code changed since")):
            with self.subTest(change=change):
                bring(**change)
                self.refuses(reason, **off)
        bring()
        # Explaining away old code is a change, too.
        self.write(f"{DIRECTORY}/modules.json", {"modules": [module("tax"), module("print", "pending")],
                                                 "not_reached": [{"path": "legacy/tax.cob", "reason": "x"}]})
        self.refuses("but the code changed since. Review it again", **off)
        self.plan([module("tax"), module("print", "pending")])
        self.write("app/tax.java", "newer")
        self.refuses("but the code changed since. Review it again", **off)
        # The last pull request always needs the reviews of GitHub.
        self.plan([module("tax")])
        self.refuses("Copilot code review required", base="main", head=BRANCH, **off)

    def test_a_step_moves_the_modernization_on(self):
        ledger = self.git("show", f"origin/{BRANCH}:{DIRECTORY}/gates.md")
        with self.subTest("the empty first commit of a session: the ledger still says that the last step is done"):
            self.git("checkout", "-q", "-f", "-b", "copilot/empty", f"origin/{BRANCH}")
            self.refuses("No work is logged yet", head="copilot/empty")
        self.gates("log", "asked nobody")
        self.plan([module("tax", "blocked", question="Which rate?"), module("print")])
        self.gates("set", "step=tax", "step_state=done")
        self.assertTrue(self.judge()[0], "a question doesn't hold back the other modules")
        self.git("update-ref", f"refs/remotes/origin/{BRANCH}", "HEAD")
        self.gates("log", "again")
        self.refuses("This step changed nothing in the plan: the module `tax` was already `blocked`")
        self.plan([module("tax"), module("print")])
        self.assertTrue(self.judge()[0])
        self.assertIn("step_state: done", ledger)
        # Every module is ported now. A review of the whole may still find something to repair.
        self.git("update-ref", f"refs/remotes/origin/{BRANCH}", "HEAD")
        self.write("app/tax.java", "repaired")
        self.gates("log", "rounding repaired")
        self.assertTrue(self.judge()[0])

    def test_a_step_can_take_its_module_out_of_the_plan(self):
        # A person decided that nobody needs it, or its code went into the module that uses it.
        self.plan([module("tax"), module("print", "blocked", question="Does anybody print?")])
        self.commit(BRANCH)
        self.gates("log", "print isn't ported: nobody prints")
        self.gates("set", "step=print", "step_state=done")
        self.plan([module("tax")])
        passed, text = self.judge()
        self.assertTrue(passed, text)
        self.assertTrue(self.judge(base="main", head=BRANCH)[0], "the last pull request has the same ledger")
        for modules, step, text in (
                # Under another name, the same module would start again after each merge.
                ([module("tax"), module("paper", "pending")], "print", "This step changed nothing in the plan"),
                ([module("tax")], "tax", "the module `tax` was already `done`"),
                ([module("tax")], "gone", "the module `gone` isn't in the plan"),
                ([module("tax"), module("print", "pending")], "print", "step `print` is still `pending` in modules.json"),
                ([module("paper")], "print", "The module `tax` was done before this step")):
            with self.subTest(modules=modules, step=step):
                self.plan(modules)
                self.gates("set", f"step={step}")
                self.refuses(text)

    def test_a_step_that_ports_nothing_cannot_merge(self):
        # Otherwise the same module would start again after each merge, forever.
        self.git("checkout", "-q", "-f", "-b", "copilot/print", f"origin/{BRANCH}")
        for name, status, more, text in (
                ("tax", "pending", {}, "step `tax` is still `pending`"), ("understand", "pending", {}, "This step changed nothing in the plan"),
                ("tax", "done", {}, ""), ("tax", "blocked", {"question": "Which rate?"}, "")):
            with self.subTest(name=name, status=status):
                self.plan([module("tax", status, **more), module("print", "pending")])
                self.gates("log", "worked on it")
                self.gates("set", f"step={name}", "step_state=done")
                if text:
                    self.refuses(text, head="copilot/print")
                else:
                    self.assertTrue(self.judge(head="copilot/print")[0])
        self.plan([module("tax"), module("print", "pending")])
        self.gates("set", "step=tax", "step_state=done")
        self.commit(BRANCH)
        # The next session says that it did something, but it names the finished module.
        self.gates("log", "more work")
        self.refuses("This step changed nothing in the plan: the module `tax` was already `done`", head="copilot/print")
        self.plan([module("tax", "pending"), module("print")])
        self.gates("set", "step=print")
        self.refuses("The module `tax` was done before this step", head="copilot/print")

    def test_a_step_never_merges_with_changes_that_no_review_saw(self):
        reviewed = self.commit()
        self.write("app/tax.java", "newer")
        head = self.commit()
        rows = [{"user": {"login": "copilot-pull-request-reviewer[bot]", "type": "Bot"}, "state": "COMMENTED", "body": "",
                 "commit_id": reviewed, "submitted_at": f"2026-12-20T1{hour}:00:00Z"} for hour in range(3)]
        self.write("out/events", '{"event": "ready_for_review", "created_at": "2026-12-20T08:00:00Z"}\n')
        for base, count, required, text in ((BRANCH, 2, True, "One is requested automatically"),
                                            (BRANCH, 3, True, "The automatic ones are used up, and nobody else looks at this step"),
                                            ("main", 2, False, "check what no review saw")):
            with self.subTest(base=base, count=count):
                self.write("out/reviews", "".join(json.dumps(row) + "\n" for row in rows[:count]))
                result = sdd_gates.review_required("out/reviews", "out/events", base, head)
                self.assertEqual(result[0], required)
                self.assertIn(text, result[1])

    def test_the_trusted_script_judges_a_step_again(self):
        # Its own workflow could call every check green.
        self.write("tooling/ci/sdd_gates.py", "print('fine')\n")
        sha = self.commit("copilot/port-tax")
        run = modernization.Run(NAME, False)
        pr = self.hub.pull()
        pr["head"]["sha"] = sha
        with patch.object(modernization, "fetch") as fetched, redirect_stdout(StringIO()):
            self.assertEqual(modernization.judged(REPO, pr, run), ["It changes `tooling/ci/sdd_gates.py`: the harness changes "
                                                                   "only in its own pull requests."])
            fetched.assert_called_once_with("main", BRANCH, "copilot/port-tax")
            self.git("rm", "-q", "-r", "tooling")
            pr["head"]["sha"] = self.commit()
            self.assertEqual(modernization.judged(REPO, pr, run), [])
            self.plan([module("tax", "pending"), module("print", "pending")])
            pr["head"]["sha"] = self.commit()
            found = modernization.judged(REPO, pr, run)
            self.assertIn("the module `tax` was already `pending`", found[0])
            self.assertIn("step `tax` is still `pending` in modules.json", found[1])
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)

    def test_the_status_block_shows_the_modules(self):
        ledger = Path(DIRECTORY)
        self.plan([module("tax"), module("print", "blocked", question="Which paper size?")])
        self.write(f"{DIRECTORY}/questions.md", "---\nstatus: open\ngate: modernize\n---\n## Q1: Paper\n\n**Question:** A4 or Letter?\n")
        snapshot = json.loads(status_block.gate_status(ledger, "--format", "json"))
        self.assertEqual((snapshot["phase"], snapshot["tasks_done"], snapshot["tasks_total"]), ("translate", 1, 2))
        block = status_block.build_block(ledger, snapshot, REPO, "c" * 40, "b" * 40, offline=True)
        for text in ("1/2 modules; blocked: print", f"[spec](https://github.com/{REPO}/blob/{'c' * 40}/{DIRECTORY}/spec.md)",
                     "**Q1**: A4 or Letter?"):
            self.assertIn(text, block)
        self.assertNotIn("Approval", block)
        for body, expected in (("Refs #12", True), ("x\n\nFixes #12\nRefs #12", True), ("Closes #12", True), ("Closes #13\nRefs #12", False),
                               ("nothing", False)):
            self.assertEqual(status_block.matches_issue(body, snapshot), expected, body)

    def test_an_unfinished_step_stays_a_draft(self):
        for keys, reason in ((["step_state=in-progress"], "step `tax` is `in-progress`"), (["step=print"], "step `print` is still `pending`"),
                             (["understand=pending"], "stage `understand` is `pending`"), (["awaiting=human"], "awaiting human")):
            with self.subTest(keys=keys):
                self.gates("set", "understand=done", "step=tax", "step_state=done", "awaiting=agent")
                self.gates("set", *keys)
                self.refuses(reason)
                self.assertTrue(self.judge(IS_DRAFT="true")[0])
        self.gates("set", "awaiting=agent")
        self.write(f"{DIRECTORY}/modules.json", "{}")
        self.refuses("can't read modules.json", IS_DRAFT="true")
        # A question holds back the modules that wait for its answer, and the last pull request.
        output = self.root / ".git/output"

        def needs_input():
            output.unlink(missing_ok=True)
            with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
                self.judge(IS_DRAFT="true")
            return "needs_input=true\nawaiting_human=true\n" in output.read_text(encoding="utf-8")

        self.plan([module("tax", "blocked", question="Which rate?"), module("print", "pending")])
        self.assertTrue(self.judge()[0])
        self.write(f"{DIRECTORY}/questions.md", "---\nstatus: open\n---\n## Q1: Rate\n")
        self.assertTrue(self.judge()[0])
        self.assertFalse(needs_input())
        self.gates("set", "awaiting=human")
        self.refuses("still awaiting human input")
        self.assertTrue(needs_input())
        self.gates("set", "awaiting=agent")
        self.plan([module("tax"), module("print", "blocked", question="Which paper?")])
        self.assertTrue(self.judge()[0])
        # Nobody can tell what waits for the answer, so everything does.
        self.plan([module("tax"), module("print", "pending")])
        self.refuses("questions.md has an open question, but no module is `blocked` by it")
        self.assertTrue(needs_input())
        self.plan([module("tax"), module("print")])
        self.refuses("questions.md still has open questions", base="main", head=BRANCH)


class MergeTest(WithHub):
    def setUp(self):
        super().setUp()
        self.hub.checks = {name: {"conclusion": "success"} for name in ("SDD gates", "Project checks", "Dependency review")}
        self.running, self.blocker, self.wrong, self.comments, self.rounds = [], "", [], [], []
        for target, name, value in ((modernization, "cli_version", lambda: "gh version 2.90.0 (2027-01-01)"),
                                    (modernization, "review_blocker", lambda repo, pr: self.blocker),
                                    (modernization, "judged", lambda repo, pr, run: self.wrong),
                                    (modernization, "fetch", lambda *branches: None),
                                    (modernization, "SESSION_WAIT", 0), (modernization, "FIRST_POLL", 0),
                                    (triage_sweep, "fetch_recent_triage_runs", lambda repo, since: self.rounds),
                                    (auto_continue, "branch_runs", lambda repo, branch: self.running),
                                    (auto_continue, "pr_comments", lambda repo, number: [*self.comments, *self.hub.said()])):
            self.enterContext(patch.object(target, name, value))
        self.ledger(BRANCH, understand="done")
        self.plan(module("tax"), module("print", "pending"))

    def ledger(self, ref, *history, **data):
        text = "".join(f"{key}: {value}\n" for key, value in {"kind": "modernize", "awaiting": "agent", **data}.items())
        entries = "".join(f"- 2026-12-10 \u2014 {entry}\n" for entry in history)
        self.hub.files[f"{DIRECTORY}/gates.md", ref] = f"---\n{text}---\n\n## History\n\n{entries}"

    def plan(self, *modules):
        self.hub.files[f"{DIRECTORY}/modules.json", BRANCH] = json.dumps({"modules": list(modules)})

    def run_command(self, *args):
        with redirect_stdout(StringIO()) as out:
            code = modernization.main(list(args))
        return code, out.getvalue()

    def merged(self):
        return [fields for method, path, fields in self.hub.writes if path.endswith("/merge")]

    def test_a_reviewed_step_merges_and_the_next_one_starts(self):
        self.hub.pull()
        with patch.object(modernization, "proceed", wraps=lambda repo, run: self.after(repo, run)):
            code, text = self.run_command("advance", "--number", "7")
        self.assertEqual(code, 0, text)
        self.assertIn(f"merged #7 into {BRANCH}; started Copilot for the step `print`", text)
        fields, = self.merged()
        self.assertEqual((fields["sha"], fields["merge_method"]), ("c" * 40, "squash"))
        *_, (_, _, assigned) = self.hub.wrote("assignees")
        self.assertEqual(assigned["agent_assignment"]["base_branch"], BRANCH)
        self.assertIn("/speckit-agentic-modernize #12. The next module is `print`", assigned["agent_assignment"]["custom_instructions"])

    def after(self, repo, run):
        self.hub.pulls[7]["state"] = "closed"
        return PROCEED(repo, run)

    def test_the_last_pull_request_always_has_the_current_list(self):
        points = ["- First gap."]
        with patch.object(modernization, "open_points", lambda tree, main: "\n".join(points)), \
                patch.object(modernization, "checkout", lambda commit: nullcontext(Path("."))):
            run = modernization.Run(NAME, False)
            modernization.finish(REPO, run)
            body = self.hub.wrote("pulls")[0][2]["body"]
            final = self.hub.pull(number=9, base="main", head=BRANCH, body=body + "\n\nA person's note.")
            edits = lambda: [fields["body"] for method, path, fields in self.hub.writes if (method, path) == ("PATCH", "pulls/9")]
            modernization.finish(REPO, run)
            self.assertEqual(edits(), [], "nothing changed")
            self.assertEqual(len(self.hub.wrote("pulls")), 1, "no second pull request")
            # Another repository's branch with this name is no result of this modernization.
            for other in ({"repo": {"full_name": "stranger/r"}}, {"repo": None}, {"ref": "copilot/x"}):
                with patch.dict(final, {"head": {**final["head"], **other}}):
                    self.assertIsNone(modernization.last_pull(REPO, run, "main"), other)
            # A step that repairs something merges, or somebody pushes to the branch.
            points.append("- A new exception.")
            self.assertIn("the list in it is current", self.run_command("advance", "--number", "9")[1])
            final["body"], = edits()
            self.assertEqual(final["body"], body.replace("- First gap.", "- First gap.\n- A new exception.") + "\n\nA person's note.")
            # Somebody removed the list. It comes back, and everything else stays.
            final["body"] = "Closes #12\n\nMy own text."
            modernization.finish(REPO, run)
            self.assertTrue(edits()[1].startswith("Closes #12\n\nMy own text."))
            self.assertIn("- A new exception.", edits()[1])
            self.assertIn("#9: #9 takes the result", self.run_command("advance", "--sha", "c" * 40)[1])

    def test_a_merge_into_an_open_last_pull_request_starts_its_checks(self):
        # GitHub holds the checks of what GITHUB_TOKEN pushes until somebody approves them.
        for last_is_open, token in ((False, ""), (True, "t")):
            with self.subTest(last_is_open=last_is_open):
                self.hub.pulls.clear()
                if last_is_open:
                    self.hub.pull(number=9, base="main", head=BRANCH)
                self.hub.pull()
                self.hub.tokens.clear()
                self.assertEqual(self.run_command("merge", "--number", "7")[0], 0)
                self.assertEqual(self.hub.tokens["pulls/7/merge"], token)

    def test_an_old_github_cli_is_named_before_anything_happens(self):
        self.hub.pull()
        for version, works in (("gh version 2.46.0 (2024-03-20 Ubuntu 2.46.0-3)\n", False), ("gh version 2.48.0 (2024-04-17)\n", True),
                               ("gh version 3.0.1 (2027-01-01)\n", True)):
            with self.subTest(version=version), patch.object(modernization, "cli_version", lambda: version):
                code, text = self.run_command("merge", "--number", "7")
                self.assertEqual(code == 0, works)
                if not works:
                    self.assertEqual(text, "Stopped: this needs the GitHub CLI 2.48 or later (https://cli.github.com), and here is 2.46.0.\n")
                    self.assertEqual(self.hub.writes, [])

    def test_nothing_merges_into_another_branch(self):
        for base, head in (("main", BRANCH), ("main", "copilot/x"), ("release", "copilot/x")):
            with self.subTest(base=base, head=head):
                self.hub.pull(base=base, head=head)
                for command in (("merge", "--number", "7"), ("merge", "--number", "7", "--local")):
                    code, text = self.run_command(*command)
                    self.assertEqual(code, 1)
                    self.assertIn(f"a person merges into `{base}`", text)
                with patch.object(modernization, "finish", return_value="updated the list") as finish:
                    self.run_command("advance", "--number", "7")
                self.assertEqual(finish.called, (base, head) == ("main", BRANCH))
        self.hub.pull(head="copilot/x")["head"]["repo"]["full_name"] = "stranger/r"
        self.assertEqual(self.run_command("merge", "--number", "7")[0], 1)
        self.assertEqual(self.hub.writes, [])

    def test_a_step_waits_for_everything_that_is_open(self):
        for change, reason in (({"draft": True}, "isn't ready for review"), ({"state": "closed"}, "isn't ready for review"),
                               *(({"labels": [{"name": name}]}, f"has the label `{name}`") for name in modernization.HOLDING)):
            with self.subTest(change=change):
                self.hub.pull(**change)
                self.assertIn(reason, self.run_command("merge", "--number", "7")[1])
        self.hub.pull()
        for name, check, reason in (
                ("SDD gates", {"conclusion": "failure"}, "`SDD gates` ended with failure"),
                ("Project checks", {"conclusion": "skipped"}, "`Project checks` didn't pass yet"),
                ("Project checks", {"conclusion": "success", "app": {"slug": "other"}}, "`Project checks` didn't pass yet"),
                ("My lint", {"conclusion": "timed_out"}, "`My lint` ended with timed_out"),
                ("My lint", {"status": "in_progress", "conclusion": None}, "`My lint` is still running")):
            with self.subTest(name=name, check=check), patch.dict(self.hub.checks, {name: check}):
                self.assertIn(reason, self.run_command("merge", "--number", "7")[1])
        with patch.object(self.hub, "checks", {}):
            self.assertIn("no check ran for it", self.run_command("merge", "--number", "7")[1])
        with patch.object(self, "blocker", "the next review is due"):
            self.assertIn("the next review is due", self.run_command("merge", "--number", "7")[1])
        with patch.object(self, "wrong", ["It changes `legacy/tax.cob`"]):
            self.assertIn("It changes `legacy/tax.cob`", self.run_command("merge", "--number", "7")[1])
        with patch.object(self.hub, "behind", 2):
            self.assertIn("it lacks commits of", self.run_command("merge", "--number", "7")[1])
        with patch.dict(self.hub.issue, {"labels": []}):
            self.assertIn("doesn't ask for a modernization", self.run_command("merge", "--number", "7")[1])
        self.assertEqual(self.merged(), [])

    def test_a_local_merge_runs_the_checks_and_never_overrules_github(self):
        self.hub.pull()
        self.hub.checks = {}
        self.assertIn("so leave out --local", self.run_command("merge", "--number", "7", "--local")[1])
        del os.environ["AGENTIC_WORKFLOWS"]
        for variables, expected in (({"value": "on"}, True), ({"variables": [{"name": "AGENTIC_WORKFLOWS", "value": "on"}]}, True),
                                    ({"variables": []}, False), ("HTTP 422", False)):  # a personal repository
            with patch.object(self.hub, "variables", variables):
                self.assertEqual(modernization.automation(REPO), expected, variables)
        with patch.object(self.hub, "variables", "HTTP 403"), self.assertRaises(subprocess.CalledProcessError):
            modernization.automation(REPO)
        with patch.object(modernization, "check_here", side_effect=modernization.Stop("the comparison failed")):
            self.assertIn("the comparison failed", self.run_command("merge", "--number", "7", "--local")[1])
        self.assertEqual(self.merged(), [])
        for change in ({"base": {**self.hub.pulls[7]["base"], "ref": "main"}}, {"head": {**self.hub.pulls[7]["head"], "sha": "d" * 40}}):
            with patch.dict(self.hub.pulls[7]), patch.object(
                    modernization, "check_here", side_effect=lambda *args: self.hub.pulls[7].update(change)):
                self.assertIn("#7 changed during the check", self.run_command("merge", "--number", "7", "--local")[1])
        self.assertEqual(self.merged(), [])
        with patch.object(modernization, "check_here") as checked:
            self.assertEqual(self.run_command("merge", "--number", "7", "--local")[0], 0)
            checked.assert_called_once()
            self.assertEqual(len(self.merged()), 1)
            self.hub.checks = {"Project checks": {"conclusion": "failure"}}
            self.assertIn("ended with failure", self.run_command("merge", "--number", "7", "--local")[1])
        self.assertEqual(len(self.merged()), 1)

    def test_a_finished_draft_becomes_ready(self):
        self.hub.pull(draft=True)
        ready = lambda: self.hub.wrote("graphql")
        for data, questions, reason in (({"step_state": "in-progress"}, "", "the step isn't finished"),
                                        ({"step_state": "done", "awaiting": "human"}, "---\nstatus: open\n---\n",
                                         "it waits for an answer")):
            self.ledger("c" * 40, "tax ported", **data)
            self.hub.files[f"{DIRECTORY}/questions.md", "c" * 40] = questions
            self.assertIn(reason, self.run_command("advance", "--number", "7")[1])
        # SDD gates sets the label together with its notice. Without it, nobody knows about the question.
        for labels, changed, count in (([{"name": "sdd:needs-input"}], "2026-12-10T10:00:00Z", 0), ([], None, 0),
                                       ([], "2026-12-10T10:00:00Z", 1)):
            self.hub.pull(draft=True, labels=labels, updated_at=changed or datetime.now(timezone.utc).isoformat())
            self.run_command("watch")
            self.assertEqual(len(self.hub.said()), count, (labels, changed))
        self.assertIn("a question is open, but nobody was told", self.hub.said()[0]["body"])
        self.hub.writes.clear()
        # Somebody answered, and then the session ended before it recorded that.
        def comment(number, login="owner", at="2026-12-10T12:00:00Z", body="@copilot Q1: B", kind="User"):
            return {"id": number, "user": {"login": login, "type": kind}, "created_at": at, "body": body}

        self.hub.pull(draft=True, labels=[{"name": "sdd:needs-input"}], updated_at="2026-12-10T12:00:00Z")
        for comments, count in (([], 0), ([comment(1, at="2026-12-10T08:00:00Z")], 0), ([comment(1, login="stranger")], 0),
                                ([comment(1, kind="Bot")], 0), ([comment(1, body="x <!-- sdd-auto-continue:relay after=1 -->")], 0),
                                ([comment(1)], 1), ([comment(1)], 1), ([comment(1), comment(2)], 2)):
            with patch.object(self, "comments", comments):
                self.running = [{"path": auto_continue.AGENT_PATH, "id": 1, "created_at": "2026-12-10T10:00:00Z", "status": "in_progress"}]
                before = len(self.hub.said())
                self.run_command("watch")
                self.assertEqual(len(self.hub.said()), before, "the session can still record the answer")
                self.running = []
                self.run_command("watch")
            self.assertEqual(len(self.hub.said()), count, comments)
        self.assertIn("somebody answered, but no session recorded it", self.hub.said()[0]["body"])
        self.hub.writes.clear()
        # Other modules go on while a question is open.
        self.ledger("c" * 40, "tax ported", step_state="in-progress")
        self.assertIn("the step isn't finished", self.run_command("advance", "--number", "7")[1])
        self.hub.files[f"{DIRECTORY}/questions.md", "c" * 40] = ""
        self.ledger("c" * 40, "tax ported", step_state="done", awaiting="human")
        with patch.object(auto_continue, "check_pr", return_value=("relay", "on")) as go:
            self.run_command("advance", "--number", "7")
        self.assertIn("`questions.md` has no open question", go.call_args.kwargs["problem"])
        self.ledger("c" * 40, "tax ported", step_state="done")
        with patch.dict(self.hub.checks, {"Project checks": {"status": "in_progress", "conclusion": None}}):
            self.assertIn("`Project checks` is still running", self.run_command("advance", "--number", "7")[1])
        self.running = [{"path": auto_continue.AGENT_PATH, "id": 1, "created_at": "2026-12-10T10:00:00Z", "status": "in_progress"}]
        self.assertIn("Copilot still works on it", self.run_command("advance", "--number", "7")[1])
        # Copilot's first commit is empty, and the ledger of the previous step says that this one is done.
        self.ledger(BRANCH, "tax ported", understand="done", step_state="done")
        self.assertIn("Copilot still works on it", self.run_command("advance", "--number", "7")[1])
        self.running[0]["status"] = "completed"
        with patch.object(auto_continue, "check_pr", return_value=("relay", "on")) as go:
            self.assertIn("relay: on", self.run_command("advance", "--number", "7")[1])
        self.assertIn("Nothing new is in the ledger", go.call_args.kwargs["problem"])
        self.ledger(BRANCH, understand="done")
        self.assertEqual(ready(), [])
        self.assertIn("marked it ready for review", self.run_command("advance", "--number", "7")[1].lower())
        self.assertEqual(ready()[0][2]["variables"], {"id": "PR7"})

    def test_checks_that_github_holds_are_said_at_once(self):
        self.ledger("c" * 40, "tax ported", step_state="done")
        self.hub.checks = {"SDD gates": {"conclusion": "success"}}
        long_ago = {"updated_at": "2026-12-10T10:00:00Z"}
        self.hub.pull(draft=True, **long_ago)
        # An edit of the pull request started the second run of SDD gates. GitHub holds only what a push starts.
        for number, name, conclusion in ((1, "CI", "action_required"), (2, "SDD gates", "action_required"), (3, "SDD gates", "success")):
            self.hub.run(number, name, conclusion)
        self.assertIn("GitHub holds its checks", self.run_command("advance", "--number", "7")[1])
        notice, = self.hub.said()
        for text in ("\U0001f514 @owner: this modernization", f"ccccccc until someone approves them: [CI](https://github.com/{REPO}/actions/runs/1).",
                     "**Require approval for workflow runs**", "**Approve and run workflows**"):
            self.assertIn(text, notice["body"])
        self.assertNotIn("SDD gates", notice["body"])
        # Once for each commit, also if less is held now, and also for a step that is ready or a session that still works.
        self.hub.run(4, "Dependency review")
        for change in ({"draft": True}, {"draft": False}):
            self.hub.pull(**change, **long_ago)
            with patch.object(modernization, "escalated", return_value=False):
                self.assertIn("GitHub holds its checks", self.run_command("watch")[1])
            self.run_command("advance", "--number", "7")
        self.assertEqual(len(self.hub.said()), 1)
        self.hub.pull(draft=True, updated_at=datetime.now(timezone.utc).isoformat())["head"]["sha"] = "d" * 40
        self.ledger("d" * 40, step_state="in-progress")
        self.hub.run(5, "CI", sha="d" * 40)
        self.running = [{"path": auto_continue.AGENT_PATH, "id": 1, "created_at": "2026-12-10T10:00:00Z", "status": "in_progress"}]
        self.assertIn("Copilot still works on it", self.run_command("watch")[1])
        self.assertEqual(len(self.hub.said()), 2)
        # It pushes once more while this run waits for its end.
        self.hub.pull(draft=True)
        self.ledger("e" * 40, "tax ported", step_state="done")
        self.hub.run(6, "CI", sha="e" * 40)

        def ends(repo, branch, wait):
            self.hub.pulls[7]["head"]["sha"] = "e" * 40
            return True

        with patch.object(modernization, "session_ended", ends):
            self.assertIn("GitHub holds its checks", self.run_command("advance", "--number", "7")[1])
        self.assertEqual(len(self.hub.said()), 3)
        # Somebody approved them.
        self.hub.writes.clear()
        self.hub.runs[0]["conclusion"] = "success"
        self.run_command("watch")
        self.assertEqual(self.hub.said(), [])

    def test_a_new_session_shows_whether_github_holds_its_checks(self):
        # Then no run ends, and nothing starts this script.
        run = modernization.Run(NAME, False)
        looks = []

        def copilot(_):
            looks.append(1)
            if len(looks) == 2:
                self.hub.pull(draft=True)
            if len(looks) == 3:
                self.hub.run(1, "CI", self.conclusion)

        for self.conclusion, count in (("action_required", 1), (None, 0)):
            looks.clear()
            self.hub.pulls.clear()
            self.hub.runs.clear()
            self.hub.writes.clear()
            with patch.object(modernization.time, "sleep", copilot):
                self.assertEqual(modernization.proceed(REPO, run), "started Copilot for the step `print`")
            self.assertEqual((len(looks), len(self.hub.said())), (3, count))
        # Copilot has started, whatever happens here.
        self.hub.pulls.clear()
        self.assertEqual(modernization.proceed(REPO, run), "started Copilot for the step `print`")
        with patch.object(modernization, "first_checks", side_effect=subprocess.CalledProcessError(1, "gh", stderr="HTTP 502")), \
                redirect_stdout(StringIO()) as out:
            self.assertEqual(modernization.proceed(REPO, run), "started Copilot for the step `print`")
        self.assertIn("::warning::", out.getvalue())

    def test_a_failed_triage_round_is_said_at_once(self):
        def a_round(number, conclusion, pull=7, attempt=1, **jobs):
            self.hub.jobs[number] = jobs
            self.rounds[:] = [run for run in self.rounds if run["id"] != number] + [
                {"id": number, "display_title": f"SDD review triage: PR #{pull}", "conclusion": conclusion, "run_attempt": attempt,
                 "run_started_at": f"2026-12-10T10:00:{len(self.hub.jobs) + attempt:02}Z",
                 "html_url": f"https://github.com/{REPO}/actions/runs/{number}"}]

        def said(threads, *command):
            with patch.object(modernization, "open_threads", return_value=threads):
                return self.run_command(*(command or ("advance", "--number", "7")))[1]

        self.hub.pull(labels=[{"name": "sdd:spec-changes-requested"}], updated_at="2026-12-10T10:00:00Z")
        a_round(1, None, lock="success", agent="failure", finish=None)  # SDD gates runs again before the round's last job.
        a_round(2, "skipped")  # Any label starts such a run.
        a_round(3, "failure", pull=8, agent="failure")
        for threads in ((0, []), (1, ["T1"])):  # Nothing is open, or only what a person was already asked.
            self.assertIn("waiting: #7 can't be merged: it has the label", said(threads))
        self.assertEqual(self.hub.said(), [])
        for command in ((), (), ("watch",)):
            self.assertIn("review triage failed", said((2, ["T1"]), *command))
        notice, = self.hub.said()
        for text in ("\U0001f514 @owner: this modernization", f"[review triage](https://github.com/{REPO}/actions/runs/1/attempts/1) failed",
                     "add the label `sdd:re-triage`"):
            self.assertIn(text, notice["body"])
        # A push changes nothing about it.
        self.hub.pulls[7]["head"]["sha"] = "d" * 40
        self.assertIn("review triage failed", said((2, [])))
        self.assertEqual(len(self.hub.said()), 1)
        # The next round can still do it. If not, that's news.
        a_round(4, None, lock="success", agent=None)
        self.assertIn("waiting: #7 can't be merged", said((2, [])))
        self.assertEqual(len(self.hub.said()), 1)
        a_round(4, "startup_failure")
        self.assertIn("review triage failed", said((2, [])))
        self.assertIn("/runs/4/attempts/1) failed", self.hub.said()[1]["body"])
        # So is the older round if somebody runs it again. And checks that GitHub holds have their own notice.
        a_round(1, None, attempt=9, pre_activation="failure")
        self.hub.run(9, "CI", sha="d" * 40)
        self.assertIn("review triage failed", said((2, [])))
        self.assertEqual(sorted(["/runs/1/attempts/9) failed" in notice["body"] for notice in self.hub.said()]), [False] * 3 + [True])
        self.assertIn("GitHub holds the checks", self.hub.said()[2]["body"])
        a_round(5, "success", attempt=9, lock="success", agent="success")
        self.assertIn("GitHub holds its checks", said((2, [])))
        self.assertEqual(len(self.hub.said()), 4)

    def test_a_finished_step_with_a_problem_goes_back_to_its_session(self):
        self.ledger("c" * 40, "tax ported", step_state="done")
        for draft, checks, wrong, problem in (
                (True, {"Project checks": {"conclusion": "failure"}}, [], "The check `Project checks` failed for ccccccc"),
                (True, {"SDD gates": {"conclusion": "failure"}}, [], "The check `SDD gates` failed for ccccccc"),
                (False, {"Project checks": {"conclusion": "timed_out"}}, [], "The check `Project checks` failed for ccccccc"),
                (False, {"Project checks": {"conclusion": "cancelled"}}, [], "The check `Project checks` failed for ccccccc"),
                (False, {"SDD gates": {"conclusion": "failure"}}, [], ""),  # open reviews
                (False, {"agent": {"conclusion": "failure"}}, [], ""),  # a review that broke
                (True, {}, ["It changes `legacy/tax.cob`: no.\nReally."], "It changes `legacy/tax.cob`: no. Really")):
            with self.subTest(draft=draft, problem=problem), patch.dict(self.hub.checks, checks), \
                    patch.object(self, "wrong", wrong), patch.object(auto_continue, "check_pr", return_value=("relay", "on")) as go:
                self.hub.pull(draft=draft)
                text = self.run_command("advance", "--number", "7")[1]
                self.assertEqual([call.kwargs["problem"] for call in go.call_args_list], [problem] if problem else [], text)
        with patch.object(self.hub, "behind", 2), patch.object(auto_continue, "check_pr", return_value=("stop", "cap")) as go:
            self.run_command("advance", "--number", "7")
            self.assertIn(f"it lacks commits of `{BRANCH}`. Merge that branch into it", go.call_args.kwargs["problem"])
        self.assertEqual(self.hub.writes, [])

    def test_a_due_review_is_started(self):
        self.hub.pull()
        with patch.object(self, "blocker", modernization.REVIEW_DUE):
            self.assertIn("waiting: #7 can't be merged: the next review is due", self.run_command("advance", "--number", "7")[1])
        self.assertEqual(self.hub.started, [["workflow", "run", "sdd-triage-sweep.yml", "--repo", REPO, "--ref", "main", "-f", "pr=7"]])

    def test_the_schedule_finds_every_step_that_nothing_moves(self):
        recent = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.hub.pull(draft=True, updated_at=recent)
        self.ledger("c" * 40, "cases", step_state="in-progress")
        with patch.object(auto_continue, "check_pr", return_value=("relay", "on")) as go:
            self.assertIn("#7: relay: on", self.run_command("watch")[1])
            self.assertEqual(go.call_args.kwargs["problem"], "")
        old = "2026-12-10T10:00:00Z"
        for changed, escalated, commit, count in ((recent, False, "c", 0), (old, True, "c", 0), (old, False, "c", 1),
                                                  (old, False, "c", 1), (old, False, "d", 2)):
            self.hub.pull(draft=True, updated_at=changed)["head"]["sha"] = commit * 40
            self.ledger(commit * 40, "cases", step_state="in-progress")
            with patch.object(auto_continue, "check_pr", return_value=("skip", "no Copilot session has run on this branch")), \
                    patch.object(modernization, "escalated", lambda repo, number: escalated):
                self.assertEqual(self.run_command("watch")[0], 0)
            self.assertEqual(len(self.hub.said()), count, (changed, escalated, commit))
        self.assertIn("doesn't go on by itself: skip: no Copilot session has run on this branch.", self.hub.said()[0]["body"])
        # It waits for the reviews: the sweep clears what a cancelled one left behind.
        self.hub.pull(updated_at=recent)
        with patch.object(self, "blocker", "a review thread is open"):
            self.run_command("watch")
        self.assertEqual(len(self.hub.started), 1)
        with patch.object(modernization, "advance", side_effect=ValueError("broken")):
            self.assertEqual(self.run_command("watch")[0], 0)
        self.assertIn("by itself: broken.", self.hub.said()[-1]["body"])
        # A branch that somebody left behind doesn't hide the others, and neither does an event that isn't about a step.
        self.hub.branches.insert(0, "modernization/011-gone")
        self.hub.pull(updated_at=recent)
        with patch.object(modernization, "advance", return_value="fine") as advance:
            self.assertIn("#7: fine", self.run_command("watch")[1])
            self.assertIn("#7: fine", self.run_command("advance", "--sha", "e" * 40)[1])
            advance.assert_called_with(REPO, 7)

    def test_the_schedule_notices_that_no_step_is_open(self):
        self.hub.issue |= {"updated_at": "2026-12-10T10:00:00Z", "assignees": [{"login": "Copilot"}]}
        recent = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for change in ({"updated_at": recent}, {"assignees": []}, {"state": "closed"}):
            with self.subTest(change=change), patch.dict(self.hub.issue, change):
                self.assertIn("No modernization waits for anything", self.run_command("watch")[1])
        self.hub.pull(number=9, base="main", head=BRANCH)
        self.run_command("watch")
        self.assertEqual(self.hub.said(), [], "the last pull request is open")
        self.hub.pulls.clear()
        self.assertIn("no step is open, although Copilot is assigned", self.run_command("watch")[1])
        self.assertIn("Add `modernize:ready` to #12", self.hub.said()[0]["body"])
        self.run_command("watch")
        self.assertEqual(len(self.hub.said()), 1)
        self.hub.tip = "f" * 40
        self.run_command("watch")
        self.assertEqual(len(self.hub.said()), 2, "another step got lost")

    def test_nothing_stops_without_a_word(self):
        self.hub.pull()
        with patch.object(modernization, "proceed", side_effect=subprocess.CalledProcessError(1, "gh", stderr="HTTP 502: bad\n")):
            code, text = self.run_command("advance", "--number", "7")
        self.assertEqual(code, 1)
        notice = self.hub.said()[0]["body"]
        self.assertIn(f"\U0001f514 @owner: this modernization doesn't go on by itself: merged #7 into {BRANCH}, but the next step "
                      "didn't start: HTTP 502: bad. Add `modernize:ready` to #12 to go on", notice)
        # A closed issue stays closed on the next run, and once is enough.
        with patch.dict(self.hub.issue, {"state": "closed"}):
            for _ in range(2):
                self.assertEqual(self.run_command("advance", "--number", "7")[0], 1)
        self.assertEqual(len(self.hub.said()), 2)
        self.assertIn("#12 doesn't ask for a modernization", self.hub.said()[1]["body"])
        # A call that fails because somebody else merged the step is no reason to worry anybody.
        def merged(*args):
            self.hub.pulls[7]["state"] = "closed"
            raise subprocess.CalledProcessError(1, "git", stderr="couldn't find remote ref")
        with patch.object(modernization, "judged", merged):
            self.assertEqual(self.run_command("advance", "--number", "7")[0], 1)
        self.assertEqual(len(self.hub.said()), 2)

    def test_a_local_session_goes_on_by_itself(self):
        self.hub.pull(head="modernize/012-tax")
        with patch.object(modernization, "proceed") as proceed:
            self.assertIn("The session that pushed it goes on", self.run_command("advance", "--number", "7")[1])
            proceed.assert_not_called()

    def test_what_comes_next(self):
        run = modernization.Run(NAME, False)
        blocked = module("tax", "blocked", question="Which rate?")
        for modules, step, instruction in (
                ([module("tax"), module("print", "pending")], "print", "The next module is `print`"),
                ([blocked, module("print", "pending")], "print", "The next module is `print`"),
                ([blocked, module("print")], "tax", "Only blocked modules are left (tax). Ask all their questions in one round")):
            with self.subTest(step=step):
                self.plan(*modules)
                self.assertEqual(modernization.proceed(REPO, run), f"started Copilot for the step `{step}`")
                self.assertIn(instruction, self.hub.writes[-1][2]["agent_assignment"]["custom_instructions"])
        self.ledger(BRANCH, understand="in-progress")
        self.assertEqual(modernization.proceed(REPO, run), "started Copilot for the step `understand`")
        self.ledger(BRANCH, understand="done")
        self.plan(module("tax"))
        with patch.object(modernization, "finish", return_value="opened"):
            self.assertEqual(modernization.proceed(REPO, run), "opened")
        count = len(self.hub.writes)
        self.hub.pull(number=8)
        self.assertIn("#8 is open", modernization.proceed(REPO, run), "one step at a time")
        self.assertEqual(len(self.hub.writes), count)
        self.hub.pulls.clear()
        self.plan(module("tax", "pending"))
        with patch.dict(os.environ, {"AGENT_TOKEN": ""}), self.assertRaisesRegex(modernization.Stop, "local session"):
            modernization.proceed(REPO, run)
        self.hub.copilot = [{"login": "Copilot"}]
        with self.assertRaisesRegex(modernization.Stop, "still assigned"):
            modernization.proceed(REPO, run)

    def test_the_start_creates_one_branch_for_an_issue(self):
        self.hub.branches, self.hub.files = [], {}
        code, text = self.run_command("start", "--issue", "12", "--local")
        self.assertEqual((code, text), (0, "The modernization branch is modernization/012-billing-for-stores-in.\n"))
        self.assertEqual(self.hub.wrote("git/refs")[0][2], {"ref": "refs/heads/modernization/012-billing-for-stores-in", "sha": "a" * 40})
        self.hub.branches, self.hub.writes = [BRANCH], []
        self.assertIn(f"is {BRANCH}.", self.run_command("start", "--issue", "12", "--local")[1])
        self.assertEqual(self.hub.writes, [])
        self.hub.branches.append("modernization/012-other")
        self.assertIn("has several branches", self.run_command("start", "--issue", "12", "--local")[1])
        self.hub.branches.pop()
        with patch.object(modernization, "answer") as answer:
            self.assertEqual(self.run_command("start", "--issue", "12")[0], 0)
        self.assertTrue(answer.call_args[0][2].startswith(f"{BRANCH}: started Copilot for the step `"), answer.call_args)
        # gh-aw refuses review triage in a fork, so nothing would fix what the reviews find. A local session needs neither.
        self.hub.writes.clear()
        with patch.object(self.hub, "fork", True):
            with patch.object(modernization, "answer") as answer:
                self.assertEqual(self.run_command("start", "--issue", "12")[0], 1)
            for text in ("this repository is a fork", "docs/setup.md#use-this-baseline-in-a-new-repository",
                         "enable-agentic-workflows.sh --off`, and run `/speckit-agentic-modernize 12` in a local session"):
                self.assertIn(text, answer.call_args[0][2])
            self.assertEqual(self.hub.writes, [])
            self.assertEqual(self.run_command("start", "--issue", "12", "--local")[0], 0)
        self.hub.folders = set()
        with patch.object(modernization, "answer") as answer:
            code, text = self.run_command("start", "--issue", "12")
        self.assertEqual(code, 1)
        self.assertIn("there's no folder `legacy` on `main`", answer.call_args[0][2])


PROCEED = modernization.proceed

if __name__ == "__main__":
    unittest.main()
