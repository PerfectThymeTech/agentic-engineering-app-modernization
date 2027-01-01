//! Billing summary: a printed list of the bills, and totals for each customer class.

use std::process::ExitCode;

fn main() -> ExitCode {
    water_billing::start(water_billing::summary::run)
}
