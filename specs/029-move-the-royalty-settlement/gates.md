---
kind: modernize
modernization: 029-move-the-royalty-settlement
issue: 29
awaiting: agent
understand: done
step: understand
step_state: done
updated: 2027-01-02
---

# Modernization ledger: 029-move-the-royalty-settlement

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

- 2027-01-02 — agent decision: two modules, quote with lib/Contracts.pm first and royalties last — only a program can reach the library, and only royalties waits for Q1
- 2027-01-02 — agent decision: Devel::Cover with an own LCOV report (modernization/perl) — it has no report in a format that the check reads
- 2027-01-02 — agent decision: kept-data for failed reads and writes, undefined-result for the order of titles without a contract, unused-feature for special file names and Perl settings — see [[settled]] and spec.md
- 2027-01-02 — asked Q1: e-books count toward the steps in the code, but not in rule 4.2. Only the module royalties waits
- 2027-01-02 — finished understand: 37 requirements, 2 modules, 10 cases recorded with Perl 5.40.1, all 36 old checks pass. modernize.py check passes. Old code that the cases reach so far: 99.4% of the lines, 75.4% of the branches
