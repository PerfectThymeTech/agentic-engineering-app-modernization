      *****************************************************************
      * LWEDITP  - PARAMETERS OF LWEDIT                               *
      *   EP-REASON IS SPACES WHEN THE RECORD IS ACCEPTED, OTHERWISE  *
      *   AN EXCEPTION CODE FROM LWMSGS                               *
      *****************************************************************
       01  EDIT-PARMS.
           05  EP-RECORD-TYPE            PIC X(01).
               88  EP-CUSTOMER               VALUE 'C'.
               88  EP-TRANSACTION            VALUE 'T'.
           05  EP-RUN-DATE               PIC 9(08).
           05  EP-REASON                 PIC X(03).
               88  EP-ACCEPTED               VALUE SPACES.
