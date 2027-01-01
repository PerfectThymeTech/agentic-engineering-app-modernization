# Operations

## Files

A program finds each file through an environment variable, `DD_` and the name of
the file. Without it, the program uses the file of that name in the current
directory.

```bash
export DD_PARMIN=run/parmin.txt DD_TARIFF=run/tariff.txt
export DD_CUSTIN=run/custmast.old DD_CUSTOUT=run/custmast.new
export DD_TRANIN=run/transactions.txt DD_BILLS=run/bills.txt
export DD_EXCEPT=run/exceptions.txt DD_REPORT=run/summary.txt
build/bin/lwbill    # return code 0 or 4: go on
build/bin/lwsumm
```

| Program | Reads | Writes |
|---|---|---|
| `lwbill` | `PARMIN`, `TARIFF`, `CUSTIN`, `TRANIN` | `CUSTOUT`, `BILLS`, `EXCEPT` |
| `lwsumm` | `BILLS` | `REPORT` |
| `lwdatx` | `DATEREQ` | `DATERES` |

See [File layouts](file-layouts.md). The programs never read the system date: the
run date comes from `PARMIN`.

## Return codes

| Program | Code | Meaning | Action |
|---|---|---|---|
| `lwbill` | 0 | All records processed | Run `lwsumm` |
| `lwbill` | 4 | Processed with exceptions | Run `lwsumm`, pass `EXCEPT` to the billing office |
| `lwbill` | 12 | `CUSTIN` or `TRANIN` isn't in sequence | Sort the file and run again |
| `lwbill` | 16 | Parameter or file error | Correct it and run again |
| `lwsumm` | 0 | Report complete | |
| `lwsumm` | 8 | A total is too large for the report | Tell the billing office |
| `lwsumm` | 16 | File error | Correct it and run again |
| `lwdatx` | 0 | All requests answered | |
| `lwdatx` | 4 | At least one request isn't valid | See the status in `DATERES` |
| `lwdatx` | 16 | File error | Correct it and run again |

After code 12 or 16, `CUSTOUT`, `BILLS` and `EXCEPT` may be incomplete. Don't use
them. Start again with the same `CUSTIN`.

For a file error, the program prints the name of the file and the COBOL file
status, for example 35 if the file doesn't exist.

## Exception codes

| Code | Meaning | Effect |
|---|---|---|
| E01 | Account number fails the check digit | Customer is copied unchanged |
| E02 | Unknown customer class | Customer is copied unchanged |
| E03 | Unknown account status | Customer is copied unchanged |
| E04 | Connection date isn't valid | Customer is copied unchanged |
| E12 | Unknown transaction type | Transaction isn't used |
| E13 | Transaction date isn't valid | Transaction isn't used |
| E14 | Transaction date is after the run date | Transaction isn't used |
| E15 | Unknown reading kind | Transaction isn't used |
| E16 | Meter reading isn't numeric | Transaction isn't used |
| E17 | Payment amount is zero or not numeric | Transaction isn't used |
| E21 | Reading isn't after the last reading | No bill, payments are booked |
| E22 | Period is longer than 366 days | No bill, payments are booked |
| E23 | No tariff for the class and date | No bill, payments are booked |
| E24 | Reading doesn't fit the last reading | No bill, payments are booked |
| E31 | Bill is too large, bill by hand | No bill, payments are booked |
| E41 | No customer for the transaction | Transaction isn't used |
| E42 | Customer is in error | Transaction isn't used |
| W43 | No reading, account isn't billed | No bill, payments are booked |
| E44 | Reading for a closed account | No bill, payments are booked |

## Date utility

`lwdatx` answers each request in `DATEREQ` with one line in `DATERES`.

| Function | Answer |
|---|---|
| `VALD` | Status only: is the first date valid? |
| `DIFF` | Days from the first date to the second |
| `ADDD` | Second date: the first date plus the days |
| `DUED` | As `ADDD`, moved to the next working day |
| `WIND` | Second date: the last six digits of the first date, with the century |

Years 50 to 99 belong to the 20th century, years 00 to 49 to the 21st. Valid
dates are from 1900 to 2099.

| Status | Meaning |
|---|---|
| 00 | Answered |
| 10 | First date isn't valid |
| 11 | Second date isn't valid |
| 90 | Unknown function |
