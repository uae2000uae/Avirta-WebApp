"""The QR encoder (contents/qr.py) against values from the QR standard, plus a
round trip through a small decoder written separately here."""
import pytest

from contents import qr


def test_reed_solomon_matches_the_worked_hello_world_example():
    data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236]
    assert qr._rs_remainder(data, qr._rs_divisor(13)) == [168, 72, 22, 82, 217, 54, 156, 0, 46, 15, 180, 122, 16]


def test_format_and_version_bits_match_the_standard_tables():
    assert format(qr.format_bits(0, ecl=1), "015b") == "111011111000100"   # L, mask 0
    assert format(qr.format_bits(0), "015b") == "101010000010010"          # M, mask 0
    assert format(qr.version_bits(7), "018b") == "000111110010010100"


def test_capacity_and_alignment_match_the_standard_tables():
    assert [qr._data_codewords(v) for v in range(1, 11)] == [16, 28, 44, 64, 86, 108, 124, 154, 182, 216]
    assert qr._alignment_positions(7) == [6, 22, 38] and qr._alignment_positions(10) == [6, 28, 50]


# -- an independent reader ---------------------------------------------------
def _function_mask(size, ver):
    """Cells that are not data: finders + separators + format, timing,
    alignment, version, dark module."""
    f = [[False] * size for _ in range(size)]
    for y in range(size):
        for x in range(size):
            if (x < 9 and y < 9) or (x >= size - 8 and y < 9) or (x < 9 and y >= size - 8):
                f[y][x] = True
            if x == 6 or y == 6:
                f[y][x] = True
    pos = qr._alignment_positions(ver)
    corner = lambda x, y: (x < 9 and y < 9) or (x >= size - 8 and y < 9) or (x < 9 and y >= size - 8)
    for ay in pos:
        for ax in pos:
            if corner(ax, ay):
                continue                       # would overlap a finder
            for y in range(ay - 2, ay + 3):
                for x in range(ax - 2, ax + 3):
                    f[y][x] = True
    if ver >= 7:
        for i in range(6):
            for j in range(3):
                f[i][size - 11 + j] = f[size - 11 + j][i] = True
    return f


def _read(grid):
    size = len(grid)
    ver = (size - 17) // 4
    # Format bits, first copy, bit 14 first: row 8 left to right then column 8 bottom-up.
    seq = [(0, 8), (1, 8), (2, 8), (3, 8), (4, 8), (5, 8), (7, 8), (8, 8), (8, 7),
           (8, 5), (8, 4), (8, 3), (8, 2), (8, 1), (8, 0)]
    word = 0
    for x, y in seq:
        word = word << 1 | grid[y][x]
    # Second copy, bit 14 first: column 8 bottom-up, then row 8 right part left to right.
    seq2 = [(8, size - 1 - i) for i in range(7)] + [(size - 8 + i, 8) for i in range(8)]
    word2 = 0
    for x, y in seq2:
        word2 = word2 << 1 | grid[y][x]
    assert word == word2, "the two format copies differ"
    valid = {qr.format_bits(m): m for m in range(8)}
    assert word in valid, "format bits are not level M"
    mask = valid[word]
    assert grid[size - 8][8], "dark module missing"

    func = _function_mask(size, ver)
    bits = []
    col = size - 1
    up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for y in rows:
            for x in (col, col - 1):
                if not func[y][x]:
                    bit = grid[y][x] ^ qr._MASKS[mask](x, y)
                    bits.append(int(bit))
        up = not up
        col -= 2
    raw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) // 8 * 8, 8)]

    blocks_n, ecc = qr._NUM_BLOCKS[ver], qr._ECC_PER_BLOCK[ver]
    total = qr._raw_data_modules(ver) // 8
    short = total // blocks_n
    n_short = blocks_n - total % blocks_n
    data_lens = [short - ecc + (0 if i < n_short else 1) for i in range(blocks_n)]
    blocks = [[] for _ in range(blocks_n)]
    k = 0
    for i in range(max(data_lens)):
        for b in range(blocks_n):
            if i < data_lens[b]:
                blocks[b].append(raw[k]); k += 1
    for i in range(ecc):
        for b in range(blocks_n):
            blocks[b].append(raw[k]); k += 1
    data = []
    for b, blk in enumerate(blocks):
        d, e = blk[:data_lens[b]], blk[data_lens[b]:]
        assert qr._rs_remainder(d, qr._rs_divisor(ecc)) == e, "error correction does not match"
        data += d

    stream = "".join(format(b, "08b") for b in data)
    assert stream[:4] == "0100", "not byte mode"
    count_len = 8 if ver <= 9 else 16
    n = int(stream[4:4 + count_len], 2)
    start = 4 + count_len
    return bytes(int(stream[start + 8 * i:start + 8 * i + 8], 2) for i in range(n)).decode("utf-8")


@pytest.mark.parametrize("text", [
    "https://avirta-s2bxcptflq-uc.a.run.app/join_room?room=fastest_35749d0a",
    "https://avirta-s2bxcptflq-uc.a.run.app/hex/play/82264b9f",
    "http://localhost:8080/join_room?room=room_92042118",
    "https://example.test/" + "x" * 150,             # a version 7+ code (version bits)
])
def test_codes_read_back_to_the_same_link(text):
    grid = [[int(c) for c in row] for row in qr.encode(text)]
    assert _read(grid) == text


def test_svg_has_the_quiet_zone_and_one_path():
    svg = qr.qr_svg("http://localhost/join")
    assert svg.startswith('<svg class="qr-code"') and svg.count("<path") == 1
    size = len(qr.encode("http://localhost/join")) + 8
    assert f'viewBox="0 0 {size} {size}"' in svg
