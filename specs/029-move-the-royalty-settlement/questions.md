---
feature: 029-move-the-royalty-settlement
gate: modernize
round: 1
status: open
---

# Open questions: modernization, round 1

The module `royalties` waits for this answer. The module `quote` goes on meanwhile. Answer with one
comment on the pull request, for example `@copilot Q1: A`.

## Q1: E-books and the steps of the printed book

**Question:** Should the sales of e-books move the printed book of the same title up its steps, as the
old program does? (FR-028)

Why it matters: it decides how much money an author gets for printed copies.

- **The program** counts both editions. A comment in `bin/royalties` (line 87) says so, too: "Copies of
  both editions move a title up its steps."
- **The written rules** say the opposite: "E-books don't count toward the steps of the printed book"
  (`docs/royalty-rules.md`, rule 4.2, version 5 from June 2017, approved by the management).
- **The old tests** don't show the difference: they pass either way.

**Example:** the rate is 7.5 % for the first 100 copies and 10 % for all others, and the net price is
10.00. 100 e-books are sold, and then 100 printed copies. For the printed copies, the program gives the
author 100.00. By the written rule, it would be 75.00. The case `royalties/old-tests/e-books-and-steps`
runs this example.

**Recommended:** Option A. It's what authors have been paid until now, and a port shouldn't change payments on the
side. If the written rule is right, you can change it afterwards in its own issue.

| Option | Description |
| --- | --- |
| A | Keep what the program does: both editions count. All payments stay the same. Rule 4.2 is then wrong and should be corrected separately |
| B | Follow rule 4.2: only printed copies count. Authors whose titles have steps and e-books can get less for printed copies than today, or lose less for returned ones. The new code then differs from the old on purpose |
