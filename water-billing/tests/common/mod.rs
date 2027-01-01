//! Helpers for tests that run a program in an empty folder.
#![allow(dead_code)] // Not every test needs all of them.

use std::ffi::{c_char, c_int};
use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::fs::OpenOptionsExt;
use std::path::PathBuf;
use std::process::{Child, Command, Output, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::thread::sleep;
use std::time::{Duration, Instant};
use water_billing::system::lock;

/// All files of the three programs.
const FILES: [&str; 10] = [
    "PARMIN", "TARIFF", "CUSTIN", "TRANIN", "CUSTOUT", "BILLS", "EXCEPT", "REPORT", "DATEREQ",
    "DATERES",
];

/// An empty folder that is deleted at the end of the test.
pub struct Folder(pub PathBuf);

impl Folder {
    pub fn new() -> Self {
        static NUMBER: AtomicUsize = AtomicUsize::new(0);
        let number = NUMBER.fetch_add(1, Ordering::Relaxed);
        let path =
            std::env::temp_dir().join(format!("water-billing-{}-{number}", std::process::id()));
        fs::create_dir(&path).expect("a new folder");
        Self(path)
    }

    pub fn with(self, name: &str, content: impl AsRef<[u8]>) -> Self {
        fs::write(self.0.join(name), content).expect("a file in the new folder");
        self
    }

    pub fn read(&self, name: &str) -> String {
        fs::read_to_string(self.0.join(name)).expect("a file that the program wrote")
    }

    pub fn read_bytes(&self, name: &str) -> Vec<u8> {
        fs::read(self.0.join(name)).expect("a file that the program wrote")
    }

    /// Whether nobody else uses a file.
    pub fn is_free(&self, name: &str) -> bool {
        let mut options = OpenOptions::new();
        let file = options.read(true).write(true).open(self.0.join(name));
        lock(&file.expect("a file in the folder"), true).is_ok()
    }

    pub fn run(&self, program: &str) -> Run {
        self.run_with(program, &[])
    }

    pub fn run_with(&self, program: &str, variables: &[(&str, &str)]) -> Run {
        let mut command = self.command(program, variables);
        Run(command.output().expect("the program starts"))
    }

    pub fn command(&self, program: &str, variables: &[(&str, &str)]) -> Command {
        let mut command = Command::new(program);
        // The files of whoever runs the tests aren't for them.
        for file in FILES {
            for prefix in ["DD_", "dd_", ""] {
                command.env_remove(format!("{prefix}{file}"));
            }
        }
        command.current_dir(&self.0).envs(variables.iter().copied());
        command
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// A library that makes closing one file fail, as it can happen on a network drive. The system still closes the file.
pub fn closing_fails(folder: &Folder, file: &str) -> String {
    let code = r#"
        int close(int file) {
            int fails = is_the_file(file);
            syscall(SYS_close, file);
            return fails ? error() : 0;
        }"#;
    library(folder, file, code)
}

/// A library that makes reading one file fail after its content, as if the disk had an error there.
pub fn reading_fails(folder: &Folder, file: &str) -> String {
    let code = r#"
        ssize_t read(int file, void *buffer, size_t size) {
            ssize_t length = syscall(SYS_read, file, buffer, size);
            return length == 0 && is_the_file(file) ? error() : length;
        }"#;
    library(folder, file, code)
}

/// Compiles a function that takes the place of one of the system. The result is for the variable `LD_PRELOAD`.
fn library(folder: &Folder, file: &str, function: &str) -> String {
    let code = format!(
        r#"
        #include <errno.h>
        #include <stdio.h>
        #include <string.h>
        #include <sys/syscall.h>
        #include <unistd.h>
        static int is_the_file(int file) {{
            char link[40], path[4096] = "";
            sprintf(link, "/proc/self/fd/%d", file);
            ssize_t length = readlink(link, path, sizeof path - 1);
            return length > 0 && strcmp(strrchr(path, '/') + 1, "{file}") == 0;
        }}
        static int error(void) {{
            errno = EIO;
            return -1;
        }}
        {function}"#
    );
    fs::write(folder.0.join("library.c"), code).expect("a file in the new folder");
    let mut compiler = folder.command("cc", &[]);
    compiler.args(["-shared", "-fPIC", "-o", "library.so", "library.c"]);
    let status = compiler
        .status()
        .expect("a C compiler, which Rust needs, too");
    assert!(status.success());
    folder.0.join("library.so").display().to_string()
}

/// Opens a terminal: the side with screen and keyboard, and the path of the side for programs.
#[allow(unsafe_code)] // Rust has no functions for this.
pub fn new_terminal() -> (File, String) {
    unsafe extern "C" {
        fn unlockpt(terminal: c_int) -> c_int;
        fn ptsname_r(terminal: c_int, name: *mut c_char, length: usize) -> c_int;
    }
    let mut options = OpenOptions::new();
    let options = options.read(true).write(true);
    let terminal = options.open("/dev/ptmx").expect("a terminal");
    let mut name = [0; 64];
    // SAFETY: the terminal is open, and the name fits with the zero at its end.
    let results = unsafe {
        let file = terminal.as_raw_fd();
        (
            unlockpt(file),
            ptsname_r(file, name.as_mut_ptr(), name.len()),
        )
    };
    assert_eq!(results, (0, 0));
    let name: Vec<u8> = name
        .iter()
        .map(|byte| *byte as u8)
        .take_while(|byte| *byte != 0)
        .collect();
    (terminal, String::from_utf8(name).expect("a path"))
}

/// Waits until something happens in another process, but not forever.
pub fn wait_until(what: &str, mut happens: impl FnMut() -> bool) {
    let start = Instant::now();
    while !happens() {
        assert!(start.elapsed() < Duration::from_secs(20), "{what}");
        sleep(Duration::from_millis(5));
    }
}

/// How many files a program has locked.
pub fn locks_of(program: &Child) -> usize {
    let process = format!(" {} ", program.id());
    let locks = fs::read_to_string("/proc/locks").expect("the locks of all programs");
    locks.lines().filter(|lock| lock.contains(&process)).count()
}

/// Whether a program waits for something other than a disk.
pub fn is_asleep(program: &Child) -> bool {
    let state = fs::read_to_string(format!("/proc/{}/stat", program.id())).expect("its state");
    state.contains(") S ")
}

/// A run that can't write the last block of a file, because the file is a pipe that is full.
pub struct WaitingRun {
    program: Child,
    pipe: File,
}

impl WaitingRun {
    pub fn start(folder: &Folder, program: &str, output: &str) -> Self {
        let made = folder.command("mkfifo", &[]).arg("PIPE").status();
        assert!(made.expect("mkfifo starts").success());
        let mut options = OpenOptions::new();
        let without_waiting = 0o4000;
        let options = options.read(true).write(true).custom_flags(without_waiting);
        let mut pipe = options.open(folder.0.join("PIPE")).expect("a pipe");
        while pipe.write(&[b'.'; 4096]).is_ok() {}

        let mut command = folder.command(program, &[(output, "PIPE")]);
        let mut program = command
            .stdout(Stdio::null())
            .spawn()
            .expect("the program starts");
        wait_until("the program locks its files", || locks_of(&program) > 0);
        wait_until("the program waits for the pipe", || is_asleep(&program));
        assert_eq!(program.try_wait().expect("its state"), None);
        Self { program, pipe }
    }

    /// Reads the pipe until the program has written its last line, and gives the return code.
    pub fn end(&mut self, last_line: &str) -> Option<i32> {
        let (mut text, mut block) = (Vec::new(), [0; 4096]);
        wait_until("the program writes the rest", || {
            let length = self.pipe.read(&mut block).unwrap_or(0);
            text.extend_from_slice(&block[..length]);
            text.ends_with(last_line.as_bytes())
        });
        self.program.wait().expect("the program ends").code()
    }
}

/// What a program said, and how it ended.
pub struct Run(pub Output);

impl Run {
    pub fn code(&self) -> i32 {
        self.0.status.code().expect("the program ends by itself")
    }

    pub fn said(&self) -> String {
        assert_eq!(self.0.stderr, b"", "nothing goes to the error output");
        String::from_utf8_lossy(&self.0.stdout).into_owned()
    }
}
