//! Numbers as they are printed for people.

/// Prints digits with a COBOL picture, such as `ZZ,ZZ9.99CR`.
///
/// | Symbol | Prints |
/// | --- | --- |
/// | `9` | A digit |
/// | `Z` | A digit, or a blank for a zero at the beginning |
/// | `,` | Itself, or a blank before the first digit |
/// | `B` | A blank |
/// | `-`, `CR` | Itself if the number is negative and not zero, otherwise blanks |
/// | `.`, `/` | Itself |
///
/// The picture has as many places as there are digits. Characters that aren't digits are printed as they are, but after
/// the point they become 0.
pub fn edit(picture: &str, digits: &[u8], negative: bool) -> Vec<u8> {
    let zero = digits.iter().all(|digit| *digit == b'0');
    let mut digits = digits.iter();
    let (mut leading, mut after_point) = (true, false);
    let mut printed = Vec::with_capacity(picture.len());
    for symbol in picture.bytes() {
        printed.push(match symbol {
            b'9' | b'Z' => {
                let digit = *digits.next().unwrap_or(&b'0');
                leading &= symbol == b'Z' && digit == b'0';
                match digit {
                    _ if leading => b' ',
                    b'B' if picture.contains('B') => b' ',
                    b'0'..=b'9' | b',' | b'.' | b'+' | b'-' | b'/' | b'B' => digit,
                    _ if after_point => b'0',
                    _ => digit,
                }
            }
            b',' if leading => b' ',
            b'B' => b' ',
            b'-' | b'C' | b'R' if !negative || zero => b' ',
            _ => symbol,
        });
        after_point |= symbol == b'.';
    }
    printed
}
