       IDENTIFICATION DIVISION.
       PROGRAM-ID. LWDATX.
      *****************************************************************
      * LARKMOOR WATER COOPERATIVE - BILLING                          *
      * DATE UTILITY FOR THE BILLING OFFICE. ANSWERS EACH REQUEST IN  *
      * DATEREQ WITH ONE LINE IN DATERES. FUNCTIONS: SEE LWDATEP.     *
      * WIND TAKES THE LAST SIX DIGITS OF THE FIRST DATE.             *
      *                                                               *
      * RETURN CODES   0  ALL REQUESTS ANSWERED                       *
      *                4  AT LEAST ONE REQUEST NOT VALID              *
      *               16  FILE ERROR                                  *
      *                                                               *
      * 1998-11  MHO  WRITTEN                                         *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT REQUEST-FILE ASSIGN TO 'DATEREQ'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
           SELECT RESULT-FILE ASSIGN TO 'DATERES'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  REQUEST-FILE.
       01  REQUEST-RECORD.
           05  RQ-FUNCTION               PIC X(04).
           05  FILLER                    PIC X(01).
           05  RQ-DATE-1                 PIC 9(08).
           05  RQ-DATE-1-PARTS REDEFINES RQ-DATE-1.
               10  FILLER                PIC X(02).
               10  RQ-SHORT-DATE         PIC 9(06).
           05  FILLER                    PIC X(01).
           05  RQ-DATE-2                 PIC 9(08).
           05  FILLER                    PIC X(01).
           05  RQ-DAYS                   PIC S9(05)
                                         SIGN LEADING SEPARATE.
       FD  RESULT-FILE.
       01  RESULT-RECORD.
           05  RS-FUNCTION               PIC X(04).
           05  FILLER                    PIC X(01).
           05  RS-STATUS                 PIC 9(02).
           05  FILLER                    PIC X(01).
           05  RS-DATE-1                 PIC 9(08).
           05  FILLER                    PIC X(01).
           05  RS-DATE-2                 PIC 9(08).
           05  FILLER                    PIC X(01).
           05  RS-DAYS                   PIC S9(05)
                                         SIGN LEADING SEPARATE.
       WORKING-STORAGE SECTION.
       01  WS-FILE-STATUS                PIC X(02).
           88  WS-FILE-OK                    VALUE '00'.
           88  WS-FILE-END                   VALUE '10'.
       01  WS-RETURN-CODE                PIC 9(02)  VALUE 0.
           COPY LWDATEP.
       PROCEDURE DIVISION.
       0000-MAIN.
           OPEN INPUT REQUEST-FILE.
           PERFORM 9100-CHECK-STATUS.
           OPEN OUTPUT RESULT-FILE.
           PERFORM 9100-CHECK-STATUS.
           PERFORM 8000-READ-REQUEST.
           PERFORM 1000-REQUEST UNTIL WS-FILE-END.
           CLOSE REQUEST-FILE RESULT-FILE.
           MOVE WS-RETURN-CODE TO RETURN-CODE.
           STOP RUN.

       1000-REQUEST.
           MOVE RQ-FUNCTION TO DP-FUNCTION.
           MOVE RQ-DATE-1 TO DP-DATE-1.
           MOVE RQ-DATE-2 TO DP-DATE-2.
           MOVE RQ-SHORT-DATE TO DP-SHORT-DATE.
           MOVE RQ-DAYS TO DP-DAYS.
           CALL 'LWDATE' USING DATE-PARMS.
           IF NOT DP-OK
               MOVE 4 TO WS-RETURN-CODE
           END-IF.
           MOVE SPACES TO RESULT-RECORD.
           MOVE RQ-FUNCTION TO RS-FUNCTION.
           MOVE DP-STATUS TO RS-STATUS.
           MOVE DP-DATE-1 TO RS-DATE-1.
           MOVE DP-DATE-2 TO RS-DATE-2.
           MOVE DP-DAYS TO RS-DAYS.
           WRITE RESULT-RECORD.
           PERFORM 9100-CHECK-STATUS.
           PERFORM 8000-READ-REQUEST.

       8000-READ-REQUEST.
           READ REQUEST-FILE
           END-READ.
           IF NOT WS-FILE-END
               PERFORM 9100-CHECK-STATUS
           END-IF.

       9100-CHECK-STATUS.
           IF NOT WS-FILE-OK
               DISPLAY 'LWDATX  FILE ERROR, STATUS ' WS-FILE-STATUS
               MOVE 16 TO RETURN-CODE
               STOP RUN
           END-IF.
       END PROGRAM LWDATX.
