       IDENTIFICATION DIVISION.
       PROGRAM-ID. LWSUMM.
      *****************************************************************
      * LARKMOOR WATER COOPERATIVE - BILLING                          *
      * PRINTS THE BILLING SUMMARY FROM THE BILL FILE: ONE LINE FOR   *
      * EACH BILL, THEN TOTALS BY CUSTOMER CLASS.                     *
      *                                                               *
      * RETURN CODES   0  REPORT COMPLETE                             *
      *                8  A TOTAL IS TOO LARGE FOR THE REPORT         *
      *               16  FILE ERROR                                  *
      *                                                               *
      * 1997-06  MHO  WRITTEN                                         *
      * 2007-05  RJT  DUE DATE COLUMN                                 *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT BILL-FILE ASSIGN TO 'BILLS'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT REPORT-FILE ASSIGN TO 'REPORT'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  BILL-FILE.
       01  BILL-RECORD.
           COPY LWBILR.
       FD  REPORT-FILE.
       01  REPORT-RECORD                 PIC X(84).
       WORKING-STORAGE SECTION.
       01  WS-FILE-STATUS                PIC X(02).
           88  WS-FILE-OK                    VALUE '00'.
           88  WS-FILE-END                   VALUE '10'.
       01  WS-FILE-NAME                  PIC X(08).
       01  WS-OVERFLOW-SW                PIC X(01)  VALUE 'N'.
           88  WS-OVERFLOW                   VALUE 'Y'.
       01  WS-PAGE-SIZE                  PIC 9(02)  VALUE 20.
       01  WS-PAGE-NO                    PIC 9(03)  VALUE 0.
       01  WS-LINE-COUNT                 PIC 9(02)  VALUE 99.
       01  WS-CLASS-VALUES.
           05  PIC X(13) VALUE 'HHOUSEHOLD   '.
           05  PIC X(13) VALUE 'BBUSINESS    '.
           05  PIC X(13) VALUE 'PPUBLIC BODY '.
       01  WS-CLASS-TABLE REDEFINES WS-CLASS-VALUES.
           05  WS-CLASS-ENTRY            OCCURS 3 TIMES
                                         INDEXED BY WS-CX.
               10  WS-CLASS-CODE         PIC X(01).
               10  WS-CLASS-NAME         PIC X(12).
       01  WS-CLASS-TOTALS               COMP-3.
           05  WS-CLASS-TOTAL            OCCURS 3 TIMES.
               10  WS-CT-COUNT           PIC S9(05).
               10  WS-CT-CONSUMPTION     PIC S9(07).
               10  WS-CT-AMOUNT          PIC S9(06)V99.
       01  WS-GRAND-TOTALS               COMP-3.
           05  WS-GT-COUNT               PIC S9(05)     VALUE 0.
           05  WS-GT-CONSUMPTION         PIC S9(07)     VALUE 0.
           05  WS-GT-AMOUNT              PIC S9(06)V99  VALUE 0.
       01  WS-SUB                        PIC 9(02)  COMP.
       01  HEADING-1.
           05  FILLER                    PIC X(45)
               VALUE 'LARKMOOR WATER COOPERATIVE - BILLING SUMMARY'.
           05  FILLER                    PIC X(04)  VALUE 'RUN '.
           05  H1-RUN-NO                 PIC 9(04).
           05  FILLER                    PIC X(04)  VALUE ' OF '.
           05  H1-DATE                   PIC 9999/99/99.
           05  FILLER                    PIC X(14)
               VALUE '         PAGE '.
           05  H1-PAGE-NO                PIC ZZ9.
       01  HEADING-2.
           05  FILLER                    PIC X(35)
               VALUE 'ACCOUNT  BILL NO   C DAYS       M3 '.
           05  FILLER                    PIC X(26)
               VALUE '    BILLED  BALANCE FWD   '.
           05  FILLER                    PIC X(23)
               VALUE 'DUE DATE         TO PAY'.
       01  DETAIL-LINE.
           05  DL-ACCOUNT-NO             PIC 999999B9.
           05  FILLER                    PIC X(01)  VALUE SPACE.
           05  DL-BILL-NO                PIC X(09).
           05  FILLER                    PIC X(01)  VALUE SPACE.
           05  DL-CLASS                  PIC X(01).
           05  FILLER                    PIC X(02)  VALUE SPACES.
           05  DL-DAYS                   PIC ZZ9.
           05  FILLER                    PIC X(02)  VALUE SPACES.
           05  DL-CONSUMPTION            PIC ZZZ,ZZ9.
           05  DL-ESTIMATE               PIC X(01).
           05  DL-BILLED                 PIC ZZ,ZZ9.99.
           05  FILLER                    PIC X(01)  VALUE SPACE.
           05  DL-BALANCE-FORWARD        PIC Z,ZZZ,ZZ9.99CR.
           05  FILLER                    PIC X(01)  VALUE SPACE.
           05  DL-DUE-DATE               PIC 9999/99/99.
           05  FILLER                    PIC X(01)  VALUE SPACE.
           05  DL-AMOUNT-DUE             PIC Z,ZZZ,ZZ9.99.
       01  TOTAL-LINE.
           05  TL-NAME                   PIC X(12).
           05  TL-COUNT                  PIC ZZ,ZZ9.
           05  FILLER                    PIC X(06)  VALUE ' BILLS'.
           05  TL-CONSUMPTION            PIC BBZ,ZZZ,ZZ9.
           05  FILLER                    PIC X(03)  VALUE ' M3'.
           05  TL-AMOUNT                 PIC BBZZZ,ZZ9.99.
       PROCEDURE DIVISION.
       0000-MAIN.
           PERFORM 1000-START.
           PERFORM 2000-BILL UNTIL WS-FILE-END.
           PERFORM 3000-TOTALS.
           CLOSE BILL-FILE REPORT-FILE.
           IF WS-OVERFLOW
               DISPLAY 'LWSUMM  TOTAL TOO LARGE, REPORT INCOMPLETE'
               MOVE 8 TO RETURN-CODE
           END-IF.
           STOP RUN.

       1000-START.
           PERFORM VARYING WS-SUB FROM 1 BY 1 UNTIL WS-SUB > 3
               MOVE ZERO TO WS-CT-COUNT (WS-SUB)
                            WS-CT-CONSUMPTION (WS-SUB)
                            WS-CT-AMOUNT (WS-SUB)
           END-PERFORM.
           MOVE 'BILLS' TO WS-FILE-NAME.
           OPEN INPUT BILL-FILE.
           PERFORM 9100-CHECK-STATUS.
           MOVE 'REPORT' TO WS-FILE-NAME.
           OPEN OUTPUT REPORT-FILE.
           PERFORM 9100-CHECK-STATUS.
           PERFORM 8000-READ-BILL.

       2000-BILL.
           IF WS-LINE-COUNT >= WS-PAGE-SIZE
               PERFORM 2100-NEW-PAGE
           END-IF.
           MOVE BL-ACCOUNT-NO TO DL-ACCOUNT-NO.
           MOVE BL-BILL-NO TO DL-BILL-NO.
           MOVE BL-CLASS TO DL-CLASS.
           MOVE BL-DAYS TO DL-DAYS.
           MOVE BL-CONSUMPTION TO DL-CONSUMPTION.
           IF BL-READ-KIND = 'E'
               MOVE 'E' TO DL-ESTIMATE
           ELSE
               MOVE SPACE TO DL-ESTIMATE
           END-IF.
           MOVE BL-TOTAL TO DL-BILLED.
           MOVE BL-BALANCE-FORWARD TO DL-BALANCE-FORWARD.
           MOVE BL-DUE-DATE TO DL-DUE-DATE.
           MOVE BL-AMOUNT-DUE TO DL-AMOUNT-DUE.
           MOVE DETAIL-LINE TO REPORT-RECORD.
           PERFORM 8100-WRITE-LINE.
           ADD 1 TO WS-LINE-COUNT.
           SET WS-CX TO 1.
           SEARCH WS-CLASS-ENTRY
               WHEN WS-CLASS-CODE (WS-CX) = BL-CLASS
                   SET WS-SUB TO WS-CX
                   PERFORM 2200-ADD-TOTALS
           END-SEARCH.
           PERFORM 8000-READ-BILL.

       2100-NEW-PAGE.
           ADD 1 TO WS-PAGE-NO.
           IF WS-PAGE-NO > 1
               MOVE SPACES TO REPORT-RECORD
               PERFORM 8100-WRITE-LINE
           END-IF.
           MOVE BL-RUN-NO TO H1-RUN-NO.
           MOVE BL-BILL-DATE TO H1-DATE.
           MOVE WS-PAGE-NO TO H1-PAGE-NO.
           MOVE HEADING-1 TO REPORT-RECORD.
           PERFORM 8100-WRITE-LINE.
           MOVE HEADING-2 TO REPORT-RECORD.
           PERFORM 8100-WRITE-LINE.
           MOVE ZERO TO WS-LINE-COUNT.

      *    A BILL THAT DOES NOT FIT IS LEFT OUT OF THE AMOUNT ONLY
       2200-ADD-TOTALS.
           ADD 1 TO WS-CT-COUNT (WS-SUB) WS-GT-COUNT.
           ADD BL-CONSUMPTION TO WS-CT-CONSUMPTION (WS-SUB)
                                 WS-GT-CONSUMPTION.
           ADD BL-AMOUNT-DUE TO WS-CT-AMOUNT (WS-SUB)
               ON SIZE ERROR
                   MOVE 'Y' TO WS-OVERFLOW-SW
           END-ADD.
           ADD BL-AMOUNT-DUE TO WS-GT-AMOUNT
               ON SIZE ERROR
                   MOVE 'Y' TO WS-OVERFLOW-SW
           END-ADD.

       3000-TOTALS.
           IF WS-GT-COUNT = ZERO
               MOVE 'NO BILLS' TO REPORT-RECORD
               PERFORM 8100-WRITE-LINE
           ELSE
               MOVE SPACES TO REPORT-RECORD
               PERFORM 8100-WRITE-LINE
               PERFORM 3100-CLASS-TOTAL
                   VARYING WS-SUB FROM 1 BY 1 UNTIL WS-SUB > 3
               MOVE 'TOTAL' TO TL-NAME
               MOVE WS-GT-COUNT TO TL-COUNT
               MOVE WS-GT-CONSUMPTION TO TL-CONSUMPTION
               MOVE WS-GT-AMOUNT TO TL-AMOUNT
               MOVE TOTAL-LINE TO REPORT-RECORD
               PERFORM 8100-WRITE-LINE
           END-IF.

       3100-CLASS-TOTAL.
           IF WS-CT-COUNT (WS-SUB) > ZERO
               MOVE WS-CLASS-NAME (WS-SUB) TO TL-NAME
               MOVE WS-CT-COUNT (WS-SUB) TO TL-COUNT
               MOVE WS-CT-CONSUMPTION (WS-SUB) TO TL-CONSUMPTION
               MOVE WS-CT-AMOUNT (WS-SUB) TO TL-AMOUNT
               MOVE TOTAL-LINE TO REPORT-RECORD
               PERFORM 8100-WRITE-LINE
           END-IF.

       8000-READ-BILL.
           MOVE 'BILLS' TO WS-FILE-NAME.
           READ BILL-FILE
           END-READ.
           IF NOT WS-FILE-END
               PERFORM 9100-CHECK-STATUS
           END-IF.

       8100-WRITE-LINE.
           MOVE 'REPORT' TO WS-FILE-NAME.
           WRITE REPORT-RECORD.
           PERFORM 9100-CHECK-STATUS.

       9100-CHECK-STATUS.
           IF NOT WS-FILE-OK
               DISPLAY 'LWSUMM  FILE ' WS-FILE-NAME ' STATUS '
                   WS-FILE-STATUS
               MOVE 16 TO RETURN-CODE
               STOP RUN
           END-IF.
       END PROGRAM LWSUMM.
