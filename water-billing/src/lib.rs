//! Batch programs that bill the members of the Larkmoor Water Cooperative once a quarter.
//!
//! Each program is a module with a function `run`. The files in `src/bin` only start them.

pub mod billing;
pub mod date_utility;
pub mod dates;
pub mod fields;
pub mod files;
pub mod picture;
pub mod summary;
#[allow(unsafe_code)] // Rust has no safe functions for what this module does.
pub mod system;

use std::io::{self, Write};
use std::process::ExitCode;

/// The return code of a program that ends before its work is done.
#[derive(Debug, PartialEq, Eq)]
pub struct Stop(u8);

impl Stop {
    /// Says at once why the program stops. Its open files write the rest of their text only after that.
    pub fn because(reason: impl AsRef<[u8]>, code: u8) -> Self {
        say(reason.as_ref());
        Self(code)
    }
}

/// Runs a program and ends it with its return code.
pub fn start(program: fn() -> Result<u8, Stop>) -> ExitCode {
    system::restore_reaction_to_a_broken_pipe();
    let code = program().unwrap_or_else(|Stop(code)| code);
    ExitCode::from(code)
}

/// Writes one line for the operator. If nobody can read it, the program still goes on.
pub fn say(line: &[u8]) {
    let _ = io::stdout().write_all(&[line, b"\n"].concat());
}
