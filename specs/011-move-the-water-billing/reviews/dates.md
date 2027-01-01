---
step: dates
commit: 80fb87385ca3dec9d119eaf31dfc04a2463159ee
reviewer: spec-reviewer (gpt-6.2-sol)
verdict: pass
---

## Modernization review: Move the water billing app (#11) — `dates`

**Verdict:** ⚠️ Conforms with notes

Reviewed PR #13 at `80fb87385ca3dec9d119eaf31dfc04a2463159ee` against base `0ecbba40edc63de3778c12d985bfe68b65555b73`. The previous blockers are resolved. I found no new unapproved behavior difference or merge blocker.

| Old behavior | New code | Case |
| --- | --- | --- |
| FR-001–003, FR-006: filename selection, bounded records, and CR/LF handling on files and pipes | `water-billing/src/files.rs:94–197` | `rules.json:326–580,968–1038`; independent malformed-input comparisons |
| FR-005: POSIX locking, literal `/dev/` exception, and truncation before locking | `water-billing/src/files.rs:75–90`, `system.rs:42–64` | `water-billing/tests/files.rs:222–278,414–445`; independent blocked-FIFO probe verified the approved longer lock lifetime |
| FR-004, FR-007–009, FR-025: output bytes, terminal timing, broken pipes, shutdown diagnostics, and file status | `water-billing/src/files.rs:199–298`, `date_utility.rs:74–98`, `system.rs:57–90` | Block-boundary, deferred-close, shared-stdout, and closed-stream tests |
| FR-011, FR-013–024: packed digits, calendar operations, copied columns, and exit codes | `water-billing/src/fields.rs:16–61`, `dates.rs:14–107`, `date_utility.rs:20–98` | Inherited `08-date-utility`, named cases, and seeded comparisons |

`rules.json` is under `modernization/cases/dates/`. The amount-rounding and trailing-sign rules in FR-010 and FR-012 do not execute in this step.

### Findings

No blocking or major findings.

- **Deferred close errors are reported.** `TextWriter::close` drains the buffer, takes ownership of the file, and checks a single descriptor close. Independent fault injection on the release binary produced **30 / 16** for `EIO` and `EINTR`, and **34 / 16** for `ENOSPC` and `EDQUOT`. When an input error had already occurred, status 09 remained the diagnostic. This matches the [Q8 decision](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/13#issuecomment-8289986421).
- **The lock-test race is resolved.** The test observes the first writer’s lock without competing for it, bounds its polling, checks that the writer is alive, and asserts **61 / 16** exactly. All **120** independent repetitions passed with eight concurrent runners. In a separate full-FIFO probe, COBOL allowed the second invocation while Rust rejected it, and the first Rust invocation completed once the FIFO drained. That is the approved Q9 difference.
- **All four closed-stream combinations are covered.** I replayed each against both binaries. COBOL put a diagnostic or warning into `DATERES`; Rust retained exit 16 and kept the data file clean. The specification and test now cover the whole case under Q9 and its standing decision.

### Notes

- **MINOR:** The summary row in `spec.md:408` says “Lose the messages.” If only stdin and stderr are closed, stdout is still open and Rust prints status 09 there. “Discard diagnostics on closed streams; never put them in a data file” would match the verified behavior.
- Rebuilt the exact revision on x86-64 Linux. All **36 Rust tests**, formatting, and Clippy passed. Independent comparisons matched **24,000** mixed date requests and **1,604** byte mutations each through a regular file and a pipe. Also verified terminal delivery before EOF, the 124/125-answer boundary, diagnostic order on shared stdout, and both inherited `SIGPIPE` dispositions. ARM64 was not runtime-tested.
- The 362 checked-in cases have no normalization or ignored files. The legacy build compiles unmodified COBOL, and coverage uses fresh reports. The `not_reached` entries (`modules.json:86–91`) still describe impossible negative remainders in generated C, not omitted COBOL behavior. The `not_ported` entries are accounted for, and `summary` and `billing` remain deferred.

### Next step

`dates` is ready to merge from this review’s perspective. Neither checkout nor GitHub state was changed.

verdict: pass
