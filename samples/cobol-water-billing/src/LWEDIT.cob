       IDENTIFICATION DIVISION.
       PROGRAM-ID. LWEDIT.
      *****************************************************************
      * LARKMOOR WATER COOPERATIVE - BILLING                          *
      * EDITS ONE CUSTOMER OR ONE TRANSACTION RECORD AND RETURNS THE  *
      * FIRST REASON TO REJECT IT.                                    *
      *                                                               *
      * 1997-03  MHO  WRITTEN                                         *
      * 2003-09  MHO  READING KIND W                                  *
      *****************************************************************
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-ACCOUNT                    PIC 9(07).
       01  WS-ACCOUNT-DIGITS REDEFINES WS-ACCOUNT.
           05  WS-DIGIT                  PIC 9(01)  OCCURS 7 TIMES.
       01  WS-WORK.
           05  WS-IX                     PIC 9(02)       COMP.
           05  WS-SUM                    PIC 9(04)       COMP.
           05  WS-QUOTIENT               PIC 9(04)       COMP.
           05  WS-REMAINDER              PIC 9(02)       COMP.
           05  WS-CHECK                  PIC 9(02).
           COPY LWDATEP.
       LINKAGE SECTION.
           COPY LWEDITP.
       01  CUSTOMER-RECORD.
           COPY LWCUST REPLACING ==:CU:== BY ==CU==.
       01  TRANSACTION-RECORD.
           COPY LWTRAN.
       PROCEDURE DIVISION USING EDIT-PARMS
                                CUSTOMER-RECORD
                                TRANSACTION-RECORD.
       0000-MAIN.
           MOVE SPACES TO EP-REASON.
           IF EP-CUSTOMER
               PERFORM 1000-EDIT-CUSTOMER
           ELSE
               PERFORM 2000-EDIT-TRANSACTION
           END-IF.
           GOBACK.

       1000-EDIT-CUSTOMER.
           PERFORM 1100-CHECK-DIGIT.
           IF EP-ACCEPTED
               IF CU-CLASS NOT = 'H' AND NOT = 'B' AND NOT = 'P'
                   MOVE 'E02' TO EP-REASON
               END-IF
           END-IF.
           IF EP-ACCEPTED
               IF NOT CU-ACTIVE AND NOT CU-CLOSED
                   MOVE 'E03' TO EP-REASON
               END-IF
           END-IF.
           IF EP-ACCEPTED
               MOVE 'WIND' TO DP-FUNCTION
               MOVE CU-CONNECT-DATE TO DP-SHORT-DATE
               CALL 'LWDATE' USING DATE-PARMS
               IF NOT DP-OK
                   MOVE 'E04' TO EP-REASON
               END-IF
           END-IF.

      *    MODULUS 11, WEIGHTS 7 TO 2 ON THE FIRST SIX DIGITS
       1100-CHECK-DIGIT.
           IF CU-ACCOUNT-NO NOT NUMERIC
               MOVE 'E01' TO EP-REASON
           ELSE
               MOVE CU-ACCOUNT-NO TO WS-ACCOUNT
               MOVE ZERO TO WS-SUM
               PERFORM VARYING WS-IX FROM 1 BY 1 UNTIL WS-IX > 6
                   COMPUTE WS-SUM = WS-SUM
                       + WS-DIGIT (WS-IX) * (8 - WS-IX)
               END-PERFORM
               DIVIDE WS-SUM BY 11
                   GIVING WS-QUOTIENT REMAINDER WS-REMAINDER
               COMPUTE WS-CHECK = 11 - WS-REMAINDER
               IF WS-CHECK = 11
                   MOVE 0 TO WS-CHECK
               END-IF
               IF WS-CHECK NOT = WS-DIGIT (7)
                   MOVE 'E01' TO EP-REASON
               END-IF
           END-IF.

       2000-EDIT-TRANSACTION.
           IF NOT TR-READING AND NOT TR-PAYMENT
               MOVE 'E12' TO EP-REASON
           END-IF.
           IF EP-ACCEPTED
               MOVE 'VALD' TO DP-FUNCTION
               MOVE TR-DATE TO DP-DATE-1
               CALL 'LWDATE' USING DATE-PARMS
               IF NOT DP-OK
                   MOVE 'E13' TO EP-REASON
               END-IF
           END-IF.
           IF EP-ACCEPTED
               IF TR-DATE > EP-RUN-DATE
                   MOVE 'E14' TO EP-REASON
               END-IF
           END-IF.
           IF EP-ACCEPTED
               IF TR-READING
                   PERFORM 2100-EDIT-READING
               ELSE
                   PERFORM 2200-EDIT-PAYMENT
               END-IF
           END-IF.

      *    AN ESTIMATE HAS NO METER READING
       2100-EDIT-READING.
           IF TR-KIND-ACTUAL OR TR-KIND-WRAPPED
               IF TR-READ-VALUE NOT NUMERIC
                   MOVE 'E16' TO EP-REASON
               END-IF
           ELSE
               IF NOT TR-KIND-ESTIMATE
                   MOVE 'E15' TO EP-REASON
               END-IF
           END-IF.

      *    A NEGATIVE PAYMENT IS A RETURNED DIRECT DEBIT OR CHEQUE
       2200-EDIT-PAYMENT.
           IF TR-PAY-AMOUNT NOT NUMERIC
               MOVE 'E17' TO EP-REASON
           ELSE
               IF TR-PAY-AMOUNT = ZERO
                   MOVE 'E17' TO EP-REASON
               END-IF
           END-IF.
       END PROGRAM LWEDIT.
