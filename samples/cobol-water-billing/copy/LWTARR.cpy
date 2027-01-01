      *****************************************************************
      * LWTARR   - TARIFF RECORD                         (34 BYTES)   *
      *            LINE SEQUENTIAL, ANY ORDER, '*' IN COLUMN 1 IS     *
      *            A COMMENT                                          *
      *****************************************************************
           05  TF-CLASS                  PIC X(01).
               88  TF-COMMENT                VALUE '*'.
           05  TF-EFFECTIVE-DATE         PIC 9(08).
           05  TF-DAILY-CHARGE           PIC 9(02)V9(04).
           05  TF-BLOCK-LIMIT            PIC 9(05).
           05  TF-BLOCK1-RATE            PIC 9(01)V9(04).
           05  TF-BLOCK2-RATE            PIC 9(01)V9(04).
           05  TF-VAT-RATE               PIC V9(04).
