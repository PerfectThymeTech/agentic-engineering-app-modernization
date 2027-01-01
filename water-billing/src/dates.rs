//! Calendar dates from 1900 to 2099, and the working days of the cooperative.

/// A day of the Gregorian calendar.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Date {
    year: i64,
    month: i64,
    day: i64,
}

/// Month and day of 1 January, 1 May, and the two days of Christmas.
const PUBLIC_HOLIDAYS: [(i64, i64); 4] = [(1, 1), (5, 1), (12, 25), (12, 26)];

impl Date {
    /// Reads `YYYYMMDD`. Gives nothing if it isn't a date from 1900 to 2099.
    pub fn parse(text: &[u8; 8]) -> Option<Self> {
        if !text.iter().all(u8::is_ascii_digit) {
            return None;
        }
        let number = |digits: &[u8]| {
            digits
                .iter()
                .fold(0, |number, digit| number * 10 + i64::from(digit - b'0'))
        };
        let (year, month, day) = (number(&text[..4]), number(&text[4..6]), number(&text[6..]));
        let exists = (1900..=2099).contains(&year)
            && (1..=12).contains(&month)
            && (1..=days_in_month(year, month)).contains(&day);
        exists.then_some(Self { year, month, day })
    }

    /// Reads `YYMMDD`. Years 50 to 99 belong to the 20th century, years 00 to 49 to the 21st.
    pub fn parse_short(text: &[u8; 6]) -> Option<Self> {
        let century = if text[0] >= b'5' { b"19" } else { b"20" };
        let mut long = [0; 8];
        long[..2].copy_from_slice(century);
        long[2..].copy_from_slice(text);
        Self::parse(&long)
    }

    /// The date as `YYYYMMDD`.
    pub fn digits(self) -> [u8; 8] {
        let mut text = [0; 8];
        let number = self.year * 10_000 + self.month * 100 + self.day;
        text.copy_from_slice(format!("{number:08}").as_bytes());
        text
    }

    /// The days from `earlier` to this date, negative if `earlier` is later.
    pub fn days_since(self, earlier: Self) -> i64 {
        self.number() - earlier.number()
    }

    /// The date that many days later, or earlier if `days` is negative. It can lie outside of 1900 to 2099.
    pub fn plus_days(self, days: i64) -> Self {
        let (mut year, mut month, mut day) = (self.year, self.month, self.day + days);
        while day > days_in_month(year, month) {
            day -= days_in_month(year, month);
            (year, month) = if month == 12 {
                (year + 1, 1)
            } else {
                (year, month + 1)
            };
        }
        while day < 1 {
            (year, month) = if month == 1 {
                (year - 1, 12)
            } else {
                (year, month - 1)
            };
            day += days_in_month(year, month);
        }
        Self { year, month, day }
    }

    /// This date, or the next one that is neither on a weekend nor a public holiday.
    pub fn working_day_from(self) -> Self {
        let mut date = self;
        while !date.is_working_day() {
            date = date.plus_days(1);
        }
        date
    }

    fn is_working_day(self) -> bool {
        // Day 1 was a Monday.
        let weekend = matches!(self.number() % 7, 0 | 6);
        !weekend && !PUBLIC_HOLIDAYS.contains(&(self.month, self.day))
    }

    /// Counts the days from 1 January of the year 1.
    fn number(self) -> i64 {
        let years = self.year - 1;
        let months: i64 = (1..self.month)
            .map(|month| days_in_month(self.year, month))
            .sum();
        years * 365 + years / 4 - years / 100 + years / 400 + months + self.day
    }
}

fn days_in_month(year: i64, month: i64) -> i64 {
    match month {
        2 if year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}
