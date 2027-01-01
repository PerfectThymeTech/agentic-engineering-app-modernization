      *****************************************************************
      * LWDATEP  - PARAMETERS OF LWDATE                               *
      *                                                               *
      *   VALD  CHECK DATE-1                                          *
      *   DIFF  DAYS = DATE-2 MINUS DATE-1                            *
      *   ADDD  DATE-2 = DATE-1 PLUS DAYS                             *
      *   DUED  AS ADDD, MOVED ON TO THE NEXT WORKING DAY             *
      *   WIND  DATE-2 = SHORT-DATE (YYMMDD) WITH CENTURY             *
      *                                                               *
      *   STATUS 00 OK, 10 DATE-1 OR SHORT-DATE NOT VALID,            *
      *          11 DATE-2 NOT VALID, 90 UNKNOWN FUNCTION             *
      *****************************************************************
       01  DATE-PARMS.
           05  DP-FUNCTION               PIC X(04).
           05  DP-DATE-1                 PIC 9(08).
           05  DP-DATE-2                 PIC 9(08).
           05  DP-SHORT-DATE             PIC 9(06).
           05  DP-DAYS                   PIC S9(05)      COMP-3.
           05  DP-STATUS                 PIC 9(02).
               88  DP-OK                     VALUE 0.
