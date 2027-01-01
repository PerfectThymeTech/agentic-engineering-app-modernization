       IDENTIFICATION DIVISION.
       PROGRAM-ID. LWDATE.
      *****************************************************************
      * LARKMOOR WATER COOPERATIVE - BILLING                          *
      * DATE ROUTINES. ALL DATES ARE YYYYMMDD, 1900 TO 2099.          *
      * FUNCTIONS AND STATUS CODES: SEE COPYBOOK LWDATEP.             *
      *                                                               *
      * 1997-02  MHO  WRITTEN                                         *
      * 1998-11  MHO  CENTURY WINDOW FOR SIX DIGIT DATES              *
      * 2007-05  RJT  DUE DATES MOVE OFF WEEKENDS AND HOLIDAYS        *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-MONTH-VALUES               PIC X(24)
                                   VALUE '312831303130313130313031'.
       01  WS-MONTH-TABLE REDEFINES WS-MONTH-VALUES.
           05  WS-MONTH-DAYS             PIC 9(02)  OCCURS 12 TIMES.
       01  WS-WORK-DATE.
           05  WS-YEAR                   PIC 9(04).
           05  WS-MONTH-DAY.
               10  WS-MONTH              PIC 9(02).
               10  WS-DAY                PIC 9(02).
       01  WS-SHORT-DATE.
           05  WS-SHORT-YEAR             PIC 9(02).
           05  WS-SHORT-MONTH-DAY        PIC 9(04).
       01  WS-SWITCHES.
           05  WS-DATE-SW                PIC X(01).
               88  WS-DATE-VALID             VALUE 'Y'.
           05  WS-WORKING-DAY-SW         PIC X(01).
               88  WS-WORKING-DAY            VALUE 'Y'.
       01  WS-COUNTERS                   COMP.
           05  WS-DAY-NUMBER             PIC S9(09).
           05  WS-DAY-NUMBER-1           PIC S9(09).
           05  WS-ROLLING-DAY            PIC S9(09).
           05  WS-PRIOR-YEARS            PIC S9(09).
           05  WS-LEAPS-4                PIC S9(09).
           05  WS-LEAPS-100              PIC S9(09).
           05  WS-LEAPS-400              PIC S9(09).
           05  WS-QUOTIENT               PIC S9(09).
           05  WS-REMAINDER-4            PIC S9(09).
           05  WS-REMAINDER-100          PIC S9(09).
           05  WS-REMAINDER-400          PIC S9(09).
           05  WS-WEEKDAY                PIC S9(09).
           05  WS-IX                     PIC S9(04).
       LINKAGE SECTION.
           COPY LWDATEP.
       PROCEDURE DIVISION USING DATE-PARMS.
       0000-MAIN.
           MOVE ZERO TO DP-STATUS.
           EVALUATE DP-FUNCTION
               WHEN 'VALD'
                   PERFORM 1000-CHECK-DATE-1
               WHEN 'DIFF'
                   PERFORM 2000-DIFFERENCE
               WHEN 'ADDD'
                   PERFORM 3000-ADD-DAYS
               WHEN 'DUED'
                   PERFORM 4000-DUE-DATE
               WHEN 'WIND'
                   PERFORM 5000-WINDOW
               WHEN OTHER
                   MOVE 90 TO DP-STATUS
           END-EVALUATE.
           GOBACK.

       1000-CHECK-DATE-1.
           MOVE DP-DATE-1 TO WS-WORK-DATE.
           PERFORM 8000-CHECK-WORK-DATE.
           IF NOT WS-DATE-VALID
               MOVE 10 TO DP-STATUS
           END-IF.

       2000-DIFFERENCE.
           PERFORM 1000-CHECK-DATE-1.
           IF DP-OK
               PERFORM 8200-DAY-NUMBER
               MOVE WS-DAY-NUMBER TO WS-DAY-NUMBER-1
               MOVE DP-DATE-2 TO WS-WORK-DATE
               PERFORM 8000-CHECK-WORK-DATE
               IF WS-DATE-VALID
                   PERFORM 8200-DAY-NUMBER
                   COMPUTE DP-DAYS = WS-DAY-NUMBER - WS-DAY-NUMBER-1
               ELSE
                   MOVE 11 TO DP-STATUS
               END-IF
           END-IF.

       3000-ADD-DAYS.
           PERFORM 1000-CHECK-DATE-1.
           IF DP-OK
               COMPUTE WS-ROLLING-DAY = WS-DAY + DP-DAYS
               PERFORM 8300-ROLL-DATE
               MOVE WS-WORK-DATE TO DP-DATE-2
           END-IF.

       4000-DUE-DATE.
           PERFORM 3000-ADD-DAYS.
           IF DP-OK
               MOVE 'N' TO WS-WORKING-DAY-SW
               PERFORM 4100-NEXT-WORKING-DAY UNTIL WS-WORKING-DAY
               MOVE WS-WORK-DATE TO DP-DATE-2
           END-IF.

      *    DAY 1 OF THE DAY NUMBER IS A MONDAY: 6 SATURDAY, 0 SUNDAY
       4100-NEXT-WORKING-DAY.
           MOVE 'Y' TO WS-WORKING-DAY-SW.
           PERFORM 8200-DAY-NUMBER.
           DIVIDE WS-DAY-NUMBER BY 7
               GIVING WS-QUOTIENT REMAINDER WS-WEEKDAY.
           IF WS-WEEKDAY = 0 OR WS-WEEKDAY = 6
               MOVE 'N' TO WS-WORKING-DAY-SW
           END-IF.
           IF WS-MONTH-DAY = '0101' OR '0501' OR '1225' OR '1226'
               MOVE 'N' TO WS-WORKING-DAY-SW
           END-IF.
           IF NOT WS-WORKING-DAY
               COMPUTE WS-ROLLING-DAY = WS-DAY + 1
               PERFORM 8300-ROLL-DATE
           END-IF.

       5000-WINDOW.
           MOVE DP-SHORT-DATE TO WS-SHORT-DATE.
           IF WS-SHORT-DATE NOT NUMERIC
               MOVE 10 TO DP-STATUS
           ELSE
               IF WS-SHORT-YEAR >= 50
                   COMPUTE WS-YEAR = 1900 + WS-SHORT-YEAR
               ELSE
                   COMPUTE WS-YEAR = 2000 + WS-SHORT-YEAR
               END-IF
               MOVE WS-SHORT-MONTH-DAY TO WS-MONTH-DAY
               PERFORM 8000-CHECK-WORK-DATE
               IF WS-DATE-VALID
                   MOVE WS-WORK-DATE TO DP-DATE-2
               ELSE
                   MOVE 10 TO DP-STATUS
               END-IF
           END-IF.

       8000-CHECK-WORK-DATE.
           MOVE 'N' TO WS-DATE-SW.
           IF WS-WORK-DATE NUMERIC
               IF WS-YEAR >= 1900 AND WS-YEAR <= 2099
                   AND WS-MONTH >= 1 AND WS-MONTH <= 12
                   PERFORM 8100-SET-FEBRUARY
                   IF WS-DAY >= 1
                       AND WS-DAY <= WS-MONTH-DAYS (WS-MONTH)
                       MOVE 'Y' TO WS-DATE-SW
                   END-IF
               END-IF
           END-IF.

       8100-SET-FEBRUARY.
           DIVIDE WS-YEAR BY 4
               GIVING WS-QUOTIENT REMAINDER WS-REMAINDER-4.
           DIVIDE WS-YEAR BY 100
               GIVING WS-QUOTIENT REMAINDER WS-REMAINDER-100.
           DIVIDE WS-YEAR BY 400
               GIVING WS-QUOTIENT REMAINDER WS-REMAINDER-400.
           MOVE 28 TO WS-MONTH-DAYS (2).
           IF WS-REMAINDER-4 = 0
               IF WS-REMAINDER-100 NOT = 0 OR WS-REMAINDER-400 = 0
                   MOVE 29 TO WS-MONTH-DAYS (2)
               END-IF
           END-IF.

      *    DAYS SINCE 31 DECEMBER OF THE YEAR BEFORE YEAR 1
       8200-DAY-NUMBER.
           PERFORM 8100-SET-FEBRUARY.
           COMPUTE WS-PRIOR-YEARS = WS-YEAR - 1.
           DIVIDE WS-PRIOR-YEARS BY 4   GIVING WS-LEAPS-4.
           DIVIDE WS-PRIOR-YEARS BY 100 GIVING WS-LEAPS-100.
           DIVIDE WS-PRIOR-YEARS BY 400 GIVING WS-LEAPS-400.
           COMPUTE WS-DAY-NUMBER = WS-PRIOR-YEARS * 365
               + WS-LEAPS-4 - WS-LEAPS-100 + WS-LEAPS-400 + WS-DAY.
           PERFORM VARYING WS-IX FROM 1 BY 1 UNTIL WS-IX >= WS-MONTH
               ADD WS-MONTH-DAYS (WS-IX) TO WS-DAY-NUMBER
           END-PERFORM.

      *    WS-ROLLING-DAY COUNTS FROM THE START OF WS-MONTH AND MAY
      *    LIE OUTSIDE OF IT
       8300-ROLL-DATE.
           PERFORM 8100-SET-FEBRUARY.
           PERFORM UNTIL WS-ROLLING-DAY <= WS-MONTH-DAYS (WS-MONTH)
               SUBTRACT WS-MONTH-DAYS (WS-MONTH) FROM WS-ROLLING-DAY
               ADD 1 TO WS-MONTH
               IF WS-MONTH > 12
                   MOVE 1 TO WS-MONTH
                   ADD 1 TO WS-YEAR
                   PERFORM 8100-SET-FEBRUARY
               END-IF
           END-PERFORM.
           PERFORM UNTIL WS-ROLLING-DAY > 0
               SUBTRACT 1 FROM WS-MONTH
               IF WS-MONTH = 0
                   MOVE 12 TO WS-MONTH
                   SUBTRACT 1 FROM WS-YEAR
                   PERFORM 8100-SET-FEBRUARY
               END-IF
               ADD WS-MONTH-DAYS (WS-MONTH) TO WS-ROLLING-DAY
           END-PERFORM.
           MOVE WS-ROLLING-DAY TO WS-DAY.
       END PROGRAM LWDATE.
