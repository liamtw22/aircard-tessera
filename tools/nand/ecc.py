"""The AirCard's flash pages as they are on the chip: 4 pieces of 528 bytes. In the bootloader's sections (cust, sbl2, aboot ...) a piece
is 512 data bytes, 10 bytes of Reed-Solomon parity (10-bit symbols, x^10+x^3+1, roots a^1..a^8, a data byte is one symbol) and 5 bytes FF.
Byte 464 of a piece is the bad-block mark and never data. Linux's own reading of those sections is wrong in about a byte a page."""
EXP, LOG = [0] * 2046, [0] * 1024
x = 1
for e in range(1023):
    EXP[e] = EXP[e + 1023] = x; LOG[x] = e; x <<= 1
    if x & 1024: x ^= 0x409
def mul(a, b): return EXP[LOG[a] + LOG[b]] if a and b else 0
GEN = [1]
for i in range(1, 9):
    g = GEN + [0]
    for k in range(len(GEN)): g[k + 1] ^= mul(GEN[k], EXP[i])
    GEN = g
def parity(data):
    r = [0] * 8
    for b in data:
        f = b ^ r[0]; r = r[1:] + [0]
        if f:
            for k in range(8): r[k] ^= mul(GEN[k + 1], f)
    return sum(s << 10 * k for k, s in enumerate(r)).to_bytes(10, 'little')
def split(page):
    for k in range(4):
        q = page[k * 528:k * 528 + 528]; q = q[:464] + q[465:]; yield q[:512], q[512:522]
def page(data):
    """One page of 2048 bytes in the bootloader's format, 2112 bytes as nandraw writes them."""
    out = b''
    for k in range(4):
        d = bytes(data[k * 512:k * 512 + 512]); out += d[:464] + b'\xff' + d[464:] + parity(d) + b'\xff' * 5
    return out
def fix(data, par):
    """The data with a single wrong byte put right; None if it is worse."""
    word = list(data) + [int.from_bytes(par, 'little') >> 10 * k & 1023 for k in range(8)]
    def syn(w):
        o = []
        for i in range(1, 9):
            s = 0
            for v in w: s = mul(s, EXP[i]) ^ v
            o.append(s)
        return o
    s = syn(word)
    if not any(s): return data, 0
    if all(s):
        at = (LOG[s[1]] - LOG[s[0]]) % 1023; val = EXP[(LOG[s[0]] - at) % 1023]
        if at < len(word):
            word[len(word) - 1 - at] ^= val
            if not any(syn(word)): return bytes(word[:len(data)]), 1
    return None, 2
