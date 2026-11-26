"""Code 128 and QR Code encoders in plain Python (FreeCAD ships neither), for the part labels.

Both follow the published standards so any scanner reads them:

- Code 128 (ISO/IEC 15417): code set B for text, code set C for an even string of digits, the
  modulo-103 check symbol, the stop pattern and a quiet zone of 10 modules on each side.
- QR Code (ISO/IEC 18004): numeric, alphanumeric or byte mode (UTF-8, with an ECI header when the
  text is not ASCII), versions 1–10, error correction L/M/Q/H, Reed–Solomon over GF(256) with the
  polynomial 0x11D, block interleaving, the eight masks scored by the four penalty rules, format
  and version information. The structure follows Project Nayuki's reference implementation (MIT).

The result is a matrix of booleans (True = dark) without the quiet zone; painting it is up to the
caller. Pure Python: no FreeCAD, no Qt.
"""
from dataclasses import dataclass
import re

# ------------------------------------------------------------------------------------------- Code 128
# Bar/space widths of the 107 symbols (value 0–105, then the stop symbol), bar first.
CODE128_PATTERNS = (
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312", "132212", "221213",
    "221312", "231212", "112232", "122132", "122231", "113222", "123122", "123221", "223211", "221132",
    "221231", "213212", "223112", "312131", "311222", "321122", "321221", "312212", "322112", "322211",
    "212123", "212321", "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121", "313121", "211331",
    "231131", "213113", "213311", "213131", "311123", "311321", "331121", "312113", "312311", "332111",
    "314111", "221411", "431111", "111224", "111422", "121124", "121421", "141122", "141221", "112214",
    "112412", "122114", "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112", "421211", "212141",
    "214121", "412121", "111143", "111341", "131141", "114113", "114311", "411113", "411311", "113141",
    "114131", "311141", "411131", "211412", "211214", "211232", "2331112",
)
START_B, START_C, STOP = 104, 105, 106
QUIET_ZONE = 10


class BarcodeError(ValueError):
    """The text cannot be encoded (unsupported characters or too long)."""


def code128_values(text: str) -> list[int]:
    """Symbol values: start, data, check (the stop symbol is added by ``code128_modules``)."""
    if not text:
        raise BarcodeError("empty text")
    if len(text) % 2 == 0 and text.isdigit() and text.isascii():
        values = [START_C] + [int(text[i:i + 2]) for i in range(0, len(text), 2)]
    else:
        if any(not 32 <= ord(ch) <= 126 for ch in text):
            raise BarcodeError("Code 128 set B takes printable ASCII only")
        values = [START_B] + [ord(ch) - 32 for ch in text]
    check = (values[0] + sum(position * value for position, value in enumerate(values[1:], 1))) % 103
    return values + [check]


def code128_modules(text: str, quiet: int = QUIET_ZONE) -> list[bool]:
    """Narrow modules from left to right (True = bar), quiet zones included."""
    modules = [False] * quiet
    for value in code128_values(text) + [STOP]:
        dark = True
        for width in CODE128_PATTERNS[value]:
            modules.extend([dark] * int(width))
            dark = not dark
    return modules + [False] * quiet


# ------------------------------------------------------------------------------------------- QR Code
ECC_LEVELS = ("L", "M", "Q", "H")
_FORMAT_BITS = {"L": 1, "M": 0, "Q": 3, "H": 2}
MAX_VERSION = 10
# Versions 1–10 (index 0 unused): error correction codewords per block and number of blocks.
_ECC_PER_BLOCK = {
    "L": (0, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18),
    "M": (0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26),
    "Q": (0, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24),
    "H": (0, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28),
}
_BLOCKS = {
    "L": (0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4),
    "M": (0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5),
    "Q": (0, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8),
    "H": (0, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8),
}
ALPHANUMERIC = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"
_MODE_BITS = {"numeric": 0b0001, "alphanumeric": 0b0010, "byte": 0b0100}
_COUNT_BITS = {"numeric": (10, 12, 14), "alphanumeric": (9, 11, 13), "byte": (8, 16, 16)}
UTF8_ECI = 26


@dataclass(frozen=True)
class Segment:
    mode: str
    count: int                 # characters (numeric/alphanumeric) or bytes
    bits: tuple[int, ...]      # data bits after the count
    eci: int | None = None     # ECI designator written before the segment


def _append(bits: list[int], value: int, length: int) -> None:
    bits.extend((value >> i) & 1 for i in reversed(range(length)))


def make_segment(text: str) -> Segment:
    """The most compact single mode for the whole text."""
    bits: list[int] = []
    if text and re.fullmatch(r"[0-9]+", text):
        for i in range(0, len(text), 3):
            chunk = text[i:i + 3]
            _append(bits, int(chunk), len(chunk) * 3 + 1)
        return Segment("numeric", len(text), tuple(bits))
    if text and all(ch in ALPHANUMERIC for ch in text):
        for i in range(0, len(text) - 1, 2):
            _append(bits, ALPHANUMERIC.index(text[i]) * 45 + ALPHANUMERIC.index(text[i + 1]), 11)
        if len(text) % 2:
            _append(bits, ALPHANUMERIC.index(text[-1]), 6)
        return Segment("alphanumeric", len(text), tuple(bits))
    data = text.encode("utf-8")
    for byte in data:
        _append(bits, byte, 8)
    return Segment("byte", len(data), tuple(bits), None if text.isascii() else UTF8_ECI)


def _count_bits(mode: str, version: int) -> int:
    return _COUNT_BITS[mode][0 if version <= 9 else 1 if version <= 26 else 2]


def _segment_length(segment: Segment, version: int) -> int:
    eci = 12 if segment.eci is not None else 0
    return eci + 4 + _count_bits(segment.mode, version) + len(segment.bits)


def raw_modules(version: int) -> int:
    """Data and error correction modules of a version (everything but the function patterns)."""
    result = (16 * version + 128) * version + 64
    if version >= 2:
        aligns = version // 7 + 2
        result -= (25 * aligns - 10) * aligns - 55
        if version >= 7:
            result -= 36
    return result


def data_codewords(version: int, ecc: str) -> int:
    return raw_modules(version) // 8 - _ECC_PER_BLOCK[ecc][version] * _BLOCKS[ecc][version]


def encode_data(text: str, ecc: str = "M", min_version: int = 1) -> tuple[int, list[int]]:
    """(version, data codewords with terminator and padding) for the smallest version that fits."""
    if ecc not in ECC_LEVELS:
        raise BarcodeError(f"error correction level must be one of {ECC_LEVELS}")
    segment = make_segment(text)
    for version in range(min_version, MAX_VERSION + 1):
        capacity = data_codewords(version, ecc) * 8
        length = _segment_length(segment, version)
        if segment.count < 1 << _count_bits(segment.mode, version) and length <= capacity:
            break
    else:
        raise BarcodeError("text too long for a QR code up to version 10")
    bits: list[int] = []
    if segment.eci is not None:
        _append(bits, 0b0111, 4)
        _append(bits, segment.eci, 8)
    _append(bits, _MODE_BITS[segment.mode], 4)
    _append(bits, segment.count, _count_bits(segment.mode, version))
    bits.extend(segment.bits)
    _append(bits, 0, min(4, capacity - len(bits)))
    _append(bits, 0, -len(bits) % 8)
    pad = 0xEC
    while len(bits) < capacity:
        _append(bits, pad, 8)
        pad ^= 0xEC ^ 0x11
    return version, [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


def _gf_multiply(x: int, y: int) -> int:
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def rs_divisor(degree: int) -> list[int]:
    """Coefficients of the generator polynomial (highest first, the leading 1 omitted)."""
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_multiply(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_multiply(root, 0x02)
    return result


def rs_remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for i, coefficient in enumerate(divisor):
            result[i] ^= _gf_multiply(coefficient, factor)
    return result


def add_ecc_and_interleave(data: list[int], version: int, ecc: str) -> list[int]:
    blocks_count = _BLOCKS[ecc][version]
    ecc_length = _ECC_PER_BLOCK[ecc][version]
    raw = raw_modules(version) // 8
    short_blocks = blocks_count - raw % blocks_count
    short_length = raw // blocks_count
    divisor = rs_divisor(ecc_length)
    blocks = []
    k = 0
    for i in range(blocks_count):
        chunk = data[k:k + short_length - ecc_length + (0 if i < short_blocks else 1)]
        k += len(chunk)
        check = rs_remainder(chunk, divisor)
        if i < short_blocks:
            chunk = chunk + [0]
        blocks.append(chunk + check)
    result = []
    for i in range(len(blocks[0])):
        for j, block in enumerate(blocks):
            if i != short_length - ecc_length or j >= short_blocks:
                result.append(block[i])
    return result


def format_bits(ecc: str, mask: int) -> int:
    """The 15 format bits (BCH code, XOR mask 0x5412)."""
    data = _FORMAT_BITS[ecc] << 3 | mask
    remainder = data
    for _ in range(10):
        remainder = (remainder << 1) ^ ((remainder >> 9) * 0x537)
    return (data << 10 | remainder) ^ 0x5412


def version_bits(version: int) -> int:
    """The 18 version bits (versions 7 and up, BCH code)."""
    remainder = version
    for _ in range(12):
        remainder = (remainder << 1) ^ ((remainder >> 11) * 0x1F25)
    return version << 12 | remainder


def alignment_positions(version: int) -> list[int]:
    if version == 1:
        return []
    size = version * 4 + 17
    aligns = version // 7 + 2
    step = (version * 8 + aligns * 3 + 5) // (aligns * 4 - 4) * 2
    return sorted([size - 7 - i * step for i in range(aligns - 1)] + [6])


_MASKS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


class _Symbol:
    def __init__(self, version: int):
        self.version = version
        self.size = version * 4 + 17
        self.dark = [[False] * self.size for _ in range(self.size)]
        self.function = [[False] * self.size for _ in range(self.size)]

    def set(self, x: int, y: int, dark: bool) -> None:
        self.dark[y][x] = dark
        self.function[y][x] = True

    def draw_function_patterns(self) -> None:
        size = self.size
        for i in range(size):
            self.set(6, i, i % 2 == 0)
            self.set(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < size and 0 <= y < size:
                        self.set(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        positions = alignment_positions(self.version)
        last = len(positions) - 1
        for i, cx in enumerate(positions):
            for j, cy in enumerate(positions):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue  # the finder patterns are there
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.set(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
        self.draw_format(0)  # reserves the area; the real bits follow the mask choice
        if self.version >= 7:
            bits = version_bits(self.version)
            for i in range(18):
                dark = (bits >> i) & 1 == 1
                a, b = size - 11 + i % 3, i // 3
                self.set(a, b, dark)
                self.set(b, a, dark)

    def draw_format(self, bits: int) -> None:
        size = self.size

        def bit(i: int) -> bool:
            return (bits >> i) & 1 == 1
        for i in range(6):
            self.set(8, i, bit(i))
        self.set(8, 7, bit(6))
        self.set(8, 8, bit(7))
        self.set(7, 8, bit(8))
        for i in range(9, 15):
            self.set(14 - i, 8, bit(i))
        for i in range(8):
            self.set(size - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.set(8, size - 15 + i, bit(i))
        self.set(8, size - 8, True)  # the dark module

    def draw_codewords(self, codewords: list[int]) -> None:
        size = self.size
        i = 0
        right = size - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vertical in range(size):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = size - 1 - vertical if upward else vertical
                    if not self.function[y][x] and i < len(codewords) * 8:
                        self.dark[y][x] = (codewords[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            right -= 2

    def apply_mask(self, mask: int) -> None:
        rule = _MASKS[mask]
        for y in range(self.size):
            for x in range(self.size):
                if not self.function[y][x] and rule(x, y):
                    self.dark[y][x] = not self.dark[y][x]

    def penalty(self) -> int:
        size, grid = self.size, self.dark
        score = 0
        lines = [row for row in grid] + [[grid[y][x] for y in range(size)] for x in range(size)]
        finder_a = [True, False, True, True, True, False, True, False, False, False, False]
        finder_b = finder_a[::-1]
        for line in lines:
            run, previous = 0, None
            for value in line:
                if value == previous:
                    run += 1
                else:
                    if run >= 5:
                        score += 3 + run - 5
                    run, previous = 1, value
            if run >= 5:
                score += 3 + run - 5
            for start in range(size - 10):
                window = line[start:start + 11]
                if window == finder_a or window == finder_b:
                    score += 40
        for y in range(size - 1):
            for x in range(size - 1):
                if grid[y][x] == grid[y][x + 1] == grid[y + 1][x] == grid[y + 1][x + 1]:
                    score += 3
        dark = sum(sum(row) for row in grid)
        total = size * size
        score += ((abs(dark * 20 - total * 10) + total - 1) // total - 1) * 10
        return score


def qr_matrix(text: str, ecc: str = "M", mask: int | None = None) -> list[list[bool]]:
    """The QR symbol of ``text`` (rows top to bottom, True = dark), without the quiet zone."""
    version, data = encode_data(text, ecc)
    codewords = add_ecc_and_interleave(data, version, ecc)
    symbol = _Symbol(version)
    symbol.draw_function_patterns()
    symbol.draw_codewords(codewords)
    if mask is None:
        best = None
        for candidate in range(8):
            symbol.apply_mask(candidate)
            symbol.draw_format(format_bits(ecc, candidate))
            score = symbol.penalty()
            if best is None or score < best[0]:
                best = (score, candidate)
            symbol.apply_mask(candidate)  # XOR again: undone
        mask = best[1]
    symbol.apply_mask(mask)
    symbol.draw_format(format_bits(ecc, mask))
    return [row[:] for row in symbol.dark]
