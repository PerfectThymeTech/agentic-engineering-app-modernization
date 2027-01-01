# Water billing

Batch programs of the Larkmoor Water Cooperative, in Rust. They replace the COBOL programs in
[`samples/cobol-water-billing`](../samples/cobol-water-billing/README.md), with the same files,
messages and return codes.

| Program | What it does | Reads | Writes |
| --- | --- | --- | --- |
| `lwsumm` | Prints the bills of a run with totals for each class | BILLS | REPORT |
| `lwdatx` | Answers questions about dates | DATEREQ | DATERES |

What each program does, requirement by requirement, is in
[the specification](../specs/011-move-the-water-billing/spec.md). It also lists
[the few differences](../specs/011-move-the-water-billing/spec.md#compared-with-the-written-rules)
from the COBOL programs. The manuals still apply:
[billing rules](../samples/cobol-water-billing/docs/billing-rules.md),
[file layouts](../samples/cobol-water-billing/docs/file-layouts.md) and
[operations](../samples/cobol-water-billing/docs/operations.md).

## Build and run

The programs need Linux on x86-64 or ARM64, for example in a container, and no library. To build
them, you need [rustup](https://rustup.rs) and a C linker. `rust-toolchain.toml` pins the version
of Rust.

```bash
cd water-billing
cargo build --release
```

The programs are then in `target/release/`. They take no arguments. An environment variable
such as `DD_DATEREQ` names each file. Without it, a program uses the file of that name in the
current folder:

```bash
DD_DATEREQ=requests.txt DD_DATERES=answers.txt target/release/lwdatx
echo $?    # 0: every request was valid
```

## Test

```bash
cargo test
cargo clippy --all-targets -- -D warnings
cargo fmt --check
```

The tests cover every line and branch. `modernize.py check` also compares the programs with the
COBOL programs, case by case ([how](../docs/modernization.md)).

## Code

| File | Content |
| --- | --- |
| `src/summary.rs` | The program `lwsumm` |
| `src/date_utility.rs` | The program `lwdatx` |
| `src/dates.rs` | Calendar, working days and holidays |
| `src/fields.rs` | Numbers as they are stored in the files |
| `src/picture.rs` | Numbers as they are printed |
| `src/files.rs` | Text files, file statuses and locks |
| `src/system.rs` | Three functions of Linux that Rust's standard library doesn't offer |
| `src/bin/` | One small `main` for each program |
