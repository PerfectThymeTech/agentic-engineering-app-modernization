# What the old water billing app does

Issue: #11. Old code: `samples/cobol-water-billing`. Target language: Rust.

This describes what the COBOL programs do today. It was taken from the code, from runs of
the programs, and from GnuCOBOL 3.2, which runs them. Each requirement names where it was
found. Paths are below `samples/cobol-water-billing/`, and `LWBILL:166` means line 166 of
`src/LWBILL.cob`. *Runtime* means a rule of GnuCOBOL 3.2 that the source doesn't show. Each
of those was confirmed with a run.

## Scope

Three batch programs for the Larkmoor Water Cooperative. An operator starts them, they read
and write files, and they end with a return code.

| Program | Parts | Reads | Writes |
| --- | --- | --- | --- |
| `lwdatx`, date utility | LWDATX, LWDATE | DATEREQ | DATERES |
| `lwsumm`, billing summary | LWSUMM | BILLS | REPORT |
| `lwbill`, billing run | LWBILL, LWEDIT, LWTARF, LWCALC, LWDATE | PARMIN, TARIFF, CUSTIN, TRANIN | CUSTOUT, BILLS, EXCEPT |

There are no screens, no databases, no jobs, and no other systems. The programs take no
arguments and never read the clock. `docs/file-layouts.md` describes every file correctly,
field by field. It isn't repeated here.

**Reference.** The README asks for "GnuCOBOL 3" and installs Ubuntu's package `gnucobol3`.
On the current Ubuntu LTS (26.04), which also runs the checks, that is GnuCOBOL 3.2. All
results come from that version. Ubuntu 24.04 has 3.1.2. Both calculate the same with valid
records, and the eight old tests pass with both. But 3.1.2 reads text files that 3.2 refuses,
also harmless ones. See *Files that GnuCOBOL 3.1 still accepts*.

## Files (all programs)

- **FR-001** A file's name comes from the first of these environment variables that is set
  and not empty: `DD_<FILE>`, `dd_<FILE>`, `<FILE>`. Without them, it's the file `<FILE>` in
  the current folder. (`ASSIGN TO` in LWBILL:21-38, LWDATX:18-23, LWSUMM:18-23, LWTARF:14;
  runtime)
- **FR-002** Text files: a line ends with LF or CR LF. The last line needs no LF, unless
  FR-003 applies. Columns that a line doesn't have are blanks. An empty line is a record of
  blanks. (`LINE SEQUENTIAL`; runtime)
- **FR-003** A text line that isn't valid is a file error. Status 06: the line is longer
  than the record (PARMIN 12, TARIFF 34, TRANIN 30, BILLS 107, DATEREQ 29 characters), or
  the last line has exactly that length and no LF. Status 09: the line has a control
  character, which is a byte below 32 except backspace, tab, form feed, SI (15) and escape.
  If both apply, it's 06. (Runtime)
  - The program stops at the first character that is too much. It doesn't wait for the end of
    the line.
  - A CR that no LF follows is a control character. At the very end of a file, it gives 06.
  - In a pipe or a terminal, such a CR swallows the character after it, which then doesn't
    count for the length. At the very end, it gives 09.
- **FR-004** Text output: blanks at the end of a line aren't written, and LF ends each line.
  If a line would contain a byte below 32, here also a tab, it isn't written and it's a file
  error with status 71. A few combinations get through by a mistake in the runtime: the byte
  is followed directly by a backspace, or after one byte by an escape, after two by a form
  feed, after three by SI, or after four by a tab. (Runtime)
- **FR-005** Opening a file fails with status 35 if an input file doesn't exist, 37 if it
  isn't allowed or if an output file is a folder, 61 if another process has locked it, and
  30 for any other reason, such as a missing folder of an output file. (Runtime)
  - Opening an output file empties it, but only after the program has the lock. So a file that
    another process has locked stays as it is, with status 61. **This is an intended
    difference** ([standing decision][decision-3]): the old programs empty it first, and
    then refuse to use it.
  - The locks are POSIX locks (`fcntl`) on the whole file: a shared one for input and an
    exclusive one for output. A file whose name starts with `/dev/` isn't locked. Old and new
    programs, and scripts that use such locks, keep away from each other's files.
  - A lock lasts until everything is written and the file is closed. **This is an intended
    difference** ([question 9][decision-3]): the old programs release it just before they write
    the last block, so a second run can write into the same file.
  - Input files are closed before the last block of the output is written, so other programs can
    use them from then on. `lwbill` closes PARMIN and TARIFF as soon as they're read.
    (LWDATX:65, LWSUMM:107, LWTARF:64, LWBILL:137, 392-393)
  - If an input and an output are the same file, closing the input ends both locks. That's how
    POSIX locks work, in the old and in the new programs.
- **FR-006** A folder as text input counts as an empty file. CUSTIN as a folder gives status 30.
  An error while a file is read is a file error with status 30. **For text files, that is an
  intended difference** ([standing decision][decision-3]): in the old programs, the file ends
  there, without a message. So payments or bills can be missing, and the return code is that of
  a good run. (Runtime)
  - Where the old programs already stop because the file ends there, their status stays: 10 for
    PARMIN, 06 or 09 for a line that isn't valid up to the error (FR-003), and `TOO MANY
    TARIFFS` after the 21st (FR-048).
  - A terminal that is closed ends the file. Nothing is lost there.
- **FR-007** A write that fails is a file error, with status 34 if the disk is full and 30
  for most other reasons. CUSTOUT is written record by record, and a record of which only a
  part fits gives status 30. Text output is written in blocks of 4,096 bytes, so an error
  shows up with the line that goes past a block. (Runtime)
  - A terminal gets each line at once.
  - If the output is a pipe that nobody reads any more, the program ends by the signal
    `SIGPIPE`, like most programs in a pipeline. This also goes for messages. If whoever
    started the program ignores this signal, it's a file error with status 30.
- **FR-008** An error while the last block is written at the end of a run, or while the file is
  closed, is a file error like any other, whatever its reason, with the same message, status
  and return code 16. A network drive, for example, can report a failed write only when the file
  is closed. This also goes for CUSTOUT.
  **This is an intended difference** ([question 3][decision] for a full disk,
  [question 8][decision-3] for every other reason). The old programs don't report it: the file
  is incomplete, and the return code is the same as with a complete file. (`CLOSE` in
  LWBILL:392, LWDATX:65, LWSUMM:107; runtime)
- **FR-009** Messages go to the standard output, and nothing goes to the error output. Files
  that were open when a program stops keep what was written until then. A program says first why
  it stops, and then writes what is left of its text files. That shows if both go to the same
  place, such as `/dev/stdout`. If a program is started with closed standard streams, its
  messages can be lost, but never get into a file. **That is an intended difference**
  ([question 9][decision-3]): in the old programs, messages or warnings end up in one of the
  files if two of the three streams are closed. **The empty error
  output is an intended difference** ([question 7][decision-2]): when `lwdatx` or `lwsumm`
  stops with a file error, GnuCOBOL adds a line for each file that is still open, such as
  `libcob: warning: implicit CLOSE of RESULT-FILE ('DATERES')`. (`DISPLAY`, `STOP RUN`;
  runtime)

## Numbers (all programs)

Amounts are decimal numbers with a fixed size. Nothing is calculated in binary fractions.

- **FR-010** A result that isn't marked as rounded is cut off after the last decimal place
  (LWCALC:83, 110, 113, 139, 147, 150, 170). A rounded one goes to the nearest value, and
  exact halves go away from zero (LWCALC:107, 122, 124, 131, 171).
- **FR-011** A result with more digits than its field **loses its leading digits**, without
  a message. The program goes on with what is left, also where it decides something, for
  example in FR-035 and FR-074. Only the total of a bill (FR-065) and the amounts of the
  summary (FR-036) are checked. That stays as it is ([decision], question 4). Example: a member who owes
  9,999,999.99 and gets a bill is asked to pay about 50,000. (`COMPUTE` and `ADD` without
  `ON SIZE ERROR`, for example LWCALC:150, LWBILL:302, LWSUMM:175)
- **FR-012** Negative numbers in text files have the letters `p` to `y` as their last
  digit, for 0 to 9 (`docs/file-layouts.md`, *Formats*). If a negative result loses all its
  digits other than zeros (FR-011), it keeps its sign: `00000000p`.
- **FR-013** The programs also calculate with fields that aren't numeric, because only some
  of them are checked (FR-041 to FR-047). Each character then counts as the digit in the
  lower half of its byte: a blank is 0, `A` is 1, `O` is 15. (Runtime) Some details:
  - If such a digit from 10 to 15 is printed or written again, it's one of the characters
    `:` to `?`.
  - In a packed number, the pair 2 and 15 counts as 25, not as 35. So `+2O449` days with a
    letter O are 25,449.
  - A tariff's number or a last reading that starts with the byte 255 counts as 10 to the
    power of its length, and with the byte 0 as the same number, but negative.
  - In sums of packed numbers, each pair of digits is added on its own. A pair whose first
    digit is above 9 counts as 0, whatever its second digit is. Any other pair whose second
    digit is above 9 counts as 255. Up to 2 hundreds are carried to the next pair, or 1 if
    the numbers have different signs. If more than 99 is left, the pair becomes two digits of
    15, which count as 0 in the next sum.
  - In sums, a packed number whose last half byte is 0 instead of a sign counts ten times as
    much. A field of blanks is such a number: a balance of blanks and a payment of 0.01 give
    202,020.19. That's 20,202,020.20 minus 0.01, without the leading digits (FR-011).
  - Some sums have no defined result. See *Where the old result is undefined*.

## Dates: LWDATE

- **FR-014** A date is valid if all eight characters are digits, the year is 1900 to 2099,
  the month is 1 to 12, and the day exists. Leap years follow the Gregorian rule: 1900
  isn't one, 2000 is. (LWDATE:141-167)
- **FR-015** `VALD` gives status 10 if the first date isn't valid. (LWDATE:67-72)
- **FR-016** `DIFF` gives the days from the first date to the second, negative if the
  second is earlier. Status 10 if the first date isn't valid, otherwise 11 if the second
  isn't. (LWDATE:74-87)
- **FR-017** `ADDD` adds a number of days, which can be negative, to the first date. The
  result isn't checked, so it can lie outside of 1900 to 2099. Status 10 if the first date
  isn't valid. (LWDATE:89-95, 183-203)
- **FR-018** `DUED` is `ADDD`. Then, as long as the result is a Saturday, a Sunday, 1 January,
  1 May, 25 December or 26 December, it moves on by one day. A working day stays as it is.
  This also applies if no days are added. (LWDATE:97-120)
- **FR-019** `WIND` adds the century to a date `YYMMDD`: years 50 to 99 are 1950 to 1999,
  years 00 to 49 are 2000 to 2049. Status 10 if it isn't numeric or no valid date.
  (LWDATE:122-139)
- **FR-020** Any other function gives status 90. (LWDATE:62-63)

## Date utility: LWDATX

- **FR-021** Each line of DATEREQ gives one line in DATERES: function, status, first date,
  second date, days. Text is copied as it came, also if it isn't valid. The second date and
  the days are the answer if the function has one, otherwise what the request had.
  (LWDATX:69-87)
- **FR-022** `WIND` takes the last six characters of the first date. (LWDATX:31-33, 73)
- **FR-023** Days have a sign in front, in the request and in the answer. Anything but `-` in
  that column counts as `+`. Only a `DIFF` with two valid dates calculates the days: the same
  date twice gives `+00000`. In every other case the days of the request come back with their
  sign, so `-00000` stays. Characters that aren't digits follow FR-013.
  (LWDATX:37-38, 49-50, 74, 84, LWDATE:83)
- **FR-024** Return code 0, or 4 if at least one status isn't 00. (LWDATX:66, 76-78)
- **FR-025** A file error prints `LWDATX  FILE ERROR, STATUS nn` and ends with code 16. An
  empty DATEREQ gives an empty DATERES and code 0. (LWDATX:96-101)

## Billing summary: LWSUMM

- **FR-030** One line for each bill, in the order of BILLS. The bills aren't checked.
  (LWSUMM:128-147)
- **FR-031** A page has two heading lines and up to 20 bills. The headings have the run
  number and the bill date of the first bill on that page. From the second page on, an
  empty line comes before the headings. (LWSUMM:129, 157-170)
- **FR-032** A bill's line has the account number with a blank before the check digit, the
  bill number, class, days, consumption, `E` after the consumption if it was estimated, the
  total of the bill, the balance before it, the due date and the amount to pay. Leading
  zeros are blanks, thousands have commas, and a balance in credit ends with `CR`. The
  total of the bill and the amount to pay have no sign. (LWSUMM:77-94, 132-146)
- **FR-033** After an empty line, one line for each class that has bills, in the order
  household, business, public body, and then a line for all: number of bills, consumption,
  amounts to pay. (LWSUMM:186-211)
- **FR-034** A bill of another class has a line, but is in no total. If no bill was
  counted, `NO BILLS` comes instead of the totals. (LWSUMM:150-154, 187-189)
- **FR-035** The number of bills has five digits and the consumption seven, for each class and
  for all. Larger totals lose their leading digits (FR-011) and don't change the return code.
  FR-033 and FR-034 look at the number that is left: after exactly 100,000 bills, the report
  ends with `NO BILLS`, and a class with exactly 100,000 bills has no line.
  (LWSUMM:50-58, 174-176, 187, 204)
- **FR-036** The amounts have six digits before the point. An amount that would make a
  total larger than 999,999.99 or smaller than -999,999.99 is left out of that total, and only
  of the amount. At the
  end, the program prints `LWSUMM  TOTAL TOO LARGE, REPORT INCOMPLETE` and ends with code
  8. Totals can be negative, but have no sign in the report. (LWSUMM:108-111, 177-184)
- **FR-037** The page number has three digits and starts again at 0 after 999. The pages 0 and
  1 that follow then have no empty line before their headings, like the first page.
  (LWSUMM:39, 158-162, 165)
- **FR-038** A file error prints `LWSUMM  FILE <name> STATUS nn` and ends with code 16. The
  name has eight columns. (LWSUMM:226-232)

## Billing run: LWBILL

### Start

- **FR-040** PARMIN has one record. Only its first line counts. Without one, it's a file
  error with status 10. The run date must be valid
  (FR-014) and the run number numeric. Otherwise: `LWBILL  PARAMETER RECORD NOT VALID`,
  code 16. This comes before any other file is opened. (LWBILL:130-146)
- **FR-048** The tariffs are loaded next: every line of TARIFF that doesn't start with `*`,
  at most 20. An empty line counts as one. A 21st gives `LWBILL  TOO MANY TARIFFS` and code
  16. Before that, the program reads one more line. If that one isn't valid (FR-003), it
  reports this file error instead. (LWTARF:52-84, LWBILL:114-120)
- **FR-049** Then CUSTIN, TRANIN, CUSTOUT, BILLS and EXCEPT are opened in this order.
  (LWBILL:148-163)

### Records

- **FR-050** Customers and transactions are matched by account number. The numbers of
  CUSTIN must ascend, without duplicates. Those of TRANIN must not descend. Otherwise:
  `LWBILL  FILE <name> OUT OF SEQUENCE AFTER <number>`, code 12. Account numbers are
  compared as text. (LWBILL:165-174, 326-356, 407-412)
- **FR-051** Every customer is written to CUSTOUT, in the same order. All fields that no
  requirement changes stay as they are, byte by byte. (LWBILL:177, 193-195)
- **FR-052** If CUSTIN ends in the middle of a record, the run stops with
  `LWBILL  FILE CUSTIN   STATUS 04` and code 16. **This is an intended difference**
  ([decision], question 2). The old program goes on: it completes the record with the
  bytes of the customer before it, or with binary zeros for the first, so a member can be
  billed with another member's balance. (`READ` in LWBILL:329; runtime)
  If a pipe delivers a record in parts, the program waits for the rest. **That is an intended
  difference, too** ([question 9][decision-3]): the old program takes each part for a record,
  and completes it in the same way.

- **FR-059** An account number of seven bytes `FF` is treated like any other damaged one: the
  customer gets E01 and is copied. A transaction gets E41, or E42 if CUSTIN has a customer with
  the same number (FR-046). No number is higher, so the
  next record with another number is out of sequence, and the run stops as in FR-050. The same
  goes for a second such customer. **This is an intended difference**
  ([question 5][decision-2]). The old program uses this value as its own mark for the end of
  a file: it ignores that record and everything after it, without a message, so these members
  are missing in CUSTOUT. (LWBILL:69-73, 107-108, 331-336, 347-352)

### Checks: LWEDIT

The first reason that applies counts.

- **FR-041** Customer: account number not numeric or wrong check digit (E01), class not
  `H`, `B` or `P` (E02), status not `A` or `C` (E03), connection date not valid by FR-019
  (E04). (LWEDIT:42-83)
- **FR-042** Check digit: the first six digits times 7, 6, 5, 4, 3, 2. The check digit is 11
  minus the remainder of the sum by 11, and 0 instead of 11. 10 never fits.
  (LWEDIT:64-83)
- **FR-043** Transaction: type not `R` or `P` (E12), date not valid (E13), date after the
  run date (E14). (LWEDIT:85-101)
- **FR-044** Reading: kind not `A`, `E` or `W` (E15). Meter reading not numeric, for `A` and
  `W` only (E16). (LWEDIT:111-121)
- **FR-045** Payment: amount not numeric with its sign, or zero (E17). (LWEDIT:123-130)
- **FR-046** A customer in error is copied unchanged, and each of its transactions gives
  E42. (LWBILL:187-192, 197-201)
- **FR-047** Everything else in a customer record isn't checked: date of the last reading,
  last reading, average, balance, charges, and number of bills.

### Exceptions

- **FR-053** EXCEPT has a line with account number, code and text for each exception, in the
  order in which the run finds them. The texts are in `copy/LWMSGS.cpy`. (LWBILL:358-370)
- **FR-054** A transaction without a customer gives E41. (LWBILL:166-170)

### What happens with an account

- **FR-055** All valid payments are taken off the balance first. A negative payment adds to
  it. (LWBILL:213-214)
- **FR-056** The last valid reading of an account in the file counts, whatever its date.
  (LWBILL:216-222)
- **FR-057** A closed account gets no bill. With a valid reading, it gives E44. An active
  account without one gives W43. Payments are booked in both cases. (LWBILL:231-252)
- **FR-058** If the bill can't be calculated (FR-060 to FR-062, FR-065), the account gets
  its reason as an exception and no bill. Payments stay booked, and nothing else changes.
  (LWBILL:240-247)

### The bill: LWCALC

- **FR-060** The period runs from the last reading to the new one, or from the connection
  date if the date of the last reading is zero. Less than one day, or a date of the last
  reading that isn't valid: E21. More than 366 days: E22. (LWBILL:255-273, LWCALC:57-69)
- **FR-061** The tariff of the class with the latest date that isn't after the new reading
  counts, for the whole period. If two have the same date, the first one in the file. None:
  E23. The date of a tariff is compared as text and isn't checked: one from 20240231 counts
  from 1 March on, and one from 00000000 never does. (LWTARF:86-106, LWCALC:71-78)
- **FR-062** Consumption: kind `A` the new reading minus the last one, E24 if that is
  negative. Kind `W` the same plus 1,000,000, E24 if the new reading isn't smaller. Readings
  are compared as text. Kind `E`: average daily use times days, cut off to whole cubic
  metres. The new last reading is then the old one plus the consumption, and only its last
  six digits stay. The reading, and the consumption in BILLS, have no sign. A negative
  average, which only a damaged file has, gives a negative consumption, and both lose their
  minus: with -1.00 for 90 days after a reading of 10, BILLS has 90 and the new reading is 80.
  (LWCALC:80-103, LWBILL:294, 322)
- **FR-063** Standing charge: daily charge times days, rounded. Households that were
  connected before 1 January 1990 pay 95 % of that rounded amount, cut off.
  (LWCALC:107-112)
- **FR-064** First block: its size for 90 days times days, divided by 90, cut off. What goes
  beyond it is in the second block. The charge of each block is rounded on its own. On the
  support scheme (`Y`), the rebate is 15 % of both, cut off, at most 30.00. VAT is on
  standing charge plus volume charge minus rebate, rounded. (LWCALC:113-142)
- **FR-066** Late payment charge, if the balance after the payments is **more than** 5.00:
  1.5 % of it, cut off, at least 1.00. Members on the support scheme pay **0.75 %**, also at
  least 1.00. That stays as it is ([decision], question 1). (LWCALC:24, 144-155)
- **FR-065** The total is all of these. If it has more than five digits before the point:
  E31. (LWCALC:157-164)
- **FR-067** The new average daily use is three parts of the old one and one part of
  consumption divided by days, which is cut off after four decimal places first. The result
  is rounded to two. An estimate doesn't change it. (LWCALC:166-174)

### What the run writes

- **FR-070** Each bill has the run number and a number in the run, from 1. The due date is
  14 days after the run date for businesses, otherwise 21, moved by FR-018.
  (LWBILL:275-311)
- **FR-071** The amount to pay is the balance plus the total, and 0 if that is negative. The
  customer's new balance is the same sum, also if it's negative. (LWBILL:302-307)
- **FR-072** The charges of the year start again with this bill if the year of the reading
  differs from the year of the last one. Otherwise, the bill is added. (LWBILL:315-320)
- **FR-073** The customer also gets the date of the reading, the new last reading, the new
  average, and one more bill in the number of bills, which starts again at 0 after 9,999.
  (LWBILL:321-324)
- **FR-074** At the end, the program prints the run, the numbers of customers, transactions,
  bills and exceptions, and the sums of payments and bills. Code 4 if there was an
  exception, otherwise 0. The numbers have five digits (FR-011), and the code follows from
  what is left: after exactly 100,000 exceptions, it's 0. The bills are numbered from 0 again
  after 99,999. (LWBILL:87-93, 276-279, 372-389)
- **FR-075** A file error prints `LWBILL  FILE <name> STATUS nn` and ends with code 16. The
  name has eight columns. (LWBILL:395-405)

## Compared with the written rules

The README, `docs/billing-rules.md`, `docs/file-layouts.md`, `docs/operations.md`, and the
comments in the code were compared with the code, sentence by sentence. They agree except
for this:

| Written rule | What the old code does | Settled |
| --- | --- | --- |
| *Billing rules* 7.2: members on the support scheme are exempt from the late payment charge | They pay half the rate, at least 1.00 (FR-066). A comment in LWCALC:142-143 says so, too | Stays as it is ([question 1][decision]) |
| *File layouts*: CUSTIN has records of 80 bytes and nothing between them | A cut-off record is completed with the data of the member before it (FR-052) | Intended difference: it's a file error ([question 2][decision]) |
| *Operations*: without `DD_<FILE>`, a program uses the file of that name in the current folder | It first looks at two more variables, `dd_<FILE>` and `<FILE>` (FR-001) | Stays as it is ([question 7][decision-2]) |
| *File layouts*: an account number has seven digits | A record with seven bytes `FF` there ends the file (FR-059) | Intended difference: it's a damaged record ([question 5][decision-2]) |
| *Operations*: code 16 for a file error, and the program prints the name of the file and the status | An error while the last block is written has no message and doesn't change the return code (FR-008). `lwdatx` prints no name (FR-025) | Intended difference: it's a file error. `lwdatx` still prints no name ([question 3][decision]) |
| *Operations*: `lwsumm` ends with code 8 if a total is too large. E31: bill is too large, bill by hand | Only the amounts are checked (FR-011, FR-035) | Stays as it is ([question 4][decision]) |

The old tests pass and contradict nothing. None of them has a member on the support scheme
who owes money, a cut-off file, a full disk, or a number that is too large.

## Oddities that stay

They contradict no written rule, so the new code does the same.

- A year outside of 1900 to 2099 can come out of `ADDD` (FR-017).
- Of two tariffs with the same class and date, the first one counts (FR-061).
- An empty line in TARIFF takes one of the 20 places (FR-048).
- In the summary, bills of an unknown class are listed but not counted (FR-034).
- In the summary, negative amounts to pay and negative totals have no sign (FR-032, FR-036).
- A balance of exactly 5.00 has no late payment charge, and 5.01 has one of 1.00 (FR-066).
- A CR at the very end of a text file gives status 06, and in a pipe 09 (FR-003).

## Where the old result is undefined

Some damaged numbers make GnuCOBOL's runtime read memory outside of one of its tables
(`libcob/numeric.c`, version 3.2, lines 3218-3357). The result then depends on what happens to
be there, and another build of GnuCOBOL can give another one. These sums are the balance with
its payments and the charges of the year in `lwbill`, and the amounts to pay in `lwsumm`. Half
bytes above 9 can't come from the programs themselves, only from a damaged file.

It happens only for a pair that counts as 255 by FR-013, and only in these two cases:

- **Both numbers have the same sign:** both have such a pair at the same place.
- **The signs differ,** so the smaller number is taken from the larger one: the smaller one has
  such a pair, and the larger one doesn't have one at the same place. Which one is smaller
  follows from their bytes without the signs, from left to right, and not from their values.

Every other combination has a defined result, also with damaged digits. Example: amounts to pay
of `000000500`, `0000000O0` and `0000000O0` add up to 45.50, because the second sum already has
two digits of 15, which count as 0.

In the two cases, the new programs give a result of their own: that pair of the sum becomes two
digits of 15, like in FR-013. That's an accepted gap ([question 6][decision-2]), and no case can
cover it. The two cases are complete: for all 65,536 combinations of two pairs, with every
possible carry, the place that the runtime reads is outside of its table exactly then.

This was checked with random files, many of them damaged:

| Program | Runs | Different | Different after the new code had got the bytes next to that table in Ubuntu's library |
| --- | --- | --- | --- |
| `lwsumm` | 15,000 | 49 | 0 |
| `lwbill` | 25,500 | 24 | 0 |

## Where the new programs keep data apart

In a few rare situations, the old programs lose, mix up or hide data only because of how GnuCOBOL
or the operating system handles files, pipes, locks or a failed write. A [standing
decision][decision-3] says that the new programs keep the data apart there, and report the failure
like every other file error. It doesn't cover anything that changes the result for valid records.
These are all the situations that were found:

| Situation | Old programs | New programs | Shown by |
| --- | --- | --- | --- |
| CUSTIN ends in the middle of a record (FR-052) | Complete it with the data of the member before it | Status 04 | Cases |
| A pipe delivers a record of CUSTIN in parts (FR-052) | Take each part for a record | Wait for the rest | Test |
| The last block of a text file can't be written (FR-008) | Say nothing | Report the status | Cases for a full disk, test for another reason |
| An output file can't be closed, because an earlier write failed after all (FR-008) | Say nothing | Report the status | Tests for DATERES, REPORT, CUSTOUT, BILLS and EXCEPT |
| A text file can't be read to its end, for example because a disk fails (FR-006) | Take it for the end of the file | Status 30 | Cases |
| An output file is locked by another process (FR-005) | Empty it, and then stop with status 61 | Stop with status 61 and leave it as it is | Test |
| Two runs write the same file, and the first one is at its last block (FR-005) | Let the second run write into it | Status 61 for the second run | Test |
| A program is started with at least two closed standard streams (FR-009) | Write their messages or GnuCOBOL's warnings into one of the files | Discard what would go to a closed stream | Test |

## Files that GnuCOBOL 3.1 still accepts

Whoever runs the old programs with GnuCOBOL 3.1 today can have files that work there, but stop
version 3.2 and the new programs with return code 16. Most of these files look harmless. This was
compared with version 3.1.2:

| In the file | Example | 3.1.2 | 3.2 and the new programs |
| --- | --- | --- | --- |
| The last line is full and has no line feed | PARMIN with `202403280042` and nothing after it. Also TARIFF, BILLS, DATEREQ, and TRANIN with 30 columns | Reads it | Status 06. They read a shorter last line |
| Blanks after the last column | A blank after `202403280042`, or TRANIN with lines of 80 columns | Ignores them | Status 06 |
| Text after the last column | A note after a tariff | Ignores it | Status 06 |
| A comment in TARIFF with more than 34 bytes | `* TARIFFS FROM 2024, DECIDED IN NOVEMBER` | Ignores it | Status 06 |
| Lines end with CR LF, but the last one only with CR or with nothing | | Reads it | Status 06 if the line is full or ends with CR |
| A CR in the middle of a line | | Ignores it | Status 09, or 06 if the line is then too long |
| Another control character, for example the end-of-file character of DOS (byte 26) | | Takes it as text | Status 09, or 06 if the line is too long |
| A tab or a form feed in a column that is printed | | Writes it | Status 71 (FR-004) |

*File layouts* says that a line feed ends each line and that blanks at its end aren't stored. So
most of these files don't follow it. It names no limit for a comment. The new program keeps what
the old one does with version 3.2, by the rule *Beyond a field* of the constitution: the text
doesn't fit into its record, and no result depends on it.

With PARMIN and TARIFF, `lwbill` stops before it writes anything. With the other files, the
programs stop at the line in question, so their output isn't complete. The messages of `lwbill`
and `lwsumm` name the file.

One command repairs the length of the lines and their ends, and so most files with status 06. It
reads them as version 3.1.2 does with its default settings: it removes each CR, cuts what comes
after the last column, and ends the last line with a line feed.

```bash
tr -d '\r' < TARIFF | cut -b1-34 > TARIFF.new    # PARMIN 12, TRANIN 30, BILLS 107, DATEREQ 29
```

Keep the old file, and compare both. Other control characters in the columns of the record stay,
and then give status 09. Whoever knows the file has to correct them.

Numbers that contain blanks or other characters can also count differently in 3.1.2 (FR-013). The
most harmless example is a date of the last reading that consists of blanks in CUSTIN. Version
3.2 and the new program take it for zero, so the first bill starts on the day of the connection.
Version 3.1.2 gives E21. *File layouts* asks for zeros there.

## What the new programs no longer have

GnuCOBOL gives every program some features of its own. The old documentation mentions none of
them, and the new programs don't have them. That's an intended difference
([question 7][decision-2]):

- GnuCOBOL's settings: environment variables such as `COB_FILE_PATH` or `COB_LS_VALIDATE`, and
  its configuration file.
- Special file names: quotes around a name, `$NAME` in a path, and a leading `-F` or `-D`.
- Its warnings and messages on the error output (FR-009), also `broken pipe (signal)`.

[decision]: https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289168642
[decision-2]: https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289396988
[decision-3]: https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/13#issuecomment-8289986421
