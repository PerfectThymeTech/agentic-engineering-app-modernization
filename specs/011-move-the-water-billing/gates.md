---
kind: modernize
modernization: 011-move-the-water-billing
issue: 11
awaiting: agent
understand: done
step: billing
step_state: done
updated: 2027-01-02
---

# Modernization ledger: 011-move-the-water-billing

This file records the modernization for one issue. `/speckit-agentic-modernize`
updates the front matter with
`.specify/extensions/agentic/scripts/python/gates.py`. The modules and their
state are in `modules.json`.

A modernization has no approval before the implementation. That holds only on
its branch `modernization/<NNN>-<slug>`: `SDD gates` rejects this kind of ledger
anywhere else.

| Key | Meaning |
| --- | --- |
| `understand` | The old code is inventoried: `spec.md`, `modules.json` and `modernization.toml` are complete |
| `step` | What the current pull request delivers: `understand`, or the name of one module |
| `step_state` | `in-progress`, or `done` when the pull request can be reviewed and merged into the modernization branch |
| `awaiting` | Who must act next: `human` (open questions), `agent`, or `none` |

## History

- 2027-01-01 — the old programs build and pass their 8 tests with GnuCOBOL 3.2 on Ubuntu 26.04
- 2027-01-01 — agent decision: GnuCOBOL 3.2 is the reference, not 3.1 — the README installs Ubuntu's package, which is 3.2 on the current LTS and in CI; the versions differ only for damaged files
- 2027-01-01 — agent decision: three modules, one for each program — a case is then a run of a real program, without a driver
- 2027-01-01 — agent decision: gcov measures the C code that cobc generates, and modernization/cobol_coverage.py assigns it to the COBOL lines — so lines and branches of the old code are measured
- 2027-01-01 — agent decision: only Rust's standard library — everything that the app uses from GnuCOBOL's runtime has an equivalent there or is small
- 2027-01-01 — agent decision: File::try_lock instead of fcntl locks — a second run is still kept away, but old and new programs don't see each other's locks
- 2027-01-01 — agent decision: GnuCOBOL's own settings (COB_*) and special file names aren't part of the app — its documentation mentions none of them
- 2027-01-01 — described the old code (spec.md), planned the new one (plan.md, modules.json), and recorded 11 cases from the old tests
- 2027-01-01 — asked 4 questions in one round: late charge on the support scheme, cut-off customer file, full disk at the end, numbers that are too large
- 2027-01-01 — applied the answers Q1: A, Q2: B, Q3: B, Q4: A — https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289168642
- 2027-01-01 — agent decision: sums of damaged packed numbers give the old results except where GnuCOBOL reads memory outside of its table — there, the old result is undefined (spec.md, Where the old result is undefined)
- 2027-01-01 — the independent review of e3a32fd asks for changes: 4 gaps in the description, file locks that differ, and 3 points that only a person can settle
- 2027-01-01 — asked 3 questions in round 2: account numbers of FF, undefined sums of damaged amounts, features of GnuCOBOL itself
- 2027-01-01 — applied the answers Q5: B, Q6: A, Q7: A — https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289396988
- 2027-01-01 — agent decision: fcntl locks, declared in locks.rs, instead of File::try_lock — old programs and scripts see them, so nothing differs (replaces the earlier decision)
- 2027-01-01 — corrected the description after the review: locks, limits of counters, days of DIFF and DUED, tariff dates, and six references to lines
- 2027-01-01 — narrowed the undefined sums to the exact condition after the second review (spec.md, Where the old result is undefined)
- 2027-01-01 — finished understand: the old code is described, 7 questions are answered, 11 cases from the old tests are recorded, and the review passed
- 2027-01-01 — ported the date utility: 353 cases give the same results as the old program, and 1 differs on purpose (question 3)
- 2027-01-01 — fixed after the review of fcf38ed: lines are read with a limit, pipes and terminals behave as before, and the exact rule for which files are locked
- 2027-01-01 — agent decision: a lock lasts until the last block is written, not until just before — another process can only get status 61 an instant longer, and never a mixed file
- 2027-01-01 — asked 2 questions in round 3, from the review of 530f2da: other errors at the end of a file, and situations in which the old programs mix up data
- 2027-01-01 — applied the answers Q8: A, Q9: A and the standing decision — https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/13#issuecomment-8289986421
- 2027-01-01 — fixed after the review of 530f2da: a message comes before the rest of the files, and a program keeps the caller's reaction to a closed pipe
- 2027-01-01 — fixed after the review of 89cb1b3: errors that only closing a file reports, the test of the lock, and more combinations of closed streams
- 2027-01-01 — finished dates: the date utility gives the same results as the old program in 361 cases and differs on purpose in 1, all new code is tested, and the review passed
- 2027-01-01 — ported the billing summary: 348 cases give the same results as the old program, and 1 differs on purpose (question 3)
- 2027-01-01 — fixed after the review of 10c8311: input files are closed before the last block of the output is written, in lwsumm and lwdatx
- 2027-01-01 — finished summary: the billing summary gives the same results as the old program in 348 cases and differs on purpose in 1, all new code is tested, and the review passed
- 2027-01-01 — ported the billing run: 527 cases give the same results as the old program, and 11 differ on purpose (questions 2, 3 and 5)
- 2027-01-01 — fixed after the review of 9ff778b: a customer record of which only a part fits, and messages that come before other files are closed
- 2027-01-01 — finished billing: the billing run gives the same results as the old program in 529 cases and differs on purpose in 12, all new code is tested, and the review passed
- 2027-01-01 — fixed after the Copilot review of the last pull request: a locked output file stays as it is, and a file that can't be read is an error (both by the standing decision), plus the tests' environment and the coverage tool for ARM64
- 2027-01-01 — fixed after the review of 32c7928: a read error is reported only where the old programs said nothing, a closed terminal ends the file, and every status that they had stays
- 2027-01-01 — fixed after the review of bee2256: a terminal that can't be read is an error unless it was closed, and too many tariffs stay too many
- 2027-01-02 — cases for values that are cut or rounded before a later rounding, for a century in lwdatx and for the limit of the support scheme. They came from changing every operator and number of the new code, one at a time. Old and new agree on all of them
- 2027-01-02 — files that GnuCOBOL 3.1 accepts and 3.2 refuses are in spec.md and the README, with a command that repairs them. They were compared with version 3.1.2. The setup now checks the version of GnuCOBOL
- 2027-01-02 — agent decision (rule Beyond a field): a comment in TARIFF with more than 34 characters stays a file error, status 06 — the manual names no limit for comments, GnuCOBOL 3.2 stops there, and no result depends on the text. GnuCOBOL 3.1 ignores it
- 2027-01-02 — fixed after the review of e3ccbeb: the command that repairs files from GnuCOBOL 3.1 counts bytes and removes each CR, the table names a CR in a line, and a case covers a negative use of a period
