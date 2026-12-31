"""Pokemon data: decrypt, change, encrypt, and the Gen 3 formulas (section 7.4). Nothing here asks the game."""
import struct

ORDER = ('GAEM GAME GEAM GEMA GMAE GMEA AGEM AGME AEGM AEMG AMGE AMEG '
         'EGAM EGMA EAGM EAMG EMGA EMAG MGAE MGEA MAGE MAEG MEGA MEAG').split()  # personality % 24
NATURES = ('HARDY LONELY BRAVE ADAMANT NAUGHTY BOLD DOCILE RELAXED IMPISH LAX TIMID HASTY SERIOUS JOLLY NAIVE '
           'MODEST MILD QUIET BASHFUL RASH CALM GENTLE SASSY CAREFUL QUIRKY').split()
STATS = ('hp', 'atk', 'def', 'spe', 'spa', 'spd')  # the order of IVs, EVs and base stats
PARTY_STATS = {'maxhp': 0x58, 'atk': 0x5A, 'def': 0x5C, 'spe': 0x5E, 'spa': 0x60, 'spd': 0x62}
# Nature n raises stat n // 5 and lowers n % 5, in this order
NATURE_STATS = ('atk', 'def', 'spe', 'spa', 'spd')
SHEDINJA = 303
MALE, FEMALE, GENDERLESS = 0x00, 0xFE, 0xFF


class Mon:
    """A BoxPokemon (80 bytes) or Pokemon (100 bytes), decrypted. Change fields, then bytes(mon)."""

    def __init__(self, data):
        self.raw = bytes(data)
        self.pid, self.otid = struct.unpack_from('<II', data)
        self.nickname, self.language, self.flags = bytes(data[8:18]), data[18], data[19]
        self.otname, self.markings = bytes(data[20:27]), data[27]
        self.checksum, self.unknown = struct.unpack_from('<HH', data, 28)
        secure = struct.pack('<12I', *(w ^ self.pid ^ self.otid for w in struct.unpack_from('<12I', data, 32)))
        self.valid = sum(struct.unpack('<24H', secure)) & 0xFFFF == self.checksum
        self.sub = {c: secure[12 * i:12 * i + 12] for i, c in enumerate(ORDER[self.pid % 24])}
        g, a, e, m = (self.sub[c] for c in 'GAEM')
        self.species, self.item, self.exp, self.ppups, self.friendship, self.filler = struct.unpack('<HHIBBH', g)
        self.moves, self.pp = list(struct.unpack('<4H', a[:8])), list(a[8:])
        self.evs, self.contest = list(e[:6]), e[6:]
        self.pokerus, self.metloc, met, ivs, self.ribbons = struct.unpack('<BBHII', m)
        self.metlevel, self.metgame, self.ball, self.otgender = met & 0x7F, met >> 7 & 15, met >> 11 & 15, met >> 15
        self.ivs, self.egg, self.ability = [ivs >> 5 * i & 31 for i in range(6)], ivs >> 30 & 1, ivs >> 31
        self.party = bytes(data[80:100])
        if self.party:
            self.status, self.level, self.mail, self.hp = struct.unpack_from('<IBBH', self.party)

    @property
    def empty(self):
        return not any(self.raw[:80])

    def secure(self):
        met = self.metlevel | self.metgame << 7 | self.ball << 11 | self.otgender << 15
        ivs = sum(v << 5 * i for i, v in enumerate(self.ivs)) | self.egg << 30 | self.ability << 31
        parts = {'G': struct.pack('<HHIBBH', self.species, self.item, self.exp, self.ppups, self.friendship, self.filler),
                 'A': struct.pack('<4H4B', *self.moves, *self.pp), 'E': bytes(self.evs) + self.contest,
                 'M': struct.pack('<BBHII', self.pokerus, self.metloc, met, ivs, self.ribbons)}
        return b''.join(parts[c] for c in ORDER[self.pid % 24])

    def __bytes__(self):
        secure = self.secure()
        self.checksum = sum(struct.unpack('<24H', secure)) & 0xFFFF
        box = (struct.pack('<II', self.pid, self.otid) + self.nickname + bytes([self.language, self.flags]) + self.otname
               + bytes([self.markings]) + struct.pack('<HH', self.checksum, self.unknown)
               + struct.pack('<12I', *(w ^ self.pid ^ self.otid for w in struct.unpack('<12I', secure))))
        return box + (struct.pack('<IBBH', self.status, self.level, self.mail, self.hp) + self.party[8:] if self.party else b'')

    # --- What the numbers mean ----------------------------------------------
    @property
    def nature(self):
        return self.pid % 25

    @property
    def shiny(self):
        return (self.otid >> 16 ^ self.otid & 0xFFFF ^ self.pid >> 16 ^ self.pid & 0xFFFF) < 8

    @property
    def hidden_power(self):
        """(type, power). Types as in the game: 0 NORMAL, 9 MYSTERY is skipped."""
        bits = lambda k: sum((v >> k & 1) << i for i, v in enumerate(self.ivs))  # noqa: E731
        kind = 15 * bits(0) // 63 + 1
        return kind + (kind >= 9), 40 * bits(1) // 63 + 30

    def stat(self, name):
        """A party stat as stored: hp, maxhp, atk, def, spe, spa, spd."""
        return struct.unpack_from('<H', self.raw, 0x56 if name == 'hp' else PARTY_STATS[name])[0]

    def fields(self):
        """Everything but the bytes that encryption and the trainer change."""
        return {k: getattr(self, k) for k in ('species', 'item', 'exp', 'ppups', 'friendship', 'moves', 'pp', 'evs', 'contest', 'pokerus',
                                              'metloc', 'metlevel', 'metgame', 'ball', 'ivs', 'egg', 'ability', 'ribbons')}


def decode(data, size=100):
    return [Mon(data[i:i + size]) for i in range(0, len(data), size)]


class Dex:
    """Species, growth and move tables, read from the ROM by symbol."""

    def __init__(self, rom):
        self.rom = rom

    def species(self, number):
        raw = self.rom.read(self.rom.addr('gSpeciesInfo') + 28 * number, 28)
        return {'base': dict(zip(STATS, raw)), 'types': raw[6:8], 'gender': raw[16], 'growth': raw[19], 'abilities': raw[22:24]}

    def exp(self, growth, level):
        return self.rom.words(self.rom.addr('gExperienceTables') + 404 * growth, 101)[level]

    def level(self, mon):
        table = self.rom.words(self.rom.addr('gExperienceTables') + 404 * self.species(mon.species)['growth'], 101)
        return max((level for level in range(1, 101) if table[level] <= mon.exp), default=1)

    def gender(self, mon):
        ratio = self.species(mon.species)['gender']
        return ratio if ratio in (MALE, FEMALE, GENDERLESS) else FEMALE if mon.pid & 0xFF < ratio else MALE

    def stats(self, mon, level=None):
        """The Gen 3 stat formula: {'maxhp', 'atk', ...}."""
        level, base = level or self.level(mon), self.species(mon.species)['base']
        out = {}
        for i, name in enumerate(STATS):
            n = (2 * base[name] + mon.ivs[i] + mon.evs[i] // 4) * level // 100
            if name == 'hp':
                out['maxhp'] = 1 if mon.species == SHEDINJA else n + level + 10
                continue
            n += 5
            up, down = NATURE_STATS[mon.nature // 5], NATURE_STATS[mon.nature % 5]
            if up != down:
                n = n * 110 // 100 if name == up else n * 90 // 100 if name == down else n
            out[name] = n
        return out

    def stored_stats(self, mon):
        return {name: mon.stat(name) for name in PARTY_STATS}

    def move(self, number):
        raw = self.rom.read(self.rom.addr('gBattleMoves') + 12 * number, 12)
        return dict(zip(('effect', 'power', 'type', 'accuracy', 'pp', 'chance', 'target'), raw))

    def _name(self, table, number, size):
        return self.rom.read(self.rom.addr(table) + size * number, size)

    def species_name(self, number):
        return self._name('gSpeciesNames', number, 11)

    def move_name(self, number):
        return self._name('gMoveNames', number, 13)

    def ability_name(self, number):
        return self._name('gAbilityNames', number, 13)

    def item_name(self, number):
        return self._name('gItems', number, 44)[:14]
