"""The comparison of old and new code (modernize.py), run on a small repository with real programs on both sides."""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from textwrap import dedent
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "modernize", ROOT / "tooling/speckit/extensions/agentic/scripts/python/modernize.py")
modernize = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(modernize)

DECISION = "https://github.com/o/r/pull/7#issuecomment-1"
DIRECTORY = "specs/012-billing"
PYTHON = f'"{Path(sys.executable).as_posix()}"'

# A coverage tool for the fixture's programs: `run STORE FOLDER SCRIPT ...` and `report STORE FOLDER OUT`.
TRACER = '''
import ast, json, os, runpy, sys
from pathlib import Path
mode, store, folder, *rest = sys.argv[1:]
folder = str(Path(folder).resolve())
if mode == "run":
    arcs = []
    def trace(frame, event, arg):
        name = os.path.abspath(frame.f_code.co_filename)
        if not name.startswith(folder):
            return None
        last = [0]
        def local(frame, event, arg):
            if event in ("line", "return"):
                line = frame.f_lineno if event == "line" else -1
                arcs.append([name, last[0], line])
                last[0] = line
            return local
        return local
    sys.argv = rest
    sys.path.insert(0, str(Path(rest[0]).resolve().parent))
    sys.settrace(trace)
    try:
        runpy.run_path(rest[0], run_name="__main__")
    finally:
        sys.settrace(None)
        with open(store, "a") as stream:
            stream.write(json.dumps(arcs) + "\\n")
else:
    text = Path(store).read_text() if Path(store).exists() else ""
    arcs = [tuple(arc) for line in text.splitlines() for arc in json.loads(line)]
    out = []
    for path in sorted(Path(folder).rglob("*.py")):
        name, tree = str(path), ast.parse(path.read_text())
        out.append("SF:" + name)
        for line in sorted({node.lineno for node in ast.walk(tree) if isinstance(node, ast.stmt)}):
            out.append(f"DA:{line},{sum(arc[0] == name and arc[2] == line for arc in arcs)}")
        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                taken = [arc[2] == node.body[0].lineno for arc in arcs if arc[:2] == (name, node.lineno)]
                out.append(f"BRDA:{node.lineno},0,0,{sum(taken)}")
                out.append(f"BRDA:{node.lineno},0,1,{len(taken) - sum(taken)}")
        out.append("end_of_record")
    Path(rest[0]).parent.mkdir(parents=True, exist_ok=True)
    Path(rest[0]).write_text("\\n".join(out))
'''

OLD = """\
import sys
amount = int(sys.argv[1])
if amount > 100:
    print("discount", amount - amount // 10)
else:
    print("full", amount)
"""
NEW = """\
import sys


def price(amount):
    if amount > 100:
        return f"discount {amount - amount // 10}"
    return f"full {amount}"


if sys.argv[1:]:
    print(price(int(sys.argv[1])))
"""
NEW_TEST = """\
import contextlib
import io
import runpy
import sys
import calc

assert calc.price(5) == "full 5"
assert calc.price(200).startswith("discount")
sys.argv = ["calc.py", "5"]
with contextlib.redirect_stdout(io.StringIO()):
    runpy.run_path(calc.__file__, run_name="__main__")
"""


def case(name, *args, **more):
    return {"name": name, "args": list(args), **more}


class Repository(unittest.TestCase):
    """`legacy/` is on the default branch. A modernization with one finished module is on its own branch."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        outside = Path(tmp.name).resolve()
        self.root = outside / "my repo"
        self.root.mkdir()
        self.tracer = f'"{(outside / "tracer.py").as_posix()}"'
        (outside / "tracer.py").write_text(TRACER, encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.write(".gitignore", "build/\n__pycache__/\n")
        self.write("legacy/calc.py", OLD)
        self.commit()
        self.git("checkout", "-q", "-b", "modernization/012-billing")
        self.write("app/src/calc.py", NEW)
        self.write("app/test/test_calc.py", NEW_TEST)
        self.config = {
            "source": {"path": "legacy", "language": "Python 2", "test": [f"{PYTHON} -c pass"],
                       "run": f"{PYTHON} {{root}}/legacy/calc.py",
                       "coverage": {"run": f'{PYTHON} {self.tracer} run "{{root}}/build/old" "{{root}}/legacy" '
                                           '{root}/legacy/calc.py',
                                    "before": [f"{PYTHON} -c \"import os; os.makedirs('build', exist_ok=True); "
                                               "open('build/old', 'w').close()\""],
                                    "after": [f"{PYTHON} {self.tracer} report build/old legacy build/old.lcov"],
                                    "report": "build/old.lcov", "format": "lcov"}},
            "target": {"path": "app", "language": "Python 3", "run": f"{PYTHON} {{root}}/app/src/calc.py",
                       "test": [f"{PYTHON} -c pass"],
                       "coverage": {"command": [f"{PYTHON} -c \"import os; os.mkdir('build')\"",
                                                f"{PYTHON} {self.tracer} run build/new app/src app/test/run.py",
                                                f"{PYTHON} {self.tracer} report build/new app/src build/new.lcov"],
                                    "report": "build/new.lcov", "format": "lcov", "files": ["app/src/**/*.py"],
                                    "tests": ["app/test/**/*.py"]}}}
        self.write("app/test/run.py", "import sys\nsys.path[:0] = ['app/src', 'app/test']\nimport test_calc\n")
        self.plan = {"modules": [{"name": "calc", "source": ["legacy/calc.py"], "target": ["app/src/calc.py"],
                                  "status": "done"}]}
        self.cases = [case("small", "5"), case("large", "200")]
        self.write_config()
        self.record()
        self.commit()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=self.root,
                              check=True, capture_output=True, text=True, encoding="utf-8").stdout

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "change", "--allow-empty")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text, indent=2), encoding="utf-8", newline="\n")

    def write_config(self):
        """The fixture's dictionaries as TOML. A JSON string or list of strings is valid TOML, too."""
        lines = [f'spec = "{DIRECTORY}"']
        for name, table in (("source", self.config.get("source")), ("target", self.config.get("target"))):
            if table is None:
                continue
            inner = table.get("coverage")
            lines += [f"[{name}]", *(f"{key} = {json.dumps(value)}" for key, value in table.items() if key != "coverage")]
            if inner is not None:
                lines += [f"[{name}.coverage]", *(f"{key} = {json.dumps(value)}" for key, value in inner.items())]
        for name in ("normalize", "exception", "settled"):
            for rule in self.config.get(name, []):
                lines += [f"[[{name}]]", *(f"{key} = {json.dumps(value)}" for key, value in rule.items())]
        self.write("modernization.toml", "\n".join(lines) + "\n")
        self.write(f"{DIRECTORY}/modules.json", self.plan)

    def record(self, only=""):
        """Keep the results that the cases already have, as in a repository."""
        self.write("modernization/cases/calc.json", self.cases)
        with redirect_stdout(StringIO()) as self.said:
            problems = modernize.record(self.root, modernize.load_config(self.root), modernize.load_cases(self.root), only)
        self.cases = json.loads((self.root / "modernization/cases/calc.json").read_text(encoding="utf-8"))
        return problems

    def check(self, main="main"):
        """(whether the check passed, its summary)"""
        self.write_config()
        self.write("modernization/cases/calc.json", self.cases)
        with patch.object(modernize, "repository", return_value=self.root), redirect_stdout(StringIO()) as out, \
                patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
            code = modernize.main(["check", "--main", main])
        return code == 0, out.getvalue()


class ComparisonTest(Repository):
    def test_the_same_behavior_passes_and_the_summary_says_what_was_checked(self):
        passed, text = self.check()
        self.assertTrue(passed, text)
        for line in ("Modules ported: 1 of 1.", "the old code has to confirm: 2 of 2. In 0 of them, it ends with an error.",
                     "the new code has to pass: 2 of 2. Per module: `calc` 2.",
                     "Old code that the cases reach: lines 5 of 5 (100.0%), branches 2 of 2 (100.0%).",
                     "New code that the tests run: lines 7 of 7 (100.0%), branches 4 of 4 (100.0%).",
                     "No `[target] lint`", "The old code ran with `Python 2`. If another version runs in production,"):
            self.assertIn(line, text)

    def test_different_behavior_fails_on_the_side_that_differs(self):
        self.write("app/src/calc.py", NEW.replace("amount // 10", "amount // 20"))
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertIn("calc/large (new code): stdout differs:", text)
        self.assertIn("-discount 180", text)
        self.assertIn("+discount 190", text)
        self.assertNotIn("calc/small", text)
        # A result that somebody wrote by hand doesn't survive, because the old code runs again.
        self.cases[1]["expect"]["stdout"] = "discount 190\n"
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertIn("calc/large (old code): stdout differs:", text)

    def test_the_comparison_ends_only_after_the_default_branch_has_the_modernization(self):
        source = self.config.pop("source")
        gone = "`[source]` is missing, so nothing compares"
        self.assertIn(gone, self.check()[1])
        self.assertIn("nobody can tell whether the migration is over", self.check("origin/nowhere")[1])
        # A commit on the modernization branch proves nothing, and neither does another modernization on main.
        self.commit()
        self.assertIn(gone, self.check()[1])
        self.config["source"] = source
        self.write_config()
        self.write("modernization.toml", (self.root / "modernization.toml").read_text(encoding="utf-8")
                   .replace("012-billing", "011-orders"))
        self.commit()
        self.git("branch", "-f", "main")
        del self.config["source"]
        self.assertIn(gone, self.check()[1])
        self.config["source"] = source
        self.write_config()
        self.commit()
        self.git("branch", "-f", "main")
        del self.config["source"]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("The comparison with the old code has ended", text)
        # From now on, the cases describe the new code. Before that, recording it would make every mistake right.
        self.write("app/src/calc.py", NEW.replace("full", "normal"))
        self.assertIn("calc/small (new code): stdout differs:", self.check()[1])
        with patch.object(modernize, "repository", return_value=self.root), redirect_stdout(StringIO()) as out:
            self.assertEqual(modernize.main(["record", "--main", "main~1"]), 1)
            self.assertEqual(modernize.main(["record", "--main", "main"]), 0)
        self.assertIn("Recorded 1 result(s) of the new code.", out.getvalue())

    def test_after_the_migration_the_plan_no_longer_binds_the_new_code(self):
        self.commit()
        self.git("branch", "-f", "main")
        del self.config["source"]
        (self.root / "app/src/calc.py").rename(self.root / "app/src/price.py")
        self.write("app/test/test_calc.py", NEW_TEST.replace("import calc", "import price as calc"))
        self.config["target"]["run"] = f"{PYTHON} {{root}}/app/src/price.py"
        (self.root / "modernization/cases/calc.json").rename(self.root / "modernization/cases/prices.json")
        real = self.write

        def write(name, text):
            if name not in ("modernization/cases/calc.json", f"{DIRECTORY}/modules.json"):
                real(name, text)

        with patch.object(self, "write", write):
            for plan in ("as it was", "gone"):
                if plan == "gone":
                    (self.root / DIRECTORY / "modules.json").unlink()
                passed, text = self.check()
                self.assertTrue(passed, text)
                self.assertIn("Cases that the new code has to pass: 2.", text)
            real("app/src/price.py", NEW.replace("full", "normal"))
            self.assertIn("prices/small (new code): stdout differs", self.check()[1])

    def test_what_is_left_out_fails_or_is_in_the_summary(self):
        for side, key, fails, text in (
                ("source", "test", False, "**the old tests didn't run.**"), ("source", "build", False, "No `[source] build`"),
                ("target", "build", False, "No `[target] build`"), ("target", "lint", False, "No `[target] lint`"),
                ("target", "test", True, "[target] `test` is missing"), ("target", "run", True, "[target] `run` is missing"),
                ("source", "run", True, "[source] `run` is missing"),
                ("source", "coverage", True, "`[source.coverage]` is missing"),
                ("target", "coverage", True, "`[target.coverage]` is missing")):
            with self.subTest(side=side, key=key), patch.dict(self.config[side]):
                self.config[side].pop(key, None)
                passed, output = self.check()
                self.assertEqual(passed, not fails, output)
                self.assertIn(text, output)
        (self.root / "modernization.toml").unlink()
        with patch.object(self, "write_config"):
            self.assertIn("can't read modernization.toml", self.check()[1])

    def test_old_code_that_no_case_reaches_fails_until_it_is_compared_or_explained(self):
        # The new code is wrong here, and its own tests cover it completely.
        self.write("app/src/calc.py", NEW.replace("amount // 10", "amount // 20"))
        del self.cases[1]
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertIn("New code that the tests run: lines 7 of 7 (100.0%)", text)
        self.assertIn("legacy/calc.py: no case reaches line 3-4", text)
        self.plan["not_reached"] = [{"path": "legacy/calc.py", "lines": "3-4", "reason": "No caller passes more than 100."}]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Old code that no case reaches, or not in every branch: `legacy/calc.py`, line 3-4. No caller", text)
        self.cases.append(case("large", "200"))
        self.record()
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertIn("a case reaches line 3-4, which `not_reached` names", text)
        self.assertIn("calc/large (new code): stdout differs:", text)
        # An entry can't hide more than what it's about.
        del self.cases[1]
        for lines in ({"lines": "1-6"}, {}):
            self.plan["not_reached"] = [{"path": "legacy/calc.py", "reason": "No caller passes more than 100.", **lines}]
            self.assertIn("a case reaches line 1-2, 6, which `not_reached` names", self.check()[1])
        # Only a finished module has to be complete.
        del self.plan["not_reached"]
        self.plan["modules"][0]["status"] = "pending"
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("in modules that aren't done: 2.", text)

    def test_only_cases_that_both_sides_ran_count_for_a_finished_module(self):
        # The case of the other module reaches the discount, but the new code doesn't run that case yet.
        self.write("app/src/calc.py", NEW.replace("amount // 10", "amount // 20"))
        self.write("legacy/main.py", "print(1)\n")
        self.commit()
        self.plan["modules"].append({"name": "main", "source": ["legacy/main.py"], "target": ["app/src/main.py"], "status": "pending"})
        self.write("modernization/cases/main.json", [self.cases.pop()])
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertIn("legacy/calc.py: no case reaches line 3-4", text)
        self.assertIn("Old code that the cases of the finished modules reach: lines 4 of 5", text)
        self.assertIn("the old code has to confirm: 2 of 2.", text)
        # As long as nothing is ported, the numbers show what the cases reach so far.
        self.plan["modules"][0]["status"] = "pending"
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Old code that the cases reach: lines 5 of 6", text)

    def test_old_files_without_code_are_named_once(self):
        self.write("legacy/rates.h", "extern int rate;\n")
        self.commit()
        self.plan["modules"][0]["source"].append("legacy/rates.h")
        self.assertIn("legacy/rates.h isn't in the coverage report of the old code", self.check()[1])
        self.config["source"]["coverage"]["without_code"] = ["legacy/**/*.h"]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Without code that runs, and so not measured: `legacy/rates.h` (1 line).", text)
        self.config["source"]["coverage"]["without_code"] = ["legacy/*"]
        self.assertIn("legacy/calc.py is listed in `without_code` of [source.coverage], but it has code", self.check()[1])

    def test_old_code_that_no_tool_can_measure_needs_a_decision(self):
        measured = self.config["source"].pop("coverage")
        rule = {"rule": "old-code-not-measured", "reason": "No tool knows this dialect.", "decision": DECISION}
        self.assertIn("`[source.coverage]` is missing", self.check()[1])
        self.config["exception"] = [{key: value for key, value in rule.items() if key != "decision"}]
        self.assertIn("`decision` must link the comment", self.check()[1])
        self.config["exception"] = [rule]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Old code that the cases reach: **not measured**.", text)
        self.assertIn(f"old code the cases reach. No tool knows this dialect. ([decision]({DECISION}))", text)
        expected, self.cases[0]["expect"] = self.cases[0]["expect"], {"exit": 0, "stdout": "full 6\n", "files": {}}
        self.assertIn("calc/small (old code): stdout differs", self.check()[1], "the cases run without a coverage tool, too")
        self.cases[0]["expect"] = expected
        self.config["source"]["coverage"] = measured
        self.assertIn("remove the exception `old-code-not-measured`", self.check()[1])
        # Without branches, a side of a condition that no case takes stays invisible.
        measured["after"].append(f"{PYTHON} -c \"import pathlib; p = pathlib.Path('build/old.lcov'); p.write_text("
                                 "''.join(line for line in p.read_text().splitlines(True) if 'BRDA' not in line))\"")
        passed, text = self.check()
        self.assertTrue(passed, text)
        del self.config["exception"]
        self.assertIn("coverage report of the old code has no branch data", self.check()[1])

    def test_the_new_code_runs_without_the_old_code_and_the_checkout_stays_as_it_is(self):
        self.write("app/src/calc.py", dedent("""\
            import pathlib
            import runpy
            runpy.run_path(str(pathlib.Path(__file__).parents[2] / "legacy/calc.py"))
            """))
        self.assertIn("calc/small (new code): exit code 1 instead of 0", self.check()[1])
        # What a developer hasn't committed is in place the whole time, so a killed check can't lose it.
        self.write("app/src/calc.py", NEW)
        self.write("legacy/calc.py", OLD + "# not committed\n")
        self.write("legacy/build/ignored.txt", "x")
        self.plan["not_ported"] = [{"path": "legacy/notes.txt", "reason": "Notes"}]
        self.write("legacy/notes.txt", "not added")
        there = [(self.root / name).as_posix() for name in ("legacy/calc.py", "legacy/build/ignored.txt", "legacy/notes.txt")]
        self.write("app/src/probe.txt", "x")
        self.config["target"]["build"] = [f"{PYTHON} -c \"import os, sys; sys.exit(os.path.exists('legacy') or not "
                                          f"os.path.exists('app/src/probe.txt') or not all(map(os.path.exists, {there})))\""]
        text = self.check()[1]
        self.assertNotIn("`build` of the new code failed", text)
        self.assertIn("2 problem(s)", text)
        for name in ("legacy/calc.py", "legacy/notes.txt"):
            self.assertIn(f"`{name}` isn't what was committed", text)
        self.assertIn("not committed", (self.root / "legacy/calc.py").read_text(encoding="utf-8"))

    def test_the_old_code_runs_as_it_is(self):
        rewrite = f"{PYTHON} -c \"import pathlib; p = pathlib.Path('{{}}'); p.write_text(p.read_text().replace('// 10', '// 20'))\""
        cases = self.root / "modernization/cases/calc.json"
        before = cases.read_text(encoding="utf-8")
        with patch.dict(self.config["source"], {"build": [rewrite.format("legacy/calc.py")]}):
            self.write_config()
            with patch.object(modernize, "repository", return_value=self.root), redirect_stdout(StringIO()) as out:
                self.assertEqual(modernize.main(["record", "--main", "main"]), 1)
            self.assertIn("change `legacy/calc.py`", out.getvalue())
            self.assertEqual(cases.read_text(encoding="utf-8"), before, "nobody gets a result of the rewritten code")
            self.assertIn("change `legacy/calc.py`", self.check()[1])
        coverage = self.config["source"]["coverage"]
        with patch.dict(coverage, {"before": [*coverage["before"], rewrite.format("legacy/calc.py")]}):
            self.assertIn("change `legacy/calc.py`", self.check()[1])
        with patch.dict(self.config["source"], {"setup": [rewrite.format("legacy/calc.py")]}):
            self.write_config()
            # The first one changes the old code, and the others find it changed.
            for command, text in ((["check", "--setup"], "the setup of [source] changes `legacy/calc.py`"),
                                  (["record"], "`legacy/calc.py` isn't what was committed"),
                                  (["setup"], "`legacy/calc.py` isn't what was committed")):
                with self.subTest(command=command), patch.object(modernize, "repository", return_value=self.root), \
                        redirect_stdout(StringIO()) as out, patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
                    self.assertEqual(modernize.main(command + (["--main", "main"] if command != ["setup"] else [])), 1)
                self.assertIn(text, out.getvalue())
        self.git("checkout", "-q", "legacy")
        with patch.dict(self.config["target"], {"setup": [rewrite.format("app/src/calc.py")]}):
            self.write_config()
            with patch.object(modernize, "repository", return_value=self.root), redirect_stdout(StringIO()) as out, \
                    patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
                self.assertEqual(modernize.main(["check", "--setup", "--main", "main"]), 1)
            self.assertIn("the setup of [target] changes `app/src/calc.py`", out.getvalue())
        self.git("checkout", "-q", "app")
        # The same for what is measured, and for the drivers of both sides.
        with patch.dict(self.config["target"], {"build": [rewrite.format("app/src/calc.py")]}):
            self.assertIn("change `app/src/calc.py`", self.check()[1])
        self.write("modernization/drivers/old.py", "# 1 // 10\n")
        with patch.dict(self.config["source"], {"build": [rewrite.format("modernization/drivers/old.py")]}):
            self.assertIn("change `modernization/drivers/old.py`", self.check()[1])
        with patch.dict(self.config["source"], {"build": [f"{PYTHON} -c pass"]}):
            passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn(f"Commands that prepare or run the old code: `{PYTHON} -c pass`, ", text)
        for side, command in (("old", coverage["after"][0]), ("new", self.config["target"]["coverage"]["command"][1])):
            line = next(line for line in text.splitlines() if line.startswith(f"- Commands that measure the {side} code: "))
            self.assertIn(f"`{command}`", line)
            self.assertIn("The settings of these tools can leave code out", line)
        self.write("modernization/drivers/old.py", "# 1 // 10\n")
        self.config["source"]["build"] = ["for name in a b; do\n  echo $name\ndone"]
        text = "\n".join(modernize.open_points(self.root, {"spec": DIRECTORY, **self.config}, self.plan, self.cases, modernize.known_files(self.root), "main"))
        self.assertIn("\n  ```sh\n  for name in a b; do\n    echo $name\n  done\n  ```\n", text)
        self.assertIn("Drivers that run the cases: `modernization/drivers/old.py`. A wrong driver can hide a difference.", text)

    def test_code_that_nobody_measures_is_named(self):
        self.git("checkout", "-q", "main")
        self.write("README.md", "one\n")
        self.write("moved.txt", "one\n")
        self.commit()
        self.git("checkout", "-q", "modernization/012-billing")
        self.git("merge", "-q", "--no-edit", "main")
        self.write("README.md", "two\n")
        self.write("lib/helper.py", "x = 1\n")
        self.write("modernization/cases/helper.py", "x = 1\n")
        self.write(f"{DIRECTORY}/helper.py", "x = 1\n")
        self.write("app/schema.sql", "select 1;\n")
        (self.root / "moved.txt").unlink()
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn(f"New files outside of `app`, which no coverage counts: `lib/helper.py`, `{DIRECTORY}/helper.py`.", text)
        self.assertIn("Changed or deleted files outside of `app`: `README.md`, `moved.txt`.", text)
        self.assertIn("Scripts that help to run or measure: `modernization/cases/helper.py`.", text)
        self.assertNotIn("Drivers that run the cases", text)
        self.assertIn("Files below `app` that no coverage tool measured: `app/schema.sql` (1 line).", text)
        # What the default branch changed meanwhile isn't this modernization's change.
        self.commit()
        self.git("checkout", "-q", "main")
        self.write("later.txt", "x\n")
        self.write("moved.txt", "two\n")
        self.commit()
        self.git("checkout", "-q", "modernization/012-billing")
        text = self.check()[1]
        self.assertNotIn("later.txt", text)
        self.plan["modules"][0]["target"] = ["lib/helper.py"]
        self.assertIn("module `calc`: `lib/helper.py` isn't below `app`, so nobody would measure it", self.check()[1])

    def test_neither_side_can_answer_for_the_other(self):
        call = dedent("""\
            import os
            import runpy
            runpy.run_path(os.environ["GITHUB_WORKSPACE"] + "/legacy/calc.py")
            """)
        self.write("app/src/calc.py", call)
        with patch.dict(os.environ, {"GITHUB_WORKSPACE": str(self.root)}):
            self.assertIn("calc/small (new code): exit code 1 instead of 0", self.check()[1])
        # Here, the new code would be compared with itself.
        self.write("app/src/calc.py", NEW.replace("amount // 10", "amount // 20"))
        self.config["source"] |= {"run": self.config["target"]["run"]}
        self.config["source"]["coverage"]["run"] = self.config["target"]["run"]
        self.cases[1]["expect"]["stdout"] = "discount 190\n"
        self.assertIn("calc/large (old code): exit code 2 instead of 0", self.check()[1])

    def test_the_old_code_can_be_built_in_a_copy_of_it(self):
        # Its build overwrites a committed file, so it can't run where it is.
        self.write("legacy/stamp.txt", "built on Monday\n")
        self.commit()
        self.plan["modules"][0]["source"].append("legacy/stamp.txt")
        coverage = self.config["source"]["coverage"]
        coverage["without_code"] = ["legacy/*.txt"]
        build = ("import os, pathlib, shutil; os.makedirs('build', exist_ok=True); shutil.copytree('legacy', 'build/src', "
                 "dirs_exist_ok=True); pathlib.Path('build/src/stamp.txt').write_text('built on Friday')")
        coverage["before"].append(f"{PYTHON} -c \"{build}\"")
        coverage["run"] = f'{PYTHON} {self.tracer} run "{{root}}/build/old" "{{root}}/build/src" {{root}}/build/src/calc.py'
        coverage["after"] = [f"{PYTHON} {self.tracer} report build/old build/src build/old.lcov"]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Old code that the cases reach: lines 5 of 5", text)
        # What it measures has to be the old code, not something that was made from it.
        coverage["before"].append(f"{PYTHON} -c \"open('build/src/calc.py', 'a').write('# converted')\"")
        text = self.check()[1]
        self.assertIn("legacy/calc.py isn't in the coverage report of the old code. The report has `build/src/calc.py`, but that "
                      "file is different.", text)

    def test_what_a_program_writes_elsewhere_is_not_lost(self):
        stray = "\nimport pathlib\nfolder = pathlib.Path(__file__).parents[{}] / '{}'\n" \
                "folder.mkdir(exist_ok=True)\n(folder / 'report.txt').write_text(sys.argv[1] if sys.argv[1:] else '')\n"
        self.write("legacy/calc.py", OLD + stray.format(1, "out"))
        self.commit()
        text = self.check()[1]
        self.assertIn("the cases write `out/report.txt` outside of their own folder, so nobody compares it (old code)", text)
        self.assertNotIn("(new code)", text)
        self.assertNotIn("build/", text.split("### Problems")[1], "what Git ignores is no result")
        # Without the coverage tool, and on the other side.
        self.plan["modules"][0]["status"] = "pending"
        self.git("checkout", "-q", "HEAD~1", "--", "legacy")
        self.commit()
        self.plan["modules"][0]["status"] = "done"
        self.write("app/src/calc.py", NEW + stray.format(2, "app"))
        self.assertIn("the cases write `app/report.txt` outside of their own folder, so nobody compares it (new code)", self.check()[1])

    def test_what_the_old_side_installs_does_not_help_the_new_one(self):
        installed = self.root.parent / "installed"
        self.config["source"]["setup"] = [f"{PYTHON} -c \"open(r'{installed.as_posix()}', 'w').close()\""]
        self.config["target"]["build"] = [f"{PYTHON} -c \"import os, sys; sys.exit(os.path.exists(r'{installed.as_posix()}'))\""]
        self.write_config()
        with patch.object(modernize, "repository", return_value=self.root), redirect_stdout(StringIO()) as out, \
                patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
            self.assertEqual(modernize.main(["check", "--setup", "--main", "main"]), 0, out.getvalue())
        self.assertTrue(installed.exists())
        self.config["source"]["setup"], self.config["target"]["build"] = [f"{PYTHON} -c \"raise SystemExit(3)\""], []
        self.write_config()
        with patch.object(modernize, "repository", return_value=self.root), redirect_stdout(StringIO()) as out, \
                patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
            self.assertEqual(modernize.main(["check", "--setup", "--main", "main"]), 1)
        self.assertIn("the setup of [source] failed", out.getvalue())

    def test_a_link_to_a_folder_works_in_the_copy(self):
        self.write("legacy/shared/rates.py", "RATE = 10\n")
        try:
            (self.root / "legacy/lib").symlink_to("shared", target_is_directory=True)
        except OSError:
            self.skipTest("links aren't allowed here")
        self.write("legacy/calc.py", OLD.replace("import sys\n", "import sys\nsys.path.insert(0, __file__.rpartition('/')[0] + '/lib')"
                                                                 "\nimport rates\n").replace("// 10", "// rates.RATE"))
        self.plan["modules"][0]["source"].append("legacy/shared/rates.py")
        del self.config["source"]["coverage"]
        self.config["exception"] = [{"rule": "old-code-not-measured", "reason": "The fixture's tool knows no links.", "decision": DECISION}]
        self.commit()
        passed, text = self.check()
        self.assertTrue(passed, text)
        report = modernize.parse_lcov("SF:legacy/lib/rates.py\nDA:1,2\nend_of_record\n")
        self.assertEqual(modernize.match_files(self.root, report, {"legacy/shared/rates.py"}),
                         {"legacy/shared/rates.py": {"lines": {1: 2}, "branches": {}}})

    def test_what_only_the_old_tests_reach_is_not_compared(self):
        source = self.config["source"]
        source["coverage"]["before"] = [f"{PYTHON} -c \"import os; os.makedirs('build', exist_ok=True)\""]
        source["test"] = [*source["coverage"]["before"],
                          f"{PYTHON} {self.tracer} run build/old legacy legacy/calc.py 200"]
        del self.cases[1]
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertIn("legacy/calc.py: no case reaches line 3-4", text)

    def test_a_coverage_report_from_an_earlier_run_does_not_count(self):
        coverage = self.config["target"]["coverage"]
        coverage["report"] = "app/new.lcov"
        coverage["command"][2] = coverage["command"][2].replace("build/new.lcov", "app/new.lcov")
        self.assertTrue(self.check()[0])
        self.write("app/new.lcov", "SF:app/src/calc.py\nDA:1,1\nBRDA:1,0,0,1\nend_of_record\n")
        self.write("app/src/calc.py", NEW + "\n\ndef unused():\n    return 1\n")
        coverage["command"] = [f"{PYTHON} -c pass"]
        self.assertIn("can't read the coverage report `app/new.lcov`", self.check()[1])

    def test_what_the_coverage_tool_or_nobody_looks_at_is_in_the_summary(self):
        hidden = "\n".join(f"#     step_{number}()" for number in range(12))
        self.write("app/src/calc.py", NEW.replace("print(price(int(sys.argv[1])))", "print(price(int(sys.argv[1])), "
                                                  "file=sys.stdout)\n    print('note', file=sys.stderr)") + hidden)
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Lines that the coverage tool doesn't count. Comments are fine, but its settings can hide code: "
                      "`app/src/calc.py` 13-24.", text)
        self.assertIn("the new code writes error output that isn't compared: 2, for example `calc/small` (note).", text)

    def test_a_difference_outside_of_utf_8_is_shown(self):
        self.write("legacy/calc.py", "import sys\nsys.stdout.buffer.write(b'Stra\\xdfe')\n")
        self.write("app/src/calc.py", "import sys\nsys.stdout.buffer.write('Stra\\xdfe'.encode())\n")
        self.cases = [case("street")]
        self.record()
        self.write_config()
        summary = self.root.parent / "summary.md"
        done = subprocess.run([sys.executable, modernize.__file__, "check", "--main", "main"], cwd=self.root,
                              env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)}, capture_output=True)
        self.assertEqual(done.returncode, 1)
        for text in (done.stdout.decode("utf-8"), summary.read_text(encoding="utf-8")):
            self.assertIn("calc/street (new code): stdout differs:", text)
            self.assertIn("-Stra\\udcdfe", text)

    def test_a_broken_coverage_report_hides_no_difference(self):
        self.write("app/src/calc.py", NEW.replace("full", "FULL"))
        self.config["target"]["coverage"]["command"] = [f"{PYTHON} -c pass"]
        text = self.check()[1]
        self.assertIn("calc/small (new code): stdout differs:", text)
        self.assertIn("can't read the coverage report `build/new.lcov`", text)

    def test_a_failing_command_or_test_fails_the_check(self):
        for side, key, text in (("source", "build", "the build of the old code failed"),
                                ("source", "test", "the old tests failed"), ("target", "build", "`build` of the new code failed"),
                                ("target", "lint", "`lint` of the new code failed"),
                                ("target", "test", "`test` of the new code failed")):
            with self.subTest(side=side, key=key), patch.dict(self.config[side], {key: [f'{PYTHON} -c "exit(3)"']}):
                passed, output = self.check()
                self.assertFalse(passed)
                self.assertIn(text, output)
                self.assertIn("ended with exit code 3", output)

    def test_exceptions_need_a_decision_and_go_when_they_are_no_longer_needed(self):
        rule = {"rule": "old-tests-fail", "reason": "Two tests expect the wrong tax.", "decision": DECISION}
        self.config["source"]["test"] = [f'{PYTHON} -c "exit(1)"']
        self.config["exception"] = [rule]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn(f"Two tests expect the wrong tax. ([decision]({DECISION}))", text)
        self.config["source"]["test"] = [f"{PYTHON} -c pass"]
        self.assertIn("remove the exception `old-tests-fail`", self.check()[1])
        for change, problem in (({"decision": "Marvin said so"}, "must link the comment"), ({"reason": ""}, "`reason` is missing"),
                                ({"rule": "anything"}, "`rule` must be one of"), ({"path": "app/x"}, "only `not-covered` names")):
            with self.subTest(change=change):
                self.config["exception"] = [rule | change]
                self.assertIn(problem, self.check()[1])
        self.config["exception"] = [rule | {"rule": "old-code-not-run"}]
        del self.config["source"]["run"], self.config["source"]["coverage"]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("⚠️ **The old code didn't run.** 2 expected result(s)", text)

    def test_the_result_of_a_decision_comes_from_the_new_code(self):
        self.write("app/src/calc.py", NEW.replace("full", "FULL"))
        self.cases[0] |= {"decision": {"reason": "Capitals", "decision": DECISION}}
        del self.cases[0]["expect"]
        self.write("modernization/cases/calc.json", self.cases)
        self.assertIn("calc/small: no expected result yet. Run `modernize.py record --decided`", self.check()[1])

        def record(*args):
            with patch.object(modernize, "repository", return_value=self.root), redirect_stdout(StringIO()) as out:
                self.assertEqual(modernize.main(["record", "--main", "main", *args]), 0, out.getvalue())
            self.cases = json.loads((self.root / "modernization/cases/calc.json").read_text(encoding="utf-8"))
            return out.getvalue()

        # Each side is recorded without the other one.
        gone = f"{PYTHON} -c \"import os, sys; sys.exit(os.path.exists('{{}}'))\""
        self.config["source"]["build"], self.config["target"]["build"] = [gone.format("app")], [gone.format("legacy")]
        self.write_config()
        self.assertIn("Recorded 0 result(s) of the old code.", record())
        large = self.cases[1]["expect"]
        self.assertIn("Recorded 1 result(s) of the new code.", record("--decided"))
        self.assertEqual(self.cases[0]["expect"]["stdout"].strip(), "FULL 5")
        self.assertEqual(self.cases[1]["expect"], large, "every other result still comes from the old code")
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertNotIn("calc/small", text.split("### Problems")[1])

    def test_an_intended_difference_needs_a_decision_and_a_difference(self):
        self.write("app/src/calc.py", NEW.replace("full", "normal"))
        self.write("app/test/test_calc.py", NEW_TEST.replace("full", "normal"))
        normal = self.cases[0]["expect"]["stdout"].replace("full", "normal")
        self.cases[0]["expect"]["stdout"] = normal
        self.cases[0]["decision"] = {"reason": "The word confused customers.", "decision": DECISION}
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Different on purpose: `calc/small`. The word confused customers.", text)
        self.assertIn("the old code has to confirm: 1 of 2.", text)
        self.assertEqual(self.record(), [])
        self.assertEqual(self.cases[0]["expect"]["stdout"], normal, "recording keeps the decision")
        self.cases[0]["expect"]["stdout"] = normal.replace("normal", "full")
        self.assertIn("the old code does this, too, so remove its `decision`", self.check()[1])

    def test_a_case_settled_by_rule_is_listed_and_proves_nothing_about_the_old_code(self):
        self.write("app/src/calc.py", NEW.replace("full", "normal"))
        self.write("app/test/test_calc.py", NEW_TEST.replace("full", "normal"))
        self.cases[0]["expect"]["stdout"] = self.cases[0]["expect"]["stdout"].replace("full", "normal")
        self.cases[0]["decision"] = {"rule": "kept-data", "reason": "A cut-off file loses an amount."}
        self.config["settled"] = [
            {"rule": "unused-feature", "where": "`CALC_PATH`", "reason": "Only the runtime's manual names it."},
            {"rule": "kept-data", "where": "two runs at once", "reason": "A cut-off file loses an amount."}]
        passed, text = self.check()
        self.assertFalse(passed)
        self.assertIn("legacy/calc.py: no case reaches line 3, 6, or only some of its branches", text)
        self.assertIn("has to confirm: 1 of 2. In 0 of them, it ends with an error. 1 settled by rule doesn't count", text)
        self.plan["not_reached"] = [{"path": "legacy/calc.py", "lines": "3, 6", "reason": "Only `calc/small` does."}]
        passed, text = self.check()
        self.assertTrue(passed, text)
        listed = text.split("**Settled by rule, without asking a person.**")[1].splitlines()
        self.assertEqual([line.partition(":")[0] for line in listed[1:6:2]],
                         ["  - Kept data", "  - Unused feature of the old runtime or platform", "- No `[source] build`"])
        self.assertEqual(listed[2:5:2], ["    - `calc/small`, two runs at once: A cut-off file loses an amount.",
                                         "    - `CALC_PATH`: Only the runtime's manual names it."])
        self.cases[0]["expect"]["stdout"] = "full 5\n"
        self.assertIn("the old code does this, too, so remove its `decision`", self.check()[1])
        self.cases = self.cases[:1]
        self.assertIn("module `calc` is done without a single case", self.check()[1])

    def test_a_known_difference_in_the_ledger_is_listed(self):
        self.write(f"{DIRECTORY}/gates.md", "---\nkind: modernize\nissue: 12\n---\n\n## History\n")
        for entry in ("finished calc: no known difference: none", "known difference: two runs in the same second: `5` / `6`"):
            subprocess.run([sys.executable, str(ROOT / "tooling/speckit/extensions/agentic/scripts/python/gates.py"), "log",
                            "--feature-dir", DIRECTORY, entry], cwd=self.root, check=True, capture_output=True)
        passed, text = self.check()
        self.assertTrue(passed, text)
        _, _, listed = text.partition("- **Different from the old code, and nobody decided it.**")
        self.assertEqual(listed.splitlines()[1], "  - two runs in the same second: `5` / `6`")
        self.assertNotIn("no known difference", text)
        after = {"spec": DIRECTORY, "target": self.config["target"]}
        points = modernize.open_points(self.root, after, {"modules": []}, self.cases, modernize.known_files(self.root), "main")
        self.assertNotIn("two runs in the same second", "\n".join(points), "the migration is over")

    def test_a_rule_fits_only_the_kind_of_case_that_it_describes(self):
        for decision, problem in (
                ({"rule": "undefined-result", "reason": "x"}, "only `kept-data` can settle a case"),
                ({"rule": ["kept-data"], "reason": "x"}, "only `kept-data` can settle a case"),
                ({"rule": "kept-data", "reason": " "}, "`reason` is missing"),
                ({"rule": "kept-data", "reason": "x", "decision": DECISION}, "either a `rule` or the link")):
            self.assertIn(problem, "\n".join(modernize.case_problems({"name": "a", "decision": decision})), decision)
        settled = {"rule": "beyond-a-field", "where": "the total", "reason": "The manual names a code for it."}
        for change, problem in (({}, None), ({"rule": "rare"}, "must be one of kept-data, "), ({"rule": []}, "must be one of"),
                                ({"where": ""}, "needs `where` and a `reason`"), ({"reason": 1}, "needs `where` and a `reason`"),
                                ({"decision": DECISION}, "unknown key `decision`")):
            found = modernize.config_problems(self.root, {"spec": DIRECTORY, **self.config, "settled": [{**settled, **change}]})
            self.assertIn(problem, "\n".join(found)) if problem else self.assertEqual(found, [])
        self.assertEqual(modernize.config_problems(self.root, {"spec": DIRECTORY, **self.config, "settled": settled}),
                         ["write each rule as `[[settled]]`"])
        self.write("modernization/cases/other.json", [{**self.cases[0], "decision": {"rule": "kept-data", "reason": "x"}}])
        self.assertIn("modernization/cases/other: no module has this name", self.check()[1])
        # No rule accepts what can't be measured.
        self.config["exception"] = [{"rule": "branches-not-measured", "reason": "x"}]
        self.assertIn("`decision` must link the comment", self.check()[1])


class RecordTest(Repository):
    def use(self, old):
        self.write("legacy/calc.py", old)
        self.commit()
        self.cases = [case("small", "5")]

    def test_a_result_that_changes_from_run_to_run_needs_a_rule(self):
        self.use("import time\nprint('made at', time.time_ns(), 'for 5')\nprint('total 5')\n")
        self.assertIn("gives two results for the same input", self.record()[0])
        self.assertNotIn("expect", self.cases[0])
        self.config["normalize"] = [{"pattern": r"\d{15,}", "replace": "<time>", "reason": "The time of the run"}]
        self.write_config()
        self.assertEqual(self.record(), [])
        recorded = self.cases[0]["expect"]["stdout"]
        self.assertEqual(self.record(), [])
        self.assertEqual(self.cases[0]["expect"]["stdout"], recorded, "the same result isn't written again")
        self.assertIn(r"Not compared: what matches `\d{15,}`, in 1 of 1 cases. The time of the run", self.check()[1])
        # Nothing is left to compare, in one piece, line by line, or with several rules together.
        for patterns in (["(?s).*"], [".+"], ["made.*", "total", r"\d"]):
            self.config["normalize"] = [{"pattern": pattern, "replace": "<x>", "reason": "x"} for pattern in patterns]
            self.assertIn("The [[normalize]] rules hide the whole stdout of `calc/small`", self.check()[1])

    def test_everything_that_a_program_leaves_behind_is_compared(self):
        self.use(dedent("""\
            import os, pathlib, sys
            text = sys.stdin.buffer.read()
            pathlib.Path("new").mkdir()
            pathlib.Path("new/raw.bin").write_bytes(b"\\xff" + text)
            pathlib.Path("changed.txt").write_text("b")
            pathlib.Path("log.txt").write_text("x")
            os.remove("old.txt")
            print(os.environ["RATE"], os.environ["TZ"], "ä")
            print("careful", file=sys.stderr)
            sys.exit(4)
            """))
        self.cases[0] |= {"stdin": "in", "env": {"RATE": "7", "PYTHONUTF8": "1"}, "ignore_files": ["*.log", "log.txt"],
                          "files": {"old.txt": "o", "changed.txt": "a", "same.txt": "s"}}
        self.assertEqual(self.record(), [])
        self.assertEqual(self.cases[0]["expect"], {"exit": 4, "stdout": f"7 UTC ä{os.linesep}",
                                                   "files": {"changed.txt": "b", "new/raw.bin": {"base64": "/2lu"},
                                                             "old.txt": None}})
        text = self.check()[1]
        self.assertIn("error output that isn't compared: 1, for example `calc/small`", text)
        self.assertIn("The error output of 1 of 1 cases isn't compared. 1 of them end with an error, and a crash could look the same.", text)
        self.assertIn("Not compared: the file `log.txt` in 1 case(s), for example `calc/small`.", text)
        for line in ("exit code 0 instead of 4", "file changed.txt is missing", "file old.txt is missing"):
            self.assertIn(line, text)
        self.cases[0]["stderr"] = True
        del self.cases[0]["expect"]
        self.assertEqual(self.record(), [])
        self.assertEqual(self.cases[0]["expect"]["stderr"], f"careful{os.linesep}")
        self.assertNotIn("error output that isn't compared", self.check()[1])

    def test_a_result_that_looks_like_a_crash_is_pointed_out(self):
        self.assertNotIn("ended with an error", self.said.getvalue())
        self.use("import sys\nprint('reading')\nopen('rates.txt')\n")
        self.assertEqual(self.record(), [])
        self.assertIn("1 of them ended with an error. Is that what the program does", self.said.getvalue())
        self.assertRegex(self.said.getvalue(), r"calc/small: exit code 1\. FileNotFoundError: .*rates\.txt")
        self.assertIn("confirm: 1 of 1. In 1 of them, it ends with an error.", self.check()[1])

    def test_line_endings_of_another_system_need_a_rule(self):
        ending = self.cases[0]["expect"]["stdout"][len("full 5"):]
        self.cases[0]["expect"]["stdout"] = "full 5" + {"\n": "\r\n", "\r\n": "\n"}[ending]
        text = self.check()[1]
        self.assertIn("Only the line endings differ. If the cases were recorded on another operating system", text)
        self.config["normalize"] = [{"pattern": r"\r\n", "replace": "\n", "reason": "Recorded on another system"}]
        passed, text = self.check()
        self.assertTrue(passed, text)

    def test_a_case_without_a_result_or_in_time_fails(self):
        del self.cases[0]["expect"]
        self.assertIn("calc/small: no expected result yet", self.check()[1])
        self.use("import time\ntime.sleep(30)\n")
        with patch.object(modernize, "DEFAULT_TIMEOUT", 1):
            self.assertEqual(self.record(), ["calc/small: the old code didn't finish in time"])

    def test_wrong_cases_are_named(self):
        for change, problem in (
                ({"name": "Not OK"}, "needs a `name`"), ({"argz": []}, "unknown key `argz`"), ({"args": [5]}, "`args` must be"),
                ({"files": {"../x": ""}}, "`../x` must be a relative path"), ({"stdin": 5}, "expected a text"),
                ({"expect": {"stdout": ""}}, "isn't a recorded result"), ({"stderr": True}, "isn't a recorded result"),
                ({"decision": {"reason": "x", "decision": "y"}}, "must link the comment"), ({"name": "large"}, "two cases")):
            with self.subTest(change=change):
                with patch.object(self, "cases", [self.cases[0] | change, self.cases[1]]):
                    self.assertIn(problem, self.check()[1])


class PlanTest(Repository):
    def module(self, name="tax", **more):
        return {"name": name, "source": ["legacy/calc.py"], "target": ["app/src/calc.py"], "status": "pending", **more}

    def test_every_old_file_is_in_the_plan(self):
        self.write("legacy/tax.py", "print(1)\n")
        self.write("legacy/docs/a.txt", "x")
        self.commit()
        text = self.check()[1]
        self.assertIn("`legacy/tax.py` is in no module", text)
        self.assertIn("`legacy/docs/a.txt` is in no module", text)
        self.plan["modules"].append(self.module(source=["legacy/tax.py"]))
        self.plan["not_ported"] = [{"path": "legacy/docs/**/*", "reason": "Documentation"}]
        passed, text = self.check()
        self.assertTrue(passed, text)
        self.assertIn("Not ported: `legacy/docs/**/*` (1 file). Documentation", text)
        self.assertIn("Modules ported: 1 of 2.", text)
        self.plan["modules"][1]["source"] = ["legacy/gone.py", "app/src/calc.py"]
        text = self.check()[1]
        for name in ("legacy/gone.py", "app/src/calc.py"):
            self.assertIn(f"modules.json names `{name}`, but the old code has no such file", text)

    def test_a_finished_module_has_code_and_cases(self):
        self.plan["modules"].append(self.module(status="done", target=["app/src/tax.py"]))
        text = self.check()[1]
        self.assertIn("module `tax` is done without a single case", text)
        self.assertIn("module `tax` is done, but `app/src/tax.py` doesn't exist", text)
        # Nobody measures a test or another kind of file, so they can't be all that a module has.
        self.plan["modules"][1]["target"] = ["app/test/test_calc.py"]
        self.assertIn("module `tax`: `app/test/test_calc.py` is a test", self.check()[1])
        self.write("app/tax.sql", "select 1;\n")
        self.plan["modules"][1]["target"] = ["app/tax.sql"]
        self.assertIn("module `tax` has no file that [target.coverage] measures", self.check()[1])
        self.write("modernization/cases/vat/rates.json", [])
        self.write("modernization/cases/vat.json", self.cases)
        self.assertIn("modernization/cases/vat: no module has this name", self.check()[1])

    def test_the_order_of_the_modules_is_the_order_of_work(self):
        def problems(*modules):
            self.write(f"{DIRECTORY}/modules.json", {"modules": list(modules)})
            try:
                return modernize.next_step(modernize.load_modules(self.root / DIRECTORY))
            except modernize.Invalid as error:
                return str(error)

        first, second = self.module("a"), self.module("b", depends_on=["a"])
        self.assertEqual(problems(first, second), ("port", "a"))
        self.assertEqual(problems(first | {"status": "done"}, second), ("port", "b"))
        blocked = first | {"status": "blocked", "question": "Which rate applies?"}
        # Work that doesn't depend on the answer goes on, and only then does somebody get asked.
        self.assertEqual(problems(blocked, second, self.module("c")), ("port", "c"))
        self.assertEqual(problems(blocked, second), ("ask", "a"))
        self.assertEqual(problems(first | {"status": "done"}), ("verify", ""))
        for modules, problem in (((second, first), "must come after the modules it depends on: a"),
                                 ((first, second | {"status": "done"}), "depends on unfinished modules: a"),
                                 ((first, first), "must be unique"), ((first | {"status": "ok"},), "`status` must be"),
                                 ((first | {"status": "blocked"},), "`question` must say"), ((), "expected `modules`"),
                                 ((first | {"source": ["../x"]},), "`source` must be a list of paths")):
            self.assertIn(problem, problems(*modules))

    def test_wrong_settings_are_named(self):
        for side, change, problem in (
                ("source", {"pth": "x"}, "[source]: unknown key `pth`"), ("source", {"path": "."}, "must be a folder inside"),
                ("source", {"path": "../old"}, "must be a folder inside"), ("source", {"path": "gone"}, "there's no folder `gone`"),
                ("source", {"path": "app"}, "must be two separate folders"), ("target", {"path": "legacy/new"}, "two separate"),
                ("target", {"test": "pytest"}, "`test` must be a list of commands"), ("target", {"language": ""}, "`language` is")):
            with self.subTest(change=change), patch.dict(self.config[side], change):
                self.assertIn(problem, self.check()[1])
        for change, problem in (({"format": "html"}, "`format` must be one of cobertura, jacoco, lcov"),
                                ({"report": "/tmp/x"}, "`report` must be a path"), ({"files": []}, "`files` must list")):
            with self.subTest(change=change), patch.dict(self.config["target"]["coverage"], change):
                self.assertIn(problem, self.check()[1])


class NewCoverageTest(Repository):
    """Reports as the tools write them, against the fixture's new code."""

    def result(self, text, **settings):
        self.config["target"]["coverage"] |= settings
        problems, notes = modernize.new_code_result(
            self.root, self.config, modernize.PARSERS[self.config["target"]["coverage"]["format"]](text),
            modernize.known_files(self.root))
        return "\n".join(problems), "\n".join(notes)

    LINES = "DA:1,1\nDA:4,1\nDA:5,2\nDA:6,1\nDA:7,1\nDA:10,1\nDA:11,1\n"
    BRANCHES = "BRDA:5,0,0,1\nBRDA:5,0,1,1\nBRDA:10,0,0,1\nBRDA:10,0,1,1\n"

    def test_every_line_and_branch_has_to_run(self):
        full = f"SF:app/src/calc.py\n{self.LINES}{self.BRANCHES}end_of_record\n"
        self.assertEqual(self.result(full)[0], "")
        self.assertIn("calc.py: no test runs line 6-7", self.result(full.replace("DA:6,1", "DA:6,0").replace("DA:7,1", "DA:7,0"))[0])
        for missed in ("BRDA:5,0,1,0", "BRDA:5,0,1,-"):
            self.assertIn("calc.py: no test runs every branch of line 5", self.result(full.replace("BRDA:5,0,1,1", missed))[0])

    def test_what_a_tool_did_not_measure_never_counts_as_covered(self):
        lines_only = f"SF:app/src/calc.py\n{self.LINES}BRF:0\nBRH:0\nend_of_record\n"
        problems, notes = self.result(lines_only)
        self.assertIn("has no branch data, so branch coverage wasn't measured", problems)
        self.assertIn("branches **not measured**", notes)
        self.config["exception"] = [{"rule": "branches-not-measured", "reason": "x", "decision": DECISION}]
        self.assertEqual(self.result(lines_only)[0], "")
        full = lines_only.replace("BRF:0\n", self.BRANCHES)
        self.assertIn("remove the exception `branches-not-measured`", self.result(full)[0])
        self.config["exception"] = []
        self.assertIn("app/src/calc.py isn't in the coverage report", self.result("SF:other.py\nDA:1,1\n")[0])
        self.assertIn("matches no file", self.result(full, files=["src/*.py"])[0])
        with self.assertRaisesRegex(ValueError, "has only totals"):
            self.result("SF:app/src/calc.py\nLF:9\nLH:9\n")

    def test_an_exception_names_one_line(self):
        twice = NEW.replace("if sys.argv", "def other(amount):\n    return f\"full {amount}\"\n\n\nif sys.argv")
        self.write("app/src/calc.py", twice)
        report = ("SF:app/src/calc.py\nDA:1,1\nDA:4,1\nDA:5,2\nDA:6,1\nDA:7,1\nDA:10,1\nDA:11,0\nDA:14,1\nDA:15,1\n"
                  f"{self.BRANCHES}end_of_record\n")
        rule = {"rule": "not-covered", "path": "app/src/calc.py", "code": 'return f"full {amount}"', "reason": "x", "decision": DECISION}
        self.config["exception"] = [rule]
        problems = self.result(report)[0]
        self.assertIn("2 places", problems)
        self.assertIn("no test runs line 11", problems)
        rule["code"] = 'def other(amount):\n    return f"full {amount}"'
        self.assertEqual(self.result(report)[0], "")
        self.assertIn("no test runs line 7", self.result(report.replace("DA:7,1", "DA:7,0"))[0])
        self.assertIn("isn't needed any more", self.result(report.replace("DA:11,0", "DA:11,1"))[0])

    def test_every_language_needs_its_branches(self):
        full = f"SF:app/src/calc.py\n{self.LINES}{self.BRANCHES}end_of_record\n"
        self.write("app/src/form.js", "const rate = 7;\n")
        files = ["app/src/*"]
        report = full + "SF:app/src/form.js\nDA:1,1\nend_of_record\n"
        self.assertEqual(self.result(report, files=files)[0], "", "there's no condition")
        self.write("app/src/form.js", "const rate = old ? 7 : 8;\n")
        self.assertIn("has no branch data for `.js` files", self.result(report, files=files)[0])
        self.config["exception"] = [{"rule": "branches-not-measured", "reason": "x", "decision": DECISION}]
        self.assertEqual(self.result(report, files=files)[0], "")
        self.assertIn("remove the exception", self.result(report + "SF:app/src/form.js\nBRDA:1,0,0,1\nend_of_record\n")[0])

    def test_only_a_condition_needs_branch_data(self):
        for name, text, lines, gap in (
                ("rates.py", "# used for the monthly report\nRATE = 7\n", [2], False),
                ("rates.py", "RATE = 7  # used for the monthly report, if any\n", [1], False),
                ("rates.h", "/* 7 in case of doubt, else 8 */\nint rate() { return 7; } // when?\n", [2], False),
                ("rates.cob", "000100* FOR THE MONTHLY REPORT\n000200     MOVE 7 TO RATE.\n", [2], False),
                ("rates.cob", "000100* RATES\n000200     IF OLD = 1 MOVE 7 TO RATE.\n", [2], True),
                ("rates.c", "int rate(int old) {\n  if (old) return 7;\n  return 8;\n}\n", [1, 2, 3], True),
                ("rates.js", "const rate = old ? 7 : 8;\n", [1], True), ("rates.rs", "let rate = if old { 7 } else { 8 };\n", [1], True),
                ("rates.go", "ok := old && valid\n", [1], True), ("rates.sh", "} else {\n", [1], True)):
            with self.subTest(name=name, text=text):
                self.write(f"legacy/{name}", text)
                file = f"legacy/{name}"
                data = {file: {"lines": dict.fromkeys(lines, 1), "branches": {}}}
                kind = Path(name).suffix
                self.assertEqual(modernize.kinds_without_branches(self.root, data, data), [kind] if gap else [])
                # If the same report has branches of another file of this kind, the tool can measure them.
                other = data | {f"legacy/other{kind}": {"lines": {1: 1}, "branches": {(1, "0"): 1}}}
                self.assertEqual(modernize.kinds_without_branches(self.root, data, other), [])

    def test_measured_code_that_is_not_in_the_repository_is_named(self):
        full = f"SF:app/src/calc.py\n{self.LINES}{self.BRANCHES}end_of_record\n"
        self.write("build/gen/form.py", "x = 1\n")
        notes = self.result(full + "SF:build/gen/form.py\nDA:1,0\nend_of_record\nSF:/usr/lib/x.py\nDA:1,0\nend_of_record\n")[1]
        self.assertIn("Measured code that isn't in the repository, for example because the build generates it. It doesn't count: "
                      "`build/gen/form.py`.", notes)
        self.assertNotIn("/usr/lib", notes)

    def test_new_code_cannot_hide_from_the_measurement(self):
        full = f"SF:app/src/calc.py\n{self.LINES}{self.BRANCHES}end_of_record\n"
        self.write("app/src/empty.py", "")
        self.write("app/tools/extra.py", "x = 1\n")
        self.write("app/schema.sql", "select 1")
        problems, _ = self.result(full)
        self.assertIn("app/src/empty.py isn't in the coverage report. If it has no code", problems)
        self.assertIn("app/tools/extra.py is in neither `files` nor `tests`", problems)
        (self.root / "app/tools/extra.py").unlink()
        self.assertEqual(self.result(full, without_code=["app/src/empty.py"])[0], "")
        self.assertIn("is listed in `without_code`, but it has code", self.result(full + "SF:app/src/empty.py\nDA:1,1\n")[0])
        self.assertIn("is in both", self.result(full, tests=["app/**/*.py"])[0])
        for marker in ("# pragma: no cover", "/* istanbul ignore next */", "#[coverage(off)]", "// LCOV_EXCL_LINE",
                       "[ExcludeFromCodeCoverage]"):
            self.write("app/src/calc.py", NEW + marker + "\n")
            self.assertIn("line 12 hides code from the coverage tool", self.result(full, tests=["app/test/*.py"])[0])

    def test_an_exception_for_a_line_follows_its_text(self):
        missed = f"SF:app/src/calc.py\n{self.LINES}{self.BRANCHES}end_of_record\n".replace("DA:7,1", "DA:7,0")
        self.config["exception"] = [{"rule": "not-covered", "path": "app/src/calc.py", "code": 'return f"full {amount}"',
                                     "reason": "x", "decision": DECISION}]
        self.assertEqual(self.result(missed)[0], "")
        # Another line has this number now, so the exception doesn't cover it.
        self.write("app/src/calc.py", NEW.replace('    return f"full {amount}"', '    amount += 1\n    return f"full {amount}"'))
        problems = self.result(missed)[0]
        self.assertIn("no test runs line 7", problems)
        self.assertIn("isn't needed any more: remove it", problems)


if __name__ == "__main__":
    unittest.main()
