//! Date utility: one answer for each request (FR-015 to FR-025).

mod common;

use common::Folder;

fn answers(requests: &str) -> (i32, String) {
    let folder = Folder::new().with("DATEREQ", requests);
    let run = folder.run(env!("CARGO_BIN_EXE_lwdatx"));
    assert_eq!(run.said(), "");
    (run.code(), folder.read("DATERES"))
}

#[test]
fn each_function_has_its_answer() {
    for (request, answer) in [
        ("VALD 20240229", "VALD 00 20240229          +00000"),
        ("DIFF 20240326 20231229", "DIFF 00 20240326 20231229 -00088"),
        (
            "DIFF 20240327 20240327 -00000",
            "DIFF 00 20240327 20240327 +00000",
        ),
        (
            "ADDD 20231215          +00021",
            "ADDD 00 20231215 20240105 +00021",
        ),
        (
            "ADDD 20240101          -00001",
            "ADDD 00 20240101 20231231 -00001",
        ),
        (
            "DUED 20240329          +00022",
            "DUED 00 20240329 20240422 +00022",
        ),
        ("WIND xx500101", "WIND 00 xx500101 19500101 +00000"),
    ] {
        assert_eq!(
            answers(&format!("{request}\n")),
            (0, format!("{answer}\n")),
            "{request}"
        );
    }
}

#[test]
fn a_request_that_is_not_valid_comes_back_with_its_status() {
    for (request, answer) in [
        (
            "VALD 20230229 20240101 -00003",
            "VALD 10 20230229 20240101 -00003",
        ),
        (
            "DIFF 20230229 20230229 +00003",
            "DIFF 10 20230229 20230229 +00003",
        ),
        (
            "DIFF 20240101 20230229 +00003",
            "DIFF 11 20240101 20230229 +00003",
        ),
        (
            "ADDD 20230229 20240101 +00003",
            "ADDD 10 20230229 20240101 +00003",
        ),
        (
            "DUED 20230229 20240101 +00003",
            "DUED 10 20230229 20240101 +00003",
        ),
        (
            "WIND 20230229 20240101 +00003",
            "WIND 10 20230229 20240101 +00003",
        ),
        (
            "vald 20240101 20240102 -00000",
            "vald 90 20240101 20240102 -00000",
        ),
        ("", "     90                   +00000"),
    ] {
        assert_eq!(
            answers(&format!("{request}\n")),
            (4, format!("{answer}\n")),
            "{request}"
        );
    }
}

#[test]
fn one_request_that_is_not_valid_is_enough_for_return_code_4() {
    let (code, text) = answers("VALD 20240101\nVALD 20240132\nVALD 20240102\n");
    assert_eq!((code, text.lines().count()), (4, 3));
    assert_eq!(answers(""), (0, String::new()));
}
