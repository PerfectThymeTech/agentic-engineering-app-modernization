# Files

## Files that the programs read

Text files in UTF-8. The fields of a line are separated by semicolons, so a field can't contain one.
Spaces around a field don't count. The first line has the names of the columns and isn't checked.
Empty lines and lines that start with `#` are skipped.

### contracts.csv

| Column | Content |
|---|---|
| `code` | Two capital letters and two digits. Each code occurs once |
| `author` | Name, as `Calloway, Ines` |
| `title` | Title of the book |
| `price` | List price of the printed book, such as `18.50`, up to 9999.99 |
| `ebook` | List price of the e-book in the same form, or empty if there is none |
| `steps` | Rates of the printed book: `10`, or with steps `7.5:3000/10:8000/12.5`. That's 7.5 % up to copy 3,000, 10 % up to copy 8,000, and 12.5 % for all others. A rate has up to two digits and one decimal place, and a limit up to six digits. The limits ascend, and the last step has none |
| `agent` | Name of the agent. Can be left out |

### balances.csv

| Column | Content |
|---|---|
| `code` | Code of the title. Each code occurs once |
| `balance` | Balance, negative for an advance: up to nine digits, and up to two decimal places |

A title without a line has a balance of 0.

### sales.csv

| Column | Content |
|---|---|
| `date` | `YYYY-MM-DD`. Only the form is checked. The year and the month decide about the half-year |
| `code` | Code of the title |
| `edition` | `print` or `ebook` |
| `channel` | `shop`, `club` or `direct` |
| `copies` | Whole number with up to six digits, negative for returned copies |

The file can have the sales of other half-years, too. They're skipped.

## Files that `royalties` writes

It writes them into the folder that it gets as its last argument. The folder has to exist. Files
with the same name are replaced.

### statement.txt

For printing. Authors are in alphabetical order, without a difference between capital and small
letters. Letters with accents come after `z`. Names are printed in capitals, but letters with accents
stay as they are. The titles of an author are in the order of their codes.

The printer counts bytes, so the columns do, too: a letter with an accent takes two places. A title
is cut off after 28 bytes.

### payments.csv

`payee`, `code` and `amount`, with two decimal places, in the order of the statement. If a title has
an agent, the agent's line comes before the author's.

### balances.csv

The balances for the next half-year, in the order of the codes. It has every title with a contract.
Amounts have no zeros at the end: `12.5`. Balances of titles without a contract are copied as they
are.

## Output

`royalties` prints the sum of the payments. Then it lists the sales that it left out: first the lines
with an error, and then the titles without a contract, each with the number of its lines.

`quote` prints the net price, the royalty, and the average royalty for a copy. The average isn't
rounded.

Error messages go to the error output.

## Return codes

| Code | Meaning |
|---|---|
| 0 | Done |
| 1 | Done, but `royalties` left out some of the sales |
| 2 | Stopped: an argument, `contracts.csv` or `balances.csv` isn't valid, or a file can't be read or written |
