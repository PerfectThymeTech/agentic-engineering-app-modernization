//! Billing run: records, checks, charges and what it writes (FR-040 to FR-075).
//!
//! The expected amounts follow from the billing rules and are easy to check by hand.

mod common;

use common::{Folder, Run, WaitingRun, closing_fails, locks_of, reading_fails, wait_until};
use std::io::Write;
use std::process::Stdio;
use std::slice::from_ref;
use std::thread::sleep;
use std::time::Duration;
use water_billing::fields::Packed;

const LWBILL: &str = env!("CARGO_BIN_EXE_lwbill");
const PARAMETERS: &str = "202403280042\n";

/// Numbers with a correct check digit, in ascending order.
const NUMBERS: [&str; 12] = [
    "1000004", "1000373", "1000748", "1001116", "1001485", "1001868", "1002228", "1002597",
    "1002961", "1003348", "1003704", "1004077",
];

/// A customer, by default an active household that was last read 10 days before `READ`.
#[derive(Clone)]
struct Account {
    number: Vec<u8>,
    class: char,
    status: char,
    support: char,
    connected: &'static str,
    last_date: &'static str,
    last_reading: &'static str,
    average: i64,
    balance: i64,
    charges_of_the_year: i64,
    bills: i16,
}

impl Default for Account {
    fn default() -> Self {
        Self {
            number: NUMBERS[0].into(),
            class: 'H',
            status: 'A',
            support: ' ',
            connected: "120614",
            last_date: "20240316",
            last_reading: "001000",
            average: 0,
            balance: 0,
            charges_of_the_year: 0,
            bills: 1,
        }
    }
}

impl Account {
    fn numbered(self, index: usize) -> Self {
        let number = NUMBERS[index].into();
        Self { number, ..self }
    }

    fn record(&self) -> Vec<u8> {
        let text = format!(
            "{:24}{}{}{}{}{}{}",
            "M. EXAMPLE",
            self.class,
            self.status,
            self.support,
            self.connected,
            self.last_date,
            self.last_reading
        );
        [
            self.number.as_slice(),
            text.as_bytes(),
            &Packed::<4>::new(self.average).bytes(),
            &Packed::<5>::new(self.balance).bytes(),
            &Packed::<5>::new(self.charges_of_the_year).bytes(),
            &self.bills.to_be_bytes(),
            b"UNUSED\x00\x01\x02\xFF",
        ]
        .concat()
    }
}

/// A tariff for households from 2023, with rates in 1/10,000 and the first block for 90 days.
fn tariff(daily: u32, block: u32, first: u32, second: u32, vat: u32) -> String {
    format!("H20230101{daily:06}{block:05}{first:05}{second:05}{vat:04}\n")
}

/// Everything is free.
fn free() -> String {
    tariff(0, 0, 0, 0, 0)
}

/// A line of BILLS, in cents and cubic metres.
#[derive(Debug, PartialEq, Eq)]
struct Bill {
    account: String,
    due: String,
    days: i64,
    consumption: i64,
    standing: i64,
    volume: i64,
    rebate: i64,
    vat: i64,
    late: i64,
    total: i64,
    to_pay: i64,
}

impl Bill {
    fn parse(line: &str) -> Self {
        let number = |from, to| line[from..to].parse::<i64>().expect("a number");
        Self {
            account: line[..7].to_string(),
            due: line[26..34].to_string(),
            days: number(34, 37),
            consumption: number(37, 43),
            standing: number(43, 50),
            volume: number(50, 59),
            rebate: number(59, 66),
            vat: number(66, 75),
            late: number(75, 82),
            total: number(82, 89),
            to_pay: number(98, 107),
        }
    }
}

/// A customer after the run.
struct Updated(Vec<u8>);

impl Updated {
    fn text(&self, from: usize, to: usize) -> String {
        String::from_utf8_lossy(&self.0[from..to]).into_owned()
    }

    fn average(&self) -> i64 {
        Packed::<4>::from_bytes(self.0[54..58].try_into().expect("four bytes")).value()
    }

    fn balance(&self) -> i64 {
        Packed::<5>::from_bytes(self.0[58..63].try_into().expect("five bytes")).value()
    }

    fn charges_of_the_year(&self) -> i64 {
        Packed::<5>::from_bytes(self.0[63..68].try_into().expect("five bytes")).value()
    }

    fn bills(&self) -> i16 {
        i16::from_be_bytes([self.0[68], self.0[69]])
    }
}

struct Outcome {
    run: Run,
    bills: Vec<Bill>,
    exceptions: Vec<String>,
    customers: Vec<Updated>,
}

fn files(tariffs: &str, customers: &[Account], transactions: impl AsRef<[u8]>) -> Folder {
    let customers: Vec<u8> = customers.iter().flat_map(Account::record).collect();
    Folder::new()
        .with("PARMIN", PARAMETERS)
        .with("TARIFF", tariffs)
        .with("CUSTIN", customers)
        .with("TRANIN", transactions)
}

fn run(folder: &Folder) -> Outcome {
    let run = folder.run(LWBILL);
    let lines = |name: &str| -> Vec<String> {
        String::from_utf8_lossy(&folder.read_bytes(name))
            .lines()
            .map(str::to_string)
            .collect()
    };
    Outcome {
        run,
        bills: lines("BILLS")
            .iter()
            .map(|line| Bill::parse(line))
            .collect(),
        exceptions: lines("EXCEPT"),
        customers: folder
            .read_bytes("CUSTOUT")
            .chunks(80)
            .map(|record| Updated(record.to_vec()))
            .collect(),
    }
}

/// A reading on 26 March 2024.
fn reading(meter: &str) -> String {
    format!("R20240326A{meter}")
}

/// Bills one account for each row: the customer and its transactions without the account number.
fn bill<const ROWS: usize>(tariffs: &str, rows: [(Account, String); ROWS]) -> Outcome {
    let mut customers = Vec::new();
    let mut transactions = String::new();
    for (index, (customer, entries)) in rows.into_iter().enumerate() {
        customers.push(customer.numbered(index));
        for entry in entries.lines() {
            transactions += &format!("{}{entry}\n", NUMBERS[index]);
        }
    }
    run(&files(tariffs, &customers, transactions))
}

/// The code of each exception.
fn codes(outcome: &Outcome) -> Vec<&str> {
    outcome.exceptions.iter().map(|line| &line[8..11]).collect()
}

#[test]
fn a_run_writes_bills_exceptions_and_the_new_customer_master() {
    let customers = [
        Account {
            support: 'Y',
            average: 31,
            balance: 1000,
            charges_of_the_year: 500,
            last_date: "20240101",
            ..Account::default()
        },
        Account::default().numbered(1),
    ];
    let transactions = format!("{0}P20240320000001234D\n{0}R20240326A001031\n", NUMBERS[0]);
    let folder = files(
        &tariff(1985, 30, 29750, 42500, 700),
        &customers,
        transactions,
    );
    let run = folder.run(LWBILL);

    // 85 days: 16.87, 28 m3 at 2.975 = 83.30 and 3 m3 at 4.25 = 12.75, 15 % = 14.40, 7 % of 98.52 = 6.90.
    assert_eq!(
        folder.read("BILLS"),
        "1000004004200001HA20240328202404180850000310001687000009605000144000000069000000000010542000000234\
         000010308\n"
            .replace("000000234", "00000023t")
    );
    assert_eq!(
        folder.read("EXCEPT"),
        "1000373 W43 NO READING, ACCOUNT NOT BILLED\n"
    );
    assert_eq!(
        run.said(),
        "LWBILL  RUN 0042 OF 20240328\n\
         CUSTOMERS READ               2\n\
         TRANSACTIONS READ            2\n\
         BILLS WRITTEN                1\n\
         EXCEPTIONS WRITTEN           1\n\
         PAYMENTS                12.34 \n\
         BILLED                 105.42 \n"
    );
    assert_eq!(run.code(), 4);

    let billed = Account {
        last_date: "20240326",
        last_reading: "001031",
        average: 32, // (3 * 0.31 + 31 / 85) / 4
        balance: 10308,
        charges_of_the_year: 11042,
        bills: 2,
        ..customers[0].clone()
    };
    assert_eq!(
        folder.read_bytes("CUSTOUT"),
        [billed.record(), customers[1].record()].concat()
    );
}

#[test]
fn a_run_without_exceptions_ends_with_code_0() {
    let outcome = bill(&free(), [(Account::default(), reading("001000"))]);
    assert_eq!((outcome.run.code(), outcome.exceptions.len()), (0, 0));
}

#[test]
fn a_parameter_record_has_a_date_and_a_number() {
    let not_valid = "LWBILL  PARAMETER RECORD NOT VALID\n";
    for (parameters, said) in [
        ("202302290042\n", not_valid),
        ("20240328004\n", not_valid),
        ("", "LWBILL  FILE PARMIN   STATUS 10\n"),
        ("2024032800421\n", "LWBILL  FILE PARMIN   STATUS 06\n"),
    ] {
        let run = Folder::new().with("PARMIN", parameters).run(LWBILL);
        assert_eq!(
            (run.code(), run.said().as_str()),
            (16, said),
            "{parameters:?}"
        );
    }
}

#[test]
fn a_parameter_file_that_cannot_be_read_counts_as_empty() {
    let run = Folder::new().run_with(LWBILL, &[("DD_PARMIN", "/proc/self/mem")]);
    let said = "LWBILL  FILE PARMIN   STATUS 10\n";
    assert_eq!((run.code(), run.said().as_str()), (16, said));
}

#[test]
fn a_file_error_names_the_file() {
    for (variable, path, said) in [
        ("DD_PARMIN", "missing", "PARMIN   STATUS 35"),
        ("DD_TARIFF", "missing", "TARIFF   STATUS 35"),
        ("DD_CUSTIN", "missing", "CUSTIN   STATUS 35"),
        ("DD_TRANIN", "missing", "TRANIN   STATUS 35"),
        ("DD_CUSTIN", ".", "CUSTIN   STATUS 30"),
        ("DD_CUSTOUT", ".", "CUSTOUT  STATUS 37"),
        ("DD_BILLS", ".", "BILLS    STATUS 37"),
        ("DD_EXCEPT", ".", "EXCEPT   STATUS 37"),
        ("DD_CUSTOUT", "/dev/full", "CUSTOUT  STATUS 34"),
        ("DD_BILLS", "/dev/full", "BILLS    STATUS 34"),
        ("DD_EXCEPT", "/dev/full", "EXCEPT   STATUS 34"),
    ] {
        let customers = [Account::default(), Account::default().numbered(1)];
        let folder = files(
            &free(),
            &customers,
            NUMBERS[0].to_string() + &reading("001000"),
        );
        let run = folder.run_with(LWBILL, &[(variable, path)]);
        assert_eq!(
            (run.code(), run.said()),
            (16, format!("LWBILL  FILE {said}\n")),
            "{variable}={path}"
        );
    }
}

#[test]
fn a_full_disk_stops_the_run_when_a_block_is_written() {
    // 4,096 bytes are about 100 exceptions, and the file is written in blocks of that size.
    let transactions = format!("{}X\n", NUMBERS[0]).repeat(200) + "not valid\x01\n";
    let run = files(&free(), &[], transactions).run_with(LWBILL, &[("DD_EXCEPT", "/dev/full")]);
    assert_eq!(
        (run.code(), run.said().as_str()),
        (16, "LWBILL  FILE EXCEPT   STATUS 34\n"),
        "the run doesn't get to the last line"
    );
}

#[test]
fn a_customer_file_that_is_cut_off_is_a_file_error() {
    let complete = Account::default().record();
    let cut_off = &Account::default().numbered(1).record()[..60];
    let folder = files(&free(), &[], "").with("CUSTIN", [complete.as_slice(), cut_off].concat());
    let run = folder.run(LWBILL);
    assert_eq!(
        (run.code(), run.said().as_str()),
        (16, "LWBILL  FILE CUSTIN   STATUS 04\n")
    );
    assert_eq!(folder.read_bytes("CUSTOUT"), complete);
}

#[test]
fn an_error_when_a_file_is_closed_is_reported() {
    for (file, said) in [
        ("CUSTOUT", "LWBILL  FILE CUSTOUT  STATUS 30\n"),
        ("BILLS", "LWBILL  FILE BILLS    STATUS 30\n"),
        ("EXCEPT", "LWBILL  FILE EXCEPT   STATUS 30\n"),
    ] {
        let folder = files(&free(), &[Account::default()], "");
        let library = closing_fails(&folder, file);
        let run = folder.run_with(LWBILL, &[("LD_PRELOAD", &library)]);
        assert_eq!((run.code(), run.said().as_str()), (16, said));
    }
}

#[test]
fn a_message_about_a_file_comes_before_the_rest_of_the_others() {
    let customers = [Account::default(), Account::default().numbered(1)];
    let folder = files(
        &free(),
        &customers,
        NUMBERS[0].to_string() + &reading("001000"),
    );
    let outputs = [("DD_BILLS", "/dev/full"), ("DD_EXCEPT", "/dev/stdout")];
    let run = folder.run_with(LWBILL, &outputs);
    let exception = format!("{} W43 NO READING, ACCOUNT NOT BILLED\n", NUMBERS[1]);
    assert_eq!(
        (run.code(), run.said()),
        (16, format!("LWBILL  FILE BILLS    STATUS 34\n{exception}"))
    );
}

#[test]
fn a_customer_that_does_not_fit_is_an_error() {
    let customers: Vec<_> = (0..25_001)
        .map(|number| Account {
            number: format!("{number:07}").into(),
            ..Account::default()
        })
        .collect();
    let folder = files(&free(), &customers, "");
    // The limit leaves room for the other files, and for a part of the last customer. Another attempt to write the rest
    // of it would end the program by a signal.
    let limit = 25_000 * 80 + 60;
    let mut command = folder.command("prlimit", &[]);
    command.args([&format!("--fsize={limit}"), LWBILL]);
    let run = Run(command.output().expect("the program starts"));
    assert_eq!(
        (run.code(), run.said().as_str()),
        (16, "LWBILL  FILE CUSTOUT  STATUS 30\n")
    );
    assert_eq!(folder.read_bytes("CUSTOUT").len(), limit);
}

#[test]
fn input_files_are_free_while_the_last_lines_are_written() {
    let folder = files(&free(), &[Account::default()], "");
    let mut run = WaitingRun::start(&folder, LWBILL, "DD_EXCEPT");
    for file in ["PARMIN", "TARIFF", "CUSTIN", "TRANIN", "CUSTOUT", "BILLS"] {
        assert!(folder.is_free(file), "{file}");
    }
    assert!(!folder.is_free("PIPE"));
    let last_line = format!("{} W43 NO READING, ACCOUNT NOT BILLED\n", NUMBERS[0]);
    assert_eq!(run.end(&last_line), Some(4));
}

#[test]
fn files_are_locked_during_the_run() {
    let folder = files(&free(), &[], "");
    let mut command = folder.command(LWBILL, &[("DD_CUSTIN", "/dev/stdin")]);
    command.stdin(Stdio::piped()).stdout(Stdio::null());
    let mut program = command.spawn().expect("the program starts");
    let files = ["TRANIN", "CUSTOUT", "BILLS", "EXCEPT"];
    wait_until("the program locks its files", || {
        locks_of(&program) == files.len()
    });
    for file in files {
        assert!(!folder.is_free(file), "{file}");
    }
    for file in ["PARMIN", "TARIFF"] {
        assert!(folder.is_free(file), "{file} is read completely before");
    }
    drop(program.stdin.take());
    assert_eq!(program.wait().expect("the program ends").code(), Some(0));
}

/// The old program took each part for a record, and completed it with the data of the member before it.
#[test]
fn a_pipe_can_deliver_a_customer_in_parts() {
    let customers = [Account::default(), Account::default().numbered(1)];
    let records: Vec<u8> = customers.iter().flat_map(Account::record).collect();
    let folder = files(&free(), &[], "");
    let mut command = folder.command(LWBILL, &[("DD_CUSTIN", "/dev/stdin")]);
    command.stdin(Stdio::piped()).stdout(Stdio::null());
    let mut child = command.spawn().expect("the program starts");
    let mut pipe = child.stdin.take().expect("its input");
    for part in records.chunks(50) {
        pipe.write_all(part).expect("it reads the part");
        sleep(Duration::from_millis(50));
    }
    drop(pipe);
    assert_eq!(child.wait().expect("the program ends").code(), Some(4));
    assert_eq!(folder.read_bytes("CUSTOUT"), records);
}

#[test]
fn account_numbers_ascend() {
    let damaged = b"\xFF\xFF\xFF\xFF\xFF\xFF\xFF";
    let account = |number: &[u8]| Account {
        number: number.to_vec(),
        ..Account::default()
    };
    let entry = |number: &[u8]| [number, b"X\n"].concat();
    let (one, two) = (NUMBERS[0].as_bytes(), NUMBERS[1].as_bytes());
    let none: &[&[u8]] = &[];
    for (customers, transactions, file, previous, written) in [
        (&[two, one][..], none, "CUSTIN", two, 1),
        (&[one, one], none, "CUSTIN", one, 1),
        (&[one, two], &[two, one][..], "TRANIN", two, 1),
        (&[damaged, one], none, "CUSTIN", damaged, 1),
        (&[damaged, damaged], none, "CUSTIN", damaged, 1),
        (&[one], &[damaged, one], "TRANIN", damaged, 1),
    ] {
        let customers: Vec<_> = customers.iter().map(|number| account(number)).collect();
        let transactions: Vec<_> = transactions
            .iter()
            .flat_map(|number| entry(number))
            .collect();
        let folder = files(&free(), &customers, transactions);
        let run = folder.run(LWBILL);
        let previous = String::from_utf8_lossy(previous);
        assert_eq!(
            (run.code(), run.said()),
            (
                12,
                format!("LWBILL  FILE {file}   OUT OF SEQUENCE AFTER {previous}\n")
            )
        );
        assert_eq!(folder.read_bytes("CUSTOUT").len(), 80 * written);
    }
}

#[test]
fn the_highest_account_number_is_not_the_end_of_a_file() {
    let damaged = Account {
        number: vec![0xFF; 7],
        ..Account::default()
    };
    let entry = [damaged.number.as_slice(), b"X\n"].concat();
    for (customers, codes_expected) in [
        (&[Account::default()][..], &["W43", "E41", "E41"][..]),
        (&[damaged], &["E01", "E42", "E42"]),
    ] {
        let outcome = run(&files(&free(), customers, entry.repeat(2)));
        let codes: Vec<_> = outcome
            .exceptions
            .iter()
            .map(|line| line.split(' ').nth(1).expect("a code"))
            .collect();
        assert_eq!((outcome.run.code(), codes.as_slice()), (4, codes_expected));
        assert_eq!(outcome.customers.len(), 1);
    }
}

#[test]
fn a_customer_in_error_is_copied_and_its_transactions_are_not_applied() {
    let default = Account::default;
    for (customer, code) in [
        (
            Account {
                number: "1000005".into(),
                ..default()
            },
            "E01",
        ),
        (
            Account {
                number: "100000 ".into(),
                class: 'X',
                ..default()
            },
            "E01",
        ),
        (
            Account {
                class: 'X',
                status: 'X',
                ..default()
            },
            "E02",
        ),
        (
            Account {
                status: 'X',
                connected: "120631",
                ..default()
            },
            "E03",
        ),
        (
            Account {
                connected: "120631",
                ..default()
            },
            "E04",
        ),
    ] {
        let number = String::from_utf8(customer.number.clone()).expect("text");
        let transactions = format!(
            "{number}{}\n{number}P20240326000000100D\n",
            reading("001000")
        );
        let outcome = run(&files(&free(), from_ref(&customer), transactions));
        assert_eq!(codes(&outcome), [code, "E42", "E42"]);
        assert_eq!(outcome.customers[0].0, customer.record());
    }
}

#[test]
fn check_digits_from_0_to_9_are_possible() {
    let customers = ["1000020", "1000039"].map(|number| Account {
        number: number.into(),
        ..Account::default()
    });
    for customer in customers {
        let outcome = run(&files(&free(), &[customer], ""));
        assert_eq!(codes(&outcome), ["W43"]);
    }
}

#[test]
fn a_transaction_in_error_is_left_out() {
    for (entry, code) in [
        ("X20240326A001031", "E12"),
        ("R20240230A001031", "E13"),
        ("R20240329A001031", "E14"),
        ("R20240326X001031", "E15"),
        ("R20240326A00103", "E16"),
        ("W20240326", "E12"),
        ("P2024032600000010AD", "E17"),
        ("P20240326000000000D", "E17"),
        ("P2024032600000000 D", "E17"),
        ("P2024032600000000pD", "E17"),
    ] {
        let outcome = bill(&free(), [(Account::default(), entry.to_string())]);
        assert_eq!(codes(&outcome), [code, "W43"], "{entry}");
    }
}

#[test]
fn payments_come_off_the_balance() {
    let account = Account {
        balance: 1000,
        ..Account::default()
    };
    let payment = |amount: &str| format!("P20240328{amount}D\n");
    let outcome = bill(
        &free(),
        [
            (
                account.clone(),
                payment("000000300") + &payment("000000200"),
            ),
            (account.clone(), payment("00000030p")),
            (
                Account {
                    status: 'C',
                    ..account.clone()
                },
                payment("000001200"),
            ),
        ],
    );
    let balances: Vec<_> = outcome.customers.iter().map(Updated::balance).collect();
    assert_eq!(balances, [500, 1300, -200]);
    assert_eq!(
        codes(&outcome),
        ["W43", "W43"],
        "a closed account needs no reading"
    );
}

#[test]
fn a_closed_account_with_a_reading_is_an_exception() {
    let closed = Account {
        status: 'C',
        ..Account::default()
    };
    let outcome = bill(&free(), [(closed, reading("001031"))]);
    assert_eq!((codes(&outcome), outcome.bills.len()), (vec!["E44"], 0));
}

#[test]
fn the_last_valid_reading_counts() {
    let entries = reading("001010") + "\n" + &reading("001020") + "\n" + &reading("00103X");
    let outcome = bill(&free(), [(Account::default(), entries)]);
    assert_eq!(codes(&outcome), ["E16"]);
    assert_eq!(outcome.bills[0].consumption, 20);
}

#[test]
fn a_period_has_1_to_366_days() {
    let last = |last_date| Account {
        last_date,
        ..Account::default()
    };
    let connected = |connected| Account {
        connected,
        ..last("00000000")
    };
    let read = || reading("001000");
    let outcome = bill(
        &free(),
        [
            (last("20240326"), read()),
            (last("20240325"), read()),
            (last("20230326"), read()),
            (last("20230325"), read()),
            (last("20230230"), read()),
            (connected("240316"), read()),
        ],
    );
    let days: Vec<_> = outcome.bills.iter().map(|bill| bill.days).collect();
    assert_eq!(days, [1, 366, 10]);
    assert_eq!(codes(&outcome), ["E21", "E22", "E21"]);
}

#[test]
fn the_latest_tariff_that_is_in_force_counts() {
    let day = |class: char, from: &str, charge: u32| format!("{class}{from}{charge:06}{:019}\n", 0);
    let tariffs = [
        "* A COMMENT\n".to_string(),
        day('H', "20240201", 2000),
        day('H', "20240301", 3000),
        day('H', "20240301", 4000),
        day('H', "20240327", 5000),
        day('H', "00000000", 6000),
        day('B', "20240302", 7000),
    ]
    .concat();
    let business = |class| Account {
        class,
        ..Account::default()
    };
    let outcome = bill(
        &tariffs,
        [
            (Account::default(), reading("001000")),
            (business('B'), reading("001000")),
            (business('P'), reading("001000")),
            (
                Account {
                    last_date: "20240101",
                    ..Account::default()
                },
                "R20240131A001000".into(),
            ),
        ],
    );
    let charges: Vec<_> = outcome.bills.iter().map(|bill| bill.standing).collect();
    assert_eq!(charges, [300, 700]);
    assert_eq!(codes(&outcome), ["E23", "E23"]);
}

#[test]
fn there_are_at_most_twenty_tariffs() {
    for (lines, said) in [
        (free().repeat(21), "LWBILL  TOO MANY TARIFFS\n"),
        (
            free().repeat(21) + "a line that is longer than a tariff\n",
            "LWBILL  FILE TARIFF   STATUS 06\n",
        ),
    ] {
        let run = files(&lines, &[], "").run(LWBILL);
        assert_eq!((run.code(), run.said().as_str()), (16, said));
    }
    let run = files(&(free().repeat(20) + "*\n"), &[], "").run(LWBILL);
    assert_eq!(run.code(), 0);
}

/// The old program took the error for the end of the file.
#[test]
fn a_tariff_file_that_cannot_be_read_to_its_end_is_an_error() {
    for (tariffs, said) in [
        (20, "LWBILL  FILE TARIFF   STATUS 30\n"),
        (21, "LWBILL  TOO MANY TARIFFS\n"),
    ] {
        let folder = files(&free().repeat(tariffs), &[], "");
        let library = reading_fails(&folder, "TARIFF");
        let run = folder.run_with(LWBILL, &[("LD_PRELOAD", &library)]);
        assert_eq!((run.code(), run.said().as_str()), (16, said));
    }
}

#[test]
fn consumption_depends_on_the_kind_of_reading() {
    let last = |last_reading| Account {
        last_reading,
        average: 155,
        ..Account::default()
    };
    let outcome = bill(
        &free(),
        [
            (last("001000"), "R20240326A001000".into()),
            (last("001000"), "R20240326A000999".into()),
            (last("999990"), "R20240326W000005".into()),
            (last("001000"), "R20240326W001000".into()),
            (last("999990"), "R20240326E".into()),
        ],
    );
    let consumption: Vec<_> = outcome.bills.iter().map(|bill| bill.consumption).collect();
    assert_eq!(consumption, [0, 15, 15], "1.55 for 10 days is cut off");
    assert_eq!(codes(&outcome), ["E24", "E24"]);
    let new: Vec<_> = outcome
        .customers
        .iter()
        .map(|customer| (customer.text(48, 54), customer.average()))
        .collect();
    let expected = [
        ("001000", 116),
        ("001000", 155),
        ("000005", 154),
        ("001000", 155),
        ("000005", 155),
    ];
    assert_eq!(
        new,
        expected.map(|(reading, average)| (reading.to_string(), average))
    );
}

#[test]
fn founding_members_pay_95_percent_of_the_standing_charge() {
    let rows = [('H', "891231"), ('H', "900101"), ('B', "891231")];
    let tariffs = tariff(1995, 0, 0, 0, 0);
    let outcome = bill(
        &(tariffs.clone() + &tariffs.replacen('H', "B", 1)),
        rows.map(|(class, connected)| {
            (
                Account {
                    class,
                    connected,
                    ..Account::default()
                },
                reading("001000"),
            )
        }),
    );
    let charges: Vec<_> = outcome.bills.iter().map(|bill| bill.standing).collect();
    assert_eq!(
        charges,
        [190, 200, 200],
        "1.995 is rounded first, and then 1.90 is exact"
    );
}

#[test]
fn each_block_has_its_rate_and_is_rounded_on_its_own() {
    // For 10 days, 17 m3 in 90 days are 1 m3.
    let outcome = bill(
        &tariff(0, 17, 50, 150, 0),
        ["001000", "001001", "001002", "001003"].map(|meter| (Account::default(), reading(meter))),
    );
    let charges: Vec<_> = outcome.bills.iter().map(|bill| bill.volume).collect();
    assert_eq!(
        charges,
        [0, 1, 3, 4],
        "0.005 is 0.01, 0.015 is 0.02, and 0.03 is exact"
    );
}

#[test]
fn the_support_scheme_gives_a_rebate_before_vat() {
    // 1.00 for each m3, and 7 % VAT.
    let supported = |support, meter| {
        (
            Account {
                support,
                ..Account::default()
            },
            reading(meter),
        )
    };
    let outcome = bill(
        &tariff(0, 99999, 10000, 10000, 700),
        [
            supported('Y', "001001"),
            supported('N', "001001"),
            supported('Y', "001199"),
            supported('Y', "001201"),
        ],
    );
    let amounts: Vec<_> = outcome
        .bills
        .iter()
        .map(|bill| (bill.rebate, bill.vat, bill.total))
        .collect();
    assert_eq!(
        amounts,
        [
            (15, 6, 91),
            (0, 7, 107),
            (2985, 1184, 18099),
            (3000, 1197, 18297)
        ]
    );
}

#[test]
fn a_debt_of_more_than_5_has_a_late_payment_charge() {
    let debts = [
        (500, ' '),
        (501, ' '),
        (6733, ' '),
        (6734, ' '),
        (20_000, ' '),
        (501, 'Y'),
        (13_466, 'Y'),
        (20_000, 'Y'),
    ];
    let outcome = bill(
        &free(),
        debts.map(|(balance, support)| {
            (
                Account {
                    balance,
                    support,
                    ..Account::default()
                },
                reading("001000"),
            )
        }),
    );
    let charges: Vec<_> = outcome.bills.iter().map(|bill| bill.late).collect();
    assert_eq!(charges, [0, 100, 100, 101, 300, 100, 100, 150]);
}

#[test]
fn a_bill_has_at_most_five_digits_before_the_point() {
    // 0.10 for each m3.
    let empty_meter = Account {
        last_reading: "000000",
        balance: 300,
        ..Account::default()
    };
    for (daily, total, codes_expected) in [(90, Some(9_999_999), vec![]), (100, None, vec!["E31"])]
    {
        let outcome = bill(
            &tariff(daily, 99999, 1000, 1000, 0),
            [(empty_meter.clone(), reading("999999"))],
        );
        assert_eq!(outcome.bills.first().map(|bill| bill.total), total);
        assert_eq!(codes(&outcome), codes_expected);
        assert_eq!(outcome.customers[0].balance(), 300 + total.unwrap_or(0));
    }
}

#[test]
fn a_bill_is_due_on_a_working_day() {
    let due = |class| {
        let account = Account {
            class,
            last_date: "20231205",
            ..Account::default()
        };
        let folder = files(
            &(free() + &free().replacen('H', "B", 1)),
            &[account],
            NUMBERS[0].to_string() + "R20231210A001000\n",
        );
        let outcome = run(&folder.with("PARMIN", "202312110042\n"));
        outcome.bills[0].due.clone()
    };
    assert_eq!(due('B'), "20231227", "14 days lead to Christmas");
    assert_eq!(due('H'), "20240102", "21 days lead to New Year");
}

#[test]
fn a_credit_is_used_up_before_there_is_something_to_pay() {
    // 31.00 for 31 m3.
    let outcome = bill(
        &tariff(0, 99999, 10000, 10000, 0),
        [-3101, -3100, -3099].map(|balance| {
            (
                Account {
                    balance,
                    ..Account::default()
                },
                reading("001031"),
            )
        }),
    );
    let amounts: Vec<_> = outcome.bills.iter().map(|bill| bill.to_pay).collect();
    let balances: Vec<_> = outcome.customers.iter().map(Updated::balance).collect();
    assert_eq!((amounts, balances), (vec![0, 0, 1], vec![-1, 0, 1]));
}

#[test]
fn the_charges_of_the_year_start_again_with_the_first_reading_of_a_year() {
    let outcome = bill(
        &tariff(0, 99999, 10000, 10000, 0),
        ["20231229", "20240102"].map(|last_date| {
            (
                Account {
                    last_date,
                    charges_of_the_year: 500,
                    ..Account::default()
                },
                reading("001001"),
            )
        }),
    );
    let charges: Vec<_> = outcome
        .customers
        .iter()
        .map(Updated::charges_of_the_year)
        .collect();
    assert_eq!(charges, [100, 600]);
    assert!(
        outcome
            .customers
            .iter()
            .all(|customer| customer.text(40, 48) == "20240326")
    );
}

#[test]
fn the_average_moves_by_a_quarter() {
    // 0.3 and 0.1 m3 for each day: (3 * 0.30 + 0.3) / 4 = 0.30, and 0.325 and 0.025 are rounded up.
    let outcome = bill(
        &free(),
        [(30, "001003"), (33, "001003"), (0, "001001")].map(|(average, meter)| {
            (
                Account {
                    average,
                    ..Account::default()
                },
                reading(meter),
            )
        }),
    );
    let averages: Vec<_> = outcome.customers.iter().map(Updated::average).collect();
    assert_eq!(averages, [30, 32, 3]);
}

/// It's as it always was: amounts that are too large lose their first digits, without a message.
#[test]
fn numbers_that_are_too_large_lose_their_first_digits() {
    let balance = |balance| {
        (
            Account {
                balance,
                ..Account::default()
            },
            reading("001000"),
        )
    };
    let outcome = bill(
        &free(),
        [
            balance(666_666_666), // 99,999.99 for late payment
            balance(666_666_667), // 100,000.00 would be one digit too many, so it's the lowest charge
            balance(999_999_999), // 149,999.99
            (
                Account {
                    bills: 9_999,
                    ..Account::default()
                },
                reading("001000"),
            ),
        ],
    );
    let amounts: Vec<_> = outcome
        .bills
        .iter()
        .map(|bill| (bill.late, bill.to_pay))
        .collect();
    assert_eq!(
        amounts,
        [
            (9_999_999, 676_666_665),
            (100, 666_666_767),
            (4_999_999, 4_999_998),
            (0, 0)
        ]
    );
    assert_eq!(outcome.customers[3].bills(), 0);
}

#[test]
fn bills_are_numbered_from_zero_again_after_99_999() {
    let check_digit = |number: u32| {
        let sum: u32 = (2..=7)
            .map(|weight| number / 10_u32.pow(weight - 2) % 10 * weight)
            .sum();
        (11 - sum % 11) % 11
    };
    let numbers = (100_000..).map(|number| (number, check_digit(number)));
    let (mut customers, mut transactions) = (Vec::new(), String::new());
    for (number, digit) in numbers.filter(|(_, digit)| *digit < 10).take(100_001) {
        let number = format!("{number}{digit}");
        transactions += &format!("{number}{}\n", reading("001000"));
        let number = number.into_bytes();
        customers.push(Account {
            number,
            ..Account::default()
        });
    }
    let folder = files(&free(), &customers, transactions);
    let run = folder.run(LWBILL);
    assert!(run.said().contains("BILLS WRITTEN                1\n"));
    let bills = folder.read("BILLS");
    let numbers: Vec<_> = bills
        .lines()
        .skip(99_997)
        .map(|bill| &bill[7..16])
        .collect();
    assert_eq!(
        numbers,
        ["004299998", "004299999", "004200000", "004200001"]
    );
}

#[test]
fn counts_start_again_at_zero_after_99_999() {
    let transaction = format!("{}X\n", NUMBERS[0]);
    let run = files(&free(), &[], transaction.repeat(100_000)).run(LWBILL);
    assert!(run.said().contains("EXCEPTIONS WRITTEN           0\n"));
    assert_eq!(run.code(), 0);
}
