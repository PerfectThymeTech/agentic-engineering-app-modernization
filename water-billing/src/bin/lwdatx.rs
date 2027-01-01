//! Date utility of the billing office: answers each request in DATEREQ with a line in DATERES.

use std::process::ExitCode;

fn main() -> ExitCode {
    water_billing::finish(water_billing::date_utility::run())
}
