//! The files of the programs: where they are, what a line can contain, and what goes wrong.
//!
//! The rules come from GnuCOBOL, which ran these programs before. Operators know its file statuses.

use crate::fields::array;
use crate::system::{close_file, lock};
use std::env;
use std::ffi::OsString;
use std::fmt;
use std::fs::{File, OpenOptions};
use std::io::{self, BufRead, BufReader, ErrorKind, IsTerminal, Read, Seek, Write};
use std::os::unix::ffi::OsStrExt;
use std::path::PathBuf;

/// A COBOL file status: two digits that say what went wrong with a file.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Status(u8);

impl Status {
    pub const INCOMPLETE_RECORD: Self = Self(4);
    pub const LINE_TOO_LONG: Self = Self(6);
    pub const CONTROL_CHARACTER_READ: Self = Self(9);
    pub const END_OF_FILE: Self = Self(10);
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
/// several can read it. Files whose path starts with `/dev/` aren't locked.
fn open(file: &'static str, output: bool) -> Result<File, FileError> {
    let path = path_of(file);
    let mut options = OpenOptions::new();
    options.read(!output).write(output).create(output);
    options
        .open(&path)
        .map_err(|error| Status::of_open(&error, output))
        .and_then(|opened| {
            if !path.as_os_str().as_bytes().starts_with(b"/dev/") {
                lock(&opened, output).map_err(|error| Status::of_lock(&error))?;
            }
            if output {
                empty(&opened).map_err(|error| Status::of_open(&error, output))?;
            }
            Ok(opened)
        })
        .map_err(|status| FileError { file, status })
}

/// Removes what an earlier run has written. Only now, because another program could have used the file until it was locked.
fn empty(file: &File) -> io::Result<()> {
    if file.metadata()?.is_file() {
        file.set_len(0)?;
    }
    Ok(())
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
    /// What comes from a pipe or a terminal can be read only once.
    is_stream: bool,
    is_terminal: bool,
    /// An error ends the file without a message.
    ignores_errors: bool,
    has_ended: bool,
    has_failed: bool,
}

impl<const WIDTH: usize> TextReader<WIDTH> {
    /// Opens a text file whose records have up to `WIDTH` characters.
    pub fn open(file: &'static str) -> Result<Self, FileError> {
        let mut input = open(file, false)?;
        Ok(Self {
            file,
            is_stream: input.stream_position().is_err(),
            is_terminal: input.is_terminal(),
            ignores_errors: false,
            input: BufReader::new(input),
            has_ended: false,
            has_failed: false,
        })
    }

    /// For a file whose end is an error anyway: it keeps the status that operators know.
    pub fn ignoring_errors(self) -> Self {
        Self {
            ignores_errors: true,
            ..self
        }
    }

    /// The next line, filled with blanks, or nothing at the end of the file.
    ///
    /// The old programs took every error for the end of the file. If that leads to another status below, it stays.
    pub fn read(&mut self) -> Result<Option<[u8; WIDTH]>, FileError> {
        if self.peek().is_none() {
            return if self.has_failed {
                self.error(Status::OTHER_ERROR)
            } else {
                Ok(None)
            };
        }
        let mut record = [b' '; WIDTH];
        let mut has_control_character = false;
        let mut has_ended = false;
        for column in &mut record {
            match self.next() {
                None | Some(b'\n') => {
                    has_ended = true;
                    break;
                }
                Some(b'\r') if self.peek() == Some(b'\n') => {}
                Some(b'\r') => {
                    has_control_character = true;
                    if self.is_stream {
                        self.next(); // The old runtime couldn't step back in a pipe, so it lost this byte.
                    } else if self.has_ended {
                        // It read the carriage return again and again, until the line was too long.
                        return self.error(Status::LINE_TOO_LONG);
                    }
                }
                Some(byte) => {
                    // Backspace, tab, form feed, shift in and escape are allowed.
                    has_control_character |= byte < b' ' && !matches!(byte, 8 | 9 | 12 | 15 | 27);
                    *column = byte;
                }
            }
        }
        if !has_ended && !self.line_ends() {
            return self.error(Status::LINE_TOO_LONG);
        }
        if has_control_character {
            return self.error(Status::CONTROL_CHARACTER_READ);
        }
        if self.has_failed {
            return self.error(Status::OTHER_ERROR);
        }
        Ok(Some(record))
    }

    /// A line of the full length needs a line feed, and can have a carriage return before it.
    fn line_ends(&mut self) -> bool {
        let next = self.next();
        let end = if next == Some(b'\r') {
            self.next()
        } else {
            next
        };
        end == Some(b'\n')
    }

    fn next(&mut self) -> Option<u8> {
        let byte = self.peek()?;
        self.input.consume(1);
        Some(byte)
    }

    /// The next byte, or nothing at the end of the file. A folder counts as an empty file.
    fn peek(&mut self) -> Option<u8> {
        if self.has_ended {
            return None;
        }
        let next = self.input.fill_buf().map(|bytes| bytes.first().copied());
        if let Err(error) = &next {
            // A terminal that is closed gives an error, too, but nothing is lost. It isn't a terminal any more then.
            let is_closed = self.is_terminal && !self.input.get_ref().is_terminal();
            self.has_failed =
                !(self.ignores_errors || is_closed || error.kind() == ErrorKind::IsADirectory);
        }
        let next = next.ok().flatten();
        self.has_ended = next.is_none();
        next
    }

    fn error<T>(&self, status: Status) -> Result<T, FileError> {
        Err(FileError {
            file: self.file,
            status,
        })
    }
}

/// A text file that is written in blocks, or line by line if it's a terminal.
pub struct TextWriter {
    file: &'static str,
    /// Nothing after the file is closed.
    output: Option<File>,
    is_terminal: bool,
    block: Vec<u8>,
}

impl TextWriter {
    const BLOCK: usize = 4096;

    /// Opens a text file and empties it.
    pub fn create(file: &'static str) -> Result<Self, FileError> {
        let output = open(file, true)?;
        Ok(Self {
            file,
            is_terminal: output.is_terminal(),
            output: Some(output),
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
        if self.is_terminal {
            self.write_block()?;
        }
        while self.block.len() > Self::BLOCK {
            let rest = self.block.split_off(Self::BLOCK);
            self.write_block()?;
            self.block = rest;
        }
        Ok(())
    }

    /// Writes the rest and closes the file. An error here is as bad as an earlier one: the file isn't complete.
    pub fn close(&mut self) -> Result<(), FileError> {
        self.write_block()?;
        let closed = self.output.take().map_or(Ok(()), close_file);
        closed.map_err(|error| self.error(&error))
    }

    fn write_block(&mut self) -> Result<(), FileError> {
        let block = std::mem::take(&mut self.block);
        let written = self
            .output
            .as_mut()
            .map_or(Ok(()), |output| output.write_all(&block));
        written.map_err(|error| self.error(&error))
    }

    fn error(&self, error: &io::Error) -> FileError {
        FileError {
            file: self.file,
            status: Status::of_write(error),
        }
    }
}

/// If a program stops early, its files keep what it has written until then.
impl Drop for TextWriter {
    fn drop(&mut self) {
        let _ = self.write_block();
    }
}

/// A file that is read record by record.
pub struct RecordReader<const LENGTH: usize> {
    file: &'static str,
    input: File,
}

impl<const LENGTH: usize> RecordReader<LENGTH> {
    /// Opens a file of records that have `LENGTH` bytes and nothing between them.
    pub fn open(file: &'static str) -> Result<Self, FileError> {
        let input = open(file, false)?;
        Ok(Self { file, input })
    }

    /// The next record, or nothing at the end of the file. A file that ends in the middle of a record is an error.
    pub fn read(&mut self) -> Result<Option<[u8; LENGTH]>, FileError> {
        let mut record = Vec::with_capacity(LENGTH);
        let mut next = (&self.input).take(LENGTH as u64);
        let status = match next.read_to_end(&mut record) {
            Ok(0) => return Ok(None),
            Ok(length) if length == LENGTH => return Ok(Some(array(&record))),
            Ok(_) => Status::INCOMPLETE_RECORD,
            Err(_) => Status::OTHER_ERROR,
        };
        Err(FileError {
            file: self.file,
            status,
        })
    }
}

/// A file that is written record by record.
pub struct RecordWriter {
    file: &'static str,
    output: File,
}

impl RecordWriter {
    /// Opens a file of records and empties it.
    pub fn create(file: &'static str) -> Result<Self, FileError> {
        let output = open(file, true)?;
        Ok(Self { file, output })
    }

    /// Writes a record. If only a part of it fits, that's an error. The rest isn't tried again.
    pub fn write(&mut self, record: &[u8]) -> Result<(), FileError> {
        let status = match self.output.write(record) {
            Ok(length) if length == record.len() => return Ok(()),
            Ok(_) => Status::OTHER_ERROR,
            Err(error) => Status::of_write(&error),
        };
        let file = self.file;
        Err(FileError { file, status })
    }

    /// Closes the file. An error here means that some records aren't there.
    pub fn close(self) -> Result<(), FileError> {
        let file = self.file;
        close_file(self.output).map_err(|error| FileError {
            file,
            status: Status::of_write(&error),
        })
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
