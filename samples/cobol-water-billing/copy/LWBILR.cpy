      *****************************************************************
      * LWBILR   - BILL RECORD                          (107 BYTES)   *
      *            LINE SEQUENTIAL, WRITTEN BY LWBILL, READ BY LWSUMM *
      *****************************************************************
           05  BL-ACCOUNT-NO             PIC 9(07).
           05  BL-BILL-NO.
               10  BL-RUN-NO             PIC 9(04).
               10  BL-SEQUENCE-NO        PIC 9(05).
           05  BL-CLASS                  PIC X(01).
           05  BL-READ-KIND              PIC X(01).
           05  BL-BILL-DATE              PIC 9(08).
           05  BL-DUE-DATE               PIC 9(08).
           05  BL-DAYS                   PIC 9(03).
           05  BL-CONSUMPTION            PIC 9(06).
           05  BL-STANDING-CHARGE        PIC S9(05)V99.
           05  BL-VOLUME-CHARGE          PIC S9(07)V99.
           05  BL-REBATE                 PIC S9(05)V99.
           05  BL-VAT                    PIC S9(07)V99.
           05  BL-LATE-CHARGE            PIC S9(05)V99.
           05  BL-TOTAL                  PIC S9(05)V99.
           05  BL-BALANCE-FORWARD        PIC S9(07)V99.
           05  BL-AMOUNT-DUE             PIC S9(07)V99.
