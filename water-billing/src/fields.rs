//! Numbers as they are stored in the files.
//!
//! The programs calculate with some fields that nobody has checked. A character then counts as the digit in the lower
//! half of its byte, as it always did: a blank is 0. Half bytes from 10 to 15 come only from damaged files. What the
//! old runtime made of them has no meaning, but the results stay the same.

use std::cmp::Ordering;

const PLUS: u8 = 0x0C;
const MINUS: u8 = 0x0D;
/// Makes the letters `p` to `y` from the last digit of a negative number.
const NEGATIVE: u8 = 0x40;

/// A packed decimal number: two digits in each byte, and the sign in the last half byte.
///
/// It keeps its bytes, so that a field that nobody changes is written back exactly as it was read.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Packed<const BYTES: usize>([u8; BYTES]);

impl<const BYTES: usize> Default for Packed<BYTES> {
    fn default() -> Self {
        Self::ZERO
    }
}

/// The digits of a number in pairs, with a zero in place of the sign. It has room for every sum.
type Pairs = [u8; 8];

impl<const BYTES: usize> Packed<BYTES> {
    pub const ZERO: Self = {
        let mut bytes = [0; BYTES];
        bytes[BYTES - 1] = PLUS;
        Self(bytes)
    };

    /// Stores a number. If it has too many digits, only the last ones stay.
    pub fn new(number: i64) -> Self {
        let text = format!("{:019}", number.unsigned_abs());
        Self::from_digits(number < 0, &text.as_bytes()[text.len() - (2 * BYTES - 1)..])
    }

    /// The number if it has no more digits than there is room for.
    pub fn checked(number: i64) -> Option<Self> {
        let packed = Self::new(number);
        (packed.value() == number).then_some(packed)
    }

    pub fn from_bytes(bytes: [u8; BYTES]) -> Self {
        Self(bytes)
    }

    pub fn bytes(self) -> [u8; BYTES] {
        self.0
    }

    /// Stores as many characters as the number has digits.
    pub fn from_digits(negative: bool, text: &[u8]) -> Self {
        let mut bytes = [0; BYTES];
        bytes[BYTES - 1] = if negative { MINUS } else { PLUS };
        for (index, character) in text.iter().enumerate() {
            let digit = character & 0x0F;
            bytes[index / 2] |= if index % 2 == 0 { digit << 4 } else { digit };
        }
        Self(bytes)
    }

    pub fn value(self) -> i64 {
        let (pairs, last) = self.0.split_at(BYTES - 1);
        let number = pairs.iter().fold(0, |number, pair| {
            number * 100
                + match pair {
                    0x2F => 25, // not 35, so `+2O449` instead of `+20449` days still gives the same answer
                    _ => i64::from(pair >> 4) * 10 + i64::from(pair & 0x0F),
                }
        });
        let number = number * 10 + i64::from(last[0] >> 4);
        if self.is_negative() { -number } else { number }
    }

    /// Also true for a zero that came from a negative number.
    pub fn is_negative(self) -> bool {
        self.0[BYTES - 1] & 0x0F == MINUS
    }

    /// The digits as characters, without the sign.
    pub fn digits(self) -> Vec<u8> {
        let mut digits: Vec<u8> = self
            .0
            .iter()
            .flat_map(|pair| [b'0' + (pair >> 4), b'0' + (pair & 0x0F)])
            .collect();
        digits.pop();
        digits
    }

    /// The digits as characters, with the sign in the last one, as in `signed_digits`.
    pub fn signed_text(self) -> Vec<u8> {
        let mut text = self.digits();
        if self.is_negative() {
            text[2 * BYTES - 2] |= NEGATIVE;
        }
        text
    }

    /// The same number with the other sign.
    pub fn negated(self) -> Self {
        Self::from_digits(!self.is_negative(), &self.digits())
    }

    /// The sum. If it has too many digits, only the last ones stay.
    pub fn plus<const OTHER: usize>(self, other: Packed<OTHER>) -> Self {
        let (negative, pairs) = sum(self, other);
        Self::from_pairs(negative, &pairs)
    }

    /// The sum, if it has no more than `places` digits.
    pub fn plus_if_it_fits<const OTHER: usize>(
        self,
        other: Packed<OTHER>,
        places: usize,
    ) -> Option<Self> {
        let (negative, pairs) = sum(self, other);
        let digits = u64::from_be_bytes(pairs) >> 4;
        (digits >> (4 * places) == 0).then(|| Self::from_pairs(negative, &pairs))
    }

    fn pairs(self) -> Pairs {
        let mut pairs = Pairs::default();
        let start = pairs.len() - BYTES;
        pairs[start..].copy_from_slice(&self.0);
        let number = u64::from_be_bytes(pairs);
        match number & 0x0F {
            // A number without a sign always counted ten times in a sum. An example is a balance of blanks.
            0 => number << 4,
            sign => number - sign,
        }
        .to_be_bytes()
    }

    fn from_pairs(negative: bool, pairs: &Pairs) -> Self {
        let mut bytes = [0; BYTES];
        bytes.copy_from_slice(&pairs[pairs.len() - BYTES..]);
        bytes[BYTES - 1] |= if negative { MINUS } else { PLUS };
        Self(bytes)
    }
}

/// The sign and the digits of a sum. A zero is negative only if both numbers are.
fn sum<const ONE: usize, const OTHER: usize>(
    one: Packed<ONE>,
    other: Packed<OTHER>,
) -> (bool, Pairs) {
    let (a, b) = (one.pairs(), other.pairs());
    if one.is_negative() == other.is_negative() {
        return (one.is_negative(), add(&a, &b));
    }
    match a.cmp(&b) {
        Ordering::Less => (other.is_negative(), subtract(&b, &a)),
        Ordering::Equal => (false, Pairs::default()),
        Ordering::Greater => (one.is_negative(), subtract(&a, &b)),
    }
}

fn add(one: &Pairs, other: &Pairs) -> Pairs {
    pair_by_pair(one, other, 2, |one, other| one + other)
}

fn subtract(larger: &Pairs, smaller: &Pairs) -> Pairs {
    pair_by_pair(larger, smaller, 1, |larger, smaller| larger - smaller)
}

/// Calculates from right to left and carries what is over. Only damaged pairs carry more than 1.
fn pair_by_pair(one: &Pairs, other: &Pairs, most: i32, calculate: fn(i32, i32) -> i32) -> Pairs {
    let mut result = Pairs::default();
    let mut carry = 0;
    for index in (0..result.len()).rev() {
        let value = calculate(two_digits(one[index]), two_digits(other[index])) + carry;
        carry = value.div_euclid(100).clamp(-1, most);
        result[index] = match value - 100 * carry {
            rest @ 0..100 => (rest / 10 * 16 + rest % 10) as u8,
            _ => 0xFF,
        };
    }
    result
}

fn two_digits(pair: u8) -> i32 {
    match (pair >> 4, pair & 0x0F) {
        (tens @ 0..10, ones @ 0..10) => i32::from(tens * 10 + ones),
        (0..10, _) => 255,
        _ => 0,
    }
}

/// The value of a number without a sign in a text file.
pub fn number(text: &[u8]) -> i64 {
    text.iter().fold(0, |number, character| {
        number * 10 + i64::from(character & 0x0F)
    })
}

/// The value of a number that the billing run calculates with. Numbers that start with a byte 255 or 0 come only from
/// damaged files. They always counted as 1 and a zero for each digit, or as the same number below zero.
pub fn calculated(text: &[u8]) -> i64 {
    match text {
        [0xFF, ..] => 10_i64.pow(text.len() as u32),
        [0, ..] => -(10_i64.pow(text.len() as u32)),
        _ => number(text),
    }
}

/// The last digits of a number as characters, without its sign.
pub fn last_digits<const DIGITS: usize>(number: i64) -> [u8; DIGITS] {
    let text = format!("{:019}", number.unsigned_abs());
    array(&text.as_bytes()[text.len() - DIGITS..])
}

/// A field of a record, with its fixed length.
pub fn array<const LENGTH: usize>(field: &[u8]) -> [u8; LENGTH] {
    let mut array = [0; LENGTH];
    array.copy_from_slice(field);
    array
}

/// The sign and the digits of a signed number in a text file. Letters `p` to `y` at the end are the digits 0 to 9 of a
/// negative number.
pub fn signed_digits(text: &[u8]) -> (bool, Vec<u8>) {
    let mut digits = text.to_vec();
    let mut negative = false;
    if let Some(last) = digits.last_mut() {
        negative = matches!(last, b'p'..=b'y');
        *last = match last {
            b'p'..=b'y' => *last & !NEGATIVE,
            b'0'..=b'9' | b' ' => *last,
            _ => b'0',
        };
    }
    (negative, digits)
}
