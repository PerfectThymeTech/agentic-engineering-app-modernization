//! Calculates one bill.
//!
//! Amounts are in cents, and rates have four decimal places. Each result is stored with the number of digits that the
//! files have for it. A result that is too large loses its first digits, except for the total of the bill.

use super::customer::Customer;
use super::exception::Exception;
use super::tariff::{Tariff, Tariffs};
use super::transaction::{Reading, ReadingKind};
use crate::dates::Date;
use crate::fields::{Packed, calculated, last_digits, number};

const LONGEST_PERIOD: i64 = 366;
/// Households that were connected before this day are founding members.
const FOUNDING_MEMBERS_UNTIL: &[u8; 8] = b"19900101";
const FOUNDING_MEMBERS_PERCENT: i64 = 95;
const REBATE_PERCENT: i64 = 15;
const HIGHEST_REBATE: i64 = 30_00;
const DEBT_WITHOUT_LATE_CHARGE: i64 = 5_00;
const LATE_CHARGE_RATE: i64 = 150; // 1.5 %
const LATE_CHARGE_RATE_ON_SUPPORT: i64 = 75; // 0.75 %
const LOWEST_LATE_CHARGE: i64 = 1_00;
const METER_SIZE: i64 = 1_000_000;

/// A bill before it is written, and what it changes in the customer master.
#[derive(Debug, PartialEq, Eq)]
pub struct Charges {
    pub days: i64,
    pub consumption: Packed<4>,
    pub standing_charge: Packed<4>,
    pub volume_charge: Packed<5>,
    pub rebate: Packed<4>,
    pub vat: Packed<5>,
    pub late_charge: Packed<4>,
    pub total: Packed<4>,
    pub new_reading: [u8; 6],
    pub new_average_daily_use: Packed<4>,
}

impl Charges {
    /// Payments must already be in the balance of the customer.
    pub fn calculate(
        customer: &Customer,
        connected: Date,
        reading: &Reading,
        tariffs: &Tariffs,
    ) -> Result<Self, Exception> {
        let days = days_in_period(customer, connected, reading)?;
        let tariff = tariffs
            .in_force(customer.class, reading.date)
            .ok_or(Exception::NoTariff)?;
        let (consumption, new_reading) = consumption(customer, reading, days)?;

        let founding_member =
            customer.class == b'H' && connected.digits() < *FOUNDING_MEMBERS_UNTIL;
        let standing_charge = standing_charge(tariff, days, founding_member);
        let volume_charge = volume_charge(tariff, days, consumption.value());
        let support = customer.is_on_support_scheme();
        let rebate = if support {
            rebate(volume_charge)
        } else {
            Packed::ZERO
        };
        let taxed = standing_charge.value() + volume_charge.value() - rebate.value();
        let vat = Packed::new(rounded(taxed * tariff.vat_rate, 10_000));
        let late_charge = late_charge(customer.balance.value(), support);

        let total = taxed + vat.value() + late_charge.value();
        Ok(Self {
            days,
            consumption,
            standing_charge,
            volume_charge,
            rebate,
            vat,
            late_charge,
            total: Packed::checked(total).ok_or(Exception::BillTooLarge)?,
            new_reading,
            new_average_daily_use: match reading.kind {
                ReadingKind::Estimate => customer.average_daily_use,
                _ => average(
                    customer.average_daily_use.value(),
                    consumption.value(),
                    days,
                ),
            },
        })
    }
}

/// From the last reading to this one. The first bill starts on the day of the connection.
fn days_in_period(
    customer: &Customer,
    connected: Date,
    reading: &Reading,
) -> Result<i64, Exception> {
    let start = if number(&customer.last_reading_date) == 0 {
        Some(connected)
    } else {
        Date::parse(&customer.last_reading_date)
    };
    match start.map(|start| reading.date.days_since(start)) {
        None | Some(..1) => Err(Exception::NotAfterLastReading),
        Some(days) if days > LONGEST_PERIOD => Err(Exception::PeriodTooLong),
        Some(days) => Ok(days),
    }
}

/// Cubic metres, and the meter reading from which the next bill starts.
fn consumption(
    customer: &Customer,
    reading: &Reading,
    days: i64,
) -> Result<(Packed<4>, [u8; 6]), Exception> {
    let last = calculated(&customer.last_reading);
    let this = calculated(&reading.meter);
    let used = match reading.kind {
        ReadingKind::Estimate => {
            let used = Packed::new(customer.average_daily_use.value() * days / 100);
            return Ok((used, last_digits(last + used.value())));
        }
        ReadingKind::Actual if reading.meter >= customer.last_reading => this - last,
        ReadingKind::Wrapped if reading.meter < customer.last_reading => METER_SIZE - last + this,
        _ => return Err(Exception::DoesNotFitLastReading),
    };
    Ok((Packed::new(used), reading.meter))
}

fn standing_charge(tariff: &Tariff, days: i64, founding_member: bool) -> Packed<4> {
    let charge = Packed::new(rounded(tariff.standing_charge * days, 100));
    if founding_member {
        Packed::new(charge.value() * FOUNDING_MEMBERS_PERCENT / 100)
    } else {
        charge
    }
}

/// The first block has its size for 90 days. What goes beyond it has the second rate.
fn volume_charge(tariff: &Tariff, days: i64, consumption: i64) -> Packed<5> {
    let first_block = tariff.first_block * days / 90;
    let first = consumption.min(first_block);
    let charge = |quantity: i64, rate: i64| Packed::<5>::new(rounded(quantity * rate, 100)).value();
    Packed::new(charge(first, tariff.first_rate) + charge(consumption - first, tariff.second_rate))
}

fn rebate(volume_charge: Packed<5>) -> Packed<4> {
    Packed::new((volume_charge.value() * REBATE_PERCENT / 100).min(HIGHEST_REBATE))
}

/// Members on the support scheme pay a lower rate, but not less than the lowest charge.
fn late_charge(debt: i64, support: bool) -> Packed<4> {
    if debt <= DEBT_WITHOUT_LATE_CHARGE {
        return Packed::ZERO;
    }
    let rate = if support {
        LATE_CHARGE_RATE_ON_SUPPORT
    } else {
        LATE_CHARGE_RATE
    };
    let charge = Packed::<4>::new(debt * rate / 10_000);
    Packed::new(charge.value().max(LOWEST_LATE_CHARGE))
}

/// Moves the average daily use: three parts old and one part new.
fn average(old: i64, consumption: i64, days: i64) -> Packed<4> {
    let new = Packed::<5>::new(consumption * 10_000 / days); // four decimal places
    Packed::new(rounded(old * 3 * 100 + new.value(), 4 * 100))
}

/// Divides, and rounds to the nearest number. Exact halves go away from zero.
fn rounded(number: i64, divisor: i64) -> i64 {
    (number + number.signum() * divisor / 2) / divisor
}
