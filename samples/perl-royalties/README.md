# Royalties, Wexcombe Row Press

Settles the royalties of the authors of Wexcombe Row Press, twice a year. It's written in Perl. The
press, its authors and all data in this directory are fictional.

## What it does

`royalties` reads the contracts, the balances from the last half-year and the sales. It writes a
statement for the authors, a file with the payments for the bank, and the balances for the next
half-year. `quote` answers a question that authors ask often: what do I get for so many copies?

| File | Purpose |
|---|---|
| `bin/royalties` | Settles a half-year |
| `bin/quote` | Calculates the royalty for a number of copies |
| `lib/Contracts.pm` | Reads the contracts and calculates the royalty for one sale. Both programs use it |

## Documentation

- [Royalty rules](docs/royalty-rules.md): what an author gets.
- [Files](docs/files.md): every file, column by column, and the return codes.

## Requirements

Perl 5.40, without any modules from CPAN. In production, it runs with the package `perl` of Ubuntu
26.04, which is version 5.40.1:

```bash
sudo apt-get install -y perl
```

## Run

Settle the first half of 2024 and write the results into the folder `2024-1`:

```bash
mkdir 2024-1
bin/royalties 2024-1 contracts.csv balances.csv sales.csv 2024-1
```

Copy `2024-1/balances.csv` for the next half-year.

What does an author get for 1,200 printed copies of the title `SL01` that bookshops sell?

```bash
bin/quote contracts.csv SL01 print shop 1200
```

A number at the end says how many copies already count toward the steps of the contract. Without it,
that's 0:

```bash
bin/quote contracts.csv SL01 print shop 1200 2500
```

## Test

```bash
prove t
```

Each folder in `t/cases/` is one test: `command` is the command line, `input/` has the files that
the program reads, and `expected/` has the exit code, the output and the files that it must write,
byte for byte. To test programs in another folder, set `BIN_DIR`:

```bash
BIN_DIR=/opt/royalties/bin prove t
```
