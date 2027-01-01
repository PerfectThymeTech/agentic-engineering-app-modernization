       IDENTIFICATION DIVISION.
       PROGRAM-ID. LWTARF.
      *****************************************************************
      * LARKMOOR WATER COOPERATIVE - BILLING                          *
      * KEEPS THE TARIFF FILE IN STORAGE AND FINDS THE RATES FOR A    *
      * CLASS AND DATE. CALL WITH LOAD ONCE, THEN WITH FIND.          *
      *                                                               *
      * 1997-03  MHO  WRITTEN                                         *
      * 2001-06  MHO  RATES WITH FOUR DECIMALS                        *
      *****************************************************************
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT TARIFF-FILE ASSIGN TO 'TARIFF'
               ORGANIZATION IS LINE SEQUENTIAL
               FILE STATUS IS WS-FILE-STATUS.
       DATA DIVISION.
       FILE SECTION.
       FD  TARIFF-FILE.
       01  TARIFF-RECORD.
           COPY LWTARR.
       WORKING-STORAGE SECTION.
       01  WS-FILE-STATUS                PIC X(02).
           88  WS-FILE-OK                    VALUE '00'.
           88  WS-FILE-END                   VALUE '10'.
       01  WS-MAX-TARIFFS                PIC 9(04)  COMP VALUE 20.
       01  WS-TARIFF-COUNT               PIC 9(04)  COMP VALUE 0.
       01  WS-IX                         PIC 9(04)  COMP.
       01  WS-BEST-IX                    PIC 9(04)  COMP.
       01  WS-BEST-DATE                  PIC 9(08).
       01  WS-TARIFF-TABLE.
           05  WT-ENTRY                  OCCURS 20 TIMES.
               10  WT-CLASS              PIC X(01).
               10  WT-EFFECTIVE-DATE     PIC 9(08).
               10  WT-DAILY-CHARGE       PIC 9(02)V9(04).
               10  WT-BLOCK-LIMIT        PIC 9(05).
               10  WT-BLOCK1-RATE        PIC 9(01)V9(04).
               10  WT-BLOCK2-RATE        PIC 9(01)V9(04).
               10  WT-VAT-RATE           PIC V9(04).
       LINKAGE SECTION.
           COPY LWTARFP.
       PROCEDURE DIVISION USING TARIFF-PARMS.
       0000-MAIN.
           MOVE ZERO TO TP-STATUS.
           IF TP-FUNCTION = 'LOAD'
               PERFORM 1000-LOAD
           ELSE
               PERFORM 2000-FIND
           END-IF.
           GOBACK.

       1000-LOAD.
           MOVE ZERO TO WS-TARIFF-COUNT.
           OPEN INPUT TARIFF-FILE.
           MOVE WS-FILE-STATUS TO TP-FILE-STATUS.
           IF NOT WS-FILE-OK
               MOVE 16 TO TP-STATUS
           ELSE
               PERFORM 1100-READ-TARIFF
               PERFORM UNTIL WS-FILE-END OR NOT TP-OK
                   PERFORM 1200-STORE-TARIFF
                   PERFORM 1100-READ-TARIFF
               END-PERFORM
               CLOSE TARIFF-FILE
           END-IF.

       1100-READ-TARIFF.
           READ TARIFF-FILE
           END-READ.
           IF NOT WS-FILE-OK AND NOT WS-FILE-END
               MOVE WS-FILE-STATUS TO TP-FILE-STATUS
               MOVE 16 TO TP-STATUS
           END-IF.

       1200-STORE-TARIFF.
           IF NOT TF-COMMENT
               IF WS-TARIFF-COUNT >= WS-MAX-TARIFFS
                   MOVE 12 TO TP-STATUS
               ELSE
                   ADD 1 TO WS-TARIFF-COUNT
                   MOVE TARIFF-RECORD TO WT-ENTRY (WS-TARIFF-COUNT)
               END-IF
           END-IF.

      *    THE LATEST TARIFF THAT IS NOT LATER THAN THE DATE
       2000-FIND.
           MOVE ZERO TO WS-BEST-IX.
           MOVE ZERO TO WS-BEST-DATE.
           PERFORM VARYING WS-IX FROM 1 BY 1
               UNTIL WS-IX > WS-TARIFF-COUNT
               IF WT-CLASS (WS-IX) = TP-CLASS
                   AND WT-EFFECTIVE-DATE (WS-IX) <= TP-DATE
                   AND WT-EFFECTIVE-DATE (WS-IX) > WS-BEST-DATE
                   MOVE WS-IX TO WS-BEST-IX
                   MOVE WT-EFFECTIVE-DATE (WS-IX) TO WS-BEST-DATE
               END-IF
           END-PERFORM.
           IF WS-BEST-IX = ZERO
               MOVE 4 TO TP-STATUS
           ELSE
               MOVE WT-DAILY-CHARGE (WS-BEST-IX) TO TP-DAILY-CHARGE
               MOVE WT-BLOCK-LIMIT (WS-BEST-IX)  TO TP-BLOCK-LIMIT
               MOVE WT-BLOCK1-RATE (WS-BEST-IX)  TO TP-BLOCK1-RATE
               MOVE WT-BLOCK2-RATE (WS-BEST-IX)  TO TP-BLOCK2-RATE
               MOVE WT-VAT-RATE (WS-BEST-IX)     TO TP-VAT-RATE
           END-IF.
       END PROGRAM LWTARF.
