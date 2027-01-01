---
step: summary
commit: 6acf130637ccc8209017c76691e5b68e335d6f21
reviewer: spec-reviewer (gpt-6.2-sol)
verdict: pass
---

## Modernization review: Move the water billing app (#11) — `summary`

**Verdict:** ⚠️ Conforms with notes

Reviewed PR #14 at `6acf130637ccc8209017c76691e5b68e335d6f21` against `03a1029ffd0bea8ae89e95336459969c06e89154`. The input-locking blocker and the rollover test gaps are resolved. I found no new unapproved behavior difference.

| Old behavior | New code | Case |
| --- | --- | --- |
| FR-001–003, FR-006: filename selection, padding, record limits, and file versus pipe handling | `src/files.rs:94–197`, `src/summary.rs:186–192` | `rules.json:479–615,648,755`; independent malformed-input comparisons |
| FR-005: release the input before the final output flush | `src/summary.rs:192–194`, `src/date_utility.rs:81–83` | `tests/summary.rs:115–122`, `tests/files.rs:402–414`; independent full-FIFO and alias probes |
| FR-004, FR-007–009, FR-038: output bytes, diagnostic order, and file errors | `src/files.rs:223–298`, `src/summary.rs:182–201` | `rules.json:581,701–753,777–798`; `tests/summary.rs:182–220`; `/dev/full` and shared-stdout replays |
| FR-010–013, FR-032, FR-036: signed and damaged digits, edited fields, and independent class and grand amount limits | `src/summary.rs:49–79,100–124,206–219`, `src/fields.rs:87–163`, `src/picture.rs:16–42` | `rules.json:190–375,411–477`; `tests/fields.rs:81–123`; seeded damaged-amount comparisons. No rounding operation runs in this step. |
| FR-030–031, FR-037: detail order, headers from the first bill on each page, and page rollover | `src/summary.rs:33–46,139–165,209–211` | `rules.json:20–103`; `tests/summary.rs:53–93`; byte-for-byte rollover replay |
| FR-033–035: class order, unknown-class exclusion, and count and consumption wrap | `src/summary.rs:100–103,167–178,212–218` | `rules.json:105–171,377–409`; `tests/summary.rs:97–111,125–130,172–178`; exact 100,000-bill replays |

Rust paths are relative to `water-billing/`; `rules.json` is under `modernization/cases/summary/`.

### Findings

No blocking or major findings.

- **The input-lock regression is fixed (FR-005).** I replayed the original failure with a full `REPORT` FIFO and waited for each summary to block in its final write. The next legacy `lwbill` now exits **0** and writes **1,188 bytes** to `BILLS` with either summary. On normal completion, both `lwsumm` and `lwdatx` release the input lock before the final write, matching `LWSUMM.cob:107` and `LWDATX.cob:65`. On an early status 09 error, both retain the input lock during the implicit flush. For distinct files, only Rust retains the **output** lock through the flush, as approved by [Q9](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/13#issuecomment-8289986421). Same-name, hard-link and symlink aliases matched on both programs; closing one descriptor releases the process’s POSIX locks on that inode, as documented in `spec.md:66–70`.
- **The rollover tests now assert the missing boundaries (FR-035, FR-037).** The tests require pages 998, 999, 0, 1 and 2 in order, with no preceding blank before 0 or 1. They also require `NO BILLS` at exactly 100,000 recognized bills and omit the wrapped class when a different class still counts. Independent runs matched the full COBOL report bytes in each case.

### Notes

- **MINOR — the FIFO helper still relies on timing** (`water-billing/tests/common/mod.rs:133–135`). Both tests passed all 120 repetitions with 12 concurrent runners, but delaying the first input read by 500 ms made both fail before the child had legitimately released its input lock. A bounded wait for the blocked output write would avoid that false failure.
- **Arithmetic and file-error parity held on the rebuilt head.** All 1,400 seeded mixed-input runs matched. Of another 3,000 targeted damaged-amount runs, all **2,861** defined legacy results matched; all **91** differences followed an out-of-bounds legacy lookup covered by [Q6](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289396988) (`spec.md:367–389`). Early `/dev/full` failures still match; late failures correctly return 34/16 even when there was also an amount overflow ([Q3](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289168642), [Q8](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/13#issuecomment-8289986421)). The absent legacy runtime warnings are covered by [Q7](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289396988).
- The Rust implementation follows the plan and keeps record parsing, pictures, totals and output separate. All **57 Rust tests**, formatting and Clippy passed on x86-64 Linux. The 349 summary fixtures have no normalizers or ignored files. The harness builds unmodified COBOL, measures fresh coverage, and adds no driver logic or coverage exclusions (`modernization.toml:5–54`, `src/bin/lwsumm.rs:5–7`). The `not_ported` entries are accounted for, and no summary code is listed as `not_reached` (`modules.json:64–91`). Billing remains the next step.

### Next step

`summary` is ready to merge from this review’s perspective. Neither checkout nor GitHub state was changed.

verdict: pass
