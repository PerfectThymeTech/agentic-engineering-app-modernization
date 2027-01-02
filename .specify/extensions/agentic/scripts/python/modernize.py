#!/usr/bin/env python3
"""Check that new code does what the old code does, for any pair of languages (stdlib only, Python 3.11+).

Usage:
  modernize.py setup                       Install both sides' tools on this machine, as CI does
  modernize.py record [--only PREFIX] [--decided] [--main REF]
                                           Run the old code and store what it does as the expected result. With
                                           --decided, run the new code for the cases in which it differs on purpose
  modernize.py check [--setup] [--main REF]
                                           Compare old and new code, and measure what the cases and tests reach
  modernize.py next                        Name the module to port next

`modernization.toml` in the repository root says how to build, test and run both sides. A case under
`modernization/cases/` is one run of a program: its arguments, standard input, environment and input files. An app
that isn't a command-line program gets a small driver on each side, which is then the program that runs. The expected
exit code, output and files come only from the old code (`record`), and `check` runs the old code again, so a case
can't claim something that the old code doesn't do. The new code builds, passes its tests and runs the cases of every
module that `modules.json` calls `done`. Each side works in its own temporary copy without the other side, so neither
can answer for the other, and the checkout stays as it is.

Two measurements look for gaps. The coverage of the **old** code by the cases shows behavior that nobody compares. For
finished modules, only the cases count that the new code ran, too. The coverage of the **new** code by its tests must
be 100% of the lines and branches.

What runs has to be what is in the repository: `check` and `record` fail if a command changes the old code, the
measured new code or a driver.

`check` fails when something can't be verified: a case without a result, old code of a finished module that no case
reaches, a file that the coverage report leaves out, or a report without branch data. Only an `[[exception]]` with a
link to a person's decision lets such a gap pass. Whatever `check` skips or can't judge is in the summary.

The new code may differ from the old in a case with a `decision`: a link to a person's, or the constitution's rule
`kept-data`. Nobody decided about a case that a rule settles, so it doesn't count for the old code's coverage. The other
rules let no case pass. `[[settled]]` only lists where an agent used one.

`[source]` may be missing only after the migration, when the default branch (`--main`) already has the same
modernization because a person merged it. The cases are then regression tests of the new code, `record` stores what the
new code does, and `modules.json` no longer binds anybody.
"""

from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from textwrap import indent

CONFIG = "modernization.toml"
FOLDER = "modernization"
CASES = f"{FOLDER}/cases"
DRIVERS = f"{FOLDER}/drivers"
MODULES = "modules.json"
LINES_RE = re.compile(r"[1-9]\d*(?:-[1-9]\d*)?(?:, ?[1-9]\d*(?:-[1-9]\d*)?)*")
SPEC_RE = re.compile(r"specs/\d{3,7}-[a-z0-9]+(?:-[a-z0-9]+)*")
DECISION_RE = re.compile(r"https://[\w.-]+/[\w.-]+/[\w.-]+/(?:issues|pull)/[1-9]\d*#(?:issuecomment-|discussion_r)\d+")
NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
STATUSES = ("pending", "blocked", "done")
DEFAULT_TIMEOUT = 60
DIFF_LINES = 20
SHOWN_PROBLEMS = 40  # GitHub drops a job summary of more than 1 MiB.
UNCOUNTED = 10  # lines in a row
LISTED = 20  # names in one sentence

COMMANDS = {"setup", "build", "test"}
KEYS = {
    "": {"spec", "source", "target", "normalize", "exception", "settled", "timeout_seconds"},
    "source": COMMANDS | {"path", "language", "run", "coverage"},
    "source.coverage": {"before", "run", "env", "after", "report", "format", "without_code"},
    "target": COMMANDS | {"path", "language", "lint", "run", "coverage"},
    "target.coverage": {"command", "report", "format", "files", "tests", "without_code"},
    "normalize": {"pattern", "replace", "reason"},
    "exception": {"rule", "path", "code", "reason", "decision"},
    "settled": {"rule", "where", "reason"},
}
# Optional commands. Each one that isn't set is a check that didn't happen, so the summary says so.
UNSET = {
    ("source", "build"): "No `[source] build`: the old code ran as it is.",
    ("source", "test"): "No `[source] test`: **the old tests didn't run.**",
    ("target", "build"): "No `[target] build`: the new code ran as it is.",
    ("target", "lint"): "No `[target] lint`: no linter checked the new code.",
}
# What each exception lets pass. `not-covered` names one line by its text, so it can't drift to another line.
RULES = {
    "old-code-not-run": "the old code can't run here, so its results weren't checked",
    "old-tests-fail": "the old tests fail on the old code",
    "old-code-not-measured": "no tool measures which lines or branches of the old code the cases reach",
    "branches-not-measured": "no tool measures branches for this language",
    "not-covered": "a line or branch that no test can reach",
}
# The constitution's four rules, in the words of the last pull request.
SETTLED = {
    "kept-data": "Kept data: the old code loses, mixes up or hides it for a technical reason, and the new code doesn't",
    "beyond-a-field": "Beyond a field: the new code does what the old code does, although a document says something else",
    "undefined-result": "Undefined result: the old one depends on chance, so the new code has its own",
    "unused-feature": "Unused feature of the old runtime or platform: the new code doesn't have it",
}
# In the ledger and not in the config, because a review stays valid when only the ledger gets a new entry.
KNOWN_DIFFERENCE = re.compile(r"^- \d{4}-\d{2}-\d{2} — known difference: (.+)$", re.M)
# A condition in most languages: a keyword at the start of a statement or of a value, or an operator. A keyword elsewhere
# in a line is usually a word in a comment or a text.
CONDITION = re.compile(
    r"^[\W\d]*(?:if|else|elsif|elif|case|switch|when|while|until|for|match|unless|evaluate)\b(?!\s*(?:=[^=]|[.,]))|"
    r"(?:[={]|=>|->|\breturn)\s*(?:if|match|switch|case|when)\b|\?[^:]*:|&&|\|\|", re.I)
# Comments and attributes that hide code from a coverage tool.
SUPPRESSIONS = re.compile(
    r"pragma:\s*no\s*(?:cover|branch)|(?:istanbul|c8|v8)\s+ignore|coverage\(off\)|no_coverage|ExcludeFromCodeCoverage|"
    r"(?:LCOV|GCOV|GCOVR)_EXCL|:nocov:|codeCoverageIgnore|tarpaulin_include|tarpaulin::skip|\$COVERAGE-OFF\$|"
    r"coverage:ignore|@Generated\b|NO_COVERAGE", re.I)


class Invalid(ValueError):
    """Problems in the configuration, the module plan or the cases."""

    def __init__(self, problems: Iterable[str]):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


# --- Configuration ----------------------------------------------------------------

def _relative(value: object) -> bool:
    """A path or pattern that can't leave the repository by its text."""
    return (isinstance(value, str) and bool(value.strip()) and "\\" not in value
            and not PurePosixPath(value).is_absolute() and ".." not in PurePosixPath(value).parts)


def _inside(root: Path, value: object) -> bool:
    """A relative path inside the repository, also after following symlinks."""
    return _relative(value) and (root / value).resolve().is_relative_to(root.resolve())


def _texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)


def _paths(value: object) -> bool:
    return isinstance(value, list) and all(map(_relative, value))


def _names(value: object) -> bool:
    return isinstance(value, dict) and all(isinstance(item, str) for item in value.values())


def _said(value: object) -> bool:
    return isinstance(value, str) and any(c.isalnum() for c in value)


def unknown_keys(table: dict, name: str, label: str = "") -> list[str]:
    return [f"{label or f'[{name}]'}: unknown key `{key}`" for key in sorted(table.keys() - KEYS[name])]


def report_problems(root: Path, table: dict, name: str) -> list[str]:
    problems = unknown_keys(table, name)
    if not _inside(root, table.get("report")):
        problems.append(f"[{name}] `report` must be a path inside the repository")
    if table.get("format") not in PARSERS:
        problems.append(f"[{name}] `format` must be one of {', '.join(sorted(PARSERS))}")
    return problems


def side_problems(root: Path, config: dict, side: str) -> list[str]:
    table = config[side]
    if not isinstance(table, dict):
        return [f"`[{side}]` must be a table"]
    problems = unknown_keys(table, side)
    path = table.get("path")
    # A folder of its own: otherwise the check can't tell old code, new code and everything else apart.
    if not _inside(root, path) or PurePosixPath(path) == PurePosixPath("."):
        problems.append(f"[{side}] `path` must be a folder inside the repository")
    elif side == "source" and not (root / path).is_dir():
        problems.append(f"[source] `path`: there's no folder `{path}`")
    if not _said(table.get("language")):
        problems.append(f"[{side}] `language` is missing")
    problems += [f"[{side}] `{key}` must be a list of commands" for key in sorted((COMMANDS | {"lint"}) & table.keys())
                 if not _texts(table[key])]
    if not _said(table.get("run")) and not (side == "source" and has_exception(config, "old-code-not-run")):
        problems.append(f"[{side}] `run` is missing: the command that runs one case")
    return problems


def old_coverage_problems(root: Path, coverage: object) -> list[str]:
    if not isinstance(coverage, dict):
        return ["`[source.coverage]` is missing: it shows the old code that no case reaches. If no tool can measure it, a "
                "person has to accept that: add an `[[exception]]` with the rule `old-code-not-measured`"]
    problems = report_problems(root, coverage, "source.coverage")
    problems += [f"[source.coverage] `{key}` must be a list of commands" for key in ("before", "after")
                 if not _texts(coverage.get(key, []))]
    if not _paths(coverage.get("without_code", [])):
        problems.append("[source.coverage] `without_code` must be a list of paths or patterns")
    if not _names(coverage.get("env", {})) or "run" in coverage and not _said(coverage["run"]):
        problems.append("[source.coverage] `env` must map names to texts, and `run` must be a command")
    return problems


def new_coverage_problems(root: Path, coverage: object) -> list[str]:
    if not isinstance(coverage, dict):
        return ["`[target.coverage]` is missing"]
    problems = report_problems(root, coverage, "target.coverage")
    if not _texts(coverage.get("command")) or not coverage["command"]:
        problems.append("[target.coverage] `command` must be a list of commands")
    if not _paths(coverage.get("files")) or not coverage["files"]:
        problems.append("[target.coverage] `files` must list patterns for the new source files")
    problems += [f"[target.coverage] `{key}` must be a list of paths or patterns" for key in ("tests", "without_code")
                 if not _paths(coverage.get(key, []))]
    return problems


def config_problems(root: Path, config: dict) -> list[str]:
    for key in ("normalize", "exception", "settled"):
        if not isinstance(config.get(key, []), list) or not all(isinstance(item, dict) for item in config.get(key, [])):
            return [f"write each rule as `[[{key}]]`"]
    problems = unknown_keys(config, "", CONFIG)
    spec = config.get("spec")
    if not isinstance(spec, str) or not SPEC_RE.fullmatch(spec):
        problems.append("`spec` must name the modernization's directory, for example `specs/012-billing`")
    if type(config.get("timeout_seconds", DEFAULT_TIMEOUT)) is not int or config.get("timeout_seconds", 1) < 1:
        problems.append("`timeout_seconds` must be a positive number of seconds")
    if "target" not in config:
        problems.append("`[target]` is missing")
    for side in ("source", "target"):
        if side in config:
            problems += side_problems(root, config, side)
    source, target = config.get("source"), config.get("target")
    if isinstance(target, dict):
        problems += new_coverage_problems(root, target.get("coverage"))
        if not target.get("test"):
            problems.append("[target] `test` is missing: the command that runs the tests of the new code")
    if isinstance(source, dict) and not has_exception(config, "old-code-not-run") and (
            "coverage" in source or not has_exception(config, "old-code-not-measured")):
        problems += old_coverage_problems(root, source.get("coverage"))
    if isinstance(source, dict) and isinstance(target, dict) and _relative(source.get("path")) \
            and _relative(target.get("path")):
        old, new = PurePosixPath(source["path"]), PurePosixPath(target["path"])
        if old.is_relative_to(new) or new.is_relative_to(old):
            problems.append("[source] `path` and [target] `path` must be two separate folders")
    for index, rule in enumerate(config.get("normalize", []), 1):
        label = f"[[normalize]] {index}"
        problems += unknown_keys(rule, "normalize", label)
        try:
            re.compile(rule.get("pattern") or "(")
        except (re.error, TypeError):
            problems.append(f"{label}: `pattern` must be a regular expression")
        if not isinstance(rule.get("replace"), str) or not _said(rule.get("reason")):
            problems.append(f"{label}: needs `replace` and a `reason`")
    for index, rule in enumerate(config.get("exception", []), 1):
        label = f"[[exception]] {index}"
        problems += unknown_keys(rule, "exception", label)
        if rule.get("rule") not in RULES:
            problems.append(f"{label}: `rule` must be one of {', '.join(RULES)}")
        elif (not (_inside(root, rule.get("path")) and _said(rule.get("code"))) if rule["rule"] == "not-covered"
              else {"path", "code"} & rule.keys()):
            problems.append(f"{label}: only `not-covered` names a `path` and the `code` of the line, and it needs both")
        problems.extend(f"{label}: {problem}" for problem in decision_problems(rule))
    for index, rule in enumerate(config.get("settled", []), 1):
        label = f"[[settled]] {index}"
        problems += unknown_keys(rule, "settled", label)
        if rule.get("rule") not in list(SETTLED):
            problems.append(f"{label}: `rule` must be one of {', '.join(SETTLED)}")
        if not _said(rule.get("where")) or not _said(rule.get("reason")):
            problems.append(f"{label}: needs `where` and a `reason`")
    return problems


def decision_problems(record: dict) -> list[str]:
    problems = [] if _said(record.get("reason")) else ["`reason` is missing"]
    if not isinstance(record.get("decision"), str) or not DECISION_RE.fullmatch(record["decision"]):
        problems.append("`decision` must link the comment in which a person decided this")
    return problems


def load_config(root: Path) -> dict:
    import tomllib  # here: gates.py imports this module, and it also runs on older Python versions

    path = root / CONFIG
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Invalid([f"can't read {CONFIG}: {error}"]) from None
    if problems := config_problems(root, config):
        raise Invalid(problems)
    return config


def comparison_problems(root: Path, config: dict, main: str) -> list[str]:
    """Without `[source]`, nothing compares the new code with the old. Only the default branch can show that the
    migration is over, because a person merges there. The branch under test can't say it about itself."""
    import tomllib

    if "source" in config:
        return []

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=root, capture_output=True)

    if git("rev-parse", "--verify", "--quiet", f"{main}^{{commit}}").returncode:
        return [f"`[source]` is missing, and without `{main}` nobody can tell whether the migration is over. Fetch the "
                "default branch and name it with `--main`"]
    merged = git("show", f"{main}:{CONFIG}")
    try:
        over = not merged.returncode and tomllib.loads(merged.stdout.decode("utf-8")).get("spec") == config["spec"]
    except ValueError:
        over = False
    return [] if over else ["`[source]` is missing, so nothing compares the new code with the old. Put it back: it can "
                            "go only after a person merged this modernization into the default branch"]


def has_exception(config: dict, rule: str) -> bool:
    return any(isinstance(item, dict) and item.get("rule") == rule for item in config.get("exception", []))


def listed(root: Path) -> set[str]:
    """What Git knows or would add, without ignored files such as build output."""
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root, check=True,
                            capture_output=True).stdout.decode("utf-8", "surrogateescape")
    return {name for name in names.split("\0") if name and os.path.lexists(root / name)}


def known_files(root: Path) -> set[str]:
    """The repository's files. A link to a folder isn't one: its files count where they are."""
    return {name for name in listed(root) if (root / name).is_file()}


def uncommitted(root: Path, folder: str) -> list[str]:
    """The old code is what was committed. Otherwise, recorded results could come from a changed copy."""
    status = subprocess.run(["git", "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", folder],
                            cwd=root, check=True, capture_output=True).stdout.decode("utf-8", "surrogateescape")
    return [f"`{entry[3:]}` isn't what was committed. Nothing may change the old code, also no command of [source]"
            for entry in status.split("\0") if entry]


def rewritten(root: Path, copy: Path, files: Iterable[str]) -> list[str]:
    """What runs has to be what is in the repository. `copy` is where the commands worked."""
    return [f"the commands or cases change `{file}`, so what ran isn't what's in the repository. Let them work in a folder "
            "that .gitignore names, for example in a copy below `build/`"
            for file in sorted(files) if not (copy / file).is_file() or (copy / file).read_bytes() != (root / file).read_bytes()]


def scripts(known: set[str]) -> set[str]:
    """The drivers, and whatever else the commands use."""
    return {file for file in below(known, FOLDER) if not (file.startswith(f"{CASES}/") and file.endswith(".json"))}


def sizes(root: Path, files: Iterable[str]) -> str:
    """The files with their length, so that real code stands out."""
    def size(file: str) -> str:
        lines = len((root / file).read_bytes().splitlines())
        return f"`{file}` ({lines} line{'' if lines == 1 else 's'})"

    names = sorted(files)
    return ", ".join(map(size, names[:LISTED])) + (f" and {len(names) - LISTED} more" if len(names) > LISTED else "")


def patterns_of(root: Path, patterns: Iterable[str], known: set[str]) -> str:
    counts = [(pattern, len(matching(root, [pattern], known))) for pattern in patterns]
    return ", ".join(f"`{pattern}` ({count} file{'' if count == 1 else 's'})" for pattern, count in counts)


def matching(root: Path, patterns: Iterable[str], known: set[str]) -> set[str]:
    return {name for pattern in patterns for path in root.glob(pattern)
            if (name := path.relative_to(root).as_posix()) in known}


def below(known: set[str], folder: str) -> set[str]:
    return {name for name in known if name.startswith(PurePosixPath(folder).as_posix() + "/")}


# --- Modules ------------------------------------------------------------------------

def load_modules(spec: Path) -> dict:
    path = spec / MODULES
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        raise Invalid([f"can't read {path.as_posix()}: {error}"]) from None
    return parse_modules(text)


def parse_modules(text: str) -> dict:
    """modules.json, or its problems that need no other file."""
    try:
        plan = json.loads(text)
        modules = plan["modules"]
        if set(plan) - {"modules", "not_ported", "not_reached"} or not isinstance(modules, list) or not modules:
            raise ValueError("expected `modules`, and only if needed `not_ported` and `not_reached`")
    except (ValueError, KeyError, TypeError) as error:
        raise Invalid([f"can't read {MODULES}: {error}"]) from None
    problems, done, seen = [], set(), set()
    for index, module in enumerate(modules, 1):
        name = module.get("name") if isinstance(module, dict) else None
        if not isinstance(name, str) or not NAME_RE.fullmatch(name) or name in seen:
            problems.append(f"module {index}: `name` must be unique and look like `tax-rules`")
            continue
        if extra := set(module) - {"name", "source", "target", "depends_on", "status", "question"}:
            problems.append(f"module `{name}`: unknown key {', '.join(sorted(extra))}")
        for key in ("source", "target"):
            if not _paths(module.get(key)) or not module[key]:
                problems.append(f"module `{name}`: `{key}` must be a list of paths")
        needs = module.get("depends_on", [])
        if not _texts(needs):
            problems.append(f"module `{name}`: `depends_on` must be a list of module names")
        # The order is the order of work, so a dependency always comes first. That also rules out cycles.
        if isinstance(needs, list) and (late := [item for item in needs if item not in seen]):
            problems.append(f"module `{name}` must come after the modules it depends on: {', '.join(map(str, late))}")
        status = module.get("status")
        if status not in STATUSES:
            problems.append(f"module `{name}`: `status` must be one of {', '.join(STATUSES)}")
        elif status == "done":
            if isinstance(needs, list) and (open_ := [item for item in needs if item not in done]):
                problems.append(f"module `{name}` is done, but it depends on unfinished modules: {', '.join(open_)}")
            done.add(name)
        elif status == "blocked" and not _said(module.get("question")):
            problems.append(f"module `{name}` is blocked: `question` must say what a person has to decide")
        seen.add(name)
    for entry in plan.get("not_ported", []):
        if (not isinstance(entry, dict) or set(entry) != {"path", "reason"} or not all(map(_said, entry.values()))
                or not _relative(entry["path"])):
            problems.append("each `not_ported` entry needs a `path` and a `reason`")
    for entry in plan.get("not_reached", []):
        # Line numbers are safe here, because the old code doesn't change during a modernization.
        if (not isinstance(entry, dict) or not {"path", "reason"} <= set(entry) <= {"path", "reason", "lines"}
                or not all(map(_said, entry.values())) or not LINES_RE.fullmatch(entry.get("lines", "1"))):
            problems.append("each `not_reached` entry needs a `path`, a `reason` and, unless it's the whole file, "
                            "`lines` such as `12, 120-180`")
    if problems:
        raise Invalid(problems)
    return plan


def next_step(plan: dict) -> tuple[str, str]:
    """("port", module), ("ask", the blocked modules' names) or ("verify", "") when every module is done."""
    done = {module["name"] for module in plan["modules"] if module["status"] == "done"}
    for module in plan["modules"]:
        if module["status"] == "pending" and set(module.get("depends_on", [])) <= done:
            return "port", module["name"]
    blocked = [module["name"] for module in plan["modules"] if module["status"] == "blocked"]
    return ("ask", ", ".join(blocked)) if blocked else ("verify", "")


def module_gaps(root: Path, config: dict, plan: dict, cases: list[dict], known: set[str]) -> list[str]:
    """Old files that nobody planned to port, and finished modules without cases or measured code."""
    source, target = config["source"], config["target"]
    named = [path for module in plan["modules"] for path in module["source"]]
    left_out = [entry["path"] for entry in plan.get("not_ported", [])]
    old = below(known, source["path"])
    problems = [f"`{path}` is in no module: add it to one, or to `not_ported` with a reason"
                for path in sorted(old - matching(root, [*named, *left_out], known))]
    problems += [f"modules.json names `{path}`, but the old code has no such file" for path in named
                 if not matching(root, [path], old)]
    tested = {case["module"] for case in cases if not by_rule(case)}
    names = {module["name"] for module in plan["modules"]}
    problems += [f"{CASES}/{name}: no module has this name" for name in sorted({case["module"] for case in cases} - names)]
    measured = matching(root, target["coverage"]["files"], known)
    tests = matching(root, target["coverage"].get("tests", []), known)
    for module in plan["modules"]:
        label = f"module `{module['name']}`"
        problems += [f"{label}: `{path}` isn't below `{target['path']}`, so nobody would measure it" for path in module["target"]
                     if not PurePosixPath(path).is_relative_to(PurePosixPath(target["path"]))]
        if module["status"] != "done":
            continue
        if module["name"] not in tested:
            problems.append(f"{label} is done without a single case, apart from what a rule settles")
        problems += [f"{label} is done, but `{path}` doesn't exist" for path in module["target"]
                     if not matching(root, [path], known)]
        ported = matching(root, module["target"], known)
        problems += [f"{label}: `{path}` is a test according to [target.coverage], so nobody measures it"
                     for path in sorted(ported & tests)]
        if ported and not ported & measured and not ported & tests:
            problems.append(f"{label} has no file that [target.coverage] measures. Put it into the module whose code uses it")
    return problems


# --- Cases --------------------------------------------------------------------------

def encode(data: bytes) -> object:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return {"base64": base64.b64encode(data).decode("ascii")}


def decode(value: object) -> bytes:
    if isinstance(value, str):
        return value.encode("utf-8")
    if isinstance(value, dict) and set(value) == {"base64"} and isinstance(value["base64"], str):
        return base64.b64decode(value["base64"], validate=True)
    raise ValueError('expected a text or {"base64": "..."}')


def case_problems(case: object) -> list[str]:
    if not isinstance(case, dict) or not isinstance(case.get("name"), str) or not NAME_RE.fullmatch(case["name"]):
        return ["every case needs a `name` such as `rounds-half-up`"]
    allowed = {"name", "why", "args", "stdin", "env", "files", "stderr", "ignore_files", "expect", "decision"}
    problems = [f"unknown key `{key}`" for key in sorted(case.keys() - allowed)]
    args, env, files = case.get("args", []), case.get("env", {}), case.get("files", {})
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        problems.append("`args` must be a list of texts")
    if not isinstance(env, dict) or not all(isinstance(value, str) for value in env.values()):
        problems.append("`env` must map names to texts")
    if type(case.get("stderr", False)) is not bool or not _texts(case.get("ignore_files", [])):
        problems.append("`stderr` must be true or false, and `ignore_files` a list of patterns")
    expect = case.get("expect", {"exit": 0, "stdout": "", "files": {}})
    if not isinstance(files, dict) or not isinstance(expect, dict):
        return [*problems, "`files` and `expect` must be objects"]
    if "expect" in case and ({"exit", "stdout", "files"} != expect.keys() - {"stderr"} or type(expect["exit"]) is not int
                             or not isinstance(expect["files"], dict)
                             or ("stderr" in expect) != case.get("stderr", False)):
        return [*problems, "`expect` isn't a recorded result: run `modernize.py record`"]
    try:
        # `null` is a file that the program deleted.
        left = [value for value in expect["files"].values() if value is not None]
        for value in (case.get("stdin", ""), *files.values(), *left, expect["stdout"], expect.get("stderr", "")):
            decode(value)
        problems += [f"`{name}` must be a relative path" for name in [*files, *expect["files"]] if not _relative(name)]
    except ValueError as error:
        problems.append(str(error))
    decision = case.get("decision", {})
    if not isinstance(decision, dict) or {"rule", "decision"} <= decision.keys():
        problems.append("`decision` needs a `reason`, and either a `rule` or the link to a person's `decision`")
    elif "rule" in decision:
        problems += [] if _said(decision.get("reason")) else ["`reason` is missing"]
        problems += [] if decision["rule"] == "kept-data" else [
            "only `kept-data` can settle a case. What another rule settles belongs into a `[[settled]]` entry"]
    elif "decision" in case:
        problems += decision_problems(decision)
    return problems


def by_rule(case: dict) -> bool:
    return "rule" in case.get("decision", {})


def load_cases(root: Path) -> list[dict]:
    """Every case with its `id`, its `module` and the `file` that holds it."""
    cases, problems, seen = [], [], set()
    base = root / CASES
    for path in sorted(base.rglob("*.json")):
        name = path.relative_to(base).with_suffix("").as_posix()
        try:
            listed = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(listed, list):
                raise ValueError("expected a list of cases")
        except (OSError, ValueError) as error:
            problems.append(f"{CASES}/{name}.json: {error}")
            continue
        for index, case in enumerate(listed, 1):
            found = case_problems(case)
            problems += [f"{CASES}/{name}.json, case {index}: {problem}" for problem in found]
            if found:
                continue
            identifier = f"{name}/{case['name']}"
            if identifier in seen:
                problems.append(f"{identifier}: two cases have this name")
            seen.add(identifier)
            cases.append({**case, "id": identifier, "module": name.split("/")[0], "file": path, "index": index - 1})
    if problems:
        raise Invalid(problems)
    return cases


def environment() -> dict[str, str]:
    """Without what leads back to the checkout, where both sides are."""
    return {key: value for key, value in os.environ.items()
            if key not in ("GITHUB_WORKSPACE", "RUNNER_WORKSPACE", "PWD", "OLDPWD")}


def place(text: str, root: Path) -> str:
    return text.replace("{root}", str(root))


def run_case(command: str, case: dict, root: Path, timeout: int, extra: dict[str, str] | None = None) -> dict:
    """One run in an empty directory: exit code, output, and the files that the program wrote, changed or deleted."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        work = Path(name)
        given = {path: decode(value) for path, value in case.get("files", {}).items()}
        for path, data in given.items():
            (work / path).parent.mkdir(parents=True, exist_ok=True)
            (work / path).write_bytes(data)
        # Replaced after splitting, because the repository's path can contain spaces and backslashes.
        argv = [place(part, root) for part in shlex.split(command)] + case.get("args", [])
        env = {**environment(), "TZ": "UTC", **{key: place(value, root) for key, value in (extra or {}).items()},
               **case.get("env", {})}
        done = subprocess.run(argv, cwd=work, env=env, input=decode(case.get("stdin", "")), capture_output=True,
                              timeout=timeout)
        after = {path.relative_to(work).as_posix(): path.read_bytes() for path in work.rglob("*") if path.is_file()}
        ignored = {path.relative_to(work).as_posix() for pattern in case.get("ignore_files", [])
                   for path in work.glob(pattern)}
    files = {path: encode(data) for path, data in sorted(after.items())
             if path not in ignored and given.get(path) != data}
    files |= {path: None for path in sorted(given.keys() - after.keys())}
    return {"exit": done.returncode, "stdout": encode(done.stdout), "stderr": encode(done.stderr), "files": files}


def compared(case: dict, result: dict) -> dict:
    """The result without the error output, unless the case asks for it: a new runtime words its messages differently."""
    return result if case.get("stderr") else {key: value for key, value in result.items() if key != "stderr"}


def normalized(value: object, rules: list[dict]) -> str | None:
    if value is None:
        return None
    text = decode(value).decode("utf-8", "surrogateescape")
    for rule in rules:
        text = re.sub(rule["pattern"], rule["replace"], text)
    return text


def parts(result: dict) -> dict[str, object]:
    return {"stdout": result["stdout"], **({"stderr": result["stderr"]} if "stderr" in result else {}),
            **{f"file {name}": value for name, value in result["files"].items()}}


def differences(expected: dict, actual: dict, rules: list[dict]) -> list[str]:
    found = []
    if expected["exit"] != actual["exit"]:
        found.append(f"exit code {actual['exit']} instead of {expected['exit']}")
    wanted, got = parts(expected), parts(actual)
    for name in sorted(wanted.keys() | got.keys()):
        if name not in got or name not in wanted:
            found.append(f"{name} {'is missing' if name not in got else 'is unexpected'}")
            continue
        before, after = normalized(wanted[name], rules), normalized(got[name], rules)
        if before == after:
            continue
        if before is None or after is None:
            found.append(f"{name} was {'kept' if before is None else 'deleted'}")
            continue
        lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(), "expected", "actual", lineterm=""))
        if not lines:
            lines = ["Only the line endings differ. If the cases were recorded on another operating system, add a "
                     r"`[[normalize]]` rule with the pattern '\r\n' and the replacement \"\n\"."]
        more = [f"… {len(lines) - DIFF_LINES} more lines"] if len(lines) > DIFF_LINES else []
        found.append("\n".join([f"{name} differs:", *lines[:DIFF_LINES], *more]))
    return found


def swallowed(cases: list[dict], rules: list[dict]) -> list[str]:
    """Rules that leave nothing of an output would make any two results equal."""
    problems = []
    for case in cases:
        for name, value in parts(case["expect"]).items() if rules and "expect" in case else ():
            text = normalized(value, []) or ""
            left = text
            for rule in rules:
                left = re.sub(rule["pattern"], "", left)
            if any(map(str.isalnum, text)) and not any(map(str.isalnum, left)):
                problems.append(f"The [[normalize]] rules hide the whole {name} of `{case['id']}`. Make them more specific")
    return problems


def hidden_by(rule: dict, cases: list[dict]) -> int:
    return sum(any(re.search(rule["pattern"], normalized(value, []) or "") for value in parts(case["expect"]).values())
               for case in cases if "expect" in case)


def last_line(output: object) -> str:
    said = decode(output).decode("utf-8", "replace").strip().splitlines()
    return said[-1].strip()[:200] if said else ""


def files_in(root: Path) -> set[str]:
    return {os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/")
            for folder, _, names in os.walk(root) for name in names}


def git_ignored(checkout: Path, files: set[str]) -> set[str]:
    found = subprocess.run(["git", "check-ignore", "-z", "--stdin", "--no-index"], cwd=checkout, capture_output=True,
                           input="\0".join(files).encode("utf-8", "surrogateescape"))
    return set(found.stdout.decode("utf-8", "surrogateescape").split("\0"))


def compare(command: str, cases: list[dict], root: Path, config: dict, side: str, checkout: Path,
            extra: dict[str, str] | None = None) -> tuple[list[str], list[str]]:
    """Run each case on one side against its expected result: (problems, the error output that nobody compares)."""
    before = files_in(root)
    problems, silent = compare_results(command, cases, root, config, side, extra)
    # Only a case's own folder is compared. A cache or coverage data is normally in .gitignore.
    new = files_in(root) - before
    problems += [f"the cases write `{file}` outside of their own folder, so nobody compares it ({side} code). Let a driver "
                 "collect it. If it's no result, such as a cache, add it to .gitignore"
                 for file in sorted(new - git_ignored(checkout, new))[:LISTED]]
    return problems, silent


def compare_results(command: str, cases: list[dict], root: Path, config: dict, side: str,
                    extra: dict[str, str] | None) -> tuple[list[str], list[str]]:
    problems, silent, rules = [], [], config.get("normalize", [])
    for case in cases:
        if "expect" not in case:
            how = " --decided" if "decision" in case and "source" in config else ""
            problems.append(f"{case['id']}: no expected result yet. Run `modernize.py record{how}`")
            continue
        try:
            actual = run_case(command, case, root, config.get("timeout_seconds", DEFAULT_TIMEOUT), extra)
        except subprocess.TimeoutExpired:
            problems.append(f"{case['id']}: the {side} code didn't finish in time")
            continue
        except OSError as error:
            return [*problems, f"can't run the {side} code: {error}"], silent
        if actual["stderr"] and not case.get("stderr"):
            silent.append(f"`{case['id']}`" + (f" ({said})" if (said := last_line(actual["stderr"])) else ""))
        found = differences(case["expect"], compared(case, actual), rules)
        if side == "old" and "decision" in case:
            # A person decided that the new code differs here, so the old code mustn't agree.
            if not found:
                problems.append(f"{case['id']}: the old code does this, too, so remove its `decision`")
            continue
        problems += [f"{case['id']} ({side} code): {item}" for item in found]
    return problems, silent


def record(root: Path, config: dict, cases: list[dict], prefix: str,
           changed_code: Callable[[], list[str]] = list, decided: bool = False) -> list[str]:
    """Write what the old code does into the cases. It must do the same thing twice. It's the new code only for the
    cases with a `decision` (`decided`), and after the migration, when there's no `[source]` any more."""
    which = "old" if "source" in config and not decided else "new"
    side, rules = config["source" if which == "old" else "target"], config.get("normalize", [])
    if not side.get("run"):
        return ["the old code can't run: `[source]` has no `run` command"]
    problems, changed, failed = [], {}, []
    for case in cases:
        if not case["id"].startswith(prefix) or "source" in config and ("decision" in case) != decided:
            continue
        try:
            results = [run_case(side["run"], case, root, config.get("timeout_seconds", DEFAULT_TIMEOUT)) for _ in range(2)]
            first, second = (compared(case, result) for result in results)
        except subprocess.TimeoutExpired:
            problems.append(f"{case['id']}: the {which} code didn't finish in time")
            continue
        except OSError as error:
            return [f"can't run the {which} code: {error}"]
        if unstable := differences(first, second, rules):
            problems.append(f"{case['id']}: the {which} code gives two results for the same input. Add a `[[normalize]]` "
                            f"rule for what changes: {unstable[0]}")
        elif "expect" not in case or differences(case["expect"], first, rules):
            changed.setdefault(case["file"], {})[case["index"]] = first
            if first["exit"]:
                failed.append(f"  {case['id']}: exit code {first['exit']}. {last_line(results[0]['stderr'])}".rstrip())
    if rewrites := changed_code():
        return rewrites
    for path, results in changed.items():
        listed = json.loads(path.read_text(encoding="utf-8"))
        for index, result in results.items():
            listed[index]["expect"] = result
        path.write_text(json.dumps(listed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"Recorded {sum(map(len, changed.values()))} result(s) of the {which} code.")
    if failed:
        # A broken driver or command looks the same as an error that the program reports on purpose.
        print(f"{len(failed)} of them ended with an error. Is that what the program does, or did it not even run?")
        print("\n".join(failed[:DIFF_LINES] + ([f"  … and {len(failed) - DIFF_LINES} more"] if len(failed) > DIFF_LINES else [])))
    return problems


# --- Coverage -----------------------------------------------------------------------

class Coverage(dict):
    """Per reported path: `lines` (number → hits) and `branches` ((line, branch) → hits)."""

    def file(self, path: str) -> dict:
        return self.setdefault(path, {"lines": {}, "branches": {}})

    def add(self, path: str, kind: str, key: object, hits: int) -> None:
        counts = self.file(path)[kind]
        counts[key] = counts.get(key, 0) + hits


def parse_lcov(text: str) -> Coverage:
    report, path = Coverage(), ""
    for line in text.splitlines():
        name, _, value = line.strip().partition(":")
        if name == "SF":
            path = value
            report.file(path)
        elif name == "DA":
            number, hits = value.split(",")[:2]
            report.add(path, "lines", int(number), int(hits))
        elif name == "BRDA":
            number, block, branch, taken = value.split(",")[0], *value.split(",", 1)[1].rsplit(",", 2)
            report.add(path, "branches", (int(number), f"{block},{branch}"), 0 if taken == "-" else int(taken))
        elif name == "LF" and int(value) and not report.file(path)["lines"]:
            raise ValueError(f"`{path}` has only totals, not its lines")
    return report


def parse_cobertura(text: str) -> Coverage:
    tree, report = ElementTree.fromstring(text), Coverage()
    sources = [node.text.strip() for node in tree.iter("source") if node.text and node.text.strip() not in ("", ".")]
    for unit in tree.iter("class"):
        path = unit.get("filename", "")
        if len(sources) == 1 and not Path(path).is_absolute():
            path = f"{sources[0].rstrip('/')}/{path}"
        report.file(path)
        for line in unit.iterfind("lines/line"):
            number = int(line.get("number", ""))
            report.add(path, "lines", number, int(line.get("hits", "")))
            if line.get("branch", "").lower() == "true":
                counts = re.search(r"\((\d+)/(\d+)\)", line.get("condition-coverage", ""))
                if not counts:
                    raise ValueError(f"`{path}` line {number} has a branch without its counts")
                for branch in range(int(counts[2])):
                    report.add(path, "branches", (number, str(branch)), int(branch < int(counts[1])))
    return report


def parse_jacoco(text: str) -> Coverage:
    report = Coverage()
    for package in ElementTree.fromstring(text).iter("package"):
        for unit in package.iterfind("sourcefile"):
            path = f"{package.get('name', '')}/{unit.get('name', '')}".lstrip("/")
            report.file(path)
            for line in unit.iterfind("line"):
                number, missed, taken = (int(line.get(key, "")) for key in ("nr", "mb", "cb"))
                # Like JaCoCo itself: a line counts once any of it ran. Its branches are counted on their own.
                report.add(path, "lines", number, int(line.get("ci", "")))
                for branch in range(missed + taken):
                    report.add(path, "branches", (number, str(branch)), int(branch < taken))
    return report


PARSERS: dict[str, Callable[[str], Coverage]] = {"lcov": parse_lcov, "cobertura": parse_cobertura,
                                                 "jacoco": parse_jacoco}


def file_here(base: Path, reported: str) -> str:
    """The reported file, if it's in `base`, or ''."""
    resolved = (base / reported.replace("\\", "/")).resolve()  # a link to a folder leads to the file itself
    return resolved.relative_to(base).as_posix() if resolved.is_relative_to(base) and resolved.is_file() else ""


def source_of(base: Path, reported: str, files: set[str]) -> str:
    """The source file that the report means, or ''. Tools write absolute paths, or paths from their own source folder.
    A build can also work in a copy of the code. An equal file there counts as the original, a changed one doesn't."""
    def common(file: str) -> int:
        pairs = zip(reversed(PurePosixPath(file).parts), reversed(PurePosixPath(name).parts))
        return next((count for count, (one, other) in enumerate(pairs) if one != other), 0)

    if name := file_here(base, reported):
        if name in files:
            return name
        content = (base / name).read_bytes()
        same = [file for file in files if common(file) and (base / file).read_bytes() == content]
        best = [file for file in same if common(file) == max(map(common, same))]
        if len(best) == 1:
            return best[0]
    path = Path(reported.replace("\\", "/"))
    ends = [file for file in files if not path.is_absolute() and f"/{file}".endswith("/" + path.as_posix().removeprefix("./"))]
    return ends[0] if len(ends) == 1 else ""


def match_files(root: Path, report: Coverage, files: set[str]) -> dict[str, dict]:
    """The reported data per source file."""
    found: dict[str, dict] = {}
    base = root.resolve()
    for reported, data in report.items():
        if not (name := source_of(base, reported, files)):
            continue
        merged = found.setdefault(name, {"lines": {}, "branches": {}})
        for kind in merged:
            for key, hits in data[kind].items():
                merged[kind][key] = merged[kind].get(key, 0) + hits
    return found


def ranges(numbers: Iterable[int]) -> str:
    """3, 5-7"""
    spans: list[list[int]] = []
    for number in sorted(set(numbers)):
        if spans and number == spans[-1][1] + 1:
            spans[-1][1] = number
        else:
            spans.append([number, number])
    return ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in spans)


def numbers(text: str) -> set[int]:
    """The reverse of `ranges`."""
    found: set[int] = set()
    for span in text.split(","):
        first, _, last = span.strip().partition("-")
        found |= set(range(int(first), int(last or first) + 1))
    return found


def read_report(root: Path, settings: dict) -> tuple[Coverage, list[str]]:
    try:
        text = (root / settings["report"]).read_text(encoding="utf-8", errors="replace")
        return PARSERS[settings["format"]](text), []
    except (OSError, ValueError, ElementTree.ParseError) as error:
        return Coverage(), [f"can't read the coverage report `{settings['report']}`: {error}"]


def kinds_without_branches(root: Path, data: dict[str, dict], report: dict[str, dict]) -> list[str]:
    """The kinds of files in `data` that have conditions, but no branches anywhere in the report: one tool can measure
    branches, and another one not. Only lines count that the report counts, so comments don't."""
    measured = {PurePosixPath(name.replace("\\", "/")).suffix for name, found in report.items() if found["branches"]}
    gaps = set()
    for file, found in data.items():
        if (kind := PurePosixPath(file).suffix) not in measured | gaps:
            text = (root / file).read_text(encoding="utf-8", errors="replace").splitlines()
            if any(CONDITION.search(text[line - 1]) for line in found["lines"] if 0 < line <= len(text)):
                gaps.add(kind)
    return sorted(gaps)


def uncounted(text: list[str], counted: Iterable[int]) -> list[int]:
    """The lines of each longer stretch that the coverage tool doesn't count."""
    found, stretch, known = [], [], set(counted)
    for number in range(1, len(text) + 2):
        if number <= len(text) and number not in known:
            stretch.append(number)
            continue
        if sum(bool(text[line - 1].strip()) for line in stretch) >= UNCOUNTED:
            found += stretch
        stretch = []
    return found


def share(hits: Iterable[int]) -> str:
    counts = list(hits)
    hit = sum(map(bool, counts))
    return f"{hit} of {len(counts)} ({100 * hit / len(counts):.1f}%)" if counts else "**not measured**"


def old_code_result(root: Path, config: dict, plan: dict, report: Coverage, known: set[str],
                    finished_only: bool = False) -> tuple[list[str], list[str]]:
    """(problems, notes) about the old code that no case reaches. Nobody compares what that code does, so a finished
    module needs a case for it, or an explanation under `not_reached`, which the summary shows. `finished_only`: only
    the cases of finished modules ran."""
    owners: dict[str, set[str]] = {}
    for module in plan["modules"]:
        for file in matching(root, module["source"], known):
            owners.setdefault(file, set()).add(module["status"])
    data, entries = match_files(root, report, set(owners)), plan.get("not_reached", [])
    empty = matching(root, config["source"]["coverage"].get("without_code", []), known)
    problems = [f"`not_reached` names `{entry['path']}`, which is in no module" for entry in entries
                if entry["path"] not in owners]
    later, absent = 0, 0
    counted = [file for file in sorted(owners) if owners[file] == {"done"} or not finished_only]
    for file in counted:
        own = [entry for entry in entries if entry["path"] == file]
        whole = any("lines" not in entry for entry in own)
        measured = data.get(file)
        finished = owners[file] == {"done"}
        if not measured or not measured["lines"]:
            absent += file not in empty
            if finished and not whole and file not in empty:
                other = next((name for name in map(lambda name: file_here(root.resolve(), name), report)
                              if PurePosixPath(name).name == PurePosixPath(file).name), "")
                problems.append(f"{file} isn't in the coverage report of the old code. " + (
                    f"The report has `{other}`, but that file is different. Only an equal copy shows what the old code does"
                    if other else "Add a case that runs it. If it has no code that runs, add it to `without_code` of "
                                  "[source.coverage]"))
            continue
        if file in empty:
            problems.append(f"{file} is listed in `without_code` of [source.coverage], but it has code that runs")
        missed = {line for line, hits in measured["lines"].items() if not hits}
        missed |= {line for (line, _), hits in measured["branches"].items() if not hits}
        explained = set(measured["lines"]) if whole else set().union(*(numbers(entry["lines"]) for entry in own))
        if reached := explained & set(measured["lines"]) - missed:
            problems.append(f"{file}: a case reaches line {ranges(reached)}, which `not_reached` names. Name only the lines "
                            "that no case reaches")
        left = missed - explained
        if left and finished:
            problems.append(f"{file}: no case reaches line {ranges(left)}, or only some of its branches. Record what the "
                            "old code does there, or explain it under `not_reached`")
        later += len(left) if not finished else 0
    lines, branches = ([hits for file in counted if file in data for hits in data[file][kind].values()]
                       for kind in ("lines", "branches"))
    accepted = has_exception(config, "old-code-not-measured")
    gaps = kinds_without_branches(root, {file: data[file] for file in counted if file in data}, report)
    if gaps and not accepted:
        problems.append(f"the coverage report of the old code has no branch data for {', '.join(f'`{kind}`' for kind in gaps)} "
                        "files, so a side of a condition that no case takes stays hidden. Turn it on in the coverage tool. If "
                        "it can't measure branches, a person has to accept that: add an `[[exception]]` with the rule "
                        "`old-code-not-measured`")
    if branches and accepted and not gaps:
        problems.append("lines and branches of the old code are measured now: remove the exception `old-code-not-measured`")
    notes = [f"Old code that the cases{' of the finished modules' if finished_only else ''} reach: lines {share(lines)}, "
             f"branches {share(branches)}."]
    if absent:
        notes.append(f"Old files that no case runs: {absent}.")
    if later:
        notes.append(f"Lines that no case reaches yet, in modules that aren't done: {later}.")
    return problems, notes


def new_code_result(root: Path, config: dict, report: Coverage, known: set[str]) -> tuple[list[str], list[str]]:
    """(problems, notes) about the new code that no test runs."""
    settings, folder = config["target"]["coverage"], below(known, config["target"]["path"])
    files, tests = matching(root, settings["files"], known), matching(root, settings.get("tests", []), known)
    if not files:
        return ["[target.coverage] `files` matches no file, so nothing was measured"], []
    kinds = {PurePosixPath(file).suffix for file in files}
    rest = folder - files - tests
    problems = [f"{file} is in neither `files` nor `tests` of [target.coverage], so nobody would notice that it isn't "
                "measured" for file in sorted(rest) if PurePosixPath(file).suffix in kinds]
    problems += [f"{file} is in both `files` and `tests` of [target.coverage]" for file in sorted(files & tests)]
    data = match_files(root, report, files)
    empty = matching(root, settings.get("without_code", []), known)
    hits_of, skipped = {"lines": [], "branches": []}, []
    excused: dict[str, dict[int, str]] = {}
    for rule in config.get("exception", []):
        if rule["rule"] != "not-covered":
            continue
        lines = [line.strip() for line in rule["code"].strip().splitlines()]
        text = [line.strip() for line in (root / rule["path"]).read_text(encoding="utf-8", errors="replace").splitlines()] \
            if (root / rule["path"]).is_file() else []
        places = [end for end in range(len(lines), len(text) + 1) if text[end - len(lines):end] == lines]
        if len(places) > 1:
            # It would also excuse a line that nobody decided about.
            problems.append(f"{rule['path']}: the exception for `{lines[-1]}` fits {len(places)} places. Put the lines before "
                            "it into `code`, until only one fits")
        elif places:
            excused.setdefault(rule["path"], {})[places[0]] = lines[-1]
        else:
            problems.append(f"{rule['path']}: the code of the exception for `{lines[-1]}` isn't there any more: remove it")
    for file in sorted(files):
        text = (root / file).read_text(encoding="utf-8", errors="replace").splitlines()
        accepted, used = excused.pop(file, {}), set()
        hidden = [number for number, line in enumerate(text, 1) if SUPPRESSIONS.search(line)]
        if hidden:
            problems.append(f"{file}: line {ranges(hidden)} hides code from the coverage tool")
        measured = data.get(file, {"lines": {}, "branches": {}})
        if not measured["lines"]:
            if file not in empty:
                problems.append(f"{file} isn't in the coverage report. If it has no code that runs, add it to "
                                "`without_code`")
            continue
        if file in empty:
            problems.append(f"{file} is listed in `without_code`, but it has code that runs")
        if long := uncounted(text, measured["lines"]):
            skipped.append(f"`{file}` {ranges(long)}")
        for kind, counts in measured.items():
            missed = []
            for key, hits in counts.items():
                number = key if kind == "lines" else key[0]
                hits_of[kind].append(hits)
                if not hits and number in accepted:
                    used.add(number)
                elif not hits:
                    missed.append(number)
            if missed:
                problems.append(f"{file}: no test runs " + ("line " if kind == "lines" else "every branch of line ")
                                + ranges(missed))
        problems += [f"{file}: the exception for `{code}` isn't needed any more: remove it" for number, code in
                     sorted(accepted.items()) if number not in used]
    problems += [f"{path}: has an exception, but [target.coverage] doesn't measure it" for path in sorted(excused)]
    gaps = kinds_without_branches(root, {file: data[file] for file in files if file in data}, report)
    unmeasured = not hits_of["branches"] or bool(gaps)
    if unmeasured and not has_exception(config, "branches-not-measured"):
        where = f" for {', '.join(f'`{kind}`' for kind in gaps)} files" if gaps and hits_of["branches"] else ""
        problems.append(f"the coverage report has no branch data{where}, so branch coverage wasn't measured. Turn it on in the "
                        "coverage tool")
    if not unmeasured and has_exception(config, "branches-not-measured"):
        problems.append("branches are measured now: remove the exception `branches-not-measured`")
    notes = [f"New code that the tests run: lines {share(hits_of['lines'])}, branches {share(hits_of['branches'])}."]
    base = root.resolve()
    generated = {file_here(base, name) for name in report if not source_of(base, name, known)} - {""}
    if generated:
        notes.append("Measured code that isn't in the repository, for example because the build generates it. It doesn't count: "
                     + ", ".join(f"`{file}`" for file in sorted(generated)[:LISTED]) + ".")
    if skipped:
        notes.append("Lines that the coverage tool doesn't count. Comments are fine, but its settings can hide code: "
                     + "; ".join(skipped) + ".")
    return problems, notes


# --- Commands -----------------------------------------------------------------------

def execute(commands: list[str], root: Path, what: str) -> list[str]:
    for command in commands:
        print(f"\n$ {command}", flush=True)
        code = subprocess.run(command, shell=True, cwd=root, env=environment()).returncode
        if code:
            return [f"{what} failed: `{command}` ended with exit code {code}"]
    return []


def setup(root: Path, config: dict, side: str) -> list[str]:
    """It works on the machine, in the checkout. So it may not change what is checked afterwards."""
    commands = config.get(side, {}).get("setup", [])
    if not commands:
        return []

    def contents() -> dict[str, bytes]:
        return {file: hashlib.sha256((root / file).read_bytes()).digest() for file in known_files(root)}

    before = contents()
    failed, after = execute(commands, root, f"the setup of [{side}]"), contents()
    return failed + [f"the setup of [{side}] changes `{file}`. It may only install tools"
                     for file in sorted(before) if after.get(file) != before[file]]


@contextmanager
def copy_without(root: Path, folder: str) -> Iterator[Path]:
    """A temporary copy of the repository without the other side's folder. One side could otherwise just call the other,
    or be compared with itself. The checkout stays as it is, whatever happens."""
    with tempfile.TemporaryDirectory(prefix="modernize-", ignore_cleanup_errors=True) as name:
        copy = Path(name).resolve()
        names = listed(root)
        for file in names - (below(names, folder) if folder else set()):
            (copy / file).parent.mkdir(parents=True, exist_ok=True)
            if (root / file).is_symlink() or (root / file).is_file():
                shutil.copy2(root / file, copy / file, follow_symlinks=False)
        yield copy


def measure(root: Path, settings: dict, *steps: Callable[[], list[str]]) -> tuple[Coverage, list[str]]:
    """Run the steps that write the coverage report. A report that was there before them is nobody's result."""
    (root / settings["report"]).unlink(missing_ok=True)
    for step in steps:
        if failed := step():
            return Coverage(), failed
    return read_report(root, settings)


def check_old(root: Path, config: dict, plan: dict, cases: list[dict], known: set[str],
              checkout: Path) -> tuple[list[str], list[str]]:
    """`root` is the copy of `checkout` without the new code."""
    source = config.get("source")
    if not source:
        return [], ["The comparison with the old code has ended: there's no `[source]` section."]
    if has_exception(config, "old-code-not-run"):
        return [], [f"⚠️ **The old code didn't run.** {len(cases)} expected result(s) come from somewhere else.",
                    "Old code that the cases reach: **not measured**."]
    if problems := execute(source.get("build", []), root, "the build of the old code"):
        return problems, []
    problems, notes = compare_old(root, config, plan, cases, known, checkout)
    problems += rewritten(checkout, root, below(known, source["path"]) | scripts(known))
    # Only now: what they run must not look as if a case had reached it.
    failed = execute(source.get("test", []), root, "the old tests")
    if has_exception(config, "old-tests-fail"):
        failed = [] if failed else ["the old tests pass now: remove the exception `old-tests-fail`"]
    return problems + failed, notes


def compare_old(root: Path, config: dict, plan: dict, cases: list[dict], known: set[str],
                checkout: Path) -> tuple[list[str], list[str]]:
    source, coverage = config["source"], config["source"].get("coverage")
    # What only the case of an unfinished module reaches isn't compared yet: the new code doesn't run that case.
    done = {module["name"] for module in plan["modules"] if module["status"] == "done"}
    both = [case for case in cases if case["module"] in done]
    finished_only = 0 < len(both) < len(cases)
    counted = [case for case in (both if finished_only else cases) if not by_rule(case)]
    problems: list[str] = []
    silent: list[str] = []

    def run(command: str, some: list[dict], env: dict[str, str] | None = None) -> list[str]:
        found, said = compare(command, some, root, config, "old", checkout, env)
        problems.extend(found)
        silent.extend(said)
        return []

    if measures := coverage is not None and bool(counted):
        report, failed = measure(
            root, coverage,
            lambda: execute(coverage.get("before", []), root, "the preparation of the old code's coverage"),
            lambda: run(coverage.get("run", source["run"]), counted, coverage.get("env")),
            lambda: execute(coverage.get("after", []), root, "the coverage report of the old code"))
    if rest := [case for case in cases if not measures or case not in counted]:
        run(source["run"], rest)
    decided = sum("decision" in case for case in cases)
    errors = sum(bool(case["expect"]["exit"]) for case in cases if "expect" in case)
    notes = [f"Cases that the old code has to confirm: {len(cases) - decided} of {len(cases)}. "
             f"In {errors} of them, it ends with an error."]
    if ruled := sum(map(by_rule, cases)):
        notes[0] += f" {ruled} settled by rule {'does' if ruled == 1 else 'do'}n't count for the coverage."
    if silent:
        notes.append(f"Cases in which the old code writes error output that isn't compared: {len(silent)}, for example "
                     f"{silent[0]}.")
    if not measures:
        return problems, [*notes, "Old code that the cases reach: **not measured**." + ("" if cases else " There's no case yet.")]
    found, more = (failed, []) if failed else old_code_result(root, config, plan, report, known, finished_only)
    return problems + found, notes + more


def check_new(root: Path, config: dict, plan: dict, cases: list[dict], known: set[str],
              checkout: Path) -> tuple[list[str], list[str]]:
    """`root` is the copy of `checkout` without the old code. Nothing is built there yet, so `build` also fetches
    dependencies. After the migration, every case counts, whatever the plan said."""
    target, done = config["target"], {module["name"] for module in plan["modules"] if module["status"] == "done"}
    if "source" in config and not done:
        return [], ["No module is ported yet, so there's no new code to check."]
    for key in ("build", "lint", "test"):
        if problems := execute(target.get(key, []), root, f"`{key}` of the new code"):
            return problems, []
    ported = [case for case in cases if case["module"] in done or "source" not in config]
    problems, silent = compare(target["run"], ported, root, config, "new", checkout)
    notes = [f"Cases that the new code has to pass: {len(ported)}" + (f" of {len(cases)}. Per module: " + ", ".join(
        f"`{name}` {sum(case['module'] == name for case in ported)}" for name in sorted(done)) if done else "") + "."]
    if silent:
        notes.append(f"Cases in which the new code writes error output that isn't compared: {len(silent)}, for example "
                     f"{silent[0]}. Is that an error that the old code reports, too, or a crash?")
    coverage = target["coverage"]
    report, failed = measure(root, coverage, lambda: execute(coverage["command"], root, "the coverage run"))
    missed, totals = (failed, []) if failed else new_code_result(root, config, report, known)
    measured = matching(checkout, [*coverage["files"], *coverage.get("tests", [])], known)
    return problems + missed + rewritten(checkout, root, measured | scripts(known)), notes + totals


def elsewhere(root: Path, config: dict, known: set[str], main: str) -> list[str]:
    """What the modernization adds, changes or deletes outside of the new code and its own folders."""
    def git(*args: str) -> set[str] | None:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True)
        return None if done.returncode else set(done.stdout.decode("utf-8", "surrogateescape").split("\0")) - {""}

    path, before = config["target"]["path"], git("ls-tree", "-r", "-z", "--name-only", main)
    if before is None:
        return [f"Files outside of `{path}`: **not checked**, because `{main}` isn't there."]
    own = {CONFIG}
    for folder in (config["source"]["path"], path, FOLDER):
        own |= below(known | before, folder)
    # The modernization's directory holds texts. Code there would be as hidden as anywhere else.
    kinds = {PurePosixPath(file).suffix for file in matching(root, config["target"]["coverage"]["files"], known)}
    own |= {file for file in below(known | before, config["spec"]) if PurePosixPath(file).suffix not in kinds}
    changed = git("diff", "--name-only", "-z", "--no-renames", main) or set()
    # What the default branch changed since then isn't this modernization's change. A shallow clone can't tell.
    fork = subprocess.run(["git", "merge-base", main, "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    if fork:
        changed &= git("diff", "--name-only", "-z", "--no-renames", fork) or set()
    texts = ((known - before, f"New files outside of `{path}`, which no coverage counts"),
             (changed & before, f"Changed or deleted files outside of `{path}`"))
    return [f"{text}: " + ", ".join(f"`{name}`" for name in sorted(files - own)) + "." for files, text in texts if files - own]


def listing(commands: list[str], warning: str) -> str:
    """Short commands in the sentence, and scripts of several lines below it, as they are."""
    short = ", ".join(f"`{command.replace('`', chr(39))}`" for command in commands if "\n" not in command)
    blocks = [indent(f"````sh\n{command}\n````" if "```" in command else f"```sh\n{command}\n```", "  ")
              for command in commands if "\n" in command]
    return f"{short}{' and ' if short and blocks else ''}{'the script below' if blocks else ''}. {warning}" + "".join(
        f"\n{block}" for block in blocks)


def open_points(root: Path, config: dict, plan: dict, cases: list[dict], known: set[str], main: str) -> list[str]:
    """What the person who merges has to know, because no check can judge it."""
    lines = [text for (side, key), text in UNSET.items() if side in config and not config[side].get(key)]
    settled: dict[str, dict[str, list[str]]] = {}
    for entry in [*({**case["decision"], "where": f"`{case['id']}`"} for case in cases if by_rule(case)),
                  *config.get("settled", [])]:
        settled.setdefault(entry["rule"], {}).setdefault(entry["reason"], []).append(entry["where"])
    if settled:
        lines.insert(0, "**Settled by rule, without asking a person.** To change one, say so before the merge:" + "".join(
            f"\n  - {SETTLED[rule]}." + "".join(f"\n    - {', '.join(where)}: {reason}" for reason, where in settled[rule].items())
            for rule in SETTLED if rule in settled))
    source, target = config.get("source", {}), config["target"]
    ledger = root / config["spec"] / "gates.md"
    known_differences = KNOWN_DIFFERENCE.findall(ledger.read_text(encoding="utf-8")) if source and ledger.is_file() else []
    if known_differences:
        lines.insert(0, "**Different from the old code, and nobody decided it.** A review found these too rare to hold a step:"
                     + "".join(f"\n  - {text}" for text in known_differences))
    if source.get("run"):
        lines.append(f"The old code ran with `{source['language']}`. If another version runs in production, it can behave "
                     "differently.")
    measured = source.get("coverage", {})
    for what, commands, warning in (
            ("prepare or run the old code", [*source.get("setup", []), *source.get("build", []), source.get("run")],
             "Nothing there may change what it does."),
            ("measure the old code", [*measured.get("before", []), measured.get("run"), *measured.get("after", [])],
             "The settings of these tools can leave code out."),
            ("measure the new code", target["coverage"]["command"], "The settings of these tools can leave code out.")):
        if commands := [command.strip() for command in commands if command]:
            lines.append(f"Commands that {what}: {listing(commands, warning)}")
    for rule in config.get("exception", []):
        where = f" (`{rule['path']}`: `{' / '.join(rule['code'].split(chr(10)))}`)" if rule["rule"] == "not-covered" else ""
        lines.append(f"Exception: {RULES[rule['rule']]}{where}. {rule['reason']} ([decision]({rule['decision']}))")
    lines += [f"Different on purpose: `{case['id']}`. {case['decision']['reason']} "
              f"([decision]({case['decision']['decision']}))" for case in cases if "decision" in case and not by_rule(case)]
    lines += [f"Not compared: what matches `{rule['pattern']}`, in {hidden_by(rule, cases)} of {len(cases)} cases. {rule['reason']}"
              for rule in config.get("normalize", [])]
    ignored: dict[str, list[str]] = {}
    for case in cases:
        for name in case.get("ignore_files", []):
            ignored.setdefault(name, []).append(case["id"])
    lines += [f"Not compared: the file `{name}` in {len(ids)} case(s), for example `{ids[0]}`."
              for name, ids in ignored.items()]
    if quiet := [case for case in cases if not case.get("stderr")]:
        errors = sum(bool(case.get("expect", {}).get("exit")) for case in quiet)
        lines.append(f"The error output of {len(quiet)} of {len(cases)} cases isn't compared." + (
            f" {errors} of them end with an error, and a crash could look the same." if errors else ""))
    if "source" in config:
        lines += [f"Not ported: {patterns_of(root, [entry['path']], known)}. {entry['reason']}"
                  for entry in plan.get("not_ported", [])]
        lines += [f"Old code that no case reaches, or not in every branch: `{entry['path']}`, "
                  + (f"line {entry['lines']}" if "lines" in entry else "the whole file") + f". {entry['reason']}"
                  for entry in plan.get("not_reached", [])]
    for table in (measured, target["coverage"]):
        if without := matching(root, table.get("without_code", []), known):
            lines.append(f"Without code that runs, and so not measured: {sizes(root, without)}.")
    files, tests = (matching(root, target["coverage"].get(key, []), known) for key in ("files", "tests"))
    if tests:
        lines.append(f"Not measured, because these are tests: {patterns_of(root, target['coverage']['tests'], known)}.")
    kinds = {PurePosixPath(file).suffix for file in files}
    if others := {file for file in below(known, target["path"]) - files - tests if PurePosixPath(file).suffix not in kinds}:
        lines.append(f"Files below `{target['path']}` that no coverage tool measured: {sizes(root, others)}.")
    found = below(known, DRIVERS)
    for what, files, warning in (("Drivers that run the cases", found, " A wrong driver can hide a difference."),
                                 ("Scripts that help to run or measure", scripts(known) - found, "")):
        if files:
            lines.append(f"{what}: {', '.join(f'`{path}`' for path in sorted(files))}.{warning}")
    return lines + (elsewhere(root, config, known, main) if "source" in config else [])


def check(root: Path, config: dict, with_setup: bool, main: str) -> int:
    problems, notes = comparison_problems(root, config, main), []
    cases, known = load_cases(root), known_files(root)
    # After the migration, a feature may move and delete what was ported, and the plan is another feature's file.
    plan = load_modules(root / config["spec"]) if "source" in config else {"modules": []}
    problems += module_gaps(root, config, plan, cases, known) if "source" in config else []
    problems += swallowed(cases, config.get("normalize", []))
    points = open_points(root, config, plan, cases, known, main)
    # First the new side: nothing that the old one installs or builds on the machine can help it.
    for side, check_side, other in (("target", check_new, "source"), ("source", check_old, "target")):
        if failed := setup(root, config, side) if with_setup else []:
            problems += failed
            continue
        if side == "source" and "source" in config:
            problems += uncommitted(root, config["source"]["path"])
        with copy_without(root, config[other]["path"] if "source" in config else "") as copy:
            found, more = check_side(copy, config, plan, cases, known, root)
        problems += found
        notes += more
    done = sum(module["status"] == "done" for module in plan["modules"])
    if "source" in config:
        notes.insert(0, f"Modules ported: {done} of {len(plan['modules'])}.")
    lines = ["## Modernization", "", "✅ Passed" if not problems else f"❌ {len(problems)} problem(s)", "",
             *(f"- {note}" for note in notes)]
    if points:
        lines += ["", "### What no check can judge", "", *(f"- {point}" for point in points)]
    if problems:
        lines += ["", "### Problems", "", *("- " + problem.replace("\n", "\n  ") for problem in problems[:SHOWN_PROBLEMS])]
        if len(problems) > SHOWN_PROBLEMS:
            lines.append(f"- … and {len(problems) - SHOWN_PROBLEMS} more.")
    text = "\n".join(lines)
    print("\n" + text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8", errors="backslashreplace") as stream:
            stream.write(text + "\n")
    return 1 if problems else 0


def default_branch(root: Path) -> str:
    """Where nobody names it, as CI does: what the clone knows. A clone with one branch doesn't know it."""
    for name in ("origin/HEAD", "origin/main", "origin/master"):
        if not subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}"], cwd=root,
                              capture_output=True).returncode:
            return name
    return "origin/HEAD"


def repository() -> Path:
    return Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True,
                               encoding="utf-8").stdout.strip())


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        # A difference can contain bytes that aren't UTF-8.
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup")
    recording, checking = commands.add_parser("record"), commands.add_parser("check")
    recording.add_argument("--only", default="", metavar="PREFIX")
    recording.add_argument("--decided", action="store_true")
    checking.add_argument("--setup", action="store_true")
    for command in (recording, checking):
        command.add_argument("--main", metavar="REF", help="the default branch (found by itself if the clone knows it)")
    commands.add_parser("next")
    args = parser.parse_args(argv)
    root = repository()
    main_ref = getattr(args, "main", None) or default_branch(root)
    try:
        config = load_config(root)
        if args.command == "check":
            return check(root, config, args.setup, main_ref)
        if args.command == "next":
            step, module = next_step(load_modules(root / config["spec"]))
            print(f"{step} {module}".strip())
            return 0
        if args.command == "setup":
            problems = setup(root, config, "source") + setup(root, config, "target")
            problems += uncommitted(root, config["source"]["path"]) if "source" in config else []
        else:
            problems = comparison_problems(root, config, main_ref)
            new = args.decided or "source" not in config
            side, cases, known = config["target" if new else "source"], load_cases(root), known_files(root)
            problems += [] if new else uncommitted(root, side["path"])
            other = config.get("source", {}).get("path", "") if new else config["target"]["path"]
            with copy_without(root, other) as copy:
                problems = problems or execute(side.get("build", []), copy, "the build")
                problems = problems or record(copy, config, cases, args.only, lambda: rewritten(
                    root, copy, scripts(known) | (set() if new else below(known, side["path"]))), args.decided)
    except Invalid as error:
        problems = error.problems
    for problem in problems:
        print(f"❌ {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
