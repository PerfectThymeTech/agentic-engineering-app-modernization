       IDENTIFICATION DIVISION.
       PROGRAM-ID. LWBILL.
      *****************************************************************
      * LARKMOOR WATER COOPERATIVE - BILLING                          *
      * QUARTERLY BILLING RUN. MATCHES THE CUSTOMER MASTER WITH THE   *
      * TRANSACTIONS, WRITES THE BILLS, THE EXCEPTIONS AND THE NEW    *
      * CUSTOMER MASTER.                                              *
      *                                                               *
      * RETURN CODES   0  ALL RECORDS PROCESSED                       *
      *                4  PROCESSED WITH EXCEPTIONS                   *
      *               12  INPUT FILE OUT OF SEQUENCE                  *
      *               16  PARAMETER OR FILE ERROR                     *
      *                                                               *
      * 1997-05  MHO  WRITTEN                                         *
      * 2003-09  MHO  EXCEPTION CODES INSTEAD OF MESSAGES ON CONSOLE  *
      * 2007-05  RJT  DUE DATE BY CLASS                               *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT PARAMETER-FILE ASSIGN TO 'PARMIN'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT CUSTOMER-FILE ASSIGN TO 'CUSTIN'
               ORGANIZATION IS SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT TRANSACTION-FILE ASSIGN TO 'TRANIN'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT NEW-CUSTOMER-FILE ASSIGN TO 'CUSTOUT'
               ORGANIZATION IS SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT BILL-FILE ASSIGN TO 'BILLS'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT EXCEPTION-FILE ASSIGN TO 'EXCEPT'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  PARAMETER-FILE.
       01  PARAMETER-RECORD.
           05  PM-RUN-DATE               PIC 9(08).
           05  PM-RUN-NO                 PIC 9(04).
       FD  CUSTOMER-FILE.
       01  CUSTOMER-RECORD.
           COPY LWCUST REPLACING ==:CU:== BY ==CU==.
       FD  TRANSACTION-FILE.
       01  TRANSACTION-RECORD.
           COPY LWTRAN.
       FD  NEW-CUSTOMER-FILE.
       01  NEW-CUSTOMER-RECORD.
           COPY LWCUST REPLACING ==:CU:== BY ==NC==.
       FD  BILL-FILE.
       01  BILL-RECORD.
           COPY LWBILR.
       FD  EXCEPTION-FILE.
       01  EXCEPTION-RECORD.
           05  EX-ACCOUNT-NO             PIC X(07).
           05  FILLER                    PIC X(01).
           05  EX-CODE                   PIC X(03).
           05  FILLER                    PIC X(01).
           05  EX-TEXT                   PIC X(36).
       WORKING-STORAGE SECTION.
       01  WS-FILE-STATUS                PIC X(02).
           88  WS-FILE-OK                    VALUE '00'.
           88  WS-FILE-END                   VALUE '10'.
       01  WS-FILE-NAME                  PIC X(08).
       01  WS-KEYS.
           05  WS-CUSTOMER-KEY           PIC X(07)  VALUE LOW-VALUES.
               88  WS-END-OF-CUSTOMERS       VALUE HIGH-VALUES.
           05  WS-TRANSACTION-KEY        PIC X(07)  VALUE LOW-VALUES.
               88  WS-END-OF-TRANSACTIONS    VALUE HIGH-VALUES.
           05  WS-PREVIOUS-KEY           PIC X(07).
       01  WS-HELD-READING.
           05  WS-HELD-SW                PIC X(01).
               88  WS-READING-HELD           VALUE 'Y'.
           05  WS-HELD-DATE              PIC 9(08).
           05  WS-HELD-KIND              PIC X(01).
           05  WS-HELD-VALUE             PIC 9(06).
       01  WS-EXCEPTION.
           05  WS-EX-ACCOUNT             PIC X(07).
           05  WS-EX-CODE                PIC X(03).
           05  WS-EX-CALC-CODE REDEFINES WS-EX-CODE.
               10  WS-EX-CALC-PREFIX     PIC X(01).
               10  WS-EX-CALC-STATUS     PIC 9(02).
       01  WS-COUNTERS                   COMP-3.
           05  WS-CUSTOMER-COUNT         PIC S9(05)     VALUE 0.
           05  WS-TRANSACTION-COUNT      PIC S9(05)     VALUE 0.
           05  WS-BILL-COUNT             PIC S9(05)     VALUE 0.
           05  WS-EXCEPTION-COUNT        PIC S9(05)     VALUE 0.
           05  WS-PAYMENT-TOTAL          PIC S9(09)V99  VALUE 0.
           05  WS-BILL-TOTAL             PIC S9(09)V99  VALUE 0.
       01  WS-DUE-DAYS                   PIC S9(05)     COMP-3.
       01  WS-AMOUNT-DUE                 PIC S9(07)V99  COMP-3.
       01  WS-DISPLAY-FIELDS.
           05  WS-DISPLAY-COUNT          PIC ZZ,ZZ9.
           05  WS-DISPLAY-AMOUNT         PIC ZZZ,ZZZ,ZZ9.99-.
           COPY LWMSGS.
           COPY LWDATEP.
           COPY LWEDITP.
           COPY LWTARFP.
           COPY LWCALCP.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-START-RUN.
           PERFORM 2000-MATCH
               UNTIL WS-END-OF-CUSTOMERS AND WS-END-OF-TRANSACTIONS.
           PERFORM 8000-END-RUN.
           STOP RUN.

       1000-START-RUN.
           PERFORM 1100-READ-PARAMETERS.
           MOVE 'LOAD' TO TP-FUNCTION.
           CALL 'LWTARF' USING TARIFF-PARMS.
           IF TP-STATUS = 12
               DISPLAY 'LWBILL  TOO MANY TARIFFS'
               MOVE 16 TO RETURN-CODE
               STOP RUN
           END-IF.
           IF NOT TP-OK
               MOVE TP-FILE-STATUS TO WS-FILE-STATUS
               MOVE 'TARIFF' TO WS-FILE-NAME
               PERFORM 9000-FILE-ERROR
           END-IF.
           PERFORM 1200-OPEN-FILES.
           PERFORM 6000-READ-CUSTOMER.
           PERFORM 6100-READ-TRANSACTION.

       1100-READ-PARAMETERS.
           MOVE 'PARMIN' TO WS-FILE-NAME.
           OPEN INPUT PARAMETER-FILE.
           PERFORM 9100-CHECK-STATUS.
           READ PARAMETER-FILE
           END-READ.
           PERFORM 9100-CHECK-STATUS.
           CLOSE PARAMETER-FILE.
           MOVE 'VALD' TO DP-FUNCTION.
           MOVE PM-RUN-DATE TO DP-DATE-1.
           CALL 'LWDATE' USING DATE-PARMS.
           IF NOT DP-OK OR PM-RUN-NO NOT NUMERIC
               DISPLAY 'LWBILL  PARAMETER RECORD NOT VALID'
               MOVE 16 TO RETURN-CODE
               STOP RUN
           END-IF.
           MOVE PM-RUN-DATE TO EP-RUN-DATE.

       1200-OPEN-FILES.
           MOVE 'CUSTIN' TO WS-FILE-NAME.
           OPEN INPUT CUSTOMER-FILE.
           PERFORM 9100-CHECK-STATUS.
           MOVE 'TRANIN' TO WS-FILE-NAME.
           OPEN INPUT TRANSACTION-FILE.
           PERFORM 9100-CHECK-STATUS.
           MOVE 'CUSTOUT' TO WS-FILE-NAME.
           OPEN OUTPUT NEW-CUSTOMER-FILE.
           PERFORM 9100-CHECK-STATUS.
           MOVE 'BILLS' TO WS-FILE-NAME.
           OPEN OUTPUT BILL-FILE.
           PERFORM 9100-CHECK-STATUS.
           MOVE 'EXCEPT' TO WS-FILE-NAME.
           OPEN OUTPUT EXCEPTION-FILE.
           PERFORM 9100-CHECK-STATUS.

       2000-MATCH.
           IF WS-TRANSACTION-KEY < WS-CUSTOMER-KEY
               MOVE 'E41' TO WS-EX-CODE
               MOVE WS-TRANSACTION-KEY TO WS-EX-ACCOUNT
               PERFORM 7000-WRITE-EXCEPTION
               PERFORM 6100-READ-TRANSACTION
           ELSE
               PERFORM 3000-CUSTOMER
               PERFORM 6000-READ-CUSTOMER
           END-IF.

       3000-CUSTOMER.
           MOVE CUSTOMER-RECORD TO NEW-CUSTOMER-RECORD.
           MOVE 'N' TO WS-HELD-SW.
           MOVE 'C' TO EP-RECORD-TYPE.
           CALL 'LWEDIT' USING EDIT-PARMS
                               CUSTOMER-RECORD
                               TRANSACTION-RECORD.
           IF EP-ACCEPTED
               PERFORM 3200-APPLY-TRANSACTION
                   UNTIL WS-TRANSACTION-KEY NOT = WS-CUSTOMER-KEY
               PERFORM 4000-BILL-CUSTOMER
           ELSE
               MOVE EP-REASON TO WS-EX-CODE
               PERFORM 3900-CUSTOMER-EXCEPTION
               PERFORM 3100-SKIP-TRANSACTION
                   UNTIL WS-TRANSACTION-KEY NOT = WS-CUSTOMER-KEY
           END-IF.
           MOVE 'CUSTOUT' TO WS-FILE-NAME.
           WRITE NEW-CUSTOMER-RECORD.
           PERFORM 9100-CHECK-STATUS.

       3100-SKIP-TRANSACTION.
           MOVE 'E42' TO WS-EX-CODE.
           PERFORM 3900-CUSTOMER-EXCEPTION.
           PERFORM 6100-READ-TRANSACTION.

      *    THE LAST VALID READING OF AN ACCOUNT COUNTS
       3200-APPLY-TRANSACTION.
           MOVE 'T' TO EP-RECORD-TYPE.
           CALL 'LWEDIT' USING EDIT-PARMS
                               CUSTOMER-RECORD
                               TRANSACTION-RECORD.
           IF NOT EP-ACCEPTED
               MOVE EP-REASON TO WS-EX-CODE
               PERFORM 3900-CUSTOMER-EXCEPTION
           ELSE
               IF TR-PAYMENT
                   SUBTRACT TR-PAY-AMOUNT FROM NC-BALANCE
                   ADD TR-PAY-AMOUNT TO WS-PAYMENT-TOTAL
               ELSE
                   MOVE 'Y' TO WS-HELD-SW
                   MOVE TR-DATE TO WS-HELD-DATE
                   MOVE TR-READ-KIND TO WS-HELD-KIND
                   MOVE ZERO TO WS-HELD-VALUE
                   IF NOT TR-KIND-ESTIMATE
                       MOVE TR-READ-VALUE TO WS-HELD-VALUE
                   END-IF
               END-IF
           END-IF.
           PERFORM 6100-READ-TRANSACTION.

       3900-CUSTOMER-EXCEPTION.
           MOVE WS-CUSTOMER-KEY TO WS-EX-ACCOUNT.
           PERFORM 7000-WRITE-EXCEPTION.

       4000-BILL-CUSTOMER.
           IF NC-CLOSED
               IF WS-READING-HELD
                   MOVE 'E44' TO WS-EX-CODE
                   PERFORM 3900-CUSTOMER-EXCEPTION
               END-IF
           ELSE
               IF WS-READING-HELD
                   PERFORM 4100-CALCULATE
                   IF CP-OK
                       PERFORM 4200-WRITE-BILL
                       PERFORM 4300-UPDATE-CUSTOMER
                   ELSE
                       MOVE 'E' TO WS-EX-CALC-PREFIX
                       MOVE CP-STATUS TO WS-EX-CALC-STATUS
                       PERFORM 3900-CUSTOMER-EXCEPTION
                   END-IF
               ELSE
                   MOVE 'W43' TO WS-EX-CODE
                   PERFORM 3900-CUSTOMER-EXCEPTION
               END-IF
           END-IF.

      *    THE FIRST BILL STARTS AT THE CONNECTION DATE
       4100-CALCULATE.
           MOVE 'WIND' TO DP-FUNCTION.
           MOVE NC-CONNECT-DATE TO DP-SHORT-DATE.
           CALL 'LWDATE' USING DATE-PARMS.
           MOVE DP-DATE-2 TO CP-CONNECT-DATE.
           IF NC-LAST-READ-DATE = ZERO
               MOVE CP-CONNECT-DATE TO CP-PERIOD-START
           ELSE
               MOVE NC-LAST-READ-DATE TO CP-PERIOD-START
           END-IF.
           MOVE WS-HELD-DATE TO CP-PERIOD-END.
           MOVE NC-CLASS TO CP-CLASS.
           MOVE NC-SUPPORT-FLAG TO CP-SUPPORT-FLAG.
           MOVE WS-HELD-KIND TO CP-READ-KIND.
           MOVE NC-LAST-READING TO CP-LAST-READING.
           MOVE WS-HELD-VALUE TO CP-THIS-READING.
           MOVE NC-AVG-DAILY-USE TO CP-AVG-DAILY-USE.
           MOVE NC-BALANCE TO CP-BALANCE.
           CALL 'LWCALC' USING CALC-PARMS.

       4200-WRITE-BILL.
           ADD 1 TO WS-BILL-COUNT.
           MOVE NC-ACCOUNT-NO TO BL-ACCOUNT-NO.
           MOVE PM-RUN-NO TO BL-RUN-NO.
           MOVE WS-BILL-COUNT TO BL-SEQUENCE-NO.
           MOVE NC-CLASS TO BL-CLASS.
           MOVE WS-HELD-KIND TO BL-READ-KIND.
           MOVE PM-RUN-DATE TO BL-BILL-DATE.
           IF NC-CLASS = 'B'
               MOVE 14 TO WS-DUE-DAYS
           ELSE
               MOVE 21 TO WS-DUE-DAYS
           END-IF.
           MOVE 'DUED' TO DP-FUNCTION.
           MOVE PM-RUN-DATE TO DP-DATE-1.
           MOVE WS-DUE-DAYS TO DP-DAYS.
           CALL 'LWDATE' USING DATE-PARMS.
           MOVE DP-DATE-2 TO BL-DUE-DATE.
           MOVE CP-DAYS TO BL-DAYS.
           MOVE CP-CONSUMPTION TO BL-CONSUMPTION.
           MOVE CP-STANDING-CHARGE TO BL-STANDING-CHARGE.
           MOVE CP-VOLUME-CHARGE TO BL-VOLUME-CHARGE.
           MOVE CP-REBATE TO BL-REBATE.
           MOVE CP-VAT TO BL-VAT.
           MOVE CP-LATE-CHARGE TO BL-LATE-CHARGE.
           MOVE CP-BILL-TOTAL TO BL-TOTAL.
           MOVE NC-BALANCE TO BL-BALANCE-FORWARD.
           ADD NC-BALANCE CP-BILL-TOTAL GIVING WS-AMOUNT-DUE.
           MOVE WS-AMOUNT-DUE TO NC-BALANCE.
           IF WS-AMOUNT-DUE < ZERO
               MOVE ZERO TO WS-AMOUNT-DUE
           END-IF.
           MOVE WS-AMOUNT-DUE TO BL-AMOUNT-DUE.
           ADD CP-BILL-TOTAL TO WS-BILL-TOTAL.
           MOVE 'BILLS' TO WS-FILE-NAME.
           WRITE BILL-RECORD.
           PERFORM 9100-CHECK-STATUS.

      *    THE YEAR TO DATE STARTS AGAIN WITH THE FIRST READING OF A
      *    CALENDAR YEAR
       4300-UPDATE-CUSTOMER.
           IF WS-HELD-DATE (1:4) = NC-LAST-READ-DATE (1:4)
               ADD CP-BILL-TOTAL TO NC-YTD-CHARGES
           ELSE
               MOVE CP-BILL-TOTAL TO NC-YTD-CHARGES
           END-IF.
           MOVE WS-HELD-DATE TO NC-LAST-READ-DATE.
           MOVE CP-NEW-READING TO NC-LAST-READING.
           MOVE CP-NEW-AVG-DAILY-USE TO NC-AVG-DAILY-USE.
           ADD 1 TO NC-BILL-COUNT.

       6000-READ-CUSTOMER.
           MOVE 'CUSTIN' TO WS-FILE-NAME.
           MOVE WS-CUSTOMER-KEY TO WS-PREVIOUS-KEY.
           READ CUSTOMER-FILE
           END-READ.
           IF WS-FILE-END
               MOVE HIGH-VALUES TO WS-CUSTOMER-KEY
           ELSE
               PERFORM 9100-CHECK-STATUS
               ADD 1 TO WS-CUSTOMER-COUNT
               MOVE CU-ACCOUNT-NO TO WS-CUSTOMER-KEY
               IF WS-CUSTOMER-KEY <= WS-PREVIOUS-KEY
                   PERFORM 9200-SEQUENCE-ERROR
               END-IF
           END-IF.

       6100-READ-TRANSACTION.
           MOVE 'TRANIN' TO WS-FILE-NAME.
           MOVE WS-TRANSACTION-KEY TO WS-PREVIOUS-KEY.
           READ TRANSACTION-FILE
           END-READ.
           IF WS-FILE-END
               MOVE HIGH-VALUES TO WS-TRANSACTION-KEY
           ELSE
               PERFORM 9100-CHECK-STATUS
               ADD 1 TO WS-TRANSACTION-COUNT
               MOVE TR-ACCOUNT-NO TO WS-TRANSACTION-KEY
               IF WS-TRANSACTION-KEY < WS-PREVIOUS-KEY
                   PERFORM 9200-SEQUENCE-ERROR
               END-IF
           END-IF.

       7000-WRITE-EXCEPTION.
           ADD 1 TO WS-EXCEPTION-COUNT.
           MOVE SPACES TO EXCEPTION-RECORD.
           MOVE WS-EX-ACCOUNT TO EX-ACCOUNT-NO.
           MOVE WS-EX-CODE TO EX-CODE.
           SET MS-IX TO 1.
           SEARCH MS-ENTRY
               WHEN MS-CODE (MS-IX) = WS-EX-CODE
                   MOVE MS-TEXT (MS-IX) TO EX-TEXT
           END-SEARCH.
           MOVE 'EXCEPT' TO WS-FILE-NAME.
           WRITE EXCEPTION-RECORD.
           PERFORM 9100-CHECK-STATUS.

       8000-END-RUN.
           PERFORM 8900-CLOSE-FILES.
           DISPLAY 'LWBILL  RUN ' PM-RUN-NO ' OF ' PM-RUN-DATE.
           MOVE WS-CUSTOMER-COUNT TO WS-DISPLAY-COUNT.
           DISPLAY 'CUSTOMERS READ          ' WS-DISPLAY-COUNT.
           MOVE WS-TRANSACTION-COUNT TO WS-DISPLAY-COUNT.
           DISPLAY 'TRANSACTIONS READ       ' WS-DISPLAY-COUNT.
           MOVE WS-BILL-COUNT TO WS-DISPLAY-COUNT.
           DISPLAY 'BILLS WRITTEN           ' WS-DISPLAY-COUNT.
           MOVE WS-EXCEPTION-COUNT TO WS-DISPLAY-COUNT.
           DISPLAY 'EXCEPTIONS WRITTEN      ' WS-DISPLAY-COUNT.
           MOVE WS-PAYMENT-TOTAL TO WS-DISPLAY-AMOUNT.
           DISPLAY 'PAYMENTS       ' WS-DISPLAY-AMOUNT.
           MOVE WS-BILL-TOTAL TO WS-DISPLAY-AMOUNT.
           DISPLAY 'BILLED         ' WS-DISPLAY-AMOUNT.
           IF WS-EXCEPTION-COUNT > ZERO
               MOVE 4 TO RETURN-CODE
           END-IF.

       8900-CLOSE-FILES.
           CLOSE PARAMETER-FILE CUSTOMER-FILE TRANSACTION-FILE
                 NEW-CUSTOMER-FILE BILL-FILE EXCEPTION-FILE.

       9000-FILE-ERROR.
           DISPLAY 'LWBILL  FILE ' WS-FILE-NAME ' STATUS '
               WS-FILE-STATUS.
           PERFORM 8900-CLOSE-FILES.
           MOVE 16 TO RETURN-CODE.
           STOP RUN.

       9100-CHECK-STATUS.
           IF NOT WS-FILE-OK
               PERFORM 9000-FILE-ERROR
           END-IF.

       9200-SEQUENCE-ERROR.
           DISPLAY 'LWBILL  FILE ' WS-FILE-NAME
               ' OUT OF SEQUENCE AFTER ' WS-PREVIOUS-KEY.
           PERFORM 8900-CLOSE-FILES.
           MOVE 12 TO RETURN-CODE.
           STOP RUN.
       END PROGRAM LWBILL.
