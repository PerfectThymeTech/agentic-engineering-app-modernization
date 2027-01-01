//! Why an account or a transaction isn't billed, as the billing office reads it in EXCEPT.

/// A reason from the list in the operations manual.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Exception {
    AccountNumber,
    CustomerClass,
    AccountStatus,
    ConnectionDate,
    TransactionType,
    TransactionDate,
    TransactionAfterRun,
    ReadingKind,
    MeterReading,
    PaymentAmount,
    NotAfterLastReading,
    PeriodTooLong,
    NoTariff,
    DoesNotFitLastReading,
    BillTooLarge,
    NoCustomer,
    CustomerInError,
    NoReading,
    ClosedAccount,
}

impl Exception {
    fn code_and_text(self) -> (&'static str, &'static str) {
        match self {
            Self::AccountNumber => ("E01", "ACCOUNT NUMBER FAILS CHECK DIGIT"),
            Self::CustomerClass => ("E02", "UNKNOWN CUSTOMER CLASS"),
            Self::AccountStatus => ("E03", "UNKNOWN ACCOUNT STATUS"),
            Self::ConnectionDate => ("E04", "CONNECTION DATE NOT VALID"),
            Self::TransactionType => ("E12", "UNKNOWN TRANSACTION TYPE"),
            Self::TransactionDate => ("E13", "TRANSACTION DATE NOT VALID"),
            Self::TransactionAfterRun => ("E14", "TRANSACTION DATE AFTER RUN DATE"),
            Self::ReadingKind => ("E15", "UNKNOWN READING KIND"),
            Self::MeterReading => ("E16", "METER READING NOT NUMERIC"),
            Self::PaymentAmount => ("E17", "PAYMENT AMOUNT NOT VALID"),
            Self::NotAfterLastReading => ("E21", "READING NOT AFTER LAST READING"),
            Self::PeriodTooLong => ("E22", "PERIOD LONGER THAN 366 DAYS"),
            Self::NoTariff => ("E23", "NO TARIFF FOR CLASS AND DATE"),
            Self::DoesNotFitLastReading => ("E24", "READING DOES NOT FIT LAST READING"),
            Self::BillTooLarge => ("E31", "BILL TOO LARGE, BILL BY HAND"),
            Self::NoCustomer => ("E41", "NO CUSTOMER FOR TRANSACTION"),
            Self::CustomerInError => ("E42", "CUSTOMER IN ERROR, NOT APPLIED"),
            Self::NoReading => ("W43", "NO READING, ACCOUNT NOT BILLED"),
            Self::ClosedAccount => ("E44", "READING FOR CLOSED ACCOUNT"),
        }
    }

    /// The line in EXCEPT: account number, code and text.
    pub fn line(self, account: &[u8; 7]) -> Vec<u8> {
        let (code, text) = self.code_and_text();
        [account.as_slice(), code.as_bytes(), text.as_bytes()].join(&b' ')
    }
}
