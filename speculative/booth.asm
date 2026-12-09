; Written by Claude AI (30 Apr 2026)
; ----------------------------------

; =============================================================================
;  Booth's Algorithm – 8×8 Signed Multiplication (16-bit result)
;  Target: 6502 / 65C02  (NMOS 6502 compatible)
; =============================================================================
;
;  ALGORITHM OVERVIEW
;  ------------------
;  Booth's algorithm multiplies two signed (two's complement) 8-bit integers
;  and produces a signed 16-bit result.
;
;  Registers used (all in Zero Page):
;
;    M_LO / M_HI   – Multiplicand M, sign-extended to 16 bits
;    NM_LO / NM_HI – Negated multiplicand (-M), pre-computed
;    A_LO / A_HI   – Accumulator (high word of the working product)
;    Q_REG         – Multiplier register (shifts right each step)
;    Q_1           – The extra "previous LSB" bit (0 or 1)
;    COUNT         – Loop counter (8 iterations)
;
;  Each of the 8 steps:
;    1. Examine (Q_REG bit 0, Q_1):
;         01 → A += M   (beginning of a run of 1s)
;         10 → A -= M   (end of a run of 1s)
;         00 / 11 → do nothing
;    2. Arithmetic right-shift the 32-bit value {A_HI,A_LO,Q_REG,Q_1}
;       by 1 bit, preserving A_HI's sign bit.
;
;  After 8 steps the 16-bit product is in {A_HI, A_LO, Q_REG} but because
;  Q_REG has shifted out its original bits and taken on the lower 8 bits of
;  the product, the final result is simply {A_HI, Q_REG}.
;
;  CALLING CONVENTION
;  ------------------
;    Store the multiplicand in MULTIPLICAND and the multiplier in MULTIPLIER
;    before calling BOOTH.  After the call the signed 16-bit result is in
;    RESULT_HI (high byte) and RESULT_LO (low byte).
;
; =============================================================================

; --- Assembler directives (ca65 / DASM style) ---------------------------------
;     Change ORG to suit your target (C64 BASIC area, 6502 monitor, etc.)

        * = $0300           ; Load address – adjust as needed

; --- Zero-page variables ------------------------------------------------------
;     Placed at $10-$1C; relocate if your ZP is already occupied.

M_LO    = $10                  ; Multiplicand, low byte  (sign-extended)
M_HI    = $11                  ; Multiplicand, high byte
NM_LO   = $12                  ; -Multiplicand, low byte
NM_HI   = $13                  ; -Multiplicand, high byte
A_LO    = $14                  ; Accumulator, low byte
A_HI    = $15                  ; Accumulator, high byte
Q_REG   = $16                  ; Multiplier shift register
Q_1     = $17                  ; Previous LSB of Q
COUNT   = $18                  ; Loop counter

; --- I/O locations (visible results) -----------------------------------------
MULTIPLICAND = $20             ; Caller writes 8-bit signed multiplicand here
MULTIPLIER   = $21             ; Caller writes 8-bit signed multiplier here
RESULT_LO    = $22             ; Routine writes low  byte of product here
RESULT_HI    = $23             ; Routine writes high byte of product here

; =============================================================================
;  BOOTH  –  Main entry point
; =============================================================================
BOOTH:
        ; -----------------------------------------------------------------
        ; 1. Sign-extend the 8-bit multiplicand into the 16-bit M register
        ; -----------------------------------------------------------------
        LDA     MULTIPLICAND
        STA     M_LO
        ; Propagate sign bit into M_HI: if bit 7 set → M_HI = $FF, else $00
        BPL     M_POS
        LDA     #$FF
        BNE     M_STORE         ; always taken
M_POS:  LDA     #$00
M_STORE: STA    M_HI

        ; -----------------------------------------------------------------
        ; 2. Pre-compute -M (two's complement negation of the 16-bit value)
        ;    -M = ~M + 1
        ; -----------------------------------------------------------------
        SEC                     ; Prime carry for subtraction
        LDA     #$00
        SBC     M_LO            ; $00 - M_LO
        STA     NM_LO
        LDA     #$00
        SBC     M_HI            ; $00 - M_HI (with borrow)
        STA     NM_HI

        ; -----------------------------------------------------------------
        ; 3. Initialise working registers
        ; -----------------------------------------------------------------
        LDA     MULTIPLIER
        STA     Q_REG           ; Q ← multiplier

        LDA     #$00
        STA     A_LO            ; A ← 0
        STA     A_HI
        STA     Q_1             ; Q_1 ← 0  (the virtual bit to the right of Q)

        LDA     #$08
        STA     COUNT           ; 8 iterations for an 8-bit multiplier

; =============================================================================
;  MAIN LOOP
; =============================================================================
LOOP:
        ; -----------------------------------------------------------------
        ; 4. Inspect (Q_REG[0], Q_1)
        ; -----------------------------------------------------------------
        LDA     Q_REG
        AND     #$01            ; isolate LSB of Q
        TAX                     ; X = Q[0]

        ; Build the two-bit selector in A: (Q[0] << 1) | Q_1
        ASL                     ; A = Q[0] << 1
        ORA     Q_1             ; A = (Q[0]<<1) | Q_1

        ; Check for "01" → add M
        CMP     #$01
        BEQ     DO_ADD

        ; Check for "10" → subtract M  (i.e. add -M)
        CMP     #$02
        BEQ     DO_SUB

        ; "00" or "11" → no arithmetic, just shift
        JMP     DO_SHIFT

; -----------------------------------------------------------------
; ADD M to Accumulator:  A += M
; -----------------------------------------------------------------
DO_ADD:
        CLC
        LDA     A_LO
        ADC     M_LO
        STA     A_LO
        LDA     A_HI
        ADC     M_HI
        STA     A_HI
        JMP     DO_SHIFT

; -----------------------------------------------------------------
; SUBTRACT M (add -M):  A += -M
; -----------------------------------------------------------------
DO_SUB:
        CLC
        LDA     A_LO
        ADC     NM_LO
        STA     A_LO
        LDA     A_HI
        ADC     NM_HI
        STA     A_HI
        ; fall through to shift

; =============================================================================
;  ARITHMETIC RIGHT SHIFT of {A_HI, A_LO, Q_REG, Q_1} by 1
;
;  The shift chain (MSB → LSB):
;    A_HI[7] stays (sign extend) → A_HI → A_LO → Q_REG → Q_1
;
;  The 6502 has no arithmetic shift right, so we emulate it:
;    • Save A_HI[7] (sign bit) in carry before shifting.
;    • Use ROR to rotate right through carry for each byte.
;    • After all four pieces are shifted, Q_1 holds the bit that fell off
;      the right end of Q_REG, which is exactly the new Q_1 for the next step.
; =============================================================================
DO_SHIFT:
        ; Save the new Q_1 = old Q_REG[0] (already in X from the inspection)
        ; We'll write it after the shift so it doesn't interfere.
        ; X still holds Q_REG[0] from the LSB extraction above.

        ; Step A: arithmetic right-shift A_HI
        ;   Replicate sign bit into carry, then ROR.
        LDA     A_HI
        ASL                     ; bit 7 → carry, rest shifted left (throwaway)
        ROR     A_HI            ; carry (=sign) → bit 7, rest shift right

        ; Step B: ROR A_LO (MSB gets bit that fell out of A_HI)
        ROR     A_LO

        ; Step C: ROR Q_REG (MSB gets bit that fell out of A_LO)
        ROR     Q_REG

        ; The bit that fell out of Q_REG (now in carry) becomes the new Q_1
        ; but we already captured the old Q_REG[0] in X for the NEXT iteration.
        ; Update Q_1 with the value we captured at the top of the loop.
        STX     Q_1

        ; -----------------------------------------------------------------
        ; 5. Decrement counter and loop
        ; -----------------------------------------------------------------
        DEC     COUNT
        BNE     LOOP

; =============================================================================
;  STORE RESULT
;  After 8 iterations: high byte = A_HI, low byte = Q_REG
; =============================================================================
DONE:
        LDA     Q_REG
        STA     RESULT_LO
        LDA     A_HI
        STA     RESULT_HI
        RTS

; =============================================================================
;  TEST HARNESS  (comment out if embedding in a larger program)
;
;  Runs four signed multiply cases and stores results at $30-$37.
;  Assemble and run from $0300 on your simulator/emulator.
; =============================================================================
        * =    $0400           ; Leave room for BOOTH routine above

TESTS:
        ; Test 1:  3 × -4 = -12  ($FFF4)
        LDA     #$03            ;  3
        STA     MULTIPLICAND
        LDA     #$FC            ; -4  (two's complement)
        STA     MULTIPLIER
        JSR     BOOTH
        LDA     RESULT_LO
        STA     $30             ; expect $F4
        LDA     RESULT_HI
        STA     $31             ; expect $FF

        ; Test 2: -3 × -4 = 12  ($000C)
        LDA     #$FD            ; -3
        STA     MULTIPLICAND
        LDA     #$FC            ; -4
        STA     MULTIPLIER
        JSR     BOOTH
        LDA     RESULT_LO
        STA     $32             ; expect $0C
        LDA     RESULT_HI
        STA     $33             ; expect $00

        ; Test 3:  7 × 3 = 21  ($0015)
        LDA     #$07
        STA     MULTIPLICAND
        LDA     #$03
        STA     MULTIPLIER
        JSR     BOOTH
        LDA     RESULT_LO
        STA     $34             ; expect $15
        LDA     RESULT_HI
        STA     $35             ; expect $00

        ; Test 4: -6 × 5 = -30  ($FFE2)
        LDA     #$FA            ; -6
        STA     MULTIPLICAND
        LDA     #$05
        STA     MULTIPLIER
        JSR     BOOTH
        LDA     RESULT_LO
        STA     $36             ; expect $E2
        LDA     RESULT_HI
        STA     $37             ; expect $FF

        BRK                     ; Return to monitor / simulator

.end
