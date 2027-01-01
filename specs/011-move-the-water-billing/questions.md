---
feature: 011-move-the-water-billing
gate: modernize
round: 1
status: answered
---

# Open questions: modernize round 1

The old code left these four points open. They are answered: **Q1: A, Q2: B, Q3: B, Q4: A**
([comment in #12](https://github.com/PerfectThymeTech/agentic-engineering-app-modernization/pull/12#issuecomment-8289168642)).

Who decided: the user told the coordinating agent to answer the questions on its own and to
review the outcomes. The agent chose the answers under that instruction.

## Q1: Late payment charge for members on the support scheme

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

## Q2: A customer file that is cut off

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

## Q3: A disk that is full at the end of a run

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

## Q4: Numbers that are too large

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
