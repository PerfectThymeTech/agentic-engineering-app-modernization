---
step: billing
commit: e0a1162e552206856fd8c63cfa80511e5ef93dc1
reviewer: spec-reviewer (gpt-6.2-sol)
verdict: pass
---

## Modernization review: Move the water billing app (#11) — `billing`

**Verdict:** ✅ Conforms

Reviewed PR #15 at `e0a1162e552206856fd8c63cfa80511e5ef93dc1` against `fdbebdb77c094f17cd732e6ecbf0841e78bac576`, including the fixes since `9ff778b`. Both prior blockers are resolved. I found no new merge-blocking difference.

In the table, Rust paths are relative to `water-billing/src/`, COBOL paths to `samples/cobol-water-billing/src/`, and `rules.json` to `modernization/cases/billing/`.

| Old behavior | New code | Case |
| --- | --- | --- |
| Read parameters and tariffs first; open files in order and report file errors (`LWBILL.cob:112–163,391–412`, FR-001–009, FR-040, FR-048–049, FR-075) | `billing.rs:81–95,145–159,320–325`, `files.rs:326–342`, `billing/tariff.rs:45–59` | Missing, inaccessible, locked, and invalid paths matched; short-write and diagnostic-order replays passed. |
| Merge by raw account bytes, validate records in order, book payments, and keep the last valid reading (`LWBILL.cob:165–252,326–370`, FR-041–047, FR-050–059) | `billing.rs:173–269`, `billing/customer.rs:30–78`, `billing/transaction.rs:67–106` | `rules.json:525–1039,2759–3118`; split, truncated, and all-`FF` master records behaved as authorized. |
| Check periods, choose the tariff, and calculate actual, wrapped, or estimated use (`LWCALC.cob:57–103`, `LWTARF.cob:85–106`, FR-013–019, FR-060–062) | `billing/charges.rs:42–58,91–127`, `billing/tariff.rs:62–79` | `rules.json:409–505,1041–1183`; the prior exhaustive first-byte meter probes matched, and the fresh run included damaged meter fields. |
| Keep the original rounding and truncation points, support rebate and late charge, VAT, and signed bill limits (`LWCALC.cob:105–173`, FR-010–013, FR-063–067) | `billing/charges.rs:54–86,129–173`, `fields.rs:36–46` | Half-cent cases at `rules.json:1207,1347,1441`; the new negative-limit cases at `:1587,1611` matched both binaries byte for byte. |
| Write bills, update the customer master, and wrap bill numbers and totals (`LWBILL.cob:275–324,372–389`, FR-070–074) | `billing.rs:273–311,326–350`, `billing/customer.rs:91–104` | `rules.json:1655–1775,2660`; `water-billing/tests/billing.rs:1034`; an independent 100,002-bill run matched every output byte. |

### Findings

No open findings. I independently replayed both prior blockers against the rebuilt release binary:

- **Short `CUSTOUT` write (FR-007, FR-075):** With two closed accounts and a 100-byte file-size limit, both programs now leave exactly the same 100-byte prefix, print `LWBILL  FILE CUSTOUT  STATUS 30`, and exit 16. Limits of 79 and 159 bytes also matched. At exactly 80 bytes, both still receive `SIGXFSZ` on the next write; at 160 bytes, both complete normally. The regression test at `water-billing/tests/billing.rs:390` asserts both the diagnostic and the partial file length.
- **Diagnostic order (FR-008–009):** With `BILLS=/dev/full` and `EXCEPT=/dev/stdout`, Rust now prints `LWBILL  FILE BILLS    STATUS 34` before the buffered W43 line, exits 16, and preserves the same `CUSTOUT` bytes as COBOL. The new fixture at `rules.json:2895` asserts that order. With `EXCEPT` mapped to a directory, `strace` confirmed that both binaries print status 37 before closing the four previously opened files. Rust closes those empty files in reverse order, but I found no change in output or status. The legacy pre-open `access` check likewise produced no status difference in the tested path matrix. Neither syscall difference needs the standing decision.

### Notes

- **Amounts and accepted gaps.** A fresh seeded comparison on this head matched exit status, stdout, stderr, and all three output files across 10,000 accounts. The preceding review's 20,000-record damaged-balance probe found no difference outside the two Q6 conditions; the packed arithmetic is unchanged. The new limit fixtures verify that `−99,999.99` is written and `−100,000.00` gives E31 without changing the customer. The rollover replay verified `99999 → 00000 → 00001` and the wrapped billed total.
- **Intended differences.** The 12 marked billing fixtures link to [Q2/Q3](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289168642) or [Q5](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289396988). Support late charges and field truncation still follow Q1/Q4. GnuCOBOL warnings, late output errors, lock retention, split records, and closed standard streams remain within Q7 and [Q8/Q9](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/13#issuecomment-8289986421). I found no new exception to record.
- **Inventory and checks.** `modules.json:2–100` accounts for all seven COBOL programs and subprograms and all nine copybooks. The omissions are build support, manuals still referenced, and the legacy suite represented by fixtures. The `not_reached` reasons hold: all 19 emitted codes are in `LWMSGS.cpy:5–23`, and the generated tariff comparisons cannot receive negative limits or counts. The Rust structure follows `plan.md`, and I found no driver, normalization, or Rust source coverage exclusion. All 93 Rust tests and all eight original tests passed; formatting and Clippy passed. I did not rerun the coverage workflow.

### Next step

The `billing` step is ready to merge into the modernization branch. No source files or GitHub state were changed by this review.

verdict: pass
