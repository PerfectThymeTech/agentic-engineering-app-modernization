//! Files: names, lines, statuses and locks (FR-001 to FR-007).

mod common;

use common::Folder;
use std::fs::{File, OpenOptions};
use std::io::{Error, ErrorKind};
use water_billing::files::Status;
use water_billing::locks::lock;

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
        results.metadata().expect("its length").len(),
        0,
        "the program empties the file before it asks for the lock"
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

#[test]
fn a_long_file_is_written_completely() {
    let (folder, _) = answer(REQUEST.repeat(1000));
    assert_eq!(folder.read("DATERES"), ANSWER.repeat(1000));
}
