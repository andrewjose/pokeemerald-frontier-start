"""SAV: battery saves, old and new (section 8.10). What a file should say comes from lib/sav.py, never from the ROM under test."""
import os
import struct
import zlib

import env
import make_fixture
import sav
import test_options as options
from errors import Fail, Stuck
from registry import test

PART = 9
FILES = ['tools/headless/fixtures/*.gz', 'tools/regress/fixtures/*.gz', *options.FILES]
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
    'SB1': [(0x34, 0x234),                          # the map as it was on screen: used once, then cleared
            (0x234, 0x490),                         # the party: compared where it lives in RAM
            (0xA30, 0x1270),                        # object events, and their templates, which the map loads again
            (0x1270 + SEEN_ON_AIR[0], 0x1271 + SEEN_ON_AIR[0]), (0x139C, 0x13BC),  # a TV flag (compared apart), temporary vars
            (0x27CC, 0x2B50)],                      # TV shows: "today's rival trainer" goes on air
}


def u16s(data, at, count):
    return list(struct.unpack_from(f'<{count}H', data, at))


def fields(sb2, sb1, pc, party, count):
    """The field set of section 8.10 as {name: value}, encrypted values decrypted, and the rest of the blocks."""
    key = struct.unpack_from('<I', sb2, 0xAC)[0]
    options = struct.unpack_from('<H', sb2, 0x14)[0]
    flags = bytearray(sb1[0x1270:0x139C])
    flags[SEEN_ON_AIR[0]] &= ~SEEN_ON_AIR[1]
    out = {
        'name': sb2[:8], 'gender': sb2[8], 'trainer ID': sb2[0xA:0xE], 'position': u16s(sb1, 0, 2), 'location': sb1[4:12],
        'party count': count, 'party': party,
        'current box': pc[0], 'boxes': pc[4:0x8344], 'box names': pc[0x8344:0x83C2], 'wallpapers': pc[0x83C2:0x83D0],
        'button mode': sb2[0x13], 'options, bits 0 to 13': options & 0x3FFF, 'flags': bytes(flags), 'vars': sb1[0x13BC:0x159C],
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
    for name in want:
        if name not in but:
            t.equal(got[name], want[name], f'{name} {where}')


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
    """Sets rows of the OPTION menu, as a player does: {row: stored value}."""
    options.open_option(g)
    for row, value in values.items():
        options.go(g, row)
        options.turn(g, row, times=(value - options.stored(g)[row]) % options.STORED[row][3])
    options.leave(g)
    for row, value in values.items():
        if options.stored(g)[row] != value:
            raise Stuck(f'OPTION: {row} is {options.stored(g)[row]} instead of {value}')


def fast_save(t):
    """A new save with BATTLE SPEED 3x and R BOOST 2x, the bits that older versions don't know."""
    g = t.game('overworld:vanilla+')
    set_options(g, {'BATTLE SPEED': 2, 'R BOOST': 1})
    new = reader(t, g.save_game(), 'new.sav')
    t.equal((new.block('SB2')[0x15] & 0xC0, new.block('SB2')[0x16] & 1), (0x80, 1), 'BATTLE SPEED and R BOOST bits in the new save')
    return new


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
    sb1[0x1274] |= 0x80                          # flag 0x27
    sb1[0x1275] = sb1[0x1275] & 0xF0 | 0x02 | 0x08  # 0x29 and 0x2B; 0x28 and 0x2A clear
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
        for index in slot['where'].values():
            sector_id, *_, data = save.sector(index)
            t.check(not any(data[sav.used(sector_id):]), f'nothing is stored past the {sav.used(sector_id)} bytes in use of sector id {sector_id}')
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
    # The game counts its own saves and steps in the statistics
    same_fields(t, file_fields(new), file_fields(old), 'in the new file', but=('game statistics',))
    t.check(play_time(new.block('SB2')) >= play_time(old.block('SB2')), 'the play time is not lower')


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


@test('SAV-11', 'A new save still loads in v1.48', 'P1', 'O/f', needs=('v1.48',))
def back_in_148(t, _):
    new = fast_save(t)
    old_game = continued(t, new, speed=2, boost=1, rom_kind='v1.48')
    from_old = reader(t, old_game.save_game(), 'v1.48.sav', counter=new.newest()['counter'] + 1)
    same_fields(t, file_fields(from_old), file_fields(new), 'in the file v1.48 wrote', but=('game statistics',))
    continued(t, from_old, speed=2, boost=1)


@test('SAV-12', 'A new save still loads in the v1.46 release ROM', 'P2', 'O/f', needs=('v1.46',))
def back_in_146(t, _):
    new = fast_save(t)
    g = t.game(rom_kind='v1.46', save=new.write(t.path('in.sav')))
    g.script((make_fixture.CONTINUE + make_fixture.save(overwrite=True)).replace('@OUT@', t.folder))  # no ELF: fixed times
    from_old = reader(t, g.sav(), 'v1.46.sav', counter=new.newest()['counter'] + 1)
    same_fields(t, file_fields(from_old), file_fields(new), 'in the file v1.46 wrote', but=('game statistics',))


@test('SAV-13', 'No save at all', 'P2', 'R/f')
def no_save(t, _):
    g = t.game()
    g.to_main_menu()
    t.equal(g.r16('gSaveFileStatus'), 0, 'gSaveFileStatus (empty)')
    menu = g.task('Task_HandleMainMenuInput')[1]
    t.equal((menu[0], menu[12]), (0, 2), 'menu kind (no saved game) and number of items')
