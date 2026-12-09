# Booth's algorithm

def print_binary(a):
    i = 128

    while(i > 0):
        if ((a & i) != 0):
            print("1", end="")
        else:
            print("0", end="")
        i = i // 2

def adc(a,b,carry):
    assert (a >= 0) and (a < 256)
    assert (b >= 0) and (b < 256)
    assert (carry == 0) or (carry == 1)
    return ((a+b+carry) & 255, 1 if ((a+b+carry) > 255) else 0)

def sbc(a,b,carry):
    assert (a >= 0) and (a < 256)
    assert (b >= 0) and (b < 256)
    assert (carry == 0) or (carry == 1)
    return ((a-b-(1-carry)) & 255, 1 if ((a-b-(1-carry)) > 255) else 0)


def negate(a):
    assert (a >= 0) and (a < 256)
    return sbc(0, a, 1);

def shift_left(a, carry):
    assert (a >= 0) and (a < 256)
    return ((a*2+carry) & 255, 1 if ((a*2+carry) > 255) else 0)

def shift_right(a, carry):
    assert (a >= 0) and (a < 256)
    return (a//2, a & 1)

if __name__ == '__main__':
    pl = 6
    ph = 0
    mu = 3

    carry = 0
    for x in range(16):
        a = pl
        if carry:
            carry = a & 1
            if not carry:
                ph, carry = adc(ph, mu, carry)
        else:
            carry = a & 1
            if carry:
                ph, carry = sbc(ph, mu, carry)

        if (x != 15):
            # sign preserving shift
            carry = 1 if ((ph & 128) != 0) else 0
            ph, carry = shift_right(ph, carry)
            pl, carry = shift_right(pl, carry)
    print(pl, ph)
