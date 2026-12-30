#!/usr/bin/env python3
"""Party fixtures: turns a SPEC file into the 600 bytes of gPlayerParty or gEnemyParty.

Usage: tools/headless/make_party.py SPEC OUT

SPEC has one line per Pokemon, # starts a comment:

    SPECIES LEVEL MOVE[,MOVE...] HP ATK DEF SPE SPA SPD [ITEM] [NICKNAME]

Names are the ones in include/constants/ without their prefix. The stats are
written as given: battles take them from the party and don't recompute them.
Personality and OT ID are fixed per species, so a SPEC always gives the same
bytes. Every move gets 40 PP.
"""
import os
import re
import struct
import sys

CONSTANTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../include/constants')
SUBSTRUCT_ORDER = ('GAEM GAME GEAM GEMA GMAE GMEA AGEM AGME AEGM AEMG AMGE AMEG '
                   'EGAM EGMA EAGM EAMG EMGA EMAG MGAE MGEA MAGE MAEG MEGA MEAG').split()  # personality % 24
OT_ID = 0x12345678


def constants(header, prefix):
    """NAME -> value, from #defines and enum entries."""
    values, last = {}, -1
    pattern = re.compile(r'^\s*(?:#define\s+(%s\w+)\s+(\w+)|(%s\w+)\s*(?:=\s*(\w+))?\s*,)' % (prefix, prefix), re.M)
    for define, define_value, entry, entry_value in pattern.findall(open(os.path.join(CONSTANTS, header)).read()):
        text = define_value if define else entry_value
        if text and text[0].isdigit():
            value = int(text, 0)
        elif text:
            value = values.get(text, 0)
        else:
            value = last + 1
        values[define or entry] = value
        if entry:
            last = value
    return values


SPECIES = constants('species.h', 'SPECIES_')
MOVES = constants('moves.h', 'MOVE_')
ITEMS = constants('items.h', 'ITEM_')


def text(string, size):
    """The game's character set, padded with EOS."""
    out = bytearray()
    for ch in string[:size]:
        if 'A' <= ch <= 'Z':
            out.append(0xBB + ord(ch) - ord('A'))
        elif '0' <= ch <= '9':
            out.append(0xA1 + ord(ch) - ord('0'))
        else:
            out.append(0)
    return bytes(out) + b'\xff' * (size - len(out))


def pokemon(species, level, moves, stats, item='NONE', name=None):
    hp, attack, defense, speed, sp_attack, sp_defense = stats
    number = SPECIES['SPECIES_' + species]
    move_ids = [MOVES['MOVE_' + m] for m in moves]
    move_ids += [0] * (4 - len(move_ids))
    personality = 0x00A5C3E8 + number * 24 * 7
    substructs = {
        'G': struct.pack('<HHIBBH', number, ITEMS['ITEM_' + item], 1000000 if level == 100 else level ** 3, 0, 255, 0),
        'A': struct.pack('<4H4B', *move_ids, *[40 if m else 0 for m in move_ids]),
        'E': bytes(12),
        'M': bytes(12),
    }
    secure = b''.join(substructs[c] for c in SUBSTRUCT_ORDER[personality % 24])
    checksum = sum(struct.unpack('<24H', secure)) & 0xFFFF
    secure = b''.join(struct.pack('<I', word ^ personality ^ OT_ID) for word in struct.unpack('<12I', secure))
    box = (struct.pack('<II', personality, OT_ID) + text(name or species, 10)
           + bytes([2, 2])  # LANGUAGE_ENGLISH, hasSpecies
           + text('TEST', 7) + b'\0' + struct.pack('<HH', checksum, 0) + secure)
    return box + struct.pack('<IBB7H', 0, level, 255, hp, hp, attack, defense, speed, sp_attack, sp_defense)


def party(path):
    """(600 bytes, number of Pokemon)"""
    mons = []
    for line in open(path):
        fields = line.split('#')[0].split()
        if fields:
            mons.append(pokemon(fields[0], int(fields[1]), fields[2].split(','), [int(x) for x in fields[3:9]], *fields[9:]))
    assert 1 <= len(mons) <= 6
    return b''.join(mons).ljust(600, b'\0'), len(mons)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[2], 'wb') as f:
        f.write(party(sys.argv[1])[0])
