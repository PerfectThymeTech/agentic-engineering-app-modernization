//! Meter readings and payments of the quarter.

use super::exception::Exception;
use crate::dates::Date;
use crate::fields::{Packed, array, signed_digits};

/// A line of TRANIN.
pub struct Transaction {
    kind: u8,
    date: [u8; 8],
    detail: [u8; 14],
}

/// A transaction that can be used.
#[derive(Debug, PartialEq, Eq)]
pub enum Entry {
    /// Negative if the payment was returned.
    Payment(Packed<5>),
    Reading(Reading),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Reading {
    pub date: Date,
    pub kind: ReadingKind,
    /// Six digits, and zeros for an estimate.
    pub meter: [u8; 6],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ReadingKind {
    Actual,
    /// Without access to the meter.
    Estimate,
    /// The meter passed 999999 and started again at 0.
    Wrapped,
}

impl ReadingKind {
    fn parse(letter: u8) -> Option<Self> {
        match letter {
            b'A' => Some(Self::Actual),
            b'E' => Some(Self::Estimate),
            b'W' => Some(Self::Wrapped),
            _ => None,
        }
    }

    pub fn letter(self) -> u8 {
        match self {
            Self::Actual => b'A',
            Self::Estimate => b'E',
            Self::Wrapped => b'W',
        }
    }
}

impl Transaction {
    pub fn parse(line: &[u8; 30]) -> Self {
        Self {
            kind: line[7],
            date: array(&line[8..16]),
            detail: array(&line[16..]),
        }
    }

    /// Gives the entry, or the first reason to reject it.
    pub fn check(&self, run_date: Date) -> Result<Entry, Exception> {
        if !matches!(self.kind, b'R' | b'P') {
            return Err(Exception::TransactionType);
        }
        let date = Date::parse(&self.date).ok_or(Exception::TransactionDate)?;
        if date > run_date {
            return Err(Exception::TransactionAfterRun);
        }
        if self.kind == b'R' {
            self.reading(date).map(Entry::Reading)
        } else {
            self.payment().map(Entry::Payment)
        }
    }

    fn reading(&self, date: Date) -> Result<Reading, Exception> {
        let kind = ReadingKind::parse(self.detail[0]).ok_or(Exception::ReadingKind)?;
        let meter = match kind {
            ReadingKind::Estimate => *b"000000",
            _ => array(&self.detail[1..7]),
        };
        if !meter.iter().all(u8::is_ascii_digit) {
            return Err(Exception::MeterReading);
        }
        Ok(Reading { date, kind, meter })
    }

    fn payment(&self) -> Result<Packed<5>, Exception> {
        let amount = &self.detail[..9];
        let (negative, digits) = signed_digits(amount);
        let numeric =
            digits.iter().all(u8::is_ascii_digit) && (negative || amount[8].is_ascii_digit());
        let payment = Packed::from_digits(negative, &digits);
        if numeric && payment.value() != 0 {
            Ok(payment)
        } else {
            Err(Exception::PaymentAmount)
        }
    }
}
