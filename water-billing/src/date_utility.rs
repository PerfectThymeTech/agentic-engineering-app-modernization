//! Answers each request in DATEREQ with one line in DATERES: a question about one or two dates.

use crate::Stop;
use crate::dates::Date;
use crate::fields::{Packed, array};
use crate::files::{FileError, TextReader, TextWriter};

const FIRST_DATE_NOT_VALID: &[u8; 2] = b"10";
const SECOND_DATE_NOT_VALID: &[u8; 2] = b"11";
const UNKNOWN_FUNCTION: &[u8; 2] = b"90";

/// A request, and its answer after `calculate`. What the function doesn't calculate stays as it was asked.
struct Request {
    function: [u8; 4],
    first: [u8; 8],
    second: [u8; 8],
    days: Packed<3>,
}

impl Request {
    /// Columns: function 1-4, first date 6-13, second date 15-22, sign of the days 24, days 25-29.
    fn parse(line: &[u8; 29]) -> Self {
        Self {
            function: array(&line[..4]),
            first: array(&line[5..13]),
            second: array(&line[14..22]),
            days: Packed::from_digits(line[23] == b'-', &line[24..]),
        }
    }

    fn calculate(&mut self) -> Result<(), &'static [u8; 2]> {
        let first = Date::parse(&self.first).ok_or(FIRST_DATE_NOT_VALID);
        match &self.function {
            b"VALD" => {
                first?;
            }
            b"DIFF" => {
                let first = first?;
                let second = Date::parse(&self.second).ok_or(SECOND_DATE_NOT_VALID)?;
                self.days = Packed::new(second.days_since(first));
            }
            b"ADDD" => self.second = first?.plus_days(self.days.value()).digits(),
            b"DUED" => {
                self.second = first?
                    .plus_days(self.days.value())
                    .working_day_from()
                    .digits();
            }
            b"WIND" => {
                self.second = Date::parse_short(&array(&self.first[2..]))
                    .ok_or(FIRST_DATE_NOT_VALID)?
                    .digits();
            }
            _ => return Err(UNKNOWN_FUNCTION),
        }
        Ok(())
    }

    /// Function, status, first date, second date, and days with their sign.
    fn line(&self, status: &[u8; 2]) -> Vec<u8> {
        let sign = if self.days.is_negative() { b"-" } else { b"+" };
        let days = [sign.as_slice(), &self.days.digits()].concat();
        [
            self.function.as_slice(),
            status,
            &self.first,
            &self.second,
            &days,
        ]
        .join(&b' ')
    }
}

/// Answers all requests. The return code is 4 if one of them isn't valid.
pub fn run() -> Result<u8, Stop> {
    let stop = |error: FileError| {
        Stop::because(format!("LWDATX  FILE ERROR, STATUS {}", error.status), 16)
    };
    let mut requests = TextReader::open("DATEREQ").map_err(stop)?;
    let mut results = TextWriter::create("DATERES").map_err(stop)?;
    let code = answer_all(&mut requests, &mut results).map_err(stop)?;
    drop(requests); // Others can use them while the last answers are written.
    results.close().map_err(stop)?;
    Ok(code)
}

fn answer_all(requests: &mut TextReader<29>, results: &mut TextWriter) -> Result<u8, FileError> {
    let mut code = 0;
    while let Some(line) = requests.read()? {
        let mut request = Request::parse(&line);
        let status = match request.calculate() {
            Ok(()) => b"00",
            Err(status) => {
                code = 4;
                status
            }
        };
        results.write(&request.line(status))?;
    }
    Ok(code)
}
