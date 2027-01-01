//! Helpers for tests that run a program in an empty folder.

use std::fs;
use std::path::PathBuf;
use std::process::{Command, Output};
use std::sync::atomic::{AtomicUsize, Ordering};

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

    pub fn run(&self, program: &str) -> Run {
        self.run_with(program, &[])
    }

    pub fn run_with(&self, program: &str, variables: &[(&str, &str)]) -> Run {
        let mut command = self.command(program, variables);
        Run(command.output().expect("the program starts"))
    }

    pub fn command(&self, program: &str, variables: &[(&str, &str)]) -> Command {
        let mut command = Command::new(program);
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
#[allow(dead_code)] // Not every test closes files.
pub fn closing_fails(folder: &Folder, file: &str) -> String {
    let code = format!(
        r#"
        #include <errno.h>
        #include <stdio.h>
        #include <string.h>
        #include <sys/syscall.h>
        #include <unistd.h>
        int close(int file) {{
            char link[40], path[4096] = "";
            sprintf(link, "/proc/self/fd/%d", file);
            ssize_t length = readlink(link, path, sizeof path - 1);
            syscall(SYS_close, file);
            if (length < 0 || strcmp(strrchr(path, '/') + 1, "{file}") != 0) return 0;
            errno = EIO;
            return -1;
        }}"#
    );
    fs::write(folder.0.join("close.c"), code).expect("a file in the new folder");
    let mut compiler = folder.command("cc", &[]);
    compiler.args(["-shared", "-fPIC", "-o", "close.so", "close.c"]);
    assert!(
        compiler
            .status()
            .expect("a C compiler, which Rust needs, too")
            .success()
    );
    folder.0.join("close.so").display().to_string()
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
