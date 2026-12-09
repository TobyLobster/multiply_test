def booths_algorithm(multiplicand: int, multiplier: int, bits: int = 8) -> int:
    """
    Multiply two signed integers using Booth's Algorithm.

    Booth's algorithm handles signed binary multiplication by examining pairs
    of bits in the multiplier and performing additions/subtractions accordingly.

    Args:
        multiplicand: The number to be multiplied (M)
        multiplier:   The number to multiply by (Q)
        bits:         Bit width for the operation (default: 8)

    Returns:
        The product of multiplicand * multiplier
    """
    M = multiplicand
    Q = multiplier
    n = bits

    # Mask to keep values within n bits
    mask = (1 << n) - 1

    # Registers
    A = 0       # Accumulator
    Q_reg = Q & mask  # Multiplier register (n bits)
    Q_1 = 0     # Extra bit (Q[-1]), initially 0

    print(f"\n{'='*65}")
    print(f"  Booth's Algorithm: {M} × {Q}  (bit width = {n})")
    print(f"{'='*65}")
    print(f"  M  = {M:>{n}b}  ({M})")
    print(f"  Q  = {Q_reg:>0{n}b}  ({Q})")
    print(f"{'='*65}")
    print(f"  {'Step':<6} {'A':^{n}} {'Q':^{n}} {'Q-1':<4} {'Operation'}")
    print(f"  {'-'*6} {'-'*n} {'-'*n} {'-'*4} {'-'*15}")

    def to_signed(val, width):
        """Convert an unsigned n-bit value to a signed Python int."""
        if val >= (1 << (width - 1)):
            val -= (1 << width)
        return val

    def fmt(val, width):
        """Format a value as an unsigned n-bit binary string."""
        return f"{val & ((1 << width) - 1):>0{width}b}"

    print(f"  {'Init':<6} {fmt(A, n)} {fmt(Q_reg, n)} {Q_1:<4}")

    for step in range(1, n + 1):
        Q0 = Q_reg & 1  # LSB of Q register

        # Determine operation based on (Q0, Q_1)
        if Q0 == 1 and Q_1 == 0:
            # Subtract M from A
            A = (A - M) & mask
            operation = "A = A - M"
        elif Q0 == 0 and Q_1 == 1:
            # Add M to A
            A = (A + M) & mask
            operation = "A = A + M"
        else:
            operation = "No operation"

        # Arithmetic right shift of {A, Q, Q_1} combined
        # Preserve the sign bit of A
        sign_bit = (A >> (n - 1)) & 1
        Q_1 = Q_reg & 1
        Q_reg = ((Q_reg >> 1) | ((A & 1) << (n - 1))) & mask
        A = ((A >> 1) | (sign_bit << (n - 1))) & mask

        print(f"  {step:<6} {fmt(A, n)} {fmt(Q_reg, n)} {Q_1:<4} {operation}")

    # The result spans {A, Q_reg} as a 2n-bit signed number
    result_unsigned = (to_signed(A, n) << n) | Q_reg
    # Interpret Q_reg as unsigned lower half
    result = (to_signed(A, n) << n) + Q_reg

    print(f"{'='*65}")
    print(f"  Result  →  A={fmt(A,n)}  Q={fmt(Q_reg,n)}")
    print(f"  Product = {M} × {Q} = {result}")
    print(f"{'='*65}\n")

    return result


# ── Demo ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    test_cases = [
        (3,  -4, 4),   #  3 × -4  = -12
        (-3, -4, 4),   # -3 × -4  =  12
        (7,   3, 6),   #  7 ×  3  =  21
        (-6,  5, 6),   # -6 ×  5  = -30
        (2,   2, 4),   #  2 ×  2  =   4
    ]

    for M, Q, bits in test_cases:
        result = booths_algorithm(M, Q, bits)
        expected = M * Q
        status = "✓" if result == expected else "✗"
        print(f"  {status}  {M} × {Q} = {result}  (expected {expected})\n")
