// Runs a routine's one-time init code (the ';! init:' header line) and saves the resulting
// 64K of memory, which the tester then loads in place of the assembled binary. It also
// reports how many bytes of tables the init code built: bytes it wrote outside the binary,
// not counting zero page and the stack.
//
//   init inputfile loadaddr initaddr outputfile

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#include "6502.h"

#define MAX_CYCLES 100000000

static zuint8 myread(void *context, zuint16 address) {
    return ((zuint8 *)context)[address];
}

static unsigned char written[65536];

static void mywrite(void *context, zuint16 address, zuint8 value) {
    written[address] = 1;
    ((zuint8 *)context)[address] = value;
}

int main(int argc, char *argv[]) {
    if (argc != 5) {
        fprintf(stderr, "usage: %s inputfile loadaddr initaddr outputfile\n", argv[0]);
        return 2;
    }
    unsigned long load_address = strtoul(argv[2], NULL, 0);
    unsigned long init_address = strtoul(argv[3], NULL, 0);
    if ((load_address > 65535) || (init_address > 65535)) {
        fprintf(stderr, "ERROR: addresses must be in range 0 to 65535\n");
        return 2;
    }

    zuint8 *memory = calloc(65536, 1);
    FILE   *input  = fopen(argv[1], "rb");
    if (!input) {
        fprintf(stderr, "ERROR: input file could not be opened\n");
        return 2;
    }
    size_t size = fread(memory + load_address, 1, 65536 - load_address, input);
    fclose(input);

    static M6502 machine;
    memset(&machine, 0, sizeof(machine));
    machine.context  = memory;
    machine.read     = &myread;
    machine.write    = &mywrite;
    machine.state.s  = 0;                   // empty stack: the final RTS pulls two bytes
    machine.state.pc = (zuint16) init_address;

    uint64_t cycles = 0;
    do {
        cycles += m6502_run(&machine, 1);
        if (cycles > MAX_CYCLES) {
            fprintf(stderr, "the init routine at $%04lx did not return within %d cycles\n", init_address, MAX_CYCLES);
            return 1;
        }
    }
    while(machine.state.s != 2);

    FILE *output = fopen(argv[4], "wb");
    if (!output || (fwrite(memory, 1, 65536, output) != 65536) || (fclose(output) != 0)) {
        fprintf(stderr, "ERROR: output file could not be written\n");
        return 2;
    }
    unsigned long table_bytes = 0;
    for(unsigned long address = 0x200; address < 65536; address++) {
        if (written[address] && ((address < load_address) || (address >= load_address + size))) {
            table_bytes++;
        }
    }
    printf("init routine took %llu cycles\n", (unsigned long long) cycles);
    printf("table bytes = %lu\n", table_bytes);
    return 0;
}
