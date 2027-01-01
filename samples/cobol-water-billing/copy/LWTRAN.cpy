      *****************************************************************
      * LWTRAN   - TRANSACTION RECORD                    (30 BYTES)   *
      *            LINE SEQUENTIAL, ASCENDING ACCOUNT NUMBER          *
      *            TR-DETAIL DEPENDS ON TR-TYPE                       *
      *****************************************************************
           05  TR-ACCOUNT-NO             PIC 9(07).
           05  TR-TYPE                   PIC X(01).
               88  TR-READING                VALUE 'R'.
               88  TR-PAYMENT                VALUE 'P'.
           05  TR-DATE                   PIC 9(08).
           05  TR-DETAIL                 PIC X(14).
           05  TR-READING-DETAIL         REDEFINES TR-DETAIL.
               10  TR-READ-KIND          PIC X(01).
                   88  TR-KIND-ACTUAL        VALUE 'A'.
                   88  TR-KIND-ESTIMATE      VALUE 'E'.
                   88  TR-KIND-WRAPPED       VALUE 'W'.
               10  TR-READ-VALUE         PIC 9(06).
               10  FILLER                PIC X(07).
           05  TR-PAYMENT-DETAIL         REDEFINES TR-DETAIL.
               10  TR-PAY-AMOUNT         PIC S9(07)V99.
               10  TR-PAY-METHOD         PIC X(01).
               10  FILLER                PIC X(04).
