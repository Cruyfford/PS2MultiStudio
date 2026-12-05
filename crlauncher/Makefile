# Cruyfford PS2 Launcher - build with ps2dev (PS2SDK + gsKit)
EE_BIN = CRLAUNCH.ELF
IRX = sio2man_irx.o padman_irx.o libsd_irx.o audsrv_irx.o
EE_OBJS = src/main.o $(IRX)
EE_INCS += -I$(GSKIT)/include
EE_LDFLAGS += -L$(GSKIT)/lib -s
EE_LIBS = -lgskit_toolkit -lgskit -ldmakit -laudsrv -lpad -lpatches -lm -lc -lkernel
EE_CFLAGS += -Os

all: $(EE_BIN)

%_irx.c: $(PS2SDK)/iop/irx/%.irx
	bin2c $< $@ $*_irx

clean:
	rm -f $(EE_BIN) $(EE_OBJS) *_irx.c

include $(PS2SDK)/samples/Makefile.pref
include $(PS2SDK)/samples/Makefile.eeglobal
