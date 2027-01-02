# Royalty rules

Version 5, June 2017. Approved by the management of the press.

## 1. Settlement

1. Royalties are settled for each half-year: January to June is the first, July to December the
   second. The date of the sale decides.
2. Each title is settled on its own. The balance of one title is never set off against another title
   of the same author.
3. The lines of the sales file are settled one by one, in the order of the file.

## 2. Net price

1. The royalty is a percentage of the net price. That's the list price of the edition less the
   discount of the channel: 45 % for bookshops, 60 % for book clubs, and none for direct sales.
2. The net price is cut off after the cent.

## 3. Printed books

1. A contract has one rate or several steps, for example 7.5 % for the first 3,000 copies and 10 %
   for all others.
2. The steps start again in each half-year.
3. If a sale goes past the limit of a step, its copies are divided between the steps.
4. Returned copies are deducted, and the number of copies sold goes down. At the start of a
   half-year, it can fall below zero. All copies of a return are deducted at the rate that would
   apply to the next copy sold.

## 4. E-books

1. The royalty for an e-book is 25 % of the net price in every contract.
2. E-books don't count toward the steps of the printed book.

## 5. Rounding

1. The royalty for each line of the sales file is rounded to the nearest cent, as Perl's `sprintf`
   does it.
2. Everything else is calculated with these rounded amounts.

## 6. Payment

1. The royalties are added to the balance of the title. An advance that isn't earned yet is a
   negative balance.
2. A balance of 50.00 or more is paid in full. A smaller one waits for the next half-year.
3. If the author has an agent, 15 % of the payment go to the agent, cut off after the cent. The
   author gets the rest.
