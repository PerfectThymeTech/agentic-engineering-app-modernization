#!/usr/bin/env python3
"""Report the COBOL lines and branches that the cases reach, as LCOV (Python 3 standard library and gcov).

Usage: cobol_coverage.py FOLDER REPORT

FOLDER holds one copy of the old code per program, which cobc built with `--coverage` and `-save-temps=build/c`. cobc
translates COBOL to C and writes the COBOL line above each translated statement. gcov counts the lines and branches of
that C code, and this script assigns them to the COBOL lines.

It leaves out only the branches that no COBOL statement asks for, because cobc adds them for its own runtime (RUNTIME).
"""

import json
import re
import subprocess
import sys
from pathlib import Path

STATEMENT = re.compile(r"\s*/\* Line: (\d+) +: (\w+)")
LABELS = ("Entry", "Paragraph")  # names of places, which don't run themselves
# Conditions in the generated C code that aren't in the COBOL source.
RUNTIME = (
    "cob_glob_ptr->cob_physical_cancel",                     # CALL: is this the first call of that program?
    "(cob_glob_ptr->cob_exception_code & 0x0b00) == 0x0b00",  # CALL: clear an exception that an earlier one left
    "unlikely(cob_glob_ptr->cob_exception_code != 0)",       # OPEN, READ, WRITE, CLOSE: the default error handler, which
                                                             # does nothing here, because every file has a FILE STATUS
)
NO_STATEMENT = ("/* Implicit PERFORM return */", "/* Program exit */")


def statements(code: str) -> dict[int, int]:
    """The line of the COBOL statement for each line of the generated C code that belongs to one."""
    found, current = {}, 0
    for number, line in enumerate(code.splitlines(), 1):
        if comment := STATEMENT.match(line):
            current = 0 if comment[2] in LABELS else int(comment[1])
        elif any(comment in line for comment in NO_STATEMENT):
            current = 0
        elif current:
            found[number] = current
    return found


def measured(folder: Path, name: str) -> list[dict]:
    """What gcov says about the C code of one program."""
    output = subprocess.run(["gcov", "--branch-probabilities", "--json-format", "--stdout", f"{name}.gcno"], cwd=folder,
                            check=True, capture_output=True, text=True).stdout
    return [line for text in output.splitlines() if text for file in json.loads(text)["files"]
            if Path(file["file"]).name == f"{name}.c" for line in file["lines"]]


def record(folder: Path, name: str) -> list[str]:
    code = (folder / f"build/c/{name}.c").read_text(encoding="latin-1")
    cobol, text = statements(code), code.splitlines()
    hits: dict[int, int] = {}
    branches = []
    for line in sorted(measured(folder, name), key=lambda line: line["line_number"]):
        number = line["line_number"]
        if number not in cobol or any(condition in text[number - 1] for condition in RUNTIME):
            continue
        hits.setdefault(cobol[number], line["count"])
        branches += [f"BRDA:{cobol[number]},{number},{index},{branch['count']}"
                     for index, branch in enumerate(line["branches"])]
    return [f"SF:{(folder / 'src' / name).as_posix()}.cob", *(f"DA:{line},{count}" for line, count in sorted(hits.items())),
            *branches, "end_of_record"]


def main(folder: Path, report: Path) -> None:
    programs = sorted(folder.glob("*/*.gcno"))
    if not programs:
        sys.exit(f"{folder}: nothing was built here to measure it")
    report.write_text("\n".join(line for file in programs for line in record(file.parent, file.stem)) + "\n",
                      encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
