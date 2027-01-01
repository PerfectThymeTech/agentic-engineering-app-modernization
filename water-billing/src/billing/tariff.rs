//! The tariffs, and which one is in force.

use super::Failure;
use crate::dates::Date;
use crate::fields::{array, calculated};
use crate::files::{Status, TextReader};

const MOST_TARIFFS: usize = 20;

/// A line of TARIFF. Nobody has checked its numbers.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Tariff {
    class: u8,
    in_force_from: [u8; 8],
    /// For each day, with four decimal places.
    pub standing_charge: i64,
    /// Cubic metres in the first block, for 90 days.
    pub first_block: i64,
    /// For each cubic metre, with four decimal places.
    pub first_rate: i64,
    pub second_rate: i64,
    /// A share with four decimal places: 700 is 7 %.
    pub vat_rate: i64,
}

impl Tariff {
    pub fn parse(line: &[u8; 34]) -> Self {
        Self {
            class: line[0],
            in_force_from: array(&line[1..9]),
            standing_charge: calculated(&line[9..15]),
            first_block: calculated(&line[15..20]),
            first_rate: calculated(&line[20..25]),
            second_rate: calculated(&line[25..30]),
            vat_rate: calculated(&line[30..]),
        }
    }
}

/// All tariffs of TARIFF, in the order of the file.
pub struct Tariffs(Vec<Tariff>);

impl Tariffs {
    /// Lines that start with `*` are comments.
    pub fn read() -> Result<Self, Failure> {
        let mut lines = TextReader::<34>::open("TARIFF")?;
        let mut tariffs = Vec::new();
        while let Some(line) = lines.read()? {
            if line[0] == b'*' {
                continue;
            }
            if tariffs.len() == MOST_TARIFFS {
                // A next line that isn't valid counts more, but not one that can't be read.
                return match lines.read() {
                    Err(error) if error.status != Status::OTHER_ERROR => Err(error.into()),
                    _ => Err(Failure::TooManyTariffs),
                };
            }
            tariffs.push(Tariff::parse(&line));
        }
        Ok(Self(tariffs))
    }

    /// The latest tariff of the class that isn't later than the date. If two have the same date, the first one counts.
    pub fn in_force(&self, class: u8, date: Date) -> Option<&Tariff> {
        let date = date.digits();
        self.0
            .iter()
            .filter(|tariff| {
                tariff.class == class
                    && tariff.in_force_from <= date
                    && tariff.in_force_from > *b"00000000"
            })
            .reduce(|best, tariff| {
                if tariff.in_force_from > best.in_force_from {
                    tariff
                } else {
                    best
                }
            })
    }
}
