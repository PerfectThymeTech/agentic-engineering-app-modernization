      *****************************************************************
      * LWCUST   - CUSTOMER MASTER RECORD                (80 BYTES)   *
      *            SEQUENTIAL, FIXED LENGTH, ASCENDING ACCOUNT NUMBER *
      *            USE WITH COPY ... REPLACING ==:CU:== BY ==XX==.    *
      *****************************************************************
           05  :CU:-ACCOUNT-NO           PIC 9(07).
           05  :CU:-NAME                 PIC X(24).
           05  :CU:-CLASS                PIC X(01).
           05  :CU:-STATUS               PIC X(01).
               88  :CU:-ACTIVE               VALUE 'A'.
               88  :CU:-CLOSED               VALUE 'C'.
           05  :CU:-SUPPORT-FLAG         PIC X(01).
           05  :CU:-CONNECT-DATE         PIC 9(06).
           05  :CU:-LAST-READ-DATE       PIC 9(08).
           05  :CU:-LAST-READING         PIC 9(06).
           05  :CU:-AVG-DAILY-USE        PIC S9(05)V99   COMP-3.
           05  :CU:-BALANCE              PIC S9(07)V99   COMP-3.
           05  :CU:-YTD-CHARGES          PIC S9(07)V99   COMP-3.
           05  :CU:-BILL-COUNT           PIC S9(04)      COMP.
           05  FILLER                    PIC X(10).
