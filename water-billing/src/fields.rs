//! Numbers as they are stored in the files.
//!
//! The programs calculate with some fields that nobody has checked. A character then counts as the digit in the lower
//! half of its byte, as it always did: a blank is 0. Half bytes from 10 to 15 come only from damaged files. What the
//! old runtime made of them has no meaning, but the results stay the same.

const PLUS: u8 = 0x0C;
const MINUS: u8 = 0x0D;

/// A packed decimal number: two digits in each byte, and the sign in the last half byte.
///
/// It keeps its bytes, so that a field that nobody changes is written back exactly as it was read.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Packed<const BYTES: usize>([u8; BYTES]);

impl<const BYTES: usize> Packed<BYTES> {
    /// Stores a number. If it has too many digits, only the last ones stay.
    pub fn new(number: i64) -> Self {
        let text = format!("{:019}", number.unsigned_abs());
        Self::from_digits(number < 0, &text.as_bytes()[text.len() - (2 * BYTES - 1)..])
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
}

/// A field of a record, with its fixed length.
pub fn array<const LENGTH: usize>(field: &[u8]) -> [u8; LENGTH] {
    let mut array = [0; LENGTH];
    array.copy_from_slice(field);
    array
}
