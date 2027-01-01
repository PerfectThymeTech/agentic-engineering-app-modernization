      *****************************************************************
      * LWCALCP  - PARAMETERS OF LWCALC                               *
      *                                                               *
      *   STATUS 00 BILL CALCULATED                                   *
      *          21 PERIOD END NOT AFTER PERIOD START                 *
      *          22 PERIOD LONGER THAN 366 DAYS                       *
      *          23 NO TARIFF                                         *
      *          24 METER READING DOES NOT FIT THE LAST ONE           *
      *          31 BILL TOTAL TOO LARGE                              *
      *****************************************************************
       01  CALC-PARMS.
           05  CP-INPUT.
               10  CP-CLASS              PIC X(01).
               10  CP-SUPPORT-FLAG       PIC X(01).
                   88  CP-ON-SUPPORT         VALUE 'Y'.
               10  CP-CONNECT-DATE       PIC 9(08).
               10  CP-PERIOD-START       PIC 9(08).
               10  CP-PERIOD-END         PIC 9(08).
               10  CP-READ-KIND          PIC X(01).
                   88  CP-ACTUAL             VALUE 'A'.
                   88  CP-ESTIMATE           VALUE 'E'.
                   88  CP-WRAPPED            VALUE 'W'.
               10  CP-LAST-READING       PIC 9(06).
               10  CP-THIS-READING       PIC 9(06).
               10  CP-AVG-DAILY-USE      PIC S9(05)V99   COMP-3.
               10  CP-BALANCE            PIC S9(07)V99   COMP-3.
           05  CP-OUTPUT.
               10  CP-DAYS               PIC S9(05)      COMP-3.
               10  CP-CONSUMPTION        PIC S9(07)      COMP-3.
               10  CP-STANDING-CHARGE    PIC S9(05)V99   COMP-3.
               10  CP-VOLUME-CHARGE      PIC S9(07)V99   COMP-3.
               10  CP-REBATE             PIC S9(05)V99   COMP-3.
               10  CP-VAT                PIC S9(07)V99   COMP-3.
               10  CP-LATE-CHARGE        PIC S9(05)V99   COMP-3.
               10  CP-BILL-TOTAL         PIC S9(05)V99   COMP-3.
               10  CP-NEW-READING        PIC 9(06).
               10  CP-NEW-AVG-DAILY-USE  PIC S9(05)V99   COMP-3.
           05  CP-STATUS                 PIC 9(02).
               88  CP-OK                     VALUE 0.
