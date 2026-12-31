"""SAV: battery saves, old and new (section 8.10). What a file should say comes from lib/sav.py, never from the ROM under test."""
import os
import struct
import zlib

import env
import make_fixture
import mon
import sav
import test_options as options
import text
from drive import party_bytes
from drivers.lobby import GO_ON_MENU, GO_ON_NO_RECORD_MENU, PAUSED, SAVING, STATUS, TEMP_STATUS, WON, YES_NO_MENU
from drivers.tower import Tower
from errors import Fail, Stuck
from registry import test

PART = 9
FILES = ['tools/headless/fixtures/*.gz', 'tools/regress/fixtures/*.gz', *options.FILES, 'tools/headless/parties/fac_strong.txt']
MD5 = {'v1.48': 'bf6e7f7bac1d58998954df4609e11dc1', 'v1.46-gcc': '1e5cbcb1bf6c19b0ef940d4e2cfe6b1b'}
SLOT_BYTES = sav.SLOT_SECTORS * sav.SECTOR
OK, ONE_SLOT_DAMAGED = 1, 0xFF  # gSaveFileStatus

# Section 7.7: every streak, record and total. (offset in SaveBlock2, how many u16)
STREAKS = {'Tower streaks': (0xCE0, 8), 'Tower records': (0xCF0, 8), 'Dome streaks': (0xD0C, 4), 'Dome records': (0xD14, 4), 'Dome totals': (0xD1C, 4),
           'Palace streaks': (0xDC8, 4), 'Palace records': (0xDD0, 4), 'Arena streaks': (0xDDA, 2), 'Arena records': (0xDDE, 2),
           'Factory streaks': (0xDE2, 4), 'Factory records': (0xDEA, 4), 'Factory rents': (0xDF2, 4), 'Factory record rents': (0xDFA, 4),
           'Pike streaks': (0xE04, 2), 'Pike records': (0xE08, 2), 'Pike totals': (0xE0C, 2), 'Pyramid streaks': (0xE1A, 2), 'Pyramid records': (0xE1E, 2)}
FRONTIER, POINTS = (0xCA8, 0xF2C), 0xEB8
POCKETS = {'items': (0x560, 30), 'key items': (0x5D8, 30), 'balls': (0x650, 16), 'TMs and HMs': (0x690, 64), 'berries': (0x790, 46)}
SEEN_ON_AIR = 0x891 // 8, 1 << 0x891 % 8  # FLAG_SYS_TV_WATCH: every map load sets it

# What CONTINUE itself changes, besides the encryption key (section 8.10). (start, end) in each block.
CHANGES = {
    'SB2': [(0x0E, 0x13), (0xAC, 0xB0)],            # play time, key
    'SB1': [(0x1C, 0x24),                           # the heal location: compared by name
            (0x34, 0x234),                          # the map as it was on screen: used once, then cleared
            (0x234, 0x490),                         # the party: compared where it lives in RAM
            (0xA30, 0x1270),                        # object events, and their templates, which the map loads again
            (0x1270 + SEEN_ON_AIR[0], 0x1271 + SEEN_ON_AIR[0]), (0x139C, 0x13BC),  # flags and vars, but for a TV flag and the temporary vars, are compared by name
            (0x27CC, 0x2B50)],                      # TV shows: "today's rival trainer" goes on air
}


NO_HEAL_LOCATION = bytes(8)                                 # new games up to v1.49, until the first visit to the Pokemon Center
HEAL_LOCATION = struct.pack('<bbbxhh', 26, 14, -1, 3, 52)  # what CONTINUE makes of it since v1.50 (BUG-05)
PETALBURG = struct.pack('<bbbxhh', 0, 0, -1, 20, 17)       # a real one, and the one most like a missing one: CONTINUE must leave it alone


def u16s(data, at, count):
    return list(struct.unpack_from(f'<{count}H', data, at))


def fields(sb2, sb1, pc, party, count):
    """The field set of section 8.10 as {name: value}, encrypted values decrypted, and the rest of the blocks."""
    key = struct.unpack_from('<I', sb2, 0xAC)[0]
    flags = bytearray(sb1[0x1270:0x139C])
    flags[SEEN_ON_AIR[0]] &= ~SEEN_ON_AIR[1]
    out = {
        'name': sb2[:8], 'gender': sb2[8], 'trainer ID': sb2[0xA:0xE], 'position': u16s(sb1, 0, 2), 'location': sb1[4:12],
        'heal location': sb1[0x1C:0x24],
        'party count': count, 'party': party,
        'current box': pc[0], 'boxes': pc[4:0x8344], 'box names': pc[0x8344:0x83C2], 'wallpapers': pc[0x83C2:0x83D0],
        'button mode': sb2[0x13], 'options word': u16s(sb2, 0x14, 1)[0], 'R BOOST and the bits after it': sb2[0x16], 'flags': bytes(flags), 'vars': sb1[0x13BC:0x159C],
        'money': struct.unpack_from('<I', sb1, 0x490)[0] ^ key, 'coins': u16s(sb1, 0x494, 1)[0] ^ key & 0xFFFF,
        'PC items': u16s(sb1, 0x498, 100), 'game statistics': [v ^ key for v in struct.unpack_from('<64I', sb1, 0x159C)],
        'berry powder': struct.unpack_from('<I', sb2, 0x1F4)[0] ^ key,
    }
    for name, (at, slots) in POCKETS.items():
        out[name] = [(item, quantity ^ key & 0xFFFF) for item, quantity in struct.iter_unpack('<HH', sb1[at:at + 4 * slots])]
    for name, (at, size) in STREAKS.items():
        out[name] = u16s(sb2, at, size)
    out['Battle Points'], out['card Battle Points'] = u16s(sb2, POINTS, 2)
    out['Frontier data'] = sb2[slice(*FRONTIER)]
    for name, block, encrypted in ('SB2', sb2, [(0x14, 0x17), (0x1F4, 0x1F8), FRONTIER]), ('SB1', sb1, [(0x490, 0x496), (0x560, 0x848), (0x159C, 0x169C)]):
        rest = bytearray(block)
        for start, end in CHANGES[name] + encrypted:
            rest[start:end] = bytes(end - start)
        out[f'the rest of {name}'] = bytes(rest)
    return out


def file_fields(save, slot=None):
    sb2, sb1, pc = (save.block(name, slot) for name in ('SB2', 'SB1', 'PC'))
    return fields(sb2, sb1, pc, sb1[0x238:0x490], sb1[0x234])


def live_fields(g):
    """The same, from the running game."""
    return fields(g.rd('*gSaveBlock2Ptr', 0xF2C), g.rd('*gSaveBlock1Ptr', 0x3D88), g.rd('*gPokemonStoragePtr', 0x83D0),
                  g.rd('gPlayerParty', 600), g.r8('gPlayerPartyCount'))


def play_time(sb2):
    hours, minutes, seconds, frames = struct.unpack_from('<HBBB', sb2, 0xE)
    return ((hours * 60 + minutes) * 60 + seconds) * 60 + frames


def same_fields(t, got, want, where, but=()):
    """GOT comes from a game or file after CONTINUE, WANT from the file it was given: a missing heal location has been filled in."""
    if want['heal location'] == NO_HEAL_LOCATION:
        want = {**want, 'heal location': HEAL_LOCATION}
    for name in want:
        if name not in but:
            t.equal(got[name], want[name], f'{name} {where}')


def saved_again_fields(t, new, old, where):
    """NEW is OLD after CONTINUE and one more save: every field is as it was, and the game has counted that save (statistic 0) and nothing else."""
    got, want = file_fields(new), file_fields(old)
    want['game statistics'][0] += 1
    same_fields(t, got, want, where)
    t.check(play_time(new.block('SB2')) >= play_time(old.block('SB2')), f'the play time is not lower {where}')


def fixture(t, name):
    """The save fixture by its short name. A damaged file is a failed check, not a broken test."""
    try:
        return sav.load(env.fixture(name))
    except (OSError, EOFError, ValueError, zlib.error) as error:
        t.require(False, f'the {name} save can be read: {error}')


def reader(t, save, name='written.sav', counter=None):
    """A save the game wrote, as sav.py reads it; its newest slot must be whole."""
    save = save if isinstance(save, sav.Save) else sav.Save(save)
    save.write(t.path(name))
    slot = max(save.slots(), key=lambda s: s['counter'], default=None)
    t.require(slot and slot['good'] == sav.SLOT_SECTORS and sorted(slot['where']) == list(range(sav.SLOT_SECTORS)) and len(slot['counters']) == 1,
              f'the save has a whole newest slot, 14 of 14 checksums ({slot})')
    if counter is not None:
        t.equal(slot['counter'], counter, 'counter of the newest slot')
    return save


def start_from(t, save, status=OK, **options):
    """Power-on with this save, to the main menu; the game must have accepted it."""
    g = t.game(save=save.write(t.path(f'in{len(t.games)}.sav')), **options)
    g.to_title()
    g.wait_cb2('CB2_MainMenu', 1200, 'START')
    if not t.equal(g.r16('gSaveFileStatus'), status, 'gSaveFileStatus at the main menu'):
        raise Fail('')
    return g


def choose_continue(g):
    """From the main menu to walking about."""
    g.wait_task('Task_HandleMainMenuInput', 1200)
    g.wait_until(lambda: not g.fading(), 300, what='main menu fade')
    g.run(2)
    g.main_menu_choose(0)
    g.wait_cb2('CB2_Overworld', 1500, check='CONTINUE reaches the overworld')
    g.wait_field(1500, check='the player can walk after CONTINUE')


def continued(t, save, slot=None, but=(), speed=0, boost=0, **options):
    """CONTINUE, and every field in RAM must be the file's."""
    g = start_from(t, save, **options)
    choose_continue(g)
    same_fields(t, live_fields(g), file_fields(save, slot), 'in RAM after CONTINUE', but)
    t.check(play_time(g.rd('*gSaveBlock2Ptr', 0x13)) >= play_time(save.block('SB2', slot)), 'the play time is not lower')
    t.equal(g.r8('*gSaveBlock2Ptr+0x15') & 0xC0, speed << 6, 'BATTLE SPEED bits')
    t.equal(g.r8('*gSaveBlock2Ptr+0x16') & 1, boost, 'R BOOST bit')
    return g


def set_options(g, values):
    """Sets rows of the OPTION menu, as a player does: {row: the choice's stored value}. Goes by what the menu shows, not by where it is stored."""
    options.open_option(g)
    for row, value in values.items():
        options.go(g, row)
        options.turn(g, row, times=(value - options.shown(g)[row]) % options.STORED[row][3])
        if options.shown(g)[row] != value:
            raise Stuck(f'OPTION: {row} shows {options.shown(g)[row]} instead of {value}')
    options.leave(g)


def fast_save(t):
    """A new save with BATTLE SPEED 3x and R BOOST 2x, the bits that older versions don't know."""
    g = t.game('overworld:vanilla+')
    set_options(g, {'BATTLE SPEED': 2, 'R BOOST': 1})
    new = reader(t, g.save_game(), 'new.sav')
    t.equal((new.block('SB2')[0x15] & 0xC0, new.block('SB2')[0x16] & 1), (0x80, 1), 'BATTLE SPEED and R BOOST bits in the new save')
    return new


class PlainTower(Tower):
    """Nothing here writes to the save block, or needs a field of SaveBlock2 to be in its place (that is what SAV-07 checks).

    The battles are played with the options the save has.
    """

    def over(self):
        """The seventh battle is over, and so is the lobby's script."""
        return len(self.outcomes) == self.info.battles and self.in_lobby() and self.g.var(TEMP_STATUS) == 0xFF and self.g.in_field()

    def fight(self):
        self.g.autobattle()
        self.outcomes.append(self.g.r8('gBattleOutcome') & 0x7F)
        self.g.wait_cb2('CB2_Overworld', 1200)
        return self.outcomes[-1]


def nothing_past_the_end(t, save, slot):
    """No sector of the slot holds anything after the bytes in use: the sizes of section 7.10."""
    for index in slot['where'].values():
        sector_id, *_, data = save.sector(index)
        t.check(not any(data[sav.used(sector_id):]), f'nothing is stored past the {sav.used(sector_id)} bytes in use of sector id {sector_id}')


def played(save):
    """A plain fixture as if it had been played with: nothing left at its default, and two slots, the older with fewer Battle Points."""
    sb2, sb1, pc = (bytearray(save.block(name)) for name in ('SB2', 'SB1', 'PC'))
    sb2[0x13] = 2  # L=A
    # INSTANT, frame 8, mono, SET, scene off, zoomed map, no preview, info screen on yours; the speed bits stay as the old version left them
    struct.pack_into('<H', sb2, 0x14, 3 | 7 << 3 | 0 << 8 | 0x3E00)
    struct.pack_into('<I', sb2, 0xCDC, 0x03F3FFFF)
    value = 101
    for at, count in STREAKS.values():
        struct.pack_into(f'<{count}H', sb2, at, *range(value, value + count))
        value += count
    sb2[0xD08] = 0xA5  # the Dome's attempted and won bits
    struct.pack_into('<HH', sb2, POINTS, 1234, 4321)
    sb1[0x1C:0x24] = PETALBURG
    sb1[0x1274] |= 0x80                          # flag 0x27
    sb1[0x1275] = sb1[0x1275] & 0xE0 | 0x02 | 0x08 | 0x10  # 0x29, 0x2B and 0x2C; 0x28 and 0x2A clear
    pc[0x8344 + 9 * 3:0x8344 + 9 * 4] = bytes([0xBB, 0xBC, 0xBD, 0xA2, 0xFF, 0, 0, 0, 0])  # ABC1
    first, last = 4, 4 + (13 * 30 + 29) * 80
    pc[last:last + 80], pc[first:first + 80] = pc[first:first + 80], bytes(80)
    for name, block in ('SB2', sb2), ('SB1', sb1), ('PC', pc):
        save.set_block(name, bytes(block))
    save.copy_slot(save.newest()['counter'] + 1)
    struct.pack_into('<H', sb2, POINTS, 2345)
    save.set_block('SB2', bytes(sb2))
    return save


@test('SAV-01', 'Fixtures are intact', 'P0', 'S/q', cases=list(MD5))
def fixtures_intact(t, name):
    save = fixture(t, name)
    t.equal(save.md5, MD5[name], 'MD5 of the unpacked file')
    slots = save.slots()
    t.equal(len(slots), 1, 'slots in use')
    for slot in slots:
        t.equal((slot['counters'], sorted(slot['where'])), ({1}, list(range(sav.SLOT_SECTORS))), 'counter and sector ids')
        t.equal(slot['good'], sav.SLOT_SECTORS, 'sectors with a good checksum')
        nothing_past_the_end(t, save, slot)
        t.equal([len(save.block(b, slot)) for b in ('SB2', 'SB1', 'PC')], [3884, 15752, 33744], 'sizes of the three blocks')


@test('SAV-02', 'v1.48 save loads', 'P0', 'R/q')
def save_148(t, _):
    save = fixture(t, 'v1.48')
    continued(t, save)


@test('SAV-03', 'v1.46 (GCC build) save loads', 'P0', 'R/q')
def save_146_gcc(t, _):
    save = fixture(t, 'v1.46-gcc')
    continued(t, save)


@test('SAV-04', 'v1.46 release (agbcc) save loads', 'P0', 'O/q', needs=('fixture:v1.46-rel',))
def save_146_release(t, _):
    save = fixture(t, 'v1.46-rel')
    continued(t, save)


@test('SAV-05', 'Played saves load with every field', 'P1', 'O/f', cases=['v1.48', 'v1.46-gcc', 'v1.46-rel'])
def played_saves(t, name):
    if name == 'v1.46-rel' and not os.path.exists(env.fixture(name)):
        t.skip('fixture missing: see section 8.10')
    save = played(fixture(t, name))
    t.require(save.newest()['counter'] == 2 and save.newest()['number'] == 0, 'the made-up newer slot is whole and where counter 2 goes')
    g = continued(t, save)
    t.equal(g.r16(f'*gSaveBlock2Ptr+0x{POINTS:X}'), 2345, "Battle Points, the newer slot's")


@test('SAV-06', 'An old save can be saved again', 'P0', 'R/q', cases=['v1.48', 'v1.46-gcc'])
def saved_again(t, name):
    old = fixture(t, name)
    g = continued(t, old)
    new = reader(t, g.save_game(), counter=old.newest()['counter'] + 1)
    other = slice(old.newest()['number'] * SLOT_BYTES, (old.newest()['number'] + 1) * SLOT_BYTES)
    t.equal(new.newest()['number'], 1 - old.newest()['number'], 'the slot it was written to')
    t.equal(bytes(new.data[other]), bytes(old.data[other]), "the other slot's bytes")
    saved_again_fields(t, new, old, 'in the new file')


@test('SAV-07', 'A new save has every field where the layout says', 'P0', 'R/q')
def layout(t, _):
    """The game writes every value itself: a poke would land at the same offset wherever a field had moved to."""
    g = t.game('overworld:modern')
    tower = PlainTower(g)
    tower.enter('singles')
    tower.finish_round()
    t.equal(tower.outcomes, [WON] * 7, 'outcomes of the Tower round')
    g.w16('gSpecialVar_0x8004', 1233)
    g.call('GiveFrontierBattlePoints')
    # Each unlike MODERN's: MID, scene off, 2x with R held, SHIFT, mono, L=A, frame 6, info screen on yours, no preview
    values = {'TEXT SPEED': 1, 'BATTLE SCENE': 1, 'R BOOST': 1, 'BATTLE STYLE': 0, 'SOUND': 0, 'BUTTON MODE': 2, 'FRAME': 5, 'INFO START': 1, 'DMG PREVIEW': 1}
    set_options(g, values)
    for flag in range(0x27, 0x2D):
        g.call('FlagSet', flag)
    party, count = party_bytes('fac_strong')
    save = reader(t, g.save_game())
    nothing_past_the_end(t, save, save.newest())
    sb2, sb1, pc = (save.block(name) for name in ('SB2', 'SB1', 'PC'))
    for what, got, want in (
            ('name', sb2[:8], text.encode('TESTER', 8)), ('gender', sb2[8], 0), ('trainer ID', sb2[0xA:0xE].hex(), '78563412'),
            ('button mode at 0x13', sb2[0x13], 2), ('text speed and frame at 0x14', sb2[0x14], 1 | 5 << 3),
            ('sound, style, scene, zoom at 0x15', sb2[0x15] & 0x0F, 0x04), ('preview and info start at 0x15', sb2[0x15] & 0x30, 0x30),
            ('BATTLE SPEED at 0x15', sb2[0x15] & 0xC0, 0x40), ('R BOOST at 0x16', sb2[0x16], 1),
            ('Pokedex order, mode, magic at 0x18', sb2[0x18:0x1B].hex(), '0001da'),
            ('Tower streaks at 0xCE0', u16s(sb2, 0xCE0, 8), [7] + [0] * 7), ('Tower records at 0xCF0', u16s(sb2, 0xCF0, 8), [7] + [0] * 7),
            ('streak bits at 0xCDC', sb2[0xCDC:0xCE0].hex(), '01000000'), ('challenge status at 0xCA8', sb2[STATUS], 0),
            ('Battle Points at 0xEB8', u16s(sb2, 0xEB8, 2), [1234, 1]),
            ('location at SB1+4', sb1[4:6].hex(), '1a05'), ('party count at SB1+0x234', sb1[0x234], count),
            ('L+R INFO at SB1+0x1274', sb1[0x1274], 0x80), ('EDIT, tutors, Factory IVs, KEEP STREAK, FACTORY GLITCH at SB1+0x1275', sb1[0x1275] & 0x1F, 0x1F),
            ('money', struct.unpack_from('<I', sb1, 0x490)[0] ^ struct.unpack_from('<I', sb2, 0xAC)[0], 3000),
            ('PC items', u16s(sb1, 0x498, 4), [13, 1, 0, 0]),
            ('Master Balls', (u16s(sb1, 0x650, 1)[0], u16s(sb1, 0x652, 1)[0] ^ u16s(sb2, 0xAC, 1)[0]), (1, 99)),
            ('national dex var', u16s(sb1, 0x1428, 1), [0x302]), ('Pokemon in the boxes', sum(not m.empty for m in mon.decode(pc[4:0x8344], 80)), 225),
            ('name of box 1', pc[0x8344:0x834D], text.encode('OFFENSE', 9))):
        t.equal(got, want, what)
    t.equal([m.species for m in mon.decode(sb1[0x238:0x490])], [m.species for m in mon.decode(party)], 'party at SB1+0x238')


@test('SAV-08', 'The older slot loads when the newer is damaged', 'P1', 'R/f')
def older_slot(t, _):
    save = played(fixture(t, 'v1.48'))
    older, newer = sorted(save.slots(), key=lambda s: s['counter'])
    save.data[newer['where'][0] * sav.SECTOR + POINTS] ^= 0x01
    g = start_from(t, save, status=ONE_SLOT_DAMAGED)
    g.wait_task('Task_HandleMainMenuInput', 1500, 'A', check='"The save file is corrupted" is followed by the main menu')
    choose_continue(g)
    # In this case the game sets every streak to 0 (src/overworld.c:1714)
    same_fields(t, live_fields(g), file_fields(save, older), "in RAM, from the older slot",
                but=('Frontier data', *(name for name in STREAKS if name.endswith('streaks'))))
    t.equal(g.r16(f'*gSaveBlock2Ptr+0x{POINTS:X}'), 1234, "Battle Points, the older slot's")


# Bytes of SaveBlock1 that no code of the game reads or writes, in the two sectors where a battle changes nothing: padding4 and unused_3598 in global.h
MARKERS = {3: (0x27CA, 0xA5), 4: (0x3598, 0x5A)}


def sector_bytes(save, index):
    return bytes(save.data[index * sav.SECTOR:(index + 1) * sav.SECTOR])


@test('SAV-09', 'A challenge save leaves the PC alone', 'P1', 'R/f')
def challenge_save(t, _):
    g = t.game('lobby:tower')
    tower = Tower(g)
    tower.enter('singles')
    t.equal(tower.next_battle(), WON, 'outcome')
    t.require(tower.to_menu(), 'the menu between battles opens')
    before = reader(t, g.sav(), 'before.sav')
    for at, value in MARKERS.values():
        t.equal(before.block('SB1')[at], 0, f'the unused byte 0x{at:X} of SaveBlock1 before')
        g.w8(f'*gSaveBlock1Ptr+0x{at:X}', value)
    after = reader(t, tower.rest(), 'after.sav')
    old, new = before.newest(), after.newest()
    t.equal((new['number'], new['counter'], new['where']), (old['number'], old['counter'], old['where']), 'slot, counter and places of the sectors')
    t.equal((before.block('SB2')[STATUS], after.block('SB2')[STATUS]), (SAVING, PAUSED), 'challenge status in the file, before and after')
    rewritten = {index for sector_id, index in old['where'].items() if sector_id < 5}
    for index in range(32):
        same = sector_bytes(before, index) == sector_bytes(after, index)
        if index not in rewritten:
            t.check(same, f'sector {index} (id {before.sector(index)[0]}) is byte for byte as before')
    # The play time, the position and, with the encryption key, the game statistics
    for sector_id in 0, 1, 2:
        t.check(sector_bytes(before, old['where'][sector_id]) != sector_bytes(after, old['where'][sector_id]), f'sector id {sector_id} is written again')
    for sector_id, (at, value) in MARKERS.items():
        t.check(after.block('SB1')[at] == value, f'sector id {sector_id} is written again: the file has what was put at 0x{at:X} of SaveBlock1')


@test('SAV-10', 'A paused challenge and a recording from v1.48 continue', 'P1', 'O/f', needs=('v1.48',))
def paused_in_148(t, _):
    g = t.game('lobby:tower', rom_kind='v1.48')
    old = PlainTower(g)
    old.enter('singles')
    t.equal(old.next_battle(), WON, 'outcome of the first battle, in v1.48')
    result = g.rd('gBattleResults', g.rom.size('gBattleResults'))
    t.equal(tuple(result[:2]), (0, 3), 'Pokemon that fainted: own, foes')
    t.require(old.to_menu() and g.multichoice() == GO_ON_MENU, 'the menu with RECORD opens')
    g.choose(GO_ON_MENU, 1)
    g.read_text(lambda: g.multichoice() == YES_NO_MENU, 1200)
    g.choose(YES_NO_MENU, 0)
    g.read_text(lambda: g.multichoice() == GO_ON_NO_RECORD_MENU, 3000)  # RECORD is gone: it was done
    save = old.rest()

    g = t.game()
    new = Tower(g)
    new.resume(save)
    new.start = old.start
    t.equal(new.statuses, [PAUSED, SAVING], 'challenge status after CONTINUE')
    t.equal((new.snapshot().battle, new.snapshot().trainers), (1, old.snapshot(save, 0, 0).trainers), 'battles won, and the opponents drawn in v1.48')
    t.check(new.finish_round(), 'the round is won')
    t.equal(new.outcomes, [WON] * 6, 'outcomes of the other six battles')
    t.equal(new.check_round_end(t, 1).streak, 7, 'streak')

    g.snap(0)
    frames = {}
    for speed in 0, 2:
        g.back(0)
        g.set_speed(speed)
        g.w32('gMain', 0)
        g.w32('gMain+4', g.rom.fn('PlayRecordedBattle'))
        g.wait_cb2('BattleMainCB2', 1500, check='the recording from v1.48 plays')
        t.equal(g.r8('gBattleTypeFlags+3') & 1, 1, 'BATTLE_TYPE_RECORDED')
        frames[speed] = g.autobattle()
        # The game clears gBattleOutcome when a playback ends; faints, turns and last moves stay
        t.equal(g.rd('gBattleResults', g.rom.size('gBattleResults')), result, f'gBattleResults after the recording, BATTLE SPEED {speed + 1}x, against v1.48')
    t.equal(frames[2], frames[0], 'frames of the playback, BATTLE SPEED 3x against 1x')


@test('SAV-11', 'A new save still loads in v1.48', 'P1', 'O/f', needs=('v1.48',))
def back_in_148(t, _):
    new = fast_save(t)
    old_game = continued(t, new, speed=2, boost=1, rom_kind='v1.48')
    from_old = reader(t, old_game.save_game(), 'v1.48.sav', counter=new.newest()['counter'] + 1)
    saved_again_fields(t, from_old, new, 'in the file v1.48 wrote')
    continued(t, from_old, speed=2, boost=1)


@test('SAV-12', 'A new save still loads in the v1.46 release ROM', 'P2', 'O/f', needs=('v1.46',))
def back_in_146(t, _):
    new = fast_save(t)
    g = t.game(rom_kind='v1.46', save=new.write(t.path('in.sav')))
    g.script((make_fixture.CONTINUE + make_fixture.save(overwrite=True)).replace('@OUT@', t.folder))  # no ELF: fixed times
    from_old = reader(t, g.sav(), 'v1.46.sav', counter=new.newest()['counter'] + 1)
    saved_again_fields(t, from_old, new, 'in the file v1.46 wrote')


@test('SAV-13', 'No save at all', 'P2', 'R/f')
def no_save(t, _):
    g = t.game()
    g.to_main_menu()
    t.equal(g.r16('gSaveFileStatus'), 0, 'gSaveFileStatus (empty)')
    menu = g.task('Task_HandleMainMenuInput')[1]
    t.equal((menu[0], menu[12]), (0, 2), 'menu kind (no saved game) and number of items')
