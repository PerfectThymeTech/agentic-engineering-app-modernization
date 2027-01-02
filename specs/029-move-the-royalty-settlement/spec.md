# What the old code does: royalty settlement

- **Issue:** #29
- **Old code:** `samples/perl-royalties`, Perl 5.40.1 (package `perl` of Ubuntu 26.04)

Wexcombe Row Press settles the royalties of its authors twice a year. `royalties` settles a
half-year, and `quote` answers what an author gets for a number of copies. Both are
command-line programs without a database, a network connection or a screen.

This file describes the behavior that the new code keeps. It comes from the code, and the odd
parts were checked by running it. In the references, **R** is `bin/royalties`, **Q** is
`bin/quote` and **C** is `lib/Contracts.pm`. *Rules* is `docs/royalty-rules.md`, and *Files* is
`docs/files.md`.

## Inventory

| File | What it is | Where it goes |
| --- | --- | --- |
| `lib/Contracts.pm` | Reads files and contracts, calculates the royalty for one sale. Both programs use it | Module `quote` |
| `bin/quote` | Program | Module `quote` |
| `bin/royalties` | Program | Module `royalties` |
| `t/` | 9 tests with 36 checks. All pass with 5.40.1 | Not ported. Their inputs are the cases `old-test-*` |
| `docs/`, `README.md`, `.gitattributes` | Documentation, and a setting for Git | Not ported |

`royalties` reads `contracts.csv`, `balances.csv` and `sales.csv`, and writes `statement.txt`,
`payments.csv` and `balances.csv`. `quote` reads `contracts.csv`. No other systems are involved.

## Requirements

### Reading files (module `quote`)

- **FR-001** Files are bytes, not characters. Only ASCII counts as white space (space, tab, line
  feed, vertical tab, form feed, carriage return), as a digit and as a letter. So the byte `A0` in
  `à` isn't a space. (C 21-32)
- **FR-002** Lines end with a line feed. White space at both ends of a line is removed, also a
  carriage return. The first line is skipped without a check, and so are empty lines and lines that
  then start with `#`. They still count for the line numbers in messages. (C 25-28)
- **FR-003** Fields are separated by `;`, and white space around it is removed. Empty fields at the
  end of a line count as missing. Additional fields are ignored. (C 28)
- **FR-004** If a file can't be opened, the message is `<file>: <reason of the system>`, and the
  program stops. (C 24)

### Contracts (module `quote`)

- **FR-005** The first problem of a contract stops the program with `<file> line <n>: <problem>`. The
  checks run in this order (C 34-60):
  1. `too few fields`: there are no steps, and no agent after them
  2. `code '<code>' not valid`: it isn't two capital letters and two digits
  3. `<code> is there twice`
  4. `no author or no title`
  5. `price not valid`: not one to four digits, a point and two digits. Only the price of the e-book
     can be empty
  6. `steps '<steps>' not valid`
- **FR-006** Steps are separated by `/`. Each is a rate with one or two digits and at most one decimal
  place, and all but the last have `:` and a limit with one to six digits. Limits are greater than 0 and
  ascend. (C 63-76)
- **FR-007** The agent is optional. An agent with the name `0` counts as none. (C 38, R 120)

### One sale (module `quote`)

- **FR-008** The first problem of a sale counts, in this order (C 79-86): `edition '<edition>' not
  valid` (not `print` or `ebook`), `there is no e-book`, `channel '<channel>' not valid` (not `shop`,
  `club` or `direct`), `copies '<copies>' not valid` (not one to six digits, with an optional minus).
- **FR-009** The net price is the list price of the edition less 45 % (`shop`), 60 % (`club`) or 0 %
  (`direct`), cut off after the cent. (C 89-93, Rules 2)
- **FR-010** The royalty for an e-book is 25 % of the net price for each copy. (C 98, Rules 4.1)
- **FR-011** Printed copies go through the steps, beginning with the copies sold before. A sale that
  goes past a limit is divided. (C 100-112, Rules 3.1 and 3.3)
- **FR-012** All returned copies are deducted at the rate for the next copy. The copies sold can fall
  below zero. Then the first step has room for more copies than its limit. (C 104-106, Rules 3.4)
- **FR-013** The royalty of a sale is rounded to a whole cent once, after its steps are added. An
  exact half goes to the even cent: 0.5 → 0, 1.5 → 2, 2.5 → 2, 3.5 → 4. The value is a binary
  floating-point number, calculated as `copies * net * rate / 100` for each step in this order. So what
  looks like a half on paper can be slightly above or below it. (C 98, 108, 113, Rules 5.1)
- **FR-014** Money is shown with two decimal places and commas between thousands: `-1,234.50`.
  A zero never has a minus. (C 117-122)

### `quote` (module `quote`)

- **FR-015** `quote CONTRACTS CODE EDITION CHANNEL COPIES [SOLD]`. With fewer than 5 or more than 6
  arguments, the message is `usage: quote CONTRACTS CODE EDITION CHANNEL COPIES [SOLD]`. (Q 17-18)
- **FR-016** After the contracts are read, the checks are: `no contract for <code>`, those of FR-008,
  `copies '<copies>' not valid` if they're 0 or less, and `sold '<sold>' not valid` if it isn't one to
  six digits with an optional minus. Without SOLD, it's 0. An empty SOLD isn't valid. (Q 20-26)
- **FR-017** It prints four lines: `<code> <title>, <edition>, <channel>`, then `Net price` and
  `<copies> copies`, each in 18 places with the amount right-aligned in 12, and `Average for a copy:
  <average>`. The copies appear as they were typed, so `0003` stays. Longer values move the
  amount to the right. (Q 28-33)
- **FR-018** The average is the rounded royalty divided by 100 and then by the copies. It's shown with up
  to 15 significant digits and no zeros at the end: `0.825`, `2`, `0.00333333333333333`. Below
  0.0001, it has an exponent with at least two digits: `1.000001000001e-05`. If the 16th digit is an
  exact half, the even digit counts: 262144 copies for 3.25 give `1.23977661132812e-05`. (Q 33)
- **FR-019** Errors go to the error output as `quote: <message>`, with the exit code 2. Nothing is
  printed to the standard output then. Otherwise the exit code is 0. (Q 16, 35-38)

### `royalties` (module `royalties`)

- **FR-020** `royalties PERIOD CONTRACTS BALANCES SALES FOLDER` needs exactly 5 arguments. Otherwise
  the message is the usage. The period is four digits, `-`, and `1` or `2`, or the message is
  `period '<period>' not valid`. (R 29-31)
- **FR-021** It reads the contracts, then the balances, then the sales. It writes only after all of them
  were read, in the order `statement.txt`, `payments.csv`, `balances.csv`. Existing files are replaced.
  If one can't be opened for writing, it stops, and the files before it stay. (R 33-41, 135-140)
- **FR-022** Errors that stop it go to the error output as `royalties: <message>`, with the exit code 2.
  (R 21-25)
- **FR-023** A balance has an optional minus, one to nine digits, and optionally a point with one or two
  digits. Otherwise the message is `<file> line <n>: balance not valid`. A second line for a code stops
  it with `<file> line <n>: <code> is there twice`. The code itself isn't checked. (R 49-60)
- **FR-024** A line of the sales with a problem is left out, and the others are settled. The message is
  `<file> line <n>: <problem>`. The checks are `too few fields`, `date '<date>' not valid` (only the form
  `dddd-dd-dd` counts), and then those of FR-008. (R 65-85)
- **FR-025** Sales of another half-year are skipped without a message, before anything after the date is
  checked. Months up to `06` belong to the first half, all others to the second, also `00` and `13`.
  (R 75, Rules 1.1)
- **FR-026** Sales of a code without a contract are left out and counted for each code. Their edition,
  channel and copies aren't checked. (R 76-79)
- **FR-027** Sales are settled one by one in the order of the file. The copies sold of a title begin at 0
  in each half-year. (R 65, 89-92, Rules 1.3 and 3.2)
- **FR-028** The copies of **both** editions move a title up its steps. This contradicts the written
  rules, see question 1. (R 87-90)
- **FR-029** Each title is settled on its own: balance before + royalties. From 50.00, all of it is
  paid, and the new balance is 0. Otherwise nothing is paid. (R 111-118, Rules 1.2, 6.1 and 6.2)
- **FR-030** With an agent, 15 % of the payment go to the agent, cut off after the cent, and the rest to
  the author. (R 119-124, Rules 6.3)
- **FR-031** `payments.csv` has the line `payee;code;amount`, and for each payment the line of the agent,
  if there is one, and that of the author. Amounts have two decimal places and no commas.
  (R 102, 120-124)
- **FR-032** `statement.txt` begins with `WEXCOMBE ROW PRESS, ROYALTIES <period>`. Each author has an empty
  line, the name in capitals, the heading, and a line for each title, also for titles without sales.
  (R 101-130)
- **FR-033** Authors are sorted without a difference between capital and small ASCII letters, and if they
  are equal then, by their bytes. Names that differ only in capitals are two authors. Titles are sorted by
  code. Only ASCII letters become capitals. (R 104-107)
- **FR-034** The columns are: code in 5 places, title in 28, printed copies and e-books in 8 each,
  and royalty, balance before, payment and new balance in 12 each. Places are bytes. A title is cut off after
  28 bytes, also in the middle of a character, so the file may not be valid UTF-8. (R 107-108, 127-129)
- **FR-035** `balances.csv` has the line `code;balance` and all codes, sorted by their bytes. Titles with a
  contract get the new balance without zeros at the end: `12.5`, `0`, `-300`. Others are copied
  as they were typed: `007.50`. (R 40-41, 126)
- **FR-036** The standard output has `Royalties <period>: <sum> to pay`, then the messages of FR-024 in the
  order of the file, then `No contract for <code>, lines: <count>` for each code. (R 43-45)
- **FR-037** The exit code is 1 if a sale was left out because of FR-024 or FR-026, otherwise 0. (R 46)

## Compared with the written rules

Everything in *Rules* and *Files* agrees with the code, except for these points:

| Document | Code | What happens |
| --- | --- | --- |
| Rules 4.2: e-books don't count toward the steps of the printed book | R 87-90: both editions count | [Question 1](questions.md). No old test shows the difference |
| Files, *Return codes*: 2 if a file can't be read or written | A folder as an input file reads as an empty file, and a failed write, such as on a full disk, isn't noticed. Both can end with 0 | `kept-data`: the new code reports it and ends with 2 |
| Files, *Output*: titles without a contract are listed, without an order | R 45: a random order, another one with every run | `undefined-result`: the new code uses the order of the codes |

## Oddities that stay

- A `/` at the end of the steps is ignored: `10/` is the same as `10`. (C 67)
- An argument may end with one line feed, which is then printed as well: `$'5\n'` for the copies. The
  same goes for the edition and the period. Fields of a file can't contain one. (C 81, 84, Q 26, R 31)
- An edition with a line feed at its end passes the check but counts as a printed book. (C 81, 91)
- A byte order mark at the start of a file is harmless, because the first line is skipped.
- `-0` is a valid number of copies in the sales, and changes nothing. `quote` refuses it.
- A rate can be `0`.

## Not kept

- Characters with a meaning for Perl's `open` in a file name, such as `cat x |` or `-`
  (`unused-feature`).
- Settings of the Perl runtime, such as `PERL5OPT` (`unused-feature`).
