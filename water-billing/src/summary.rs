//! Prints the billing summary from BILLS to REPORT: one line for each bill, then totals for each customer class.

use crate::Stop;
use crate::fields::{Packed, number, signed_digits};
use crate::files::{FileError, TextReader, TextWriter};
use crate::picture::edit;

const BILLS_ON_A_PAGE: usize = 20;
const COLUMNS: &str =
    "ACCOUNT  BILL NO   C DAYS       M3     BILLED  BALANCE FWD   DUE DATE         TO PAY";
const CLASSES: [(u8, &str); 3] = [
    (b'H', "HOUSEHOLD"),
    (b'B', "BUSINESS"),
    (b'P', "PUBLIC BODY"),
];

/// The columns of a bill that the summary uses. Nobody has checked them.
struct Bill<'a> {
    account: &'a [u8],
    number: &'a [u8],
    class: u8,
    reading_kind: u8,
    bill_date: &'a [u8],
    due_date: &'a [u8],
    days: &'a [u8],
    consumption: &'a [u8],
    total: &'a [u8],
    balance_before: &'a [u8],
    to_pay: &'a [u8],
}

impl<'a> Bill<'a> {
    fn parse(line: &'a [u8; 107]) -> Self {
        Self {
            account: &line[..7],
            number: &line[7..16],
            class: line[16],
            reading_kind: line[17],
            bill_date: &line[18..26],
            due_date: &line[26..34],
            days: &line[34..37],
            consumption: &line[37..43],
            total: &line[82..89],
            balance_before: &line[89..98],
            to_pay: &line[98..],
        }
    }

    fn line(&self) -> Vec<u8> {
        let amount = |picture, text| {
            let (negative, digits) = signed_digits(text);
            edit(picture, &digits, negative)
        };
        let estimate = if self.reading_kind == b'E' {
            b"E"
        } else {
            b" "
        };
        [
            &edit("999999B9", self.account, false),
            b" ".as_slice(),
            self.number,
            b" ",
            &[self.class],
            b"  ",
            &edit("ZZ9", self.days, false),
            b"  ",
            &edit("ZZZ,ZZ9", self.consumption, false),
            estimate,
            &amount("ZZ,ZZ9.99", self.total),
            b" ",
            &amount("Z,ZZZ,ZZ9.99CR", self.balance_before),
            b" ",
            &edit("9999/99/99", self.due_date, false),
            b" ",
            &amount("Z,ZZZ,ZZ9.99", self.to_pay),
        ]
        .concat()
    }
}

/// How many bills there are, how much water, and how much money.
#[derive(Clone, Copy)]
struct Totals {
    bills: i64,
    cubic_metres: i64,
    to_pay: Packed<5>,
}

impl Totals {
    const NOTHING: Self = Self {
        bills: 0,
        cubic_metres: 0,
        to_pay: Packed::ZERO,
    };

    /// Says whether the amount fits. One that doesn't is left out, but the bill still counts.
    ///
    /// The other totals have a fixed number of digits, too: a larger one loses its first digits.
    fn add(&mut self, bill: &Bill) -> bool {
        self.bills = (self.bills + 1) % 100_000;
        self.cubic_metres = (self.cubic_metres + number(bill.consumption)) % 10_000_000;
        let (negative, digits) = signed_digits(bill.to_pay);
        let sum = self
            .to_pay
            .plus_if_it_fits(Packed::<5>::from_digits(negative, &digits), 8);
        self.to_pay = sum.unwrap_or(self.to_pay);
        sum.is_some()
    }

    fn line(&self, name: &str) -> Vec<u8> {
        let number = |picture, number| edit(picture, &digits_of(number, picture), false);
        [
            format!("{name:12}").as_bytes(),
            &number("ZZ,ZZ9", self.bills),
            b" BILLS",
            &number("BBZ,ZZZ,ZZ9", self.cubic_metres),
            b" M3",
            &edit("BBZZZ,ZZ9.99", &self.to_pay.digits()[1..], false),
        ]
        .concat()
    }
}

/// As many digits as the picture has places.
fn digits_of(number: i64, picture: &str) -> Vec<u8> {
    let places = picture.matches(['9', 'Z']).count();
    format!("{number:0places$}").into_bytes()
}

/// The report while it is printed.
struct Report {
    output: TextWriter,
    page: i64,
    bills_on_page: usize,
}

impl Report {
    fn bill(&mut self, bill: &Bill) -> Result<(), FileError> {
        if self.bills_on_page >= BILLS_ON_A_PAGE {
            self.new_page(bill)?;
        }
        self.bills_on_page += 1;
        self.output.write(&bill.line())
    }

    /// The first bill of the page gives the run number and the date.
    fn new_page(&mut self, bill: &Bill) -> Result<(), FileError> {
        self.page = (self.page + 1) % 1000;
        if self.page > 1 {
            self.output.write(b"")?;
        }
        let heading = [
            b"LARKMOOR WATER COOPERATIVE - BILLING SUMMARY RUN ".as_slice(),
            &bill.number[..4],
            b" OF ",
            &edit("9999/99/99", bill.bill_date, false),
            b"         PAGE ",
            &edit("ZZ9", &digits_of(self.page, "ZZ9"), false),
        ];
        self.output.write(&heading.concat())?;
        self.output.write(COLUMNS.as_bytes())?;
        self.bills_on_page = 0;
        Ok(())
    }

    fn totals(&mut self, classes: &[Totals; 3], all: &Totals) -> Result<(), FileError> {
        if all.bills == 0 {
            return self.output.write(b"NO BILLS");
        }
        self.output.write(b"")?;
        for (totals, (_, name)) in classes.iter().zip(CLASSES) {
            if totals.bills > 0 {
                self.output.write(&totals.line(name))?;
            }
        }
        self.output.write(&all.line("TOTAL"))
    }
}

/// Prints the report. The return code is 8 if an amount didn't fit into a total.
pub fn run() -> Result<u8, Stop> {
    let stop = |FileError { file, status }| {
        Stop::because(format!("LWSUMM  FILE {file:8} STATUS {status}"), 16)
    };
    let mut bills = TextReader::open("BILLS").map_err(stop)?;
    let mut report = Report {
        output: TextWriter::create("REPORT").map_err(stop)?,
        page: 0,
        bills_on_page: BILLS_ON_A_PAGE,
    };
    let complete = print(&mut bills, &mut report).map_err(stop)?;
    drop(bills); // Others can use them while the last lines are written.
    report.output.close().map_err(stop)?;
    if complete {
        Ok(0)
    } else {
        Err(Stop::because(
            "LWSUMM  TOTAL TOO LARGE, REPORT INCOMPLETE",
            8,
        ))
    }
}

/// Prints all bills and the totals. Says whether every amount is in the totals.
fn print(bills: &mut TextReader<107>, report: &mut Report) -> Result<bool, FileError> {
    let (mut classes, mut all) = ([Totals::NOTHING; 3], Totals::NOTHING);
    let mut complete = true;
    while let Some(line) = bills.read()? {
        let bill = Bill::parse(&line);
        report.bill(&bill)?;
        let class = CLASSES.iter().position(|(class, _)| *class == bill.class);
        if let Some(class) = class {
            complete &= classes[class].add(&bill);
            complete &= all.add(&bill);
        }
    }
    report.totals(&classes, &all)?;
    Ok(complete)
}
