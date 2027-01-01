//! Numbers as they are stored in the files (FR-011 to FR-013).

use water_billing::fields::{Packed, calculated, number, signed_digits};

#[test]
fn packed_numbers_keep_their_value_and_sign() {
    for (number, digits) in [
        (0, "00000"),
        (1, "00001"),
        (-1, "00001"),
        (12_345, "12345"),
        (-99_999, "99999"),
    ] {
        let packed = Packed::<3>::new(number);
        assert_eq!(packed.value(), number);
        assert_eq!(packed.digits(), digits.as_bytes());
        assert_eq!(packed.is_negative(), number < 0);
        assert_eq!(packed, Packed::from_digits(number < 0, digits.as_bytes()));
    }
}

#[test]
fn a_number_that_is_too_large_keeps_its_last_digits_and_its_sign() {
    assert_eq!(Packed::<3>::new(1_234_567).value(), 34_567);
    assert_eq!(Packed::<3>::new(-1_234_567).value(), -34_567);
    let zero = Packed::<3>::new(-100_000);
    assert_eq!(zero.value(), 0);
    assert!(zero.is_negative());
}

#[test]
fn other_characters_count_with_the_lower_half_of_their_byte() {
    for (text, number) in [
        ("   12", 12),
        ("1 2 3", 10_203),
        ("0001A", 11),
        ("000O0", 150),
        ("1O000", 25_000),
        ("2O000", 25_000), // not 35,000, as it always was
        ("3O000", 45_000),
    ] {
        assert_eq!(
            Packed::<3>::from_digits(false, text.as_bytes()).value(),
            number,
            "{text}"
        );
    }
    assert_eq!(Packed::<3>::from_digits(false, b"0O0A0").digits(), b"0?010");
}

#[test]
fn sums_keep_the_sign_and_the_last_digits() {
    for (one, other, sum) in [
        (150, 75, 225),
        (150, -75, 75),
        (-150, 75, -75),
        (75, -150, -75),
        (-75, -150, -225),
        (150, -150, 0),
        (99_999, 1, 0),
        (-99_999, -2, -1),
        (100, -1, 99),
    ] {
        assert_eq!(
            Packed::<3>::new(one).plus(Packed::<4>::new(other)).value(),
            sum,
            "{one} + {other}"
        );
    }
    let zero = Packed::<3>::new(-150).plus(Packed::<3>::new(150));
    assert_eq!(zero, Packed::ZERO, "a zero from two signs is positive");
    assert!(
        Packed::<3>::new(-99_999)
            .plus(Packed::<3>::new(-1))
            .is_negative(),
        "a zero that lost its first digit isn't"
    );
}

#[test]
fn a_sum_can_be_limited() {
    let limited = |one, other| {
        Packed::<5>::new(one)
            .plus_if_it_fits(Packed::<5>::new(other), 8)
            .map(Packed::value)
    };
    assert_eq!(limited(99_999_998, 1), Some(99_999_999));
    assert_eq!(limited(99_999_999, 1), None);
    assert_eq!(limited(-99_999_999, -1), None);
    assert_eq!(limited(99_999_999, -1), Some(99_999_998));
}

/// What the old programs made of half bytes that aren't digits.
#[test]
fn sums_of_damaged_numbers_stay_as_they_were() {
    let sum = |one: &str, other: i64| {
        let one = Packed::<5>::from_digits(false, one.as_bytes());
        String::from_utf8_lossy(&one.plus(Packed::<5>::new(other)).digits()).into_owned()
    };
    assert_eq!(
        sum("0000O0000", 100),
        "000000100",
        "15 in front of a digit counts as 0"
    );
    assert_eq!(
        sum("00000O000", 1),
        "000255001",
        "15 after a digit makes the pair 255"
    );
    assert_eq!(
        sum("00000O000", 99_000),
        "0002??000",
        "a pair that gets too large is lost"
    );
    assert_eq!(sum("00000O000", -6_000), "0001??000");
}

#[test]
fn a_damaged_number_without_a_sign_counts_ten_times_in_a_sum() {
    let blanks = Packed::<5>::from_bytes(*b"     ");
    assert_eq!(blanks.value(), 202_020_202);
    assert_eq!(blanks.plus(Packed::<5>::new(-1)).value(), 20_202_019);
}

#[test]
fn numbers_in_text_files() {
    assert_eq!(number(b"  0 27"), 27);
    assert_eq!(number(b"00A"), 1);
    for (text, negative, digits) in [
        ("125", false, "125"),
        ("12u", true, "125"),
        ("12p", true, "120"),
        ("12y", true, "129"),
        ("12 ", false, "12 "),
        ("12z", false, "120"),
        ("", false, ""),
    ] {
        assert_eq!(
            signed_digits(text.as_bytes()),
            (negative, digits.as_bytes().to_vec()),
            "{text}"
        );
    }
    assert_eq!(calculated(b"0125"), 125);
    assert_eq!(calculated(b"\xFF125"), 10_000, "a damaged first byte");
    assert_eq!(calculated(b"\x00125"), -10_000, "a damaged first byte");
}
