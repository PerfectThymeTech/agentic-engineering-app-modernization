//! Billing summary: lines, pages and totals (FR-030 to FR-038).

mod common;

use common::{Folder, Run, WaitingRun, closing_fails};

const LWSUMM: &str = env!("CARGO_BIN_EXE_lwsumm");

/// A bill of 56.18 for 27 cubic metres, with this class, balance before it and amount to pay.
fn bill(class: char, cubic_metres: u32, balance: &str, to_pay: &str) -> String {
    format!(
        "1000144004200001{class}A2024032820240418088{cubic_metres:06}\
         0001747000003503000000000000036800000000005618{balance:0>9}{to_pay:0>9}\n"
    )
}

fn summary(bills: &str) -> (Run, Vec<String>) {
    let folder = Folder::new().with("BILLS", bills);
    let run = folder.run(LWSUMM);
    (
        run,
        folder.read("REPORT").lines().map(str::to_string).collect(),
    )
}

#[test]
fn a_page_has_headings_a_line_for_each_bill_and_totals() {
    let (run, report) = summary(&(bill('H', 27, "125p", "4368") + &bill('B', 1000, "0", "123456")));
    assert_eq!((run.code(), run.said().as_str()), (0, ""));
    assert_eq!(
        report,
        [
            "LARKMOOR WATER COOPERATIVE - BILLING SUMMARY RUN 0042 OF 2024/03/28         PAGE   1",
            "ACCOUNT  BILL NO   C DAYS       M3     BILLED  BALANCE FWD   DUE DATE         TO PAY",
            "100014 4 004200001 H   88       27     56.18        12.50CR 2024/04/18        43.68",
            "100014 4 004200001 B   88    1,000     56.18         0.00   2024/04/18     1,234.56",
            "",
            "HOUSEHOLD        1 BILLS         27 M3       43.68",
            "BUSINESS         1 BILLS      1,000 M3    1,234.56",
            "TOTAL            2 BILLS      1,027 M3    1,278.24",
        ]
    );
}

#[test]
fn an_estimate_is_marked() {
    let estimate = bill('P', 27, "0", "1").replacen("PA", "PE", 1);
    let (_, report) = summary(&estimate);
    assert!(report[2].contains("       27E    56.18"), "{}", report[2]);
}

#[test]
fn a_new_page_starts_after_twenty_bills() {
    let (_, report) = summary(&bill('H', 1, "0", "1").repeat(41));
    let pages: Vec<_> = report
        .iter()
        .enumerate()
        .filter(|(_, line)| line.starts_with("LARKMOOR"))
        .map(|(number, line)| (number, &line[line.len() - 8..]))
        .collect();
    assert_eq!(pages, [(0, "PAGE   1"), (23, "PAGE   2"), (46, "PAGE   3")]);
    assert_eq!((report[22].as_str(), report[45].as_str()), ("", ""));
}

#[test]
fn page_numbers_and_the_number_of_bills_start_again_at_zero() {
    let (_, report) = summary(&bill('H', 0, "0", "0").repeat(100_001));
    let headings = report.iter().enumerate();
    let pages: Vec<_> = headings
        .filter(|(_, line)| line.starts_with("LARKMOOR"))
        .map(|(number, line)| {
            (
                report[number.saturating_sub(1)].is_empty(),
                &line[line.len() - 8..],
            )
        })
        .collect();
    assert_eq!(pages.len(), 5001);
    assert_eq!(
        pages[997..1002],
        [
            (true, "PAGE 998"),
            (true, "PAGE 999"),
            (false, "PAGE   0"),
            (false, "PAGE   1"),
            (true, "PAGE   2"),
        ],
        "without an empty line before the pages 0 and 1"
    );
    assert_eq!(
        report.last().map(String::as_str),
        Some("TOTAL            1 BILLS          0 M3        0.00")
    );
}

#[test]
fn exactly_100_000_bills_count_as_none() {
    let bills = bill('H', 0, "0", "0").repeat(100_000);
    assert_eq!(
        summary(&bills).1.last().map(String::as_str),
        Some("NO BILLS")
    );
    let (_, report) = summary(&(bills + &bill('B', 5, "0", "1")));
    assert_eq!(
        report[report.len() - 3..],
        [
            "",
            "BUSINESS         1 BILLS          5 M3        0.01",
            "TOTAL            1 BILLS          5 M3        0.01"
        ]
    );
}

#[test]
fn the_bills_are_free_while_the_last_lines_are_written() {
    let folder = Folder::new().with("BILLS", bill('H', 27, "0", "1"));
    let mut run = WaitingRun::start(&folder, LWSUMM, "DD_REPORT");
    assert!(folder.is_free("BILLS"));
    assert!(!folder.is_free("PIPE"));
    let last_line = "TOTAL            1 BILLS         27 M3        0.01\n";
    assert_eq!(run.end(last_line), Some(0));
}

#[test]
fn bills_of_an_unknown_class_are_in_no_total() {
    let (run, report) = summary(&bill('X', 27, "0", "4368"));
    assert_eq!((run.code(), report[3].as_str()), (0, "NO BILLS"));
    let (_, report) = summary("");
    assert_eq!(report, ["NO BILLS"]);
}

#[test]
fn an_amount_that_does_not_fit_is_left_out() {
    for (amounts, code, total) in [
        (
            &["99999998", "1"][..],
            0,
            "2 BILLS          2 M3  999,999.99",
        ),
        (&["99999999", "1"], 8, "2 BILLS          2 M3  999,999.99"),
        (
            &["99999000", "1000", "999"],
            8,
            "3 BILLS          3 M3  999,999.99",
        ),
        (&["100000000"], 8, "1 BILLS          1 M3        0.00"),
        (&["9999999y", "q"], 8, "2 BILLS          2 M3  999,999.99"),
    ] {
        let bills: String = amounts
            .iter()
            .map(|amount| bill('H', 1, "0", amount))
            .collect();
        let (run, report) = summary(&bills);
        let said = if code == 8 {
            "LWSUMM  TOTAL TOO LARGE, REPORT INCOMPLETE\n"
        } else {
            ""
        };
        assert_eq!(
            (run.code(), run.said().as_str()),
            (code, said),
            "{amounts:?}"
        );
        assert!(
            report.last().is_some_and(|line| line.ends_with(total)),
            "{amounts:?}: {report:?}"
        );
    }
}

#[test]
fn a_consumption_that_is_too_large_loses_its_first_digit() {
    let (run, report) = summary(&bill('H', 999_999, "0", "0").repeat(11));
    assert_eq!(run.code(), 0);
    assert_eq!(
        report[14],
        "HOUSEHOLD       11 BILLS    999,989 M3        0.00"
    );
}

#[test]
fn a_file_error_names_the_file() {
    for (variable, path, status) in [
        ("DD_BILLS", "missing", "BILLS    STATUS 35"),
        ("DD_REPORT", ".", "REPORT   STATUS 37"),
    ] {
        let run = Folder::new()
            .with("BILLS", "")
            .run_with(LWSUMM, &[(variable, path)]);
        assert_eq!(
            (run.code(), run.said()),
            (16, format!("LWSUMM  FILE {status}\n"))
        );
    }
}

#[test]
fn a_full_disk_is_a_file_error() {
    for bills in [1, 60] {
        let run = Folder::new()
            .with("BILLS", bill('H', 27, "0", "5618").repeat(bills))
            .run_with(LWSUMM, &[("DD_REPORT", "/dev/full")]);
        assert_eq!(
            (run.code(), run.said().as_str()),
            (16, "LWSUMM  FILE REPORT   STATUS 34\n"),
            "{bills} bills"
        );
    }
}

#[test]
fn an_error_when_the_report_is_closed_is_reported() {
    let folder = Folder::new().with("BILLS", bill('H', 27, "0", "1"));
    let library = closing_fails(&folder, "REPORT");
    let run = folder.run_with(LWSUMM, &[("LD_PRELOAD", &library)]);
    assert_eq!(
        (run.code(), run.said().as_str()),
        (16, "LWSUMM  FILE REPORT   STATUS 30\n")
    );
}
