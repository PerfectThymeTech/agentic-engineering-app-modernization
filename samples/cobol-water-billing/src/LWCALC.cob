       IDENTIFICATION DIVISION.
       PROGRAM-ID. LWCALC.
      *****************************************************************
      * LARKMOOR WATER COOPERATIVE - BILLING                          *
      * CALCULATES ONE BILL. THE CALLER HAS ALREADY TAKEN PAYMENTS    *
      * OFF THE BALANCE AND LOADED THE TARIFFS.                       *
      *                                                               *
      * 1997-04  MHO  WRITTEN                                         *
      * 2003-09  MHO  METERS THAT PASSED 999999                       *
      * 2009-01  RJT  SUPPORT SCHEME                                  *
      * 2016-10  RJT  LATE PAYMENT RATES                              *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-CONSTANTS.
           05  WS-FOUNDER-DATE           PIC 9(08)     VALUE 19900101.
           05  WS-FOUNDER-SHARE          PIC V9(02)    VALUE .95.
           05  WS-REBATE-RATE            PIC V9(02)    VALUE .15.
           05  WS-REBATE-LIMIT           PIC 9(03)V99  VALUE 30.00.
           05  WS-LATE-THRESHOLD         PIC 9(03)V99  VALUE 5.00.
           05  WS-LATE-MINIMUM           PIC 9(03)V99  VALUE 1.00.
           05  WS-LATE-RATE              PIC V9(04)    VALUE .0150.
           05  WS-LATE-RATE-SUPPORT      PIC V9(04)    VALUE .0075.
           05  WS-METER-SIZE             PIC 9(07)     VALUE 1000000.
       01  WS-WORK.
           05  WS-NEXT-READING           PIC 9(08).
           05  WS-BLOCK-LIMIT            PIC 9(07).
           05  WS-BLOCK1-QUANTITY        PIC S9(07)    COMP-3.
           05  WS-BLOCK2-QUANTITY        PIC S9(07)    COMP-3.
           05  WS-BLOCK1-CHARGE          PIC S9(07)V99 COMP-3.
           05  WS-BLOCK2-CHARGE          PIC S9(07)V99 COMP-3.
           05  WS-PERIOD-AVERAGE         PIC S9(05)V9(04) COMP-3.
           COPY LWDATEP.
           COPY LWTARFP.
       LINKAGE SECTION.
           COPY LWCALCP.
       PROCEDURE DIVISION USING CALC-PARMS.
       0000-MAIN.
           MOVE ZERO TO CP-STATUS.
           INITIALIZE CP-OUTPUT.
           PERFORM 1000-PERIOD.
           IF CP-OK
               PERFORM 2000-TARIFF
           END-IF.
           IF CP-OK
               PERFORM 3000-CONSUMPTION
           END-IF.
           IF CP-OK
               PERFORM 4000-CHARGES
               PERFORM 5000-LATE-CHARGE
               PERFORM 6000-BILL-TOTAL
               PERFORM 7000-NEW-AVERAGE
           END-IF.
           GOBACK.

       1000-PERIOD.
           MOVE 'DIFF' TO DP-FUNCTION.
           MOVE CP-PERIOD-START TO DP-DATE-1.
           MOVE CP-PERIOD-END TO DP-DATE-2.
           CALL 'LWDATE' USING DATE-PARMS.
           MOVE DP-DAYS TO CP-DAYS.
           IF NOT DP-OK OR CP-DAYS <= 0
               MOVE 21 TO CP-STATUS
           ELSE
               IF CP-DAYS > 366
                   MOVE 22 TO CP-STATUS
               END-IF
           END-IF.

       2000-TARIFF.
           MOVE 'FIND' TO TP-FUNCTION.
           MOVE CP-CLASS TO TP-CLASS.
           MOVE CP-PERIOD-END TO TP-DATE.
           CALL 'LWTARF' USING TARIFF-PARMS.
           IF NOT TP-OK
               MOVE 23 TO CP-STATUS
           END-IF.

       3000-CONSUMPTION.
           EVALUATE TRUE
               WHEN CP-ESTIMATE
                   COMPUTE CP-CONSUMPTION = CP-AVG-DAILY-USE * CP-DAYS
                   ADD CP-LAST-READING CP-CONSUMPTION
                       GIVING WS-NEXT-READING
                   MOVE WS-NEXT-READING TO CP-NEW-READING
               WHEN CP-WRAPPED
                   IF CP-THIS-READING >= CP-LAST-READING
                       MOVE 24 TO CP-STATUS
                   ELSE
                       COMPUTE CP-CONSUMPTION = WS-METER-SIZE
                           - CP-LAST-READING + CP-THIS-READING
                       MOVE CP-THIS-READING TO CP-NEW-READING
                   END-IF
               WHEN OTHER
                   IF CP-THIS-READING < CP-LAST-READING
                       MOVE 24 TO CP-STATUS
                   ELSE
                       COMPUTE CP-CONSUMPTION =
                           CP-THIS-READING - CP-LAST-READING
                       MOVE CP-THIS-READING TO CP-NEW-READING
                   END-IF
           END-EVALUATE.

      *    THE BLOCK LIMIT OF THE TARIFF IS FOR 90 DAYS
       4000-CHARGES.
           COMPUTE CP-STANDING-CHARGE ROUNDED =
               CP-DAYS * TP-DAILY-CHARGE.
           IF CP-CLASS = 'H' AND CP-CONNECT-DATE < WS-FOUNDER-DATE
               COMPUTE CP-STANDING-CHARGE =
                   CP-STANDING-CHARGE * WS-FOUNDER-SHARE
           END-IF.
           COMPUTE WS-BLOCK-LIMIT = TP-BLOCK-LIMIT * CP-DAYS / 90.
           IF CP-CONSUMPTION > WS-BLOCK-LIMIT
               MOVE WS-BLOCK-LIMIT TO WS-BLOCK1-QUANTITY
               COMPUTE WS-BLOCK2-QUANTITY =
                   CP-CONSUMPTION - WS-BLOCK-LIMIT
           ELSE
               MOVE CP-CONSUMPTION TO WS-BLOCK1-QUANTITY
               MOVE ZERO TO WS-BLOCK2-QUANTITY
           END-IF.
           COMPUTE WS-BLOCK1-CHARGE ROUNDED =
               WS-BLOCK1-QUANTITY * TP-BLOCK1-RATE.
           COMPUTE WS-BLOCK2-CHARGE ROUNDED =
               WS-BLOCK2-QUANTITY * TP-BLOCK2-RATE.
           ADD WS-BLOCK1-CHARGE WS-BLOCK2-CHARGE
               GIVING CP-VOLUME-CHARGE.
           IF CP-ON-SUPPORT
               PERFORM 4100-SUPPORT-REBATE
           END-IF.
           COMPUTE CP-VAT ROUNDED =
               (CP-STANDING-CHARGE + CP-VOLUME-CHARGE - CP-REBATE)
               * TP-VAT-RATE.

       4100-SUPPORT-REBATE.
           IF CP-VOLUME-CHARGE * WS-REBATE-RATE > WS-REBATE-LIMIT
               MOVE WS-REBATE-LIMIT TO CP-REBATE
           ELSE
               COMPUTE CP-REBATE = CP-VOLUME-CHARGE * WS-REBATE-RATE
           END-IF.

      *    NO VAT ON THE LATE PAYMENT CHARGE. ACCOUNTS ON THE SUPPORT
      *    SCHEME PAY THE REDUCED RATE.
       5000-LATE-CHARGE.
           IF CP-BALANCE > WS-LATE-THRESHOLD
               IF CP-ON-SUPPORT
                   COMPUTE CP-LATE-CHARGE =
                       CP-BALANCE * WS-LATE-RATE-SUPPORT
               ELSE
                   COMPUTE CP-LATE-CHARGE = CP-BALANCE * WS-LATE-RATE
               END-IF
               IF CP-LATE-CHARGE < WS-LATE-MINIMUM
                   MOVE WS-LATE-MINIMUM TO CP-LATE-CHARGE
               END-IF
           END-IF.

       6000-BILL-TOTAL.
           COMPUTE CP-BILL-TOTAL = CP-STANDING-CHARGE
               + CP-VOLUME-CHARGE - CP-REBATE + CP-VAT
               + CP-LATE-CHARGE
               ON SIZE ERROR
                   MOVE 31 TO CP-STATUS
           END-COMPUTE.

      *    MOVING AVERAGE, THREE PARTS OLD AND ONE PART NEW
       7000-NEW-AVERAGE.
           IF CP-ESTIMATE
               MOVE CP-AVG-DAILY-USE TO CP-NEW-AVG-DAILY-USE
           ELSE
               COMPUTE WS-PERIOD-AVERAGE = CP-CONSUMPTION / CP-DAYS
               COMPUTE CP-NEW-AVG-DAILY-USE ROUNDED =
                   (CP-AVG-DAILY-USE * 3 + WS-PERIOD-AVERAGE) / 4
           END-IF.
       END PROGRAM LWCALC.
