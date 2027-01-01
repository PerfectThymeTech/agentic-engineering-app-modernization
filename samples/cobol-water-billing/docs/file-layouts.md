# File layouts

Positions start at 1. Text files have one record on each line, and a line feed
ends the line. Spaces at the end of a line aren't stored.

Formats:

- **N**: digits, with leading zeros. `N 7.2` has seven digits before and two
  after the decimal point. The point isn't stored.
- **S**: as N, with a sign in the last digit. A positive number has plain digits.
  In a negative number, the last digit 0 to 9 is stored as the letter `p` to `y`:
  -12.50 in `S 7.2` is `00000125p`.
- **P**: packed decimal, two digits in each byte. The last half byte is the sign:
  hexadecimal `C` for positive, `D` for negative.
- **B**: binary, two bytes, high byte first.
- **X**: text, padded with spaces.

Dates are `YYYYMMDD` unless stated otherwise.

## PARMIN, run parameters

Text, one record.

| Position | Format | Field |
|---|---|---|
| 1-8 | N 8 | Run date |
| 9-12 | N 4 | Run number |

## TARIFF, tariffs

Text, in any order. Lines with `*` in position 1 are comments. At most 20
tariffs.

| Position | Format | Field |
|---|---|---|
| 1 | X 1 | Customer class |
| 2-9 | N 8 | In force from |
| 10-15 | N 2.4 | Standing charge for each day |
| 16-20 | N 5 | First block in cubic metres, for 90 days |
| 21-25 | N 1.4 | Rate of the first block |
| 26-30 | N 1.4 | Rate of the second block |
| 31-34 | N 0.4 | VAT rate, `0700` is 7 % |

## CUSTIN and CUSTOUT, customer master

Binary file with records of 80 bytes and nothing between them, in ascending order
of account number. Each number occurs once.

| Position | Format | Field |
|---|---|---|
| 1-7 | N 7 | Account number, the last digit is a check digit |
| 8-31 | X 24 | Name |
| 32 | X 1 | Class: `H` household, `B` business, `P` public body |
| 33 | X 1 | Status: `A` active, `C` closed |
| 34 | X 1 | `Y` if the member is on the support scheme |
| 35-40 | N 6 | Connection date, `YYMMDD` |
| 41-48 | N 8 | Date of the last reading, zeros before the first bill |
| 49-54 | N 6 | Last reading |
| 55-58 | P 5.2 | Average daily use in cubic metres |
| 59-63 | P 7.2 | Balance, negative if the account is in credit |
| 64-68 | P 7.2 | Charges of the year |
| 69-70 | B | Number of bills |
| 71-80 | X 10 | Not used |

The check digit is calculated with modulus 11. Multiply the first six digits by
7, 6, 5, 4, 3 and 2, and divide the sum by 11. The check digit is 11 minus the
remainder, or 0 if that is 11. Numbers for which it would be 10 aren't issued.

## TRANIN, transactions

Text, in ascending order of account number.

| Position | Format | Field |
|---|---|---|
| 1-7 | N 7 | Account number |
| 8 | X 1 | Type: `R` reading, `P` payment |
| 9-16 | N 8 | Date |
| 17-30 | | Depends on the type |

Reading:

| Position | Format | Field |
|---|---|---|
| 17 | X 1 | Kind: `A` actual, `E` estimate, `W` meter started again at 0 |
| 18-23 | N 6 | Meter reading, not used for an estimate |

Payment:

| Position | Format | Field |
|---|---|---|
| 17-25 | S 7.2 | Amount, negative if the payment was returned |
| 26 | X 1 | Method, for information only |

## BILLS, bills

Text, in ascending order of account number.

| Position | Format | Field |
|---|---|---|
| 1-7 | N 7 | Account number |
| 8-16 | N 9 | Bill number: run number (4) and sequence number (5) |
| 17 | X 1 | Customer class |
| 18 | X 1 | Kind of the reading |
| 19-26 | N 8 | Bill date |
| 27-34 | N 8 | Due date |
| 35-37 | N 3 | Days |
| 38-43 | N 6 | Consumption |
| 44-50 | S 5.2 | Standing charge |
| 51-59 | S 7.2 | Volume charge |
| 60-66 | S 5.2 | Rebate, as a positive number |
| 67-75 | S 7.2 | VAT |
| 76-82 | S 5.2 | Late payment charge |
| 83-89 | S 5.2 | Total of this bill |
| 90-98 | S 7.2 | Balance before this bill |
| 99-107 | S 7.2 | Amount to pay |

## EXCEPT, exceptions

Text, in the order in which the run found them.

| Position | Format | Field |
|---|---|---|
| 1-7 | X 7 | Account number |
| 9-11 | X 3 | [Exception code](operations.md#exception-codes) |
| 13-48 | X 36 | Text |

## REPORT, billing summary

Text for printing, up to 84 characters in a line.

## DATEREQ and DATERES, date utility

Text. Days have a sign in front: `+00021`.

| Position in DATEREQ | Format | Field |
|---|---|---|
| 1-4 | X 4 | [Function](operations.md#date-utility) |
| 6-13 | N 8 | First date |
| 15-22 | N 8 | Second date |
| 24-29 | sign, N 5 | Days |

| Position in DATERES | Format | Field |
|---|---|---|
| 1-4 | X 4 | Function |
| 6-7 | N 2 | Status |
| 9-16 | N 8 | First date |
| 18-25 | N 8 | Second date |
| 27-32 | sign, N 5 | Days |
