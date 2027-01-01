      *****************************************************************
      * LWTARFP  - PARAMETERS OF LWTARF                               *
      *                                                               *
      *   LOAD  READ THE TARIFF FILE INTO STORAGE                     *
      *   FIND  RATES OF A CLASS THAT ARE IN FORCE ON A DATE          *
      *                                                               *
      *   STATUS 00 OK, 04 NO TARIFF, 12 TABLE FULL, 16 FILE ERROR    *
      *****************************************************************
       01  TARIFF-PARMS.
           05  TP-FUNCTION               PIC X(04).
           05  TP-CLASS                  PIC X(01).
           05  TP-DATE                   PIC 9(08).
           05  TP-DAILY-CHARGE           PIC 9(02)V9(04).
           05  TP-BLOCK-LIMIT            PIC 9(05).
           05  TP-BLOCK1-RATE            PIC 9(01)V9(04).
           05  TP-BLOCK2-RATE            PIC 9(01)V9(04).
           05  TP-VAT-RATE               PIC V9(04).
           05  TP-STATUS                 PIC 9(02).
               88  TP-OK                     VALUE 0.
           05  TP-FILE-STATUS            PIC X(02).
