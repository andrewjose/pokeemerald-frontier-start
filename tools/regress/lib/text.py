"""The game's text, to and from Unicode, and reading text back from a window's pixels (section 8.5)."""
import functools
import re

import env

EOS = 0xFF


@functools.lru_cache(None)
def charmap():
    """({character: byte}, {byte: character}) of charmap.txt's one-byte Latin characters."""
    encode, decode = {}, {}
    for line in open(f'{env.ROOT}/charmap.txt', encoding='utf-8'):
        m = re.match(r"'(\\?.)'\s*=\s*([0-9A-Fa-f]{2})\s*(@.*)?$", line.rstrip())
        if not m:
            continue
        character, value = m[1][-1] if m[1] != '\\n' else '\n', int(m[2], 16)
        if '\u3040' <= character <= '\u30ff':  # the kana share the codes
            continue
        encode.setdefault(character, value)
        decode.setdefault(value, character)
    encode.update({'\n': 0xFE})
    decode.update({0xFE: '\n', 0xFB: '\\p', 0xFA: '\\l', 0x53: 'PK', 0x54: 'MN', 0x34: 'Lv'})
    return encode, decode


def encode(string, size=None):
    """With EOS; padded with EOS to SIZE."""
    out = bytes(charmap()[0][c] for c in string) + bytes([EOS])
    return out if size is None else (out + bytes([EOS]) * size)[:size]


def decode(data):
    """Up to EOS. Unknown bytes show as {XX}."""
    out = ''
    for value in data:
        if value == EOS:
            break
        out += charmap()[1].get(value, f'{{{value:02X}}}')
    return out


class Font:
    """Glyph bitmaps of a Latin font, as rows of 'is ink' bits, read from the ROM."""

    def __init__(self, rom, name='gFontSmallLatin', height=12):  # 13 rows, but lines 12 apart overlap
        self.glyphs, self.widths, self.height = rom.read(f'{name}Glyphs'), rom.read(f'{name}GlyphWidths'), height

    @functools.lru_cache(None)
    def glyph(self, code):
        """A tuple of columns; a column has 2 bits a row: 1 for the text color, 2 for its shadow."""
        width, data = self.widths[code], self.glyphs[64 * code:64 * code + 64]
        columns = [0] * width
        for y in range(self.height):
            for x in range(width):
                tile = 16 * (x // 8) + 32 * (y // 8)
                pair = data[tile + 2 * (y % 8):tile + 2 * (y % 8) + 2]  # high byte: the left four pixels
                byte = pair[1] if x % 8 < 4 else pair[0]
                value = byte >> 2 * (3 - x % 4) & 3  # 1 ink, 2 shadow, 0 and 3 background
                columns[x] |= (value if value < 3 else 0) << 2 * y
        return tuple(columns)

    def width(self, codes):
        return sum(self.widths[c] for c in codes)


    @functools.lru_cache(None)
    def canon(self, string):
        """STRING with each character replaced by the first one that is drawn the same (O and 0 are)."""
        first = {}
        for code in sorted(charmap()[1]):
            if code < 0xF7:
                first.setdefault((self.glyph(code), self.widths[code]), charmap()[1][code])
        codes = charmap()[0]
        return ''.join(first[self.glyph(codes[c]), self.widths[codes[c]]] if c in codes else c for c in string)


class Window:
    """A window's pixels, fetched once."""

    def __init__(self, gba, number):
        raw = gba.rd(gba.address('gWindows') + 12 * number, 12)
        self.width, self.height = 8 * raw[3], 8 * raw[4]
        self.tiles = gba.rd(int.from_bytes(raw[8:12], 'little'), 32 * raw[3] * raw[4])

    def pixel(self, x, y):
        byte = self.tiles[32 * (y // 8 * (self.width // 8) + x // 8) + 4 * (y % 8) + x % 8 // 2]
        return byte >> 4 if x & 1 else byte & 15


def read_window(gba, number, x0, y, x1, colors, font=None, window=None):
    """The text drawn with FONT at row Y between columns X0 and X1.

    COLORS lists the (text, shadow) palette pairs the text may use; anything else is background. Matches glyphs
    left to right, the widest-ink match first, and skips background between words. '?' for ink no glyph explains.
    Some characters are drawn alike: compare font.canon(got) with font.canon(want).
    """
    font, window = font or Font(gba.rom), window or Window(gba, number)
    columns = []
    for x in range(x0, min(x1, window.width)):
        column = 0
        for row in range(1, min(font.height, window.height - y)):  # row 0 is blank but for the line above's descenders
            p = window.pixel(x, y + row)
            column |= (1 if any(p == t for t, _ in colors) else 2 if any(p == s for _, s in colors) else 0) << 2 * row
        columns.append(column)
    known = {}
    for code in charmap()[1]:
        if code < 0xF7 and code < 512 and font.widths[code]:
            glyph = tuple(font.glyph(code))
            if any(glyph):
                known.setdefault(glyph, code)
    # A printer draws only ink: trailing blank columns still count in the advance
    order = sorted(known.items(), key=lambda item: -sum(bin(c).count('1') for c in item[0]))
    space, out, x, blank = font.widths[0], '', 0, 0
    while x < len(columns):
        match = next(((g, c) for g, c in order if x + len(g) <= len(columns) + 1
                      and all(columns[x + i] == g[i] for i in range(min(len(g), len(columns) - x)))), None)
        if match:
            if blank >= space and out:
                out += ' '
            out += charmap()[1][match[1]]
            x, blank = x + len(match[0]), 0
        elif columns[x]:
            out, x, blank = out + '?', x + 1, 0
        else:
            x, blank = x + 1, blank + 1
    return out
