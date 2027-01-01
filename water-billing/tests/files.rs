//! Files: names, lines, statuses and locks (FR-001 to FR-007).

mod common;

use common::{
    Folder, Run, WaitingRun, closing_fails, is_asleep, locks_of, new_terminal, reading_fails,
    wait_until,
};
use std::ffi::{c_char, c_int, c_uint};
use std::fs::{File, OpenOptions};
use std::io::{BufRead, BufReader, Error, ErrorKind, Write};
use std::os::fd::{AsRawFd, FromRawFd};
use std::os::unix::process::ExitStatusExt;
use std::process::Stdio;
use std::thread::sleep;
use std::time::Duration;
use water_billing::files::Status;
use water_billing::system::lock;

const LWDATX: &str = env!("CARGO_BIN_EXE_lwdatx");
const REQUEST: &str = "VALD 20240101\n";
const ANSWER: &str = "VALD 00 20240101          +00000\n";

/// Runs the date utility on a request file with this content.
fn answer(requests: impl AsRef<[u8]>) -> (Folder, String) {
    let folder = Folder::new().with("DATEREQ", requests);
    let said = folder.run(LWDATX).said();
    (folder, said)
}

fn stopped_with(status: &str) -> String {
    format!("LWDATX  FILE ERROR, STATUS {status}\n")
}

#[test]
fn a_line_ends_with_a_line_feed_and_maybe_a_carriage_return() {
    for requests in ["VALD 20240101\n", "VALD 20240101\r\n", "VALD 20240101"] {
        let (folder, said) = answer(requests);
        assert_eq!(
            (folder.read("DATERES").as_str(), said.as_str()),
            (ANSWER, ""),
            "{requests:?}"
        );
    }
}

#[test]
fn a_line_that_is_not_valid_is_a_file_error() {
    let full = "DIFF 20240101 20240102 +00000";
    for (line, status) in [
        (format!("{full}x\n"), "06"),
        (full.to_string(), "06"),
        ("VALD 20240101\r".to_string(), "06"),
        (format!("{full}\rx\n"), "06"),
        ("VALD\x0020240101\n".to_string(), "09"),
        ("VALD\x1f20240101\n".to_string(), "09"),
        ("VALD 20240101\r\r\n".to_string(), "09"),
    ] {
        let (folder, said) = answer(format!("{REQUEST}{line}"));
        assert_eq!(said, stopped_with(status), "{line:?}");
        assert_eq!(
            folder.read("DATERES"),
            ANSWER,
            "what was written before stays"
        );
    }
}

/// The old programs couldn't step back in a pipe, so a carriage return without a line feed gives another status there.
#[test]
fn a_carriage_return_in_a_pipe_has_its_own_status() {
    let full = "DIFF 20240101 20240102 +0000";
    for (line, in_a_file, in_a_pipe) in [
        ("VALD 20240101\r".to_string(), "06", "09"),
        (format!("\r{full}0\n"), "06", "09"),
        (format!("\r{full}\n"), "09", "09"),
        (format!("{full}\r"), "06", "06"),
    ] {
        assert_eq!(answer(&line).1, stopped_with(in_a_file), "{line:?}");
        let folder = Folder::new();
        let mut command = folder.command(LWDATX, &[("DD_DATEREQ", "/dev/stdin")]);
        let mut child = (command.stdin(Stdio::piped()).stdout(Stdio::piped()).spawn())
            .expect("the program starts");
        let mut input = child.stdin.take().expect("its input");
        input.write_all(line.as_bytes()).expect("it reads the line");
        drop(input);
        let output = child.wait_with_output().expect("the program ends");
        assert_eq!(
            String::from_utf8_lossy(&output.stdout),
            stopped_with(in_a_pipe),
            "{line:?}"
        );
    }
}

#[test]
fn a_line_that_is_too_long_is_an_error_before_it_ends() {
    let folder = Folder::new();
    let mut command = folder.command("timeout", &[("DD_DATEREQ", "/dev/stdin")]);
    let mut child =
        (command.args(["10", LWDATX]).stdin(Stdio::piped()).spawn()).expect("the program starts");
    let mut input = child.stdin.take().expect("its input");
    input.write_all(&[b'x'; 30]).expect("it reads the line");
    let status = child.wait().expect("the program ends");
    assert_eq!(status.code(), Some(16), "it doesn't wait for more");
}

#[test]
fn some_control_characters_can_be_read_but_not_written() {
    let (folder, said) = answer(
        "VALD\x0820240101\nVALD\t20240101\nVALD\x0c20240101\nVALD\x0f20240101\nVALD\x1b20240101\n",
    );
    assert_eq!(
        (folder.read("DATERES"), said.as_str()),
        (ANSWER.repeat(5), "")
    );

    let (folder, said) = answer(format!("{REQUEST}VALD 2024\t101\n"));
    assert_eq!(
        (folder.read("DATERES").as_str(), said),
        (ANSWER, stopped_with("71"))
    );
}

#[test]
fn a_control_character_gets_through_if_a_certain_one_follows() {
    for (date, passes) in [
        ("20\t\x08 101", true),
        ("20\tx\x1b101", true),
        ("20\txxxx\t", true),
        ("20\t\x08\x1b\x08xx", true),
        ("20\x08\t 101", false),
        ("20\t\x08\x1bxxx", false),
    ] {
        let (_, said) = answer(format!("VALD {date}\n"));
        assert_eq!(said.is_empty(), passes, "{date:?}");
    }
}

#[test]
fn environment_variables_name_a_file() {
    let folder = Folder::new()
        .with("one", "VALD 20240101\n")
        .with("two", "VALD 20240102\n")
        .with("three", "VALD 20240103\n")
        .with("DATEREQ", "VALD 20240104\n");
    for (variables, date) in [
        (
            &[
                ("DD_DATEREQ", "one"),
                ("dd_DATEREQ", "two"),
                ("DATEREQ", "three"),
            ][..],
            "20240101",
        ),
        (
            &[
                ("DD_DATEREQ", ""),
                ("dd_DATEREQ", "two"),
                ("DATEREQ", "three"),
            ],
            "20240102",
        ),
        (&[("DATEREQ", "three")], "20240103"),
        (&[], "20240104"),
    ] {
        assert_eq!(folder.run_with(LWDATX, variables).code(), 0);
        assert_eq!(folder.read("DATERES"), ANSWER.replace("20240101", date));
    }
}

#[test]
fn a_file_that_cannot_be_opened_has_a_status() {
    for (variable, path, status) in [
        ("DD_DATEREQ", "missing", "35"),
        ("DD_DATEREQ", "DATEREQ/x", "30"),
        ("DD_DATERES", ".", "37"),
        ("DD_DATERES", "missing/x", "30"),
    ] {
        let run = Folder::new()
            .with("DATEREQ", REQUEST)
            .run_with(LWDATX, &[(variable, path)]);
        assert_eq!(
            (run.code(), run.said()),
            (16, stopped_with(status)),
            "{variable}={path}"
        );
    }
}

#[test]
fn every_reason_has_its_status() {
    let permission = Error::from(ErrorKind::PermissionDenied);
    let unchangeable = Error::from_raw_os_error(1);
    assert_eq!(Status::of_open(&permission, false), Status::NOT_ALLOWED);
    assert_eq!(Status::of_open(&unchangeable, true), Status::OTHER_ERROR);
    assert_eq!(
        Status::of_open(&Error::from(ErrorKind::ReadOnlyFilesystem), true),
        Status::NOT_ALLOWED
    );

    assert_eq!(
        Status::of_write(&Error::from(ErrorKind::QuotaExceeded)),
        Status::DISK_FULL
    );
    assert_eq!(Status::of_write(&permission), Status::NOT_ALLOWED);
    assert_eq!(
        Status::of_write(&Error::from(ErrorKind::BrokenPipe)),
        Status::OTHER_ERROR
    );

    assert_eq!(Status::of_lock(&permission), Status::LOCKED);
}

#[test]
fn a_folder_as_input_counts_as_an_empty_file() {
    let folder = Folder::new();
    let run = folder.run_with(LWDATX, &[("DD_DATEREQ", ".")]);
    assert_eq!(
        (
            run.code(),
            run.said().as_str(),
            folder.read("DATERES").as_str()
        ),
        (0, "", "")
    );
}

/// The old programs took every error for the end of the file. This file can be opened, but not read.
#[test]
fn a_file_that_cannot_be_read_is_an_error() {
    let run = Folder::new().run_with(LWDATX, &[("DD_DATEREQ", "/proc/self/mem")]);
    assert_eq!((run.code(), run.said()), (16, stopped_with("30")));
}

/// What was wrong with the line before the error keeps its status.
#[test]
fn an_error_in_a_line_has_the_status_that_fits() {
    let full = "DIFF 20240101 20240102 +00000";
    for (line, status) in [
        ("VALD 20240101", "30"),
        ("VALD\x0120240101", "09"),
        ("VALD 20240101\r", "06"),
        (full, "06"),
    ] {
        let folder = Folder::new().with("DATEREQ", REQUEST.to_string() + line);
        let library = reading_fails(&folder, "DATEREQ");
        let run = folder.run_with(LWDATX, &[("LD_PRELOAD", &library)]);
        assert_eq!(
            (run.code(), run.said()),
            (16, stopped_with(status)),
            "{line:?}"
        );
        assert_eq!(folder.read("DATERES"), ANSWER);
    }
}

/// The system gives an error for it, but everything that came from the terminal was read.
#[test]
fn a_terminal_that_is_closed_ends_the_file() {
    let (mut keyboard, path) = new_terminal();
    let folder = Folder::new();
    let mut program = folder.command(LWDATX, &[("DD_DATEREQ", &path)]);
    let mut program = program.spawn().expect("the program starts");
    keyboard.write_all(REQUEST.as_bytes()).expect("a request");
    wait_until("the program has opened its files", || {
        locks_of(&program) > 0
    });
    wait_until("the program waits for more", || is_asleep(&program));
    sleep(Duration::from_millis(100)); // in case it slept before it read the request
    drop(keyboard);
    assert_eq!(program.wait().expect("the program ends").code(), Some(0));
    assert_eq!(folder.read("DATERES"), ANSWER);
}

/// A program in the background can't read from its terminal. If it ignores the signal for that, it gets an error.
#[test]
fn a_terminal_that_cannot_be_read_is_an_error() {
    let (mut keyboard, path) = new_terminal();
    keyboard.write_all(REQUEST.as_bytes()).expect("a request");
    let folder = Folder::new();
    let mut shell = folder.command("setsid", &[("DD_DATEREQ", &path)]);
    let in_the_background = "trap '' TTIN; set -m; \"$0\" > said & wait $!";
    shell.args(["--ctty", "--wait", "sh", "-c", in_the_background, LWDATX]);
    let terminal = OpenOptions::new().read(true).write(true).open(&path);
    let terminal = terminal.expect("the side for programs");
    let code = shell.stdin(terminal).status().expect("a shell").code();
    assert_eq!((code, folder.read("said")), (Some(16), stopped_with("30")));
}

/// A file in memory that is sealed against shrinking can be written, but not emptied.
#[test]
#[allow(unsafe_code)]
fn a_file_that_cannot_be_emptied_is_an_error() {
    unsafe extern "C" {
        fn memfd_create(name: *const c_char, flags: c_uint) -> c_int;
        fn fcntl(file: c_int, command: c_int, ...) -> c_int;
    }
    let (allow_sealing, add_seals, against_shrinking) = (2, 1033, 2);
    // SAFETY: the name ends with a zero, and nobody else knows the new file.
    let mut file = unsafe { File::from_raw_fd(memfd_create(c"sealed".as_ptr(), allow_sealing)) };
    file.write_all(ANSWER.as_bytes()).expect("a file in memory");
    // SAFETY: this only changes what the file allows.
    assert_eq!(
        unsafe { fcntl(file.as_raw_fd(), add_seals, against_shrinking) },
        0
    );

    let path = format!("/proc/self/fd/{}", file.as_raw_fd());
    let run = (Folder::new().with("DATEREQ", REQUEST)).run_with(LWDATX, &[("DD_DATERES", &path)]);
    assert_eq!((run.code(), run.said()), (16, stopped_with("30")));
}

#[test]
fn a_file_that_another_program_uses_is_locked() {
    let folder = Folder::new()
        .with("DATEREQ", REQUEST)
        .with("DATERES", ANSWER);
    let open = |name: &str| {
        let mut options = OpenOptions::new();
        let file = options.read(true).write(true).open(folder.0.join(name));
        file.expect("a file in the folder")
    };

    let requests = open("DATEREQ");
    lock(&requests, true).expect("a lock that excludes others");
    assert_eq!(folder.run(LWDATX).said(), stopped_with("61"));
    lock(&requests, false).expect("a lock for reading");
    assert_eq!(
        folder.run(LWDATX).said(),
        "",
        "two programs can read the same file"
    );

    let results = open("DATERES");
    lock(&results, false).expect("a lock for reading");
    assert_eq!(folder.run(LWDATX).said(), stopped_with("61"));
    assert_eq!(
        folder.read("DATERES"),
        ANSWER,
        "the old programs emptied a file before they asked for the lock"
    );
}

#[test]
fn a_file_that_is_only_read_cannot_be_locked_for_writing() {
    let folder = Folder::new().with("DATEREQ", REQUEST);
    let requests = File::open(folder.0.join("DATEREQ")).expect("the requests");
    let error = lock(&requests, true).expect_err("the system refuses it");
    assert_eq!(Status::of_lock(&error), Status::OTHER_ERROR);
}

#[test]
fn only_paths_that_start_with_dev_are_not_locked() {
    let folder = Folder::new().with("DATEREQ", REQUEST).with("DATERES", "");
    let path = folder.0.join("DATERES");
    let results = OpenOptions::new()
        .write(true)
        .open(&path)
        .expect("the results");
    lock(&results, true).expect("a lock that excludes others");
    for (start, said) in [("/dev/..", String::new()), ("//dev/..", stopped_with("61"))] {
        let path = format!("{start}{}", path.display());
        let run = folder.run_with(LWDATX, &[("DD_DATERES", &path)]);
        assert_eq!(run.said(), said, "{path}");
    }
}

#[test]
fn one_program_can_use_a_file_under_two_names() {
    let folder = Folder::new().with("DATEREQ", REQUEST);
    let run = folder.run_with(LWDATX, &[("DD_DATERES", "DATEREQ")]);
    assert_eq!((run.code(), run.said().as_str()), (0, ""));
    assert_eq!(
        folder.read("DATEREQ"),
        "",
        "opening the results has emptied it"
    );
}

#[test]
fn a_full_disk_is_a_file_error() {
    for requests in [1, 200] {
        let run = Folder::new()
            .with("DATEREQ", REQUEST.repeat(requests))
            .run_with(LWDATX, &[("DD_DATERES", "/dev/full")]);
        assert_eq!(
            (run.code(), run.said()),
            (16, stopped_with("34")),
            "{requests} requests"
        );
    }
}

/// 124 answers of 33 bytes fit into a block of 4,096 bytes.
#[test]
fn a_full_disk_shows_up_with_the_line_that_goes_past_a_block() {
    for (requests, status) in [(124, "09"), (125, "34")] {
        let run = Folder::new()
            .with("DATEREQ", REQUEST.repeat(requests) + "\x01\n")
            .run_with(LWDATX, &[("DD_DATERES", "/dev/full")]);
        assert_eq!(run.said(), stopped_with(status), "{requests} requests");
    }
}

#[test]
fn a_program_says_why_it_stops_before_it_writes_the_rest() {
    let run = Folder::new()
        .with("DATEREQ", REQUEST.to_string() + "\x01\n")
        .run_with(LWDATX, &[("DD_DATERES", "/dev/stdout")]);
    assert_eq!(run.said(), stopped_with("09") + ANSWER);
}

#[test]
fn a_terminal_gets_each_answer_at_once() {
    let (screen, path) = new_terminal();
    let folder = Folder::new();
    let files = [("DD_DATEREQ", "/dev/stdin"), ("DD_DATERES", path.as_str())];
    let mut command = folder.command("timeout", &files);
    command.args(["10", LWDATX]).stdin(Stdio::piped());
    let mut program = command.spawn().expect("the program starts");
    let mut input = program.stdin.take().expect("its input");
    input
        .write_all(REQUEST.as_bytes())
        .expect("it reads the request");
    let mut line = String::new();
    BufReader::new(screen)
        .read_line(&mut line)
        .expect("an answer before the input ends");
    assert_eq!(line.trim_end(), ANSWER.trim_end());
    drop(input);
    assert!(program.wait().expect("the program ends").success());
}

/// Some callers ignore broken pipes, for example services of systemd. Programs that they start do the same.
#[test]
fn a_caller_can_ignore_broken_pipes() {
    let folder = Folder::new().with("DATEREQ", REQUEST.repeat(10_000));
    let mut command = folder.command("sh", &[("DD_DATERES", "/dev/stderr")]);
    command.args(["-c", "trap '' PIPE; exec \"$0\"", LWDATX]);
    let mut child = (command
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn())
    .expect("the program starts");
    drop(child.stderr.take());
    let output = child.wait_with_output().expect("the program ends");
    assert_eq!(output.status.code(), Some(16));
    assert_eq!(String::from_utf8_lossy(&output.stdout), stopped_with("30"));
}

#[test]
fn a_program_ends_if_nobody_reads_its_results() {
    let folder = Folder::new().with("DATEREQ", REQUEST.repeat(10_000));
    let mut command = folder.command(LWDATX, &[("DD_DATERES", "/dev/stdout")]);
    let mut child = command
        .stdout(Stdio::piped())
        .spawn()
        .expect("the program starts");
    drop(child.stdout.take());
    let broken_pipe = 13;
    assert_eq!(
        child.wait().expect("the program ends").signal(),
        Some(broken_pipe)
    );
}

/// The old programs ignored every error at the end of a file.
#[test]
fn every_error_at_the_end_of_a_file_is_reported() {
    let folder = Folder::new().with("DATEREQ", REQUEST);
    let mut command = folder.command("sh", &[]);
    command.args(["-c", "trap '' XFSZ; exec prlimit --fsize=12 \"$0\"", LWDATX]);
    // The limit would also hit the file in which the coverage is measured.
    command.env("LLVM_PROFILE_FILE", "/dev/null");
    let run = Run(command.output().expect("the program starts"));
    assert_eq!((run.code(), run.said()), (16, stopped_with("30")));
    assert_eq!(folder.read("DATERES"), ANSWER[..12]);
}

/// On a network drive, for example, an error of a write can show up only when the file is closed.
#[test]
fn an_error_when_a_file_is_closed_is_reported() {
    let folder = Folder::new().with("DATEREQ", REQUEST);
    let library = closing_fails(&folder, "DATERES");
    let run = folder.run_with(LWDATX, &[("LD_PRELOAD", &library)]);
    assert_eq!((run.code(), run.said()), (16, stopped_with("30")));
}

/// The old programs gave a file free before they wrote its last block, so a second run could write into it.
#[test]
fn a_file_is_locked_until_everything_is_written() {
    let folder = Folder::new().with("DATEREQ", REQUEST).with("NOTHING", "");
    let mut first = WaitingRun::start(&folder, LWDATX, "DD_DATERES");
    assert!(folder.is_free("DATEREQ"), "what is read completely");

    let files = [("DD_DATEREQ", "NOTHING"), ("DD_DATERES", "PIPE")];
    let second = folder.run_with(LWDATX, &files);
    assert_eq!((second.code(), second.said()), (16, stopped_with("61")));
    assert_eq!(first.end(ANSWER), Some(0));
    assert_eq!(folder.run_with(LWDATX, &files).code(), 0);
}

/// Without these streams, the first files that the old programs opened took their place. Then their messages and the
/// warnings of GnuCOBOL got into the results.
#[test]
fn a_message_never_gets_into_a_file() {
    for closed in ["<&- >&-", "<&- 2>&-", ">&- 2>&-", "<&- >&- 2>&-"] {
        let folder = Folder::new().with("DATEREQ", REQUEST.to_string() + "\x01\n");
        let mut command = folder.command("sh", &[]);
        command.args(["-c", &format!("exec \"$0\" {closed}"), LWDATX]);
        let run = Run(command.output().expect("the program starts"));
        assert_eq!(run.code(), 16);
        assert_eq!(folder.read("DATERES"), ANSWER, "{closed}");
    }
}

#[test]
fn a_long_file_is_written_completely() {
    let (folder, _) = answer(REQUEST.repeat(1000));
    assert_eq!(folder.read("DATERES"), ANSWER.repeat(1000));
}
