# Plan: the water billing app in Rust

Issue: #11. What the app does is in [spec.md](spec.md). The modules and their progress are in
[modules.json](modules.json).

## Result

One Cargo package, `water-billing/`, with a library and three programs that have the same
names, files, messages and return codes as before: `lwbill`, `lwsumm`, `lwdatx`. An operator
can replace the old programs without changing a script.

| | Choice | Why |
| --- | --- | --- |
| Language | Rust 1.101.0, edition 2024, pinned in `water-billing/rust-toolchain.toml` | The issue names Rust. This is the current stable release |
| Libraries | Only the standard library | See *Dependencies* |
| Platform | Linux on x86-64 or ARM64 | The old programs run on Ubuntu. The numbers for `fcntl` differ on other processors, so the build refuses those |
| Storage, hosting | The same files, the same batch runs | Nothing changes for operation |
| Tests | `cargo test`, in `water-billing/tests/` | The test framework that comes with Rust |
| Linter, formatter | `cargo clippy` with warnings as errors, `cargo fmt` | The standard tools |
| Coverage | `cargo-llvm-cov` 0.9.4 with the toolchain `nightly-2027-01-01`, only for this measurement | Stable Rust doesn't measure branches |
| CI | `modernize.py check` in `Project checks` runs build, linter, tests, cases and coverage | It comes with this repository |

## Folders

```text
water-billing/
  Cargo.toml, Cargo.lock, rust-toolchain.toml, README.md
  src/lib.rs             what the three programs share at start and end
  src/files.rs           opens, reads and writes files, and knows the file statuses
  src/system.rs          locks, closed pipes and errors at the end, as the old programs and operators need them
  src/fields.rs          numbers as they are stored in the files
  src/dates.rs           LWDATE
  src/date_utility.rs    LWDATX
  src/picture.rs         numbers as they are printed
  src/summary.rs         LWSUMM
  src/billing.rs         LWBILL
  src/billing/           LWEDIT, LWTARF, LWCALC, and the records of the billing run
  src/bin/               one small `main` for each program
  tests/                 tests of the library and of the programs
```

## How things map

| COBOL | Rust | Why |
| --- | --- | --- |
| A record (`FD`, copybook) | A struct that is read from the bytes of a line or a record and written back | Names and types instead of positions. The layout is in one place |
| `PIC 9`, `PIC S9` in a text file | The characters, until the program calculates with them. Then `fields::number` or `fields::signed` | Several fields are copied without a check, so their characters must survive (FR-013, FR-021) |
| `COMP-3` | `fields::Packed<N>`, which holds the N bytes and gives an `i64` | CUSTOUT has to keep each byte of a field that doesn't change (FR-051), and a zero can be negative (FR-012) |
| Amounts with two decimal places | `i64` in cents. Products have more places, for example 1/10,000 cents for a rate | Exact. All limits fit with room to spare |
| `COMPUTE`, `COMPUTE ROUNDED` | Integer division: cut off, or rounded half away from zero | FR-010 |
| A result that is too large | `Packed::store` keeps the last digits. `Packed::checked` is for `ON SIZE ERROR` | FR-011 |
| Edited pictures (`PIC ZZ,ZZ9.99-`) | `picture::edit` with the same picture | The pictures are the clearest description of the columns |
| `88` levels, codes | `enum` and `match`, or constants | |
| `PERFORM`, working storage | Functions with parameters and results | No global state |
| `CALL` | A function call | |
| `FILE STATUS` and `STOP RUN` in the middle of a run | `Result<_, Stop>` and `?`. `Stop` has the return code | One place ends the program |
| Return code | `ExitCode` from `main` | |

**Errors.** A function that can end the run returns `Result`. A rejected record or a bill
that can't be calculated is an ordinary value, an exception code, because the run goes on.
There is no `panic!`, `unwrap` or `expect` on data from a file.

**Damaged input.** GnuCOBOL's rules for it are part of today's behavior (FR-003, FR-013). They
live only in `files.rs` and `fields.rs`, so the rest of the code reads like the billing rules.
Sums of packed numbers are calculated pair by pair, because only that gives the old results for
damaged numbers, too.

**Locks (FR-005).** The old programs lock their files with `fcntl`, and so do the new ones. Rust's
own `File::try_lock` takes another kind of lock, which the old programs and scripts with
`fcntl` locks wouldn't notice. The standard library has no function for `fcntl`, so
`system.rs` declares it.

**Closed pipes (FR-007).** Rust's runtime makes every program ignore the signal `SIGPIPE` before
`main` starts. The old programs keep the reaction that they were started with, and normally end by
the signal. So `system.rs` remembers that reaction before the runtime starts, and each program
restores it with `signal`. Rust has an option for this only in nightly versions.

**Errors at the end (FR-008).** A `File` that is dropped ignores an error of `close`, and the
standard library has no function that returns it. So `system.rs` also calls `close` itself. These
calls of `fcntl`, `signal` and `close` are the only `unsafe` code. `Cargo.toml` denies it
everywhere else.

**Messages (FR-009).** `Stop::because` prints the message at once, while the files are still open.
What is left of their text is written when they are dropped, after that.

## Dependencies

The old code needs only GnuCOBOL's runtime. What the app uses from it has an equivalent in
Rust's standard library or is small: packed decimals, edited pictures, and text files with a
fixed record length. The exceptions are `fcntl`, `signal` and `close`, functions of the C library
that every Rust program on Linux is linked with anyway. So nothing is added.

## Modules

Each program is one module, so that a case is one run of a real program, without a driver
that could hide a difference.

1. `dates`: LWDATE with LWDATX, and what all programs need for files and numbers.
2. `summary`: LWSUMM.
3. `billing`: LWBILL with LWEDIT, LWTARF and LWCALC. It comes last, because it is the main
   program and uses the dates.

## How the old code is measured

cobc translates COBOL to C, and gcov measures C. `modernization/cobol_coverage.py` assigns
gcov's counts to the COBOL lines, with the line numbers that cobc writes into the C code. The
build is the old Makefile with other options, in a copy below `build/`.

It leaves out three conditions that cobc adds and that aren't in the COBOL source: two before
each `CALL`, and the runtime's own error handler after each file operation, which does nothing
when a file has a `FILE STATUS`. All files here have one. Every other condition counts.

## Rejected

| Alternative | Why not |
| --- | --- |
| A translation line by line, with the same paragraphs and global fields | It would be COBOL in Rust's syntax, and nobody could maintain it |
| A decimal library such as `rust_decimal` | All amounts fit into `i64` with a fixed number of places. The rules for numbers that are too large (FR-011) would need code of our own anyway |
| `f64` for amounts | It can't represent cents exactly |
| `BigDecimal`-like types for intermediate results | The largest product has 20 digits and is calculated in `i128` |
| `File::try_lock` for the locks | It takes another kind of lock than the old programs, so they and scripts with `fcntl` locks wouldn't notice it |
| The crate `libc` or `rustix` for `fcntl`, `signal` and `close` | A dependency for three functions and one structure |
| `clap`, `anyhow`, `csv` | There are no arguments, one kind of error, and no CSV |
| Five or more modules, with a COBOL driver for LWEDIT, LWTARF and LWCALC | Each driver would be new COBOL code between the old code and the results. All three can be reached through `lwbill` |
| `lcov` for the old code | It reads the same gcov data, but knows only the C lines |
| One Cargo package for each program | They share files, numbers and dates |

## Commands

They are in `modernization.toml`. In short:

```bash
python3 .specify/extensions/agentic/scripts/python/modernize.py setup   # tools for both sides
python3 .specify/extensions/agentic/scripts/python/modernize.py check   # everything
cd water-billing && cargo build --release    # target/release/lwbill, lwsumm and lwdatx
```
