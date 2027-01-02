# Water billing

Batch programs of the Larkmoor Water Cooperative, in Rust. They replace the COBOL programs in
[`samples/cobol-water-billing`](../samples/cobol-water-billing/README.md), with the same files,
messages and return codes.

| Program | What it does | Reads | Writes |
| --- | --- | --- | --- |
| `lwbill` | The billing run: reads meter readings and payments, and writes the bills and the new customer master | PARMIN, TARIFF, CUSTIN, TRANIN | CUSTOUT, BILLS, EXCEPT |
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
such as `DD_BILLS` names each file. Without it, a program uses the file of that name in the
current folder. This does a billing run with the files of one of the old tests:

```bash
input=../samples/cobol-water-billing/tests/cases/02-exceptions/input
export DD_PARMIN=$input/PARMIN.txt DD_TARIFF=$input/TARIFF.txt
export DD_CUSTIN=$input/CUSTIN.dat DD_TRANIN=$input/TRANIN.txt
export DD_CUSTOUT=/tmp/CUSTOUT.dat DD_BILLS=/tmp/BILLS.txt
export DD_EXCEPT=/tmp/EXCEPT.txt DD_REPORT=/tmp/REPORT.txt

target/release/lwbill    # return code 4: EXCEPT has exceptions
target/release/lwsumm    # return code 0
cat /tmp/EXCEPT.txt /tmp/REPORT.txt
```

The old tests themselves run with the new programs, too:

```bash
BIN_DIR=target/release ../samples/cobol-water-billing/tests/run-tests.sh
```

If you run the COBOL programs with GnuCOBOL 3.1 today, check your text files first. That version
also reads lines that are too long, and a full last line without a line feed. These programs stop
there with status 06, like the COBOL programs with GnuCOBOL 3.2.
[The specification](../specs/011-move-the-water-billing/spec.md#files-that-gnucobol-31-still-accepts)
lists these files and a command that repairs them.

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
| `src/billing.rs` | The program `lwbill`: matches customers and transactions, and writes the results |
| `src/billing/` | Its parts: customers, transactions, tariffs, the calculation of a bill, and the exceptions |
| `src/summary.rs` | The program `lwsumm` |
| `src/date_utility.rs` | The program `lwdatx` |
| `src/dates.rs` | Calendar, working days and holidays |
| `src/fields.rs` | Numbers as they are stored in the files |
| `src/picture.rs` | Numbers as they are printed |
| `src/files.rs` | Text files, file statuses and locks |
| `src/system.rs` | Three functions of Linux that Rust's standard library doesn't offer |
| `src/bin/` | One small `main` for each program |
