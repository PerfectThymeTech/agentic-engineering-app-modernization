//! Calendar, working days and centuries (FR-014 to FR-019).

use water_billing::dates::Date;

fn date(text: &str) -> Date {
    parse(text).unwrap_or_else(|| panic!("{text} is a date"))
}

fn parse(text: &str) -> Option<Date> {
    Date::parse(text.as_bytes().try_into().expect("eight characters"))
}

fn text(date: Date) -> String {
    String::from_utf8_lossy(&date.digits()).into_owned()
}

#[test]
fn only_days_of_the_calendar_from_1900_to_2099_are_dates() {
    for valid in [
        "19000101", "20991231", "20240131", "20240430", "20230228", "20240229", "20000229",
    ] {
        assert_eq!(text(date(valid)), valid);
    }
    for wrong in [
        "18991231", "21000101", "20240001", "20241301", "20240100", "20240132", "20240431",
        "20230229", "19000229", "2024 101", "2024O101", "+2024010",
    ] {
        assert_eq!(parse(wrong), None, "{wrong}");
    }
}

#[test]
fn short_dates_get_their_century() {
    let long = |short: &str| {
        let short = short.as_bytes().try_into().expect("six characters");
        Date::parse_short(short).map(text)
    };
    assert_eq!(long("500101").as_deref(), Some("19500101"));
    assert_eq!(long("991231").as_deref(), Some("19991231"));
    assert_eq!(long("000229").as_deref(), Some("20000229"));
    assert_eq!(long("491231").as_deref(), Some("20491231"));
    assert_eq!(long("230229"), None);
    assert_eq!(long("24O101"), None);
}

#[test]
fn days_between_two_dates() {
    for (earlier, later, days) in [
        ("20240101", "20240101", 0),
        ("20240228", "20240301", 2),
        ("20230228", "20230301", 1),
        ("19000228", "19000301", 1),
        ("20000228", "20000301", 2),
        ("20231231", "20240101", 1),
        ("19000101", "20991231", 73_048),
    ] {
        assert_eq!(
            date(later).days_since(date(earlier)),
            days,
            "{earlier} {later}"
        );
        assert_eq!(
            date(earlier).days_since(date(later)),
            -days,
            "{later} {earlier}"
        );
        assert_eq!(date(earlier).plus_days(days), date(later));
        assert_eq!(date(later).plus_days(-days), date(earlier));
    }
}

#[test]
fn a_result_can_lie_outside_of_the_calendar() {
    assert_eq!(text(date("20991231").plus_days(1)), "21000101");
    assert_eq!(text(date("19000101").plus_days(-1)), "18991231");
}

#[test]
fn weekends_and_public_holidays_are_no_working_days() {
    for (day, working_day) in [
        ("20240614", "20240614"), // Friday
        ("20240615", "20240617"), // Saturday
        ("20240616", "20240617"), // Sunday
        ("20240101", "20240102"), // Monday, 1 January
        ("20240501", "20240502"), // Wednesday, 1 May
        ("20241225", "20241227"), // Wednesday, 25 December
        ("20241226", "20241227"),
        ("20201225", "20201228"), // Friday, and then a weekend
        ("20221231", "20230102"), // Saturday before 1 January
    ] {
        assert_eq!(text(date(day).working_day_from()), working_day, "{day}");
    }
}
