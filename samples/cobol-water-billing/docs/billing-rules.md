# Billing rules

Issue 7, October 2016. Adopted by the members' council.

## 1. Who gets a bill

1. Every active account with a valid meter reading in the run gets one bill.
   If an account has several valid readings, the last one in the file counts.
2. An active account without a valid reading isn't billed. It's listed as an
   exception.
3. A closed account is never billed. Payments are still booked.
4. All payments of the run are booked before the bill is calculated. A negative
   payment is a returned direct debit or cheque.

## 2. Billing period

1. The period runs from the last reading to the new one. For the first bill, it
   starts on the connection date.
2. The number of days is the difference between the two dates. A period can't be
   longer than 366 days.

## 3. Consumption

1. Consumption is the new reading minus the last one, in cubic metres.
2. Meters count to 999999 and start again at 0. The meter reader marks such a
   reading with kind `W`.
3. Without access to the meter, the reader enters an estimate (kind `E`).
   Consumption is then the average daily use of the account times the number of
   days, without the fraction. The last reading moves on by the same quantity.

## 4. Charges

1. The tariff that is in force on the day of the new reading applies to the
   whole period.
2. The standing charge is the daily charge times the number of days. Households
   that were connected before 1 January 1990 are founding members and pay 95 %
   of it.
3. The volume charge has two blocks. The tariff states the size of the first
   block for 90 days. It's adjusted to the number of days, without the fraction.
   Consumption above it is charged at the second rate.

## 5. Support scheme

1. Members on the support scheme get a rebate of 15 % on the volume charge, at
   most 30.00 for each bill.

## 6. VAT

1. VAT is due on the standing charge and the volume charge, after the rebate.
2. There's no VAT on the late payment charge.

## 7. Late payment

1. An account that owes more than 5.00 after its payments are booked pays a late
   payment charge of 1.5 % of that balance, at least 1.00.
2. Members on the support scheme are exempt from the late payment charge.

## 8. Rounding

1. The standing charge, the charge for each block and VAT are rounded to the
   nearest cent. Half a cent is rounded up.
2. The founding members' standing charge, the rebate and the late payment charge
   are cut off after the cent.

## 9. Payment

1. The amount to pay is the balance plus the new bill. If the account is still in
   credit, nothing is to pay and the credit stays on the account.
2. Bills are due 21 days after the run date, for businesses 14 days.
3. A due date on a Saturday, a Sunday or a public holiday moves to the next
   working day. Public holidays are 1 January, 1 May, 25 December and
   26 December.

## 10. Account figures

1. The average daily use is a moving average: three parts of the old average and
   one part of the use in the new period. An estimate doesn't change it.
2. The charges of the year start again with the first bill whose reading falls in
   a new calendar year.
