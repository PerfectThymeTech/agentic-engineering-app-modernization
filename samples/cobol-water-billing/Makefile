COBC     ?= cobc
COBFLAGS ?= -x -std=default -Wall

BIN       = build/bin
COPYBOOKS = $(wildcard copy/*.cpy)

.PHONY: all test clean

all: $(BIN)/lwbill $(BIN)/lwsumm $(BIN)/lwdatx

$(BIN)/lwbill: src/LWBILL.cob src/LWEDIT.cob src/LWTARF.cob src/LWCALC.cob src/LWDATE.cob
$(BIN)/lwsumm: src/LWSUMM.cob
$(BIN)/lwdatx: src/LWDATX.cob src/LWDATE.cob

$(BIN)/%: $(COPYBOOKS)
	@mkdir -p $(BIN)
	$(COBC) $(COBFLAGS) -I copy -o $@ $(filter %.cob,$^)

test: all
	bash tests/run-tests.sh

clean:
	rm -rf build
