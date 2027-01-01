//! The customer master: one record of 80 bytes for each account.

use super::charges::Charges;
use super::exception::Exception;
use super::transaction::Reading;
use crate::dates::Date;
use crate::fields::{Packed, array};

/// An account. Fields that nobody checks keep the bytes that were read.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Customer {
    pub account: [u8; 7],
    name: [u8; 24],
    pub class: u8,
    status: u8,
    support: u8,
    connected: [u8; 6],
    /// Zeros before the first bill.
    pub last_reading_date: [u8; 8],
    pub last_reading: [u8; 6],
    /// Cubic metres, with two decimal places.
    pub average_daily_use: Packed<4>,
    /// Negative if the account is in credit.
    pub balance: Packed<5>,
    charges_of_the_year: Packed<5>,
    bills: i16,
    unused: [u8; 10],
}

impl Customer {
    pub fn parse(record: &[u8; 80]) -> Self {
        Self {
            account: array(&record[..7]),
            name: array(&record[7..31]),
            class: record[31],
            status: record[32],
            support: record[33],
            connected: array(&record[34..40]),
            last_reading_date: array(&record[40..48]),
            last_reading: array(&record[48..54]),
            average_daily_use: Packed::from_bytes(array(&record[54..58])),
            balance: Packed::from_bytes(array(&record[58..63])),
            charges_of_the_year: Packed::from_bytes(array(&record[63..68])),
            bills: i16::from_be_bytes(array(&record[68..70])),
            unused: array(&record[70..]),
        }
    }

    pub fn record(&self) -> Vec<u8> {
        [
            self.account.as_slice(),
            &self.name,
            &[self.class, self.status, self.support],
            &self.connected,
            &self.last_reading_date,
            &self.last_reading,
            &self.average_daily_use.bytes(),
            &self.balance.bytes(),
            &self.charges_of_the_year.bytes(),
            &self.bills.to_be_bytes(),
            &self.unused,
        ]
        .concat()
    }

    /// Checks what the billing run relies on, and gives the date on which the member was connected.
    pub fn check(&self) -> Result<Date, Exception> {
        if !has_check_digit(&self.account) {
            return Err(Exception::AccountNumber);
        }
        if !matches!(self.class, b'H' | b'B' | b'P') {
            return Err(Exception::CustomerClass);
        }
        if !matches!(self.status, b'A' | b'C') {
            return Err(Exception::AccountStatus);
        }
        Date::parse_short(&self.connected).ok_or(Exception::ConnectionDate)
    }

    pub fn is_closed(&self) -> bool {
        self.status == b'C'
    }

    pub fn is_on_support_scheme(&self) -> bool {
        self.support == b'Y'
    }

    /// Adds the bill to the balance and to the charges of the year, and moves the last reading on.
    ///
    /// The charges start again with the first reading of a calendar year, and the number of bills after 9,999.
    pub fn add_bill(&mut self, reading: &Reading, charges: &Charges) {
        self.balance = Packed::new(self.balance.value() + charges.total.value());
        let date = reading.date.digits();
        let same_year = date[..4] == self.last_reading_date[..4];
        let charges_before = if same_year {
            self.charges_of_the_year
        } else {
            Packed::ZERO
        };
        self.charges_of_the_year = charges_before.plus(charges.total);
        self.last_reading_date = date;
        self.last_reading = charges.new_reading;
        self.average_daily_use = charges.new_average_daily_use;
        self.bills = ((i32::from(self.bills) + 1) % 10_000) as i16;
    }
}

/// Modulus 11, with the weights 7 to 2 for the first six digits. Numbers that would need 10 don't exist.
fn has_check_digit(account: &[u8; 7]) -> bool {
    if !account.iter().all(u8::is_ascii_digit) {
        return false;
    }
    let digits = account.map(|digit| u32::from(digit - b'0'));
    let sum: u32 = (2..=7)
        .rev()
        .zip(digits)
        .map(|(weight, digit)| weight * digit)
        .sum();
    (11 - sum % 11) % 11 == digits[6]
}
