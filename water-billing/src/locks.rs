//! Locks on whole files.
//!
//! These are POSIX locks, like those of the COBOL programs, so that both kinds of programs and the scripts around them
//! keep away from each other's files. `File::try_lock` takes another kind, which they wouldn't notice.

use std::ffi::{c_int, c_short};
use std::fs::File;
use std::io;
use std::os::fd::AsRawFd;

#[cfg(not(all(target_os = "linux", target_pointer_width = "64")))]
compile_error!("the numbers and the structure below are those of 64-bit Linux");

const SET_LOCK: c_int = 6;
const FOR_READING: c_short = 0;
const FOR_WRITING: c_short = 1;

/// `struct flock` in `fcntl.h`. All zeros, except for the kind, mean the whole file.
#[repr(C)]
#[derive(Default)]
struct Lock {
    kind: c_short,
    whence: c_short,
    start: i64,
    length: i64,
    process: c_int,
}

unsafe extern "C" {
    fn fcntl(file: c_int, command: c_int, ...) -> c_int;
}

/// Locks a file until this process closes it, or fails at once if another process has a lock that doesn't allow it.
pub fn lock(file: &File, for_writing: bool) -> io::Result<()> {
    let lock = Lock {
        kind: if for_writing {
            FOR_WRITING
        } else {
            FOR_READING
        },
        ..Lock::default()
    };
    // SAFETY: the file is open, and this command only reads the structure, which lives until the call is over.
    let result = unsafe { fcntl(file.as_raw_fd(), SET_LOCK, &raw const lock) };
    if result == -1 {
        return Err(io::Error::last_os_error());
    }
    Ok(())
}
