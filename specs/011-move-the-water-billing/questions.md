---
feature: 011-move-the-water-billing
gate: modernize
round: 3
status: answered
---

# Open questions: modernize round 3

The independent review of the first ported program found two more points that only a person can
settle. They concern rare situations around files and pipes, in all three programs. They are
answered: **Q8: A, Q9: A**
([comment in #13](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/13#issuecomment-8289986421)).
The comment also has a standing decision for further cases of this kind.

Who decided: the user told the coordinating agent to answer the questions on its own and to
review the outcomes. The agent chose these answers under that instruction. The user hasn't
seen these two questions. Rounds 1 and 2 (Q1 to Q7) are at the end of this file.

## Q8: Other errors at the end of a file

**Question:** Does the answer to Q3 also cover other reasons than a full disk?

Q3 asked what happens if the last part of a text file can't be written. The answer names a full
disk: status 34 and return code 16. The same can happen for other reasons, for example if a file
reaches a size limit, or if a network drive or a disk fails. GnuCOBOL then has status 30. In a test
with a size limit of 12 bytes, both programs wrote 12 of 33 bytes. The old one ended with code 0
and no message, and the new one with status 30 and code 16.

Why it matters: a file can be incomplete although the run looks good, as in Q3.

**Recommended:** Option A. It's the same harm as in Q3, and while the file is written, both programs
already report such an error with status 30.

| Option | Description |
| --- | --- |
| A | Yes. Report every error at the end of a file like every other file error, with its own status |
| B | No. Report only a full disk, and ignore the others as today |

## Q9: Where the old programs mix up data

**Question:** May the new programs avoid situations in which the old ones mix up data because of how
GnuCOBOL handles files and pipes?

Three such situations were found with runs of the old programs:

- **Two runs write the same file.** The old program releases its lock just before it writes the last
  part of a text file. A second run that starts at this moment isn't refused and can write into the
  same file. With a file on a disk, that is an instant. If the output is a pipe whose reader
  waits, it can last long. The new program keeps the lock until everything is written, so the second
  run gets status 61 and code 16.
- **The customer master comes from a pipe.** If a pipe delivers a record of 80 bytes in two parts,
  the old program takes each part for a record of its own and fills it up with the data of the
  member before it. That's the harm of Q2. The new program waits for the rest of the record.
- **Input and output are closed.** If a script starts a program with closed standard input and
  output (`<&- >&-`), the message of a file error ends up inside of DATERES. The new program
  loses the message, but never writes it into a data file.

Why it matters: with these differences, a run can stop or succeed where the old one wrote wrong data
without a message.

**Recommended:** Option A. Nobody can rely on these results, and two of them depend on timing.

| Option | Description |
| --- | --- |
| A | Yes. Keep the data apart in these three situations |
| B | No. Do the same as the old programs, also here |

## Round 2, answered

**Q5: B, Q6: A, Q7: A**
([comment in #12](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289396988)).

Who decided: the user told the coordinating agent to answer the questions on its own and to
review the outcomes. The agent chose these answers under that instruction. The user hasn't
seen these three questions.

### Q5: An account number of highest bytes

**Question:** What happens if an account number consists of seven bytes `FF`?

The billing run uses this value as its own mark for the end of a file (`src/LWBILL.cob`, lines
69-73, 105-109, 326-356). If a damaged record of CUSTIN or TRANIN has it, the run takes it for
the end and ignores everything after it. In a run with four customers, of which the second one was
damaged like that, CUSTOUT had only the first one. The program said `CUSTOMERS READ 2` and ended
with code 4, like a run with a normal exception. No message names the problem.

Why it matters: CUSTOUT is the customer master of the next run. All members after the damaged
record are gone from it.

**Recommended:** Option B. Here, today's behavior does harm. Nothing else has to be invented for
it, because the rules for every other damaged record then apply to this one, too.

| Option | Description |
| --- | --- |
| A | Keep it as today: the file ends there, without a message |
| B | Treat it like every other damaged record. The customer gets E01 and is copied, the transaction gets E41. The next record is out of sequence, because no number is higher: the run stops with `OUT OF SEQUENCE` and code 12 |

### Q6: Damaged amounts whose old result depends on memory

**Question:** Is it acceptable that the new code gives its own result where the old one is undefined?

Amounts in CUSTIN are packed: two digits for each byte. Those in BILLS are text, and the
program packs them before it adds them. If a damaged file leads to a half byte above 9, the
programs still calculate with it. For most of these numbers, the old result
follows a rule, and the new code gives the same one. But in some sums, GnuCOBOL 3.2 reads
memory outside of its own table (`libcob/numeric.c`), so the result depends on what happens to
be there. Another build of GnuCOBOL can give another result. This can't be tested.

It needs damaged amounts: 12,000 random runs of `lwbill` and 10,000 of `lwsumm`, many with damaged
files, gave about 45 different results. With the bytes that Ubuntu's library has at that place, a test
version of the new code gave the same result in every run.

Why it matters: in these cases, the new and the old amount differ. Both are meaningless.

**Recommended:** Option A. There's no old result to keep.

| Option | Description |
| --- | --- |
| A | Accept it. Such a pair of digits counts as 255, like the other damaged pairs next to it |
| B | Stop with a message and code 16 when a sum contains a damaged amount. Then files that go through today, with a defined result, stop, too |

### Q7: What GnuCOBOL adds around the programs

**Question:** Which features of GnuCOBOL itself must the new programs still have?

GnuCOBOL gives every program some features that neither the code nor the manuals mention:

- **Settings:** for example, `COB_FILE_PATH=BATCH` puts all files into the folder `BATCH`. There are
  dozens of `COB_*` variables and a configuration file.
- **File names:** quotes around a name in `DD_BILLS` are removed, `$NAME` in a path is replaced, and
  a name can start with `-F`.
- **Warnings:** if a program stops with a file error, GnuCOBOL prints lines such as
  `libcob: warning: implicit CLOSE of RESULT-FILE ('DATERES')` to the error output. The messages
  of the programs themselves go to the standard output.

`docs/operations.md` names only `DD_<FILE>` and the current folder. I can't see whether your
own scripts use more than that. The new programs keep `DD_<FILE>`, `dd_<FILE>` and `<FILE>`, as
GnuCOBOL has them, and the same file locks.

Why it matters: a script that uses such a setting wouldn't find its files. The program would then
stop with status 35 and code 16 before it writes anything, or write its result into another folder.

**Recommended:** Option A, if none of your scripts has a `COB_` variable or such a file name.

| Option | Description |
| --- | --- |
| A | None of them. They belong to GnuCOBOL and not to the application |
| B | `COB_FILE_PATH` and quotes around file names, but no other setting and no warnings |

## Round 1, answered

**Q1: A, Q2: B, Q3: B, Q4: A**
([comment in #12](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289168642)).

Who decided: the user told the coordinating agent to answer the questions on its own and to
review the outcomes. The agent chose the answers under that instruction.

### Q1: Late payment charge for members on the support scheme

**Question:** Do members on the support scheme pay a late payment charge?

The written rule says no: "Members on the support scheme are exempt from the late payment
charge" (`docs/billing-rules.md`, 7.2, October 2016). The program charges them half the
normal rate, 0.75 % of the balance and at least 1.00 (`src/LWCALC.cob`, lines 24 and
142-155, also changed in October 2016). None of the old tests has such a member with a debt.

Why it matters: these members get higher bills than the rules allow, or the rules describe
something that was never meant.

| Debt | Charge today | By the written rule |
| --- | --- | --- |
| 50.00 | 1.00 | 0.00 |
| 400.00 | 3.00 | 0.00 |

**Recommended:** Option A. The comment in the code shows that the reduced rate is there on
purpose, and a change of bills is a decision of its own, apart from the move to Rust.

| Option | Description |
| --- | --- |
| A | Keep the reduced rate, as today. Somebody should then correct rule 7.2 |
| B | No charge for them, as the rule says. Their bills become lower than today |

### Q2: A customer file that is cut off

**Question:** What happens if the last record of the customer master is incomplete?

If CUSTIN was cut off, for example by a copy that broke, the program completes the last
record with the data of the member before it and goes on with return code 0. In a run with
two members, the second one was billed with the class of its own, but with the debt of the
first member: 123.45 that it doesn't owe. `docs/file-layouts.md` says that each record has
80 bytes. GnuCOBOL 3.1 stopped here with status 04, and version 3.2 doesn't any more.

Why it matters: a member gets a bill with somebody else's figures, and nobody is told.

**Recommended:** Option B. Here, today's behavior does harm.

| Option | Description |
| --- | --- |
| A | Keep it as today: mix the two records, return code 0 |
| B | Stop with `LWBILL  FILE CUSTIN   STATUS 04` and return code 16, like every other file error |

### Q3: A disk that is full at the end of a run

**Question:** Does a program report it if it can't write the last part of a text file?

`docs/operations.md` gives return code 16 to a file error. All three programs keep to that
while they run. But the last 4,096 bytes of BILLS, EXCEPT, REPORT and DATERES are written
when the file is closed, and an error there isn't reported. In a run with a full disk, BILLS
was empty and the program said `BILLS WRITTEN 1` with return code 0.

The same page says that a program prints the name of the file. `lwdatx` prints only the
status.

Why it matters: bills can be missing although the run looks good.

**Recommended:** Option B. Here, today's behavior does harm. The message of `lwdatx` stays as
it is, so that scripts that read it go on working.

| Option | Description |
| --- | --- |
| A | Keep both as today |
| B | Report such an error like every other one: message with status 34, return code 16. `lwdatx` still prints no name |
| C | As B, and `lwdatx` prints the name of the file, too |

### Q4: Numbers that are too large

**Question:** What happens if an amount or a total has more digits than its field?

`docs/operations.md` has return code 8 for "A total is too large for the report", and E31 for
"Bill is too large, bill by hand". The programs check only the amounts in the report and the
total of a bill. Everything else loses its leading digits, without a message:

- `lwsumm`: a consumption of 10,999,989 m³ in all is printed as 999,989, with code 0.
- `lwbill`: a member who owes 9,999,999.99 is asked to pay 50,056.16 after the next bill.

Why it matters: the numbers would be wrong and look right. It takes more than 10 million m³ in
one run, or a member who owes more than 6.6 million.

**Recommended:** Option A. A cooperative of this size doesn't get near these limits, and the new
code then does exactly the same as the old one.

| Option | Description |
| --- | --- |
| A | Keep it as today |
| B | `lwsumm` ends with code 8 for every total that is too large, and `lwbill` gives E31 for every bill with an amount that doesn't fit |
