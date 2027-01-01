# Water billing, Larkmoor Water Cooperative

Batch programs that bill the members of the Larkmoor Water Cooperative once a
quarter. They're written in COBOL and run with
[GnuCOBOL](https://gnucobol.sourceforge.io/). The cooperative, its members and
all data in this directory are fictional.

## What it does

`lwbill` reads the customer master and the transactions of the quarter (meter
readings and payments). It writes one bill for each account with a reading, a
list of exceptions for the billing office, and the customer master for the next
run. `lwsumm` prints a summary of the bills. `lwdatx` is a small utility that
answers date questions for the billing office.

| Program | Source | Calls | Purpose |
|---|---|---|---|
| `lwbill` | `src/LWBILL.cob` | `LWEDIT`, `LWTARF`, `LWCALC`, `LWDATE` | Billing run |
| `lwsumm` | `src/LWSUMM.cob` | | Billing summary |
| `lwdatx` | `src/LWDATX.cob` | `LWDATE` | Date utility |
| | `src/LWEDIT.cob` | `LWDATE` | Checks a customer or a transaction |
| | `src/LWTARF.cob` | | Loads and finds tariffs |
| | `src/LWCALC.cob` | `LWDATE`, `LWTARF` | Calculates one bill |
| | `src/LWDATE.cob` | | Date routines |

Record layouts and call parameters are copybooks in `copy/`.

## Documentation

- [Billing rules](docs/billing-rules.md): how a bill is calculated.
- [File layouts](docs/file-layouts.md): every file, field by field.
- [Operations](docs/operations.md): how to run the programs, return codes and
  exception codes.

## Build

You need GnuCOBOL 3 and make. On Ubuntu:

```bash
sudo apt-get update
sudo apt-get install -y gnucobol3 make
make
```

The programs are written to `build/bin/`. Ubuntu's compiler settings cause a warning
about `_FORTIFY_SOURCE` for each source file. You can ignore it.

## Test

```bash
make test
```

Each directory in `tests/cases/` is one test. `steps` names the programs to run
and the return code that each must give, `input/` holds the files they read, and
`expected/` holds the files they must write, byte for byte. `<program>.out` is
what a program prints on the console.

To run some of the tests, name them. To test programs in another directory, set
`BIN_DIR`:

```bash
tests/run-tests.sh 01-quarterly-run
BIN_DIR=/opt/billing/bin tests/run-tests.sh
```
