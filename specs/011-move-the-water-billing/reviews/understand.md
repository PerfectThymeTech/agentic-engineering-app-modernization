---
step: understand
commit: 5df3aff149d825d81676455fb54f61024db8805a
reviewer: spec-reviewer (gpt-6.2-sol)
verdict: pass
---

## Modernization review

**PR #12 · Water billing (#11) · `understand` · `5df3aff149d825d81676455fb54f61024db8805a`**

**Verdict:** ⚠️ Conforms with notes

Spec references are relative to `specs/011-move-the-water-billing/`. COBOL sources are under `samples/cobol-water-billing/src/`.

| Old behavior | Spec | Evidence |
| --- | --- | --- |
| File routing, line I/O, locking, and diagnostics | FR-001–009, `spec.md:33–74`; `plan.md:68–78` | Legacy probes confirmed shared input locks, exclusive output locks, truncation before status 61, alternate filename lookup, and implicit-close warnings. The plan preserves POSIX locking. Q3 and Q7 cover the intended differences. |
| Fixed-width decimals, rounding, and damaged amounts | FR-010–013, `spec.md:80–109,339–360` | Independently checked all 65,536 byte pairs across both arithmetic paths and their possible carries or borrows: 393,216 checks matched the revised out-of-bounds conditions in GnuCOBOL 3.2 `libcob/numeric.c:2764–2776,3218–3357`. The three-bill counterexample still returns 0 and prints **45.50** for both totals. Q6 now excludes only undefined results. |
| Date validation, arithmetic, and output | FR-014–025, `spec.md:113–145` | `LWDATE.cob:49–203`, `LWDATX.cob:69–101`. Legacy probes confirmed that same-day `DIFF` returns `+00000`, `VALD` preserves `-00000`, and `DUED` leaves a working day unchanged. |
| Summary layout, pagination, and totals | FR-030–038, `spec.md:149–178` | `LWSUMM.cob:128–211`. Legacy probes confirmed negative overflow, no separator before wrapped pages 0 and 1, and `NO BILLS` when the recognized count wraps to zero. |
| Billing startup, merge, validation, and exceptions | FR-040–059, `spec.md:184–254` | `LWBILL.cob:105–252,326–370`, `LWEDIT.cob:42–130`, `LWTARF.cob:52–84`. Confirmed the silent `FF` cutoff and that a malformed line after tariff 21 takes precedence over `TOO MANY TARIFFS`. FR-059 now specifies E41 for an unmatched transaction and E42 for one matching a rejected customer, consistent with the ordinary damaged-key behavior I verified using `FE`. |
| Bill calculation and account updates | FR-060–075, `spec.md:258–307` | `LWCALC.cob:39–173`, `LWTARF.cob:86–106`, `LWBILL.cob:255–324,372–389`. Legacy probes confirmed bytewise tariff selection, the late-charge threshold, unsigned estimate output, and return code 0 when exactly 100,000 exceptions wrap the count. |

### Findings

No BLOCKING or MAJOR findings remain. FR-013 now gives the invalid high nibble precedence, the Q6 exception no longer includes the deterministic three-bill case, and `questions.md:43–45` correctly distinguishes packed CUSTIN amounts from BILLS display digits.

### Notes

- **MINOR:** In `spec.md:350–351`, clarify that the subtraction path orders the aligned **raw magnitudes** with `memcmp`, not the signed or decoded numeric values (`libcob/numeric.c:3274–3304`). This matters when implementing the rule for malformed digits.
- The [Q1–Q4](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289168642) and [Q5–Q7](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289396988) decisions count under `REVIEW.md:82–99`. The revised specification stays within those decisions.
- All 11 imported cases replayed with the recorded exit codes, stdout, and files. The source commands build and run unmodified COBOL in copies (`modernization.toml:5–27`). The unchanged coverage mapper excludes generated scaffolding, not application branches (`modernization/cobol_coverage.py:19–65`). The module inventory accounts for the legacy files and gives valid reasons for the exclusions (`modules.json:4–83`).

### Next step

Merge `understand` and proceed in module order. Carry the **45.50** case into `summary` and the matched and unmatched `FF` cases into `billing`; neither the new cases nor the Rust implementation is due in this step.

verdict: pass
