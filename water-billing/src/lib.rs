//! Batch programs that bill the members of the Larkmoor Water Cooperative once a quarter.
//!
//! Each program is a module with a function `run`. The files in `src/bin` only start them.

pub mod date_utility;
pub mod dates;
pub mod fields;
pub mod files;
#[allow(unsafe_code)] // Rust has no safe functions for what this module does.
pub mod system;

use std::io::{self, Write};
use std::process::ExitCode;

/// Why a program ends before its work is done: what it says, and its return code.
#[derive(Debug, PartialEq, Eq)]
pub struct Stop {
    message: Vec<u8>,
    code: u8,
}

impl Stop {
    pub fn new(message: impl Into<Vec<u8>>, code: u8) -> Self {
        Self {
            message: message.into(),
            code,
        }
    }
}

/// Runs a program and ends it with its return code.
pub fn start(program: fn() -> Result<u8, Stop>) -> ExitCode {
    system::end_with_a_broken_pipe();
    let code = program().unwrap_or_else(|stop| {
        say(&stop.message);
        stop.code
    });
    ExitCode::from(code)
}

/// Writes one line for the operator. If nobody can read it, the program still goes on.
pub fn say(line: &[u8]) {
    let _ = io::stdout().write_all(&[line, b"\n"].concat());
}
