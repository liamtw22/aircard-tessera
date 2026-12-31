"""Puts another picture into the AirCard's start-up picture block (erase block 7 of `cust`), as pages for `nandraw write`.

    python splash.py BLOCK.raw PICTURE.png OUT.raw      BLOCK.raw: `nandraw read /dev/mtd1 7 1`, the block as it is now

The start code (SBL2) draws picture 0, 265 x 63 points, in the middle of a white screen before Linux starts. The block has a
header of 0x190 bytes, an 84-byte table, three pictures of 16-bit points
(blue in the top 5 bits, then 6 bits green, then 5 bits red) and unused bytes. Only the points of picture 0 and the checksum
of the pictures (0x118) change; everything else stays byte for byte."""
import binascii
import pathlib
import struct
import sys

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ecc  # noqa: E402

W, H, HEAD, TABLE, SIZE, PAGE = 265, 63, 0x190, 84, 0x1c462, 2112


def crc(data):
    return binascii.crc32(data) ^ 0xffffffff


def read(raw):
    """The block's data with wrong bits put right, one entry per page; None for an empty page."""
    pages, fixed = [], 0
    for i in range(0, len(raw), PAGE):
        page = raw[i:i + PAGE]
        if page.count(0xff) == PAGE:
            pages.append(None)
            continue
        out = b''
        for data, parity in ecc.split(page):
            good, state = ecc.fix(data, parity)
            if good is None:
                raise SystemExit(f'page {i // PAGE} has more wrong bytes than can be put right; read the block again')
            fixed += state
            out += good
        pages.append(out)
    return pages, fixed


def points(image):
    image = image.convert('RGB')
    if image.size != (W, H):
        raise SystemExit(f'the picture must be {W} x {H} points, not {image.size}')
    return b''.join(struct.pack('<H', (b >> 3) << 11 | (g >> 2) << 5 | r >> 3) for r, g, b in (image.get_flattened_data() if hasattr(image, 'get_flattened_data') else image.getdata()))


def main():
    raw = pathlib.Path(sys.argv[1]).read_bytes()
    if len(raw) != 64 * PAGE:
        raise SystemExit(f'{sys.argv[1]} is not one whole block')
    pages, fixed = read(raw)
    used = next(i for i, p in enumerate(pages) if p is None)
    if any(p is not None for p in pages[used:]):
        raise SystemExit('the block has a gap; not the picture block')
    data = bytearray(b''.join(pages[:used]))
    if struct.unpack_from('>I', data, 0x118)[0] != crc(data[HEAD:HEAD + SIZE]):
        raise SystemExit('the checksum of the block as it is does not fit; nothing written')
    before = bytes(data)
    new = points(Image.open(sys.argv[2]))
    data[HEAD + TABLE:HEAD + TABLE + len(new)] = new
    struct.pack_into('>I', data, 0x118, crc(data[HEAD:HEAD + SIZE]))
    out = b''.join(ecc.page(bytes(data[i:i + 2048])) for i in range(0, len(data), 2048)) + b'\xff' * PAGE * (64 - used)
    back, wrong = read(out)
    assert wrong == 0 and b''.join(back[:used]) == bytes(data) and len(out) == len(raw)
    changed = [i for i in range(len(data)) if data[i] != before[i]]
    assert all(0x118 <= i < 0x11c or HEAD + TABLE <= i < HEAD + TABLE + len(new) for i in changed)
    pathlib.Path(sys.argv[3]).write_bytes(out)
    print(f'{used} pages, {fixed} pieces of the old block repaired, {len(changed)} bytes changed, checksum {struct.unpack_from(">I", data, 0x118)[0]:08x}')


main()
