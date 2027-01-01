//! Functions of the operating system that Rust's standard library doesn't offer.

use std::ffi::{c_int, c_short};
use std::fs::File;
use std::io;
use std::os::fd::{AsRawFd, IntoRawFd};
use std::sync::atomic::{AtomicUsize, Ordering};

#[cfg(not(all(
    target_os = "linux",
    any(target_arch = "x86_64", target_arch = "aarch64")
)))]
compile_error!("the numbers and the structure below are those of Linux on x86-64 and ARM64");

const SET_LOCK: c_int = 6;
const FOR_READING: c_short = 0;
const FOR_WRITING: c_short = 1;
const BROKEN_PIPE: c_int = 13;
const DEFAULT_REACTION: usize = 0;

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
    fn signal(signal: c_int, reaction: usize) -> usize;
    fn close(file: c_int) -> c_int;
}

/// Locks a file until this process closes it, or fails at once if another process has a lock that doesn't allow it.
///
/// This is a POSIX lock, like those of the COBOL programs, so that both kinds of programs and the scripts around them
/// keep away from each other's files. `File::try_lock` takes another kind, which they wouldn't notice.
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
    succeeded(unsafe { fcntl(file.as_raw_fd(), SET_LOCK, &raw const lock) })
}

/// Closes a file. Some errors of earlier writes show up only here, for example on a network drive, and a `File` that is
/// dropped ignores them.
pub fn close_file(file: File) -> io::Result<()> {
    // SAFETY: nobody else can use the file any more, because this function owns it. It's closed even after an error.
    succeeded(unsafe { close(file.into_raw_fd()) })
}

fn succeeded(result: c_int) -> io::Result<()> {
    if result == -1 {
        return Err(io::Error::last_os_error());
    }
    Ok(())
}

/// How this process reacts to a broken pipe. Whoever started it decides that, and by default it ends the process.
static REACTION: AtomicUsize = AtomicUsize::new(DEFAULT_REACTION);

/// Runs before `main`, because Rust's runtime ignores broken pipes from there on.
#[used]
#[unsafe(link_section = ".init_array")]
static BEFORE_MAIN: extern "C" fn() = remember_reaction;

extern "C" fn remember_reaction() {
    REACTION.store(react_to_a_broken_pipe(DEFAULT_REACTION), Ordering::Relaxed);
}

/// Writing to a pipe that nobody reads any more has the same effect again as in any other program.
pub fn restore_reaction_to_a_broken_pipe() {
    react_to_a_broken_pipe(REACTION.load(Ordering::Relaxed));
}

/// Gives the reaction until now.
fn react_to_a_broken_pipe(reaction: usize) -> usize {
    // SAFETY: both reactions, to end and to ignore, come from the system, and none of them runs code of this program.
    unsafe { signal(BROKEN_PIPE, reaction) }
}
