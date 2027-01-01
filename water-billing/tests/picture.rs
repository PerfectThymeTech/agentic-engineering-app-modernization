//! Numbers as they are printed (FR-013, FR-032).

use water_billing::picture::edit;

fn printed(picture: &str, digits: &str, negative: bool) -> String {
    String::from_utf8_lossy(&edit(picture, digits.as_bytes(), negative)).into_owned()
}

#[test]
fn zeros_at_the_beginning_are_blanks() {
    for (digits, text) in [
        ("0000000", "     0.00"),
        ("0000001", "     0.01"),
        ("0000100", "     1.00"),
        ("0099999", "   999.99"),
        ("0100000", " 1,000.00"),
        ("9999999", "99,999.99"),
    ] {
        assert_eq!(printed("ZZ,ZZ9.99", digits, false), text);
    }
}

#[test]
fn the_sign_follows_the_number() {
    for (digits, negative, credit, minus) in [
        ("00123", false, "  1.23  ", "  1.23 "),
        ("00123", true, "  1.23CR", "  1.23-"),
        ("00000", true, "  0.00  ", "  0.00 "),
    ] {
        assert_eq!(printed("ZZ9.99CR", digits, negative), credit);
        assert_eq!(printed("ZZ9.99-", digits, negative), minus);
    }
}

#[test]
fn a_picture_can_have_blanks_and_slashes() {
    assert_eq!(printed("999999B9", "0001444", false), "000144 4");
    assert_eq!(printed("BBZ,ZZ9", "0027", false), "     27");
    assert_eq!(printed("9999/99/99", "20240328", false), "2024/03/28");
}

#[test]
fn other_characters_stay_but_become_zero_after_the_point() {
    assert_eq!(printed("ZZ9.99", " A7 O", false), " A7.00");
    assert_eq!(printed("ZZ9.99", "00x,-", false), "  x.,-");
    assert_eq!(printed("999B9", "1B3B", false), "1 3  ");
    assert_eq!(printed("999", "1B3", false), "1B3");
    assert_eq!(printed("ZZ9", "1", false), "100", "missing digits are 0");
}
