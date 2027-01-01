//! Quarterly billing run: bills, exceptions, and the customer master for the next run.

use std::process::ExitCode;

fn main() -> ExitCode {
    water_billing::start(water_billing::billing::run)
}
