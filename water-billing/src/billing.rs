//! Quarterly billing run: matches the customer master with the transactions, and writes the bills, the exceptions and
//! the new customer master.

mod charges;
mod customer;
mod exception;
mod tariff;
mod transaction;

use crate::dates::Date;
use crate::fields::{Packed, array};
use crate::files::{FileError, RecordReader, RecordWriter, Status, TextReader, TextWriter};
use crate::picture::edit;
use crate::{Stop, say};
use charges::Charges;
use customer::Customer;
use exception::Exception;
use tariff::Tariffs;
use transaction::{Entry, Reading, Transaction};

/// How far a file is read: to the record of an account, or to its end, which comes after every account.
#[derive(PartialEq, Eq, PartialOrd, Ord)]
enum Position {
    Account([u8; 7]),
    End,
}

/// Does one billing run. The return code is 4 if there was an exception.
pub fn run() -> Result<u8, Stop> {
    let parameters = Parameters::read().map_err(Failure::stop)?;
    let tariffs = Tariffs::read().map_err(Failure::stop)?;
    let mut run = Run::open(parameters, tariffs)?;
    run.bill_all_accounts().map_err(Failure::stop)?;
    run.finish()
}

/// Why a run ends before all accounts are done.
enum Failure {
    File(FileError),
    Parameters,
    TooManyTariffs,
    OutOfSequence {
        file: &'static str,
        previous: [u8; 7],
    },
}

impl From<FileError> for Failure {
    fn from(error: FileError) -> Self {
        Self::File(error)
    }
}

impl Failure {
    fn stop(self) -> Stop {
        match self {
            Self::File(FileError { file, status }) => {
                Stop::because(format!("LWBILL  FILE {file:8} STATUS {status}"), 16)
            }
            Self::Parameters => Stop::because("LWBILL  PARAMETER RECORD NOT VALID", 16),
            Self::TooManyTariffs => Stop::because("LWBILL  TOO MANY TARIFFS", 16),
            Self::OutOfSequence { file, previous } => {
                let message = format!("LWBILL  FILE {file:8} OUT OF SEQUENCE AFTER ");
                Stop::because([message.as_bytes(), &previous].concat(), 12)
            }
        }
    }
}

fn file_error(error: FileError) -> Stop {
    Failure::File(error).stop()
}

/// The record of PARMIN.
struct Parameters {
    run_date: Date,
    run_number: [u8; 4],
}

impl Parameters {
    fn read() -> Result<Self, Failure> {
        let mut file = TextReader::<12>::open("PARMIN")?.ignoring_errors();
        let line = file.read()?.ok_or(FileError {
            file: "PARMIN",
            status: Status::END_OF_FILE,
        })?;
        let (run_date, run_number) = (array(&line[..8]), array(&line[8..]));
        match Date::parse(&run_date) {
            Some(run_date) if run_number.iter().all(u8::is_ascii_digit) => Ok(Self {
                run_date,
                run_number,
            }),
            _ => Err(Failure::Parameters),
        }
    }
}

/// What the operator reads at the end.
#[derive(Default)]
struct Counts {
    customers: Count,
    transactions: Count,
    bills: Count,
    exceptions: Count,
    payments: Packed<6>,
    billed: Packed<6>,
}

/// A number with five digits: it starts again at 0 after 99,999.
#[derive(Default)]
struct Count(u32);

impl Count {
    fn one_more(&mut self) {
        self.0 = (self.0 + 1) % 100_000;
    }

    fn digits(&self) -> Vec<u8> {
        format!("{:05}", self.0).into_bytes()
    }
}

/// Customers and transactions start with the account number.
fn account_of(record: &[u8]) -> [u8; 7] {
    array(&record[..7])
}

struct Run {
    parameters: Parameters,
    tariffs: Tariffs,
    customers: RecordReader<80>,
    customer: [u8; 80],
    customer_position: Position,
    transactions: TextReader<30>,
    transaction: [u8; 30],
    transaction_position: Position,
    new_customers: RecordWriter,
    bills: TextWriter,
    exceptions: TextWriter,
    counts: Counts,
}

impl Run {
    /// If a file can't be opened, the others stay open until the message is out.
    fn open(parameters: Parameters, tariffs: Tariffs) -> Result<Self, Stop> {
        Ok(Self {
            parameters,
            tariffs,
            customers: RecordReader::open("CUSTIN").map_err(file_error)?,
            customer: [0; 80],
            customer_position: Position::Account([0; 7]),
            transactions: TextReader::open("TRANIN").map_err(file_error)?,
            transaction: [0; 30],
            transaction_position: Position::Account([0; 7]),
            new_customers: RecordWriter::create("CUSTOUT").map_err(file_error)?,
            bills: TextWriter::create("BILLS").map_err(file_error)?,
            exceptions: TextWriter::create("EXCEPT").map_err(file_error)?,
            counts: Counts::default(),
        })
    }

    fn bill_all_accounts(&mut self) -> Result<(), Failure> {
        self.next_customer()?;
        self.next_transaction()?;
        while self.customer_position != Position::End || self.transaction_position != Position::End
        {
            self.next_account()?;
        }
        Ok(())
    }

    /// Each account number occurs once, in ascending order.
    fn next_customer(&mut self) -> Result<(), Failure> {
        let Some(record) = self.customers.read()? else {
            self.customer_position = Position::End;
            return Ok(());
        };
        self.counts.customers.one_more();
        let (previous, account) = (account_of(&self.customer), account_of(&record));
        if account <= previous {
            return Err(Failure::OutOfSequence {
                file: "CUSTIN",
                previous,
            });
        }
        self.customer = record;
        self.customer_position = Position::Account(account);
        Ok(())
    }

    /// An account can have several transactions, in a row.
    fn next_transaction(&mut self) -> Result<(), Failure> {
        let Some(line) = self.transactions.read()? else {
            self.transaction_position = Position::End;
            return Ok(());
        };
        self.counts.transactions.one_more();
        let (previous, account) = (account_of(&self.transaction), account_of(&line));
        if account < previous {
            return Err(Failure::OutOfSequence {
                file: "TRANIN",
                previous,
            });
        }
        self.transaction = line;
        self.transaction_position = Position::Account(account);
        Ok(())
    }

    fn next_account(&mut self) -> Result<(), Failure> {
        if self.transaction_position < self.customer_position {
            self.except(account_of(&self.transaction), Exception::NoCustomer)?;
            return self.next_transaction();
        }
        let mut customer = Customer::parse(&self.customer);
        match customer.check() {
            Ok(connected) => {
                let reading = self.apply_transactions(&mut customer)?;
                self.bill(&mut customer, connected, reading)?;
            }
            Err(reason) => {
                self.except(customer.account, reason)?;
                while self.transaction_position == self.customer_position {
                    self.except(customer.account, Exception::CustomerInError)?;
                    self.next_transaction()?;
                }
            }
        }
        self.new_customers.write(&customer.record())?;
        self.next_customer()
    }

    /// Books the payments, and gives the last valid reading.
    fn apply_transactions(&mut self, customer: &mut Customer) -> Result<Option<Reading>, Failure> {
        let mut last_reading = None;
        while self.transaction_position == self.customer_position {
            match Transaction::parse(&self.transaction).check(self.parameters.run_date) {
                Ok(Entry::Payment(amount)) => {
                    customer.balance = customer.balance.plus(amount.negated());
                    self.counts.payments = self.counts.payments.plus(amount);
                }
                Ok(Entry::Reading(reading)) => last_reading = Some(reading),
                Err(reason) => self.except(customer.account, reason)?,
            }
            self.next_transaction()?;
        }
        Ok(last_reading)
    }

    fn bill(
        &mut self,
        customer: &mut Customer,
        connected: Date,
        reading: Option<Reading>,
    ) -> Result<(), Failure> {
        let Some(reading) = reading else {
            return if customer.is_closed() {
                Ok(())
            } else {
                self.except(customer.account, Exception::NoReading)
            };
        };
        if customer.is_closed() {
            return self.except(customer.account, Exception::ClosedAccount);
        }
        match Charges::calculate(customer, connected, &reading, &self.tariffs) {
            Ok(charges) => self.write_bill(customer, &reading, &charges),
            Err(reason) => self.except(customer.account, reason),
        }
    }

    /// Writes the bill, and updates the account with it.
    fn write_bill(
        &mut self,
        customer: &mut Customer,
        reading: &Reading,
        charges: &Charges,
    ) -> Result<(), Failure> {
        self.counts.bills.one_more();
        self.counts.billed = self.counts.billed.plus(charges.total);
        let run_date = self.parameters.run_date;
        let days_to_pay = if customer.class == b'B' { 14 } else { 21 };
        let due_date = run_date.plus_days(days_to_pay).working_day_from();
        let balance_before = customer.balance;
        customer.add_bill(reading, charges);
        // An account that is still in credit has nothing to pay.
        let to_pay = if customer.balance.value() < 0 {
            Packed::ZERO
        } else {
            customer.balance
        };
        let line = [
            customer.account.as_slice(),
            &self.parameters.run_number,
            &self.counts.bills.digits(),
            &[customer.class, reading.kind.letter()],
            &run_date.digits(),
            &due_date.digits(),
            format!("{:03}", charges.days).as_bytes(),
            &charges.consumption.digits()[1..],
            &charges.standing_charge.signed_text(),
            &charges.volume_charge.signed_text(),
            &charges.rebate.signed_text(),
            &charges.vat.signed_text(),
            &charges.late_charge.signed_text(),
            &charges.total.signed_text(),
            &balance_before.signed_text(),
            &to_pay.signed_text(),
        ]
        .concat();
        Ok(self.bills.write(&line)?)
    }

    fn except(&mut self, account: [u8; 7], reason: Exception) -> Result<(), Failure> {
        self.counts.exceptions.one_more();
        Ok(self.exceptions.write(&reason.line(&account))?)
    }

    /// Closes all files, and says what the run has done.
    fn finish(mut self) -> Result<u8, Stop> {
        // Others can use the input files while the last lines are written.
        drop((self.customers, self.transactions));
        self.new_customers.close().map_err(file_error)?;
        self.bills.close().map_err(file_error)?;
        self.exceptions.close().map_err(file_error)?;
        let counts = self.counts;
        let print = |text: &str, number: Vec<u8>| say(&[text.as_bytes(), &number].concat());
        print("LWBILL  RUN ", {
            let (number, date) = (self.parameters.run_number, self.parameters.run_date);
            [number.as_slice(), b" OF ", &date.digits()].concat()
        });
        for (text, count) in [
            ("CUSTOMERS READ          ", &counts.customers),
            ("TRANSACTIONS READ       ", &counts.transactions),
            ("BILLS WRITTEN           ", &counts.bills),
            ("EXCEPTIONS WRITTEN      ", &counts.exceptions),
        ] {
            print(text, edit("ZZ,ZZ9", &count.digits(), false));
        }
        for (text, sum) in [
            ("PAYMENTS       ", counts.payments),
            ("BILLED         ", counts.billed),
        ] {
            print(
                text,
                edit("ZZZ,ZZZ,ZZ9.99-", &sum.digits(), sum.is_negative()),
            );
        }
        Ok(if counts.exceptions.0 > 0 { 4 } else { 0 })
    }
}
