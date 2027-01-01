//! The files of the programs: where they are, what a line can contain, and what goes wrong.
//!
//! The rules come from GnuCOBOL, which ran these programs before. Operators know its file statuses.

use crate::locks::lock;
use std::env;
use std::ffi::OsString;
use std::fmt;
use std::fs::File;
use std::io::{self, BufRead, BufReader, ErrorKind, Write};
use std::path::PathBuf;

/// A COBOL file status: two digits that say what went wrong with a file.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Status(u8);

impl Status {
    pub const LINE_TOO_LONG: Self = Self(6);
    pub const CONTROL_CHARACTER_READ: Self = Self(9);
    pub const OTHER_ERROR: Self = Self(30);
    pub const DISK_FULL: Self = Self(34);
    pub const NOT_FOUND: Self = Self(35);
    pub const NOT_ALLOWED: Self = Self(37);
    pub const LOCKED: Self = Self(61);
    pub const CONTROL_CHARACTER_WRITTEN: Self = Self(71);

    /// Why a file can't be opened.
    pub fn of_open(error: &io::Error, output: bool) -> Self {
        const OPERATION_NOT_PERMITTED: i32 = 1; // for example, a file that nobody can change
        match error.kind() {
            _ if error.raw_os_error() == Some(OPERATION_NOT_PERMITTED) => Self::OTHER_ERROR,
            // Nobody misses an output file, so then its folder is missing.
            ErrorKind::NotFound if !output => Self::NOT_FOUND,
            ErrorKind::PermissionDenied
            | ErrorKind::IsADirectory
            | ErrorKind::ReadOnlyFilesystem => Self::NOT_ALLOWED,
            _ => Self::OTHER_ERROR,
        }
    }

    /// Why a file can't be locked.
    pub fn of_lock(error: &io::Error) -> Self {
        match error.kind() {
            ErrorKind::WouldBlock | ErrorKind::PermissionDenied => Self::LOCKED,
            _ => Self::OTHER_ERROR,
        }
    }

    /// Why a file can't be written.
    pub fn of_write(error: &io::Error) -> Self {
        match error.kind() {
            ErrorKind::StorageFull | ErrorKind::QuotaExceeded => Self::DISK_FULL,
            ErrorKind::PermissionDenied => Self::NOT_ALLOWED,
            _ => Self::OTHER_ERROR,
        }
    }
}

impl fmt::Display for Status {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        write!(formatter, "{:02}", self.0)
    }
}

/// A file that a program can't use, by the name that the documentation gives it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FileError {
    pub file: &'static str,
    pub status: Status,
}

/// Opens a file, or creates it if it's for output. Other programs can't use it until this one closes it, except that
/// several can read it. Devices aren't locked.
fn open(file: &'static str, output: bool) -> Result<File, FileError> {
    let path = path_of(file);
    let opened = if output {
        File::create(&path)
    } else {
        File::open(&path)
    };
    opened
        .map_err(|error| Status::of_open(&error, output))
        .and_then(|opened| {
            if !path.starts_with("/dev") {
                lock(&opened, output).map_err(|error| Status::of_lock(&error))?;
            }
            Ok(opened)
        })
        .map_err(|status| FileError { file, status })
}

/// An environment variable such as `DD_BILLS` names the file. Without one, it's the file `BILLS` in this folder.
fn path_of(file: &str) -> PathBuf {
    ["DD_", "dd_", ""]
        .iter()
        .filter_map(|prefix| env::var_os(format!("{prefix}{file}")))
        .find(|path| !path.is_empty())
        .unwrap_or_else(|| OsString::from(file))
        .into()
}

/// A text file that is read line by line.
pub struct TextReader<const WIDTH: usize> {
    file: &'static str,
    input: BufReader<File>,
}

impl<const WIDTH: usize> TextReader<WIDTH> {
    /// Opens a text file whose records have up to `WIDTH` characters.
    pub fn open(file: &'static str) -> Result<Self, FileError> {
        Ok(Self {
            file,
            input: BufReader::new(open(file, false)?),
        })
    }

    /// The next line, filled with blanks, or nothing at the end of the file.
    pub fn read(&mut self) -> Result<Option<[u8; WIDTH]>, FileError> {
        let mut line = Vec::new();
        // What can't be read counts as the end of the file.
        let _ = self.input.read_until(b'\n', &mut line);
        if line.is_empty() {
            return Ok(None);
        }
        let complete = line.pop_if(|last| *last == b'\n').is_some();
        if complete {
            line.pop_if(|last| *last == b'\r');
        }
        // Without a line feed, the last line can't have the full length, and a carriage return can't end it.
        let too_long =
            line.len() > WIDTH || !complete && (line.len() == WIDTH || line.ends_with(b"\r"));
        let error = |status| {
            Err(FileError {
                file: self.file,
                status,
            })
        };
        if too_long {
            return error(Status::LINE_TOO_LONG);
        }
        // Backspace, tab, form feed, shift in and escape are allowed.
        if line
            .iter()
            .any(|byte| *byte < b' ' && !matches!(byte, 8 | 9 | 12 | 15 | 27))
        {
            return error(Status::CONTROL_CHARACTER_READ);
        }
        let mut record = [b' '; WIDTH];
        record[..line.len()].copy_from_slice(&line);
        Ok(Some(record))
    }
}

/// A text file that is written in blocks.
pub struct TextWriter {
    file: &'static str,
    output: File,
    block: Vec<u8>,
}

impl TextWriter {
    const BLOCK: usize = 4096;

    /// Opens a text file and empties it.
    pub fn create(file: &'static str) -> Result<Self, FileError> {
        Ok(Self {
            file,
            output: open(file, true)?,
            block: Vec::new(),
        })
    }

    /// Writes one line, without the blanks at its end.
    pub fn write(&mut self, text: &[u8]) -> Result<(), FileError> {
        let length = text
            .iter()
            .rposition(|byte| *byte != b' ')
            .map_or(0, |last| last + 1);
        let line = &text[..length];
        if has_control_character(line) {
            return Err(FileError {
                file: self.file,
                status: Status::CONTROL_CHARACTER_WRITTEN,
            });
        }
        self.block.extend_from_slice(line);
        self.block.push(b'\n');
        while self.block.len() > Self::BLOCK {
            let rest = self.block.split_off(Self::BLOCK);
            self.write_block()?;
            self.block = rest;
        }
        Ok(())
    }

    /// Writes the rest. An error here is as bad as an earlier one: the file isn't complete.
    pub fn close(mut self) -> Result<(), FileError> {
        self.write_block()
    }

    fn write_block(&mut self) -> Result<(), FileError> {
        let block = std::mem::take(&mut self.block);
        self.output.write_all(&block).map_err(|error| FileError {
            file: self.file,
            status: Status::of_write(&error),
        })
    }
}

/// If a program stops early, its files keep what it has written until then.
impl Drop for TextWriter {
    fn drop(&mut self) {
        let _ = self.write_block();
    }
}

/// Whether a line has a control character that can't be written. Unlike in input, a tab is one, too.
///
/// A few combinations always got through: a control character that is followed by one of `LETS_PASS` at the distance of
/// its place in that list. Nothing between the two is checked.
fn has_control_character(line: &[u8]) -> bool {
    const LETS_PASS: [u8; 5] = [8, 27, 12, 15, 9];
    let mut rest = line;
    while let Some(start) = rest.iter().position(|byte| *byte < b' ') {
        rest = &rest[start + 1..];
        match LETS_PASS
            .iter()
            .zip(rest)
            .position(|(passes, byte)| passes == byte)
        {
            Some(distance) => rest = &rest[distance + 1..],
            None => return true,
        }
    }
    false
}
