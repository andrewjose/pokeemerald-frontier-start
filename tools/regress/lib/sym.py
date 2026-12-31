"""Symbols of a ROM, from its ELF and link map, and the ROM's own bytes."""
import bisect
import functools
import os
import re
import struct
import subprocess

import env

# Static functions the compiler may inline or rename at -O2: their address, if there is one, proves nothing.
INLINED = {'LoadBakedBoxes', 'GetShinyPersonalityForOtId', 'FillPartyRecommended', 'CheckCombo', 'DrawDamagePanel',
           'SetUpBar', 'FindPersonality', 'IsBattleKindEligible', 'BaseSpeed', 'BoostSpeed'}


class SymbolError(Exception):
    pass


class Rom:
    """A ROM, with symbols if its ELF and link map lie next to it (old releases have none)."""

    def __init__(self, path, kind='R'):
        self.path, self.kind = os.path.abspath(path), kind
        self.elf, self.map = self.path[:-3] + 'elf', self.path[:-3] + 'map'
        self.data = open(self.path, 'rb').read()
        self.md5 = env.md5(self.path)
        self.has_symbols = os.path.exists(self.elf) and os.path.exists(self.map)
        self.table, self.objects, self.names_file = {}, {}, None
        if self.has_symbols:
            self._load()

    def _load(self):
        out = subprocess.run(['arm-none-eabi-nm', '-S', self.elf], check=True, capture_output=True, text=True).stdout
        kept = []
        for line in out.splitlines():
            parts = line.split()
            if len(parts) < 3 or parts[-2] in 'aA' or parts[-1][0] in '$.':
                continue
            kept.append(line)
            size = int(parts[1], 16) if len(parts) == 4 else 0
            self.table.setdefault(parts[-1], {}).setdefault(int(parts[0], 16), size)
        folder = os.path.join(env.WORK, 'symbols')
        os.makedirs(folder, exist_ok=True)
        # The ELF, not only the ROM, decides the names
        self.names_file = os.path.join(folder, f'{self.md5}-{env.md5(self.elf)[:8]}.txt')
        if not os.path.exists(self.names_file):
            with open(f'{self.names_file}.{os.getpid()}', 'w') as f:
                f.write('\n'.join(kept) + '\n')
            os.replace(f.name, self.names_file)
        pattern = re.compile(r'^ \S*\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(\S+\.o)\s*$', re.M)
        for start, size, path in pattern.findall(open(self.map).read()):
            start, size = int(start, 16), int(size, 16)
            if size and start >= 0x02000000:
                self.objects.setdefault(os.path.basename(path), []).append((start, start + size))
        self.by_address = sorted((a, n) for n, places in self.table.items() for a in places)

    def find(self, name):
        """(address, size) of NAME or NAME@file.o. Two definitions without @file.o are an error (rule D7)."""
        name, _, where = name.partition('@')
        if name in INLINED:
            raise SymbolError(f'{name} may be inlined: never use it as a symbol')
        places = self.table.get(name, {})
        if where:
            places = {a: s for a, s in places.items() if any(lo <= a < hi for lo, hi in self.objects.get(where, ()))}
        if len(places) != 1:
            raise SymbolError(f'{name}{"@" + where if where else ""}: {len(places)} definitions')
        return next(iter(places.items()))

    def addr(self, name):
        return self.find(name)[0]

    def size(self, name):
        return self.find(name)[1]

    def fn(self, name):
        """A THUMB function as the game stores a pointer to it."""
        return self.addr(name) | 1

    def has(self, name):
        try:
            return bool(self.find(name))
        except SymbolError:
            return False

    def at(self, address):
        """NAME+0xOFF for an address, for reports."""
        i = bisect.bisect_right(self.by_address, (address & ~1, '\x7f')) - 1
        if i < 0 or self.by_address[i][0] >> 24 != address >> 24:
            return f'0x{address:08x}'
        start, name = self.by_address[i]
        return name + (f'+0x{(address & ~1) - start:x}' if (address & ~1) != start else '')

    def resolve(self, where):
        """A ROM address from a number, or NAME, NAME@file.o, NAME+OFF."""
        if isinstance(where, int):
            return where
        name, _, offset = where.partition('+')
        return self.addr(name) + (int(offset, 0) if offset else 0)

    def read(self, where, size=None):
        """Bytes of the ROM file, at a symbol or an address."""
        address = self.resolve(where)
        size = self.size(where) if size is None else size
        if not 0x08000000 <= address < 0x0A000000:
            raise SymbolError(f'{where} is not in ROM')
        return self.data[address - 0x08000000:address - 0x08000000 + size]

    def words(self, where, count, form='I'):
        return struct.unpack(f'<{count}{form}', self.read(where, count * struct.calcsize('<' + form)))


@functools.lru_cache(None)
def rom(kind):
    """'R' the release build, 'T' the statistics build, 'v1.48' and 'v1.46' old ones."""
    paths = {'R': f'{env.ROM_DIR}/pokeemerald_modern.gba', 'T': f'{env.ROM_DIR}/pokeemerald_modern_stats.gba',
             'v1.48': f'{env.BUILD}/v1.48/pokeemerald_modern.gba', 'v1.46': f'{env.BUILD}/roms/v1.46.gba'}
    return Rom(paths[kind], kind)
