//! Numbers as they are stored in the files (FR-011 to FR-013).

use water_billing::fields::Packed;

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
