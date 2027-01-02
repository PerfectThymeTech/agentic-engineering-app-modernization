---
kind: modernize
modernization: 029-move-the-royalty-settlement
issue: 29
awaiting: agent
understand: pending
step: understand
step_state: in-progress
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

