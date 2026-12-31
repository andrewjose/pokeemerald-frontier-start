"""PKD: the table that tells PokeDaisy where this build keeps things (section 8.11).

Reads the ROM and the ELF on its own; tools/pokedaisy/fill_table.py, which fills the table, is not imported.
"""
import functools
import re
import struct
import subprocess
import sys

import env
import mon
import sav
from registry import test

PART = 10
PINNED = 'tools/regress/fixtures/pkdaisy_keys.txt'
FILL_TABLE = 'tools/pokedaisy/fill_table.py'
MAGIC, GAME, COUNT, ENTRY = b'PKDAISY\0', b'BATTLE_FRONTIER_START', 129, 36
SIZE = 36 + COUNT * ENTRY
THUMB_KEYS = {'PC.pcFn', 'FLIGHT.spriteDummy'}  # stored as the game stores a function pointer; the other functions with bit 0 clear
EWRAM, EWRAM_END, EWRAM_LIMIT = 0x02000000, 0x02040000, 0x0203F800
POKEMON_STORAGE_SPECIAL = 63  # the special that opens the PC


def places(rom):
    return [m.start() for m in re.finditer(re.escape(MAGIC), rom.data)]


def entries(rom):
    """[(key, address)] as the ROM has them."""
    start = places(rom)[0] + 36
    raw = (rom.data[start + i * ENTRY:start + (i + 1) * ENTRY] for i in range(COUNT))
    return [(e[:32].split(b'\0')[0].decode('ascii', 'replace'), struct.unpack_from('<I', e, 32)[0]) for e in raw]


def pinned(t):
    """[(key, symbol, object or None, offset, thumb)] from the fixture."""
    rows = [line.split() for line in t.read(PINNED).splitlines() if line and not line.startswith('#')]
    return [(row[0], row[1], None if row[2] == '-' else row[2], int(row[3], 0), row[4] == 'thumb') for row in rows]


@functools.lru_cache(None)
def elf_symbols(elf):
    """{name: {(address, size, is a function)}} from the ELF's symbol table."""
    out = subprocess.run(['arm-none-eabi-objdump', '-t', elf], check=True, capture_output=True, text=True).stdout
    symbols = {}
    for address, debugging, kind, section, size, name in re.findall(r'^([0-9a-f]{8}) .{5}(.)(.) (\S+)\t([0-9a-f]{8}) (?:\.hidden )?(\S+)$', out, re.M):
        if section != '*ABS*' and debugging != 'd' and not name.startswith('$'):  # d: the sections themselves
            symbols.setdefault(name, set()).add((int(address, 16), int(size, 16), kind == 'F'))
    return symbols


def ewram_end(elf):
    return max(address + size for found in elf_symbols(elf).values() for address, size, _ in found if EWRAM <= address < EWRAM_END)


@test('PKD-01', 'Table format', 'P0', 'S/q', cases=[('release', 'R'), ('statistics', 'T')], roms=['R', 'T'])
def table_format(t, kind):
    rom = t.rom(kind)
    found = places(rom)
    t.require(len(found) == 1, f'{len(found)} tables in the ROM (want 1)')
    at = found[0]
    t.equal(at % 4, 0, 'alignment of the table')
    t.equal(rom.data[at + 8:at + 32], GAME.ljust(24, b'\0'), 'game')
    t.equal(struct.unpack_from('<HH', rom.data, at + 32), (1, COUNT), 'version and count')
    for i in range(COUNT):
        raw = rom.data[at + 36 + i * ENTRY:][:32]
        key = raw.rstrip(b'\0')
        t.check(re.fullmatch(rb'[!-~]{1,31}', key), f'key {i} is 1 to 31 printable characters, then zeros: {raw!r}')


@test('PKD-02', 'Keys are the agreed list, in order', 'P0', 'S/q', files=[PINNED])
def agreed_keys(t, _):
    t.equal([key for key, _ in entries(t.rom())], [row[0] for row in pinned(t)], 'keys')


@test('PKD-03', "Every address is the symbol's", 'P0', 'S/q', files=[PINNED])
def addresses(t, _):
    rom = t.rom()
    symbols, have = elf_symbols(rom.elf), dict(entries(rom))
    for key, symbol, where, offset, thumb in pinned(t):
        if symbol == '(ewram_end)':
            t.equal(have[key], ewram_end(rom.elf), key)
            continue
        found = symbols.get(symbol, set())
        if where:
            found = {f for f in found if any(low <= f[0] < high for low, high in rom.objects.get(where, ()))}
        if not t.check(len(found) == 1, f'{key}: {len(found)} definitions of {symbol} (want 1)'):
            continue
        address, _, function = min(found)
        t.equal(have[key], address + offset | thumb, f'{key} ({symbol})')
        if function:
            t.equal(have[key] & 1, int(key in THUMB_KEYS), f'{key}: bit 0')
        t.check(have[key], f'{key} is not 0')


@test('PKD-04', 'EWRAM end', 'P0', 'S/q')
def end_of_ewram(t, _):
    end = ewram_end(t.rom().elf)
    t.equal(dict(entries(t.rom()))['meta.ewramEnd'], end, 'meta.ewramEnd')
    t.check(end <= EWRAM_LIMIT, f'EWRAM is used up to 0x{end:08X}, at most 0x{EWRAM_LIMIT:08X}')


@test('PKD-05', "The ELF is this ROM's", 'P1', 'S/q')
def same_build(t, _):
    rom, made = t.rom(), t.path('elf.bin')
    subprocess.run(['arm-none-eabi-objcopy', '-O', 'binary', rom.elf, made], check=True)
    with open(made, 'rb') as f:
        elf = bytearray(f.read())
    t.check(len(rom.data) >= len(elf) > 0xC0, f'sizes: ROM {len(rom.data)}, ELF {len(elf)}')
    image = bytearray(rom.data)
    start = places(rom)[0] + 36
    for content in image, elf:
        content[4:0xBE] = bytes(0xBE - 4)  # the cartridge header, which gbafix writes
        for i in range(COUNT):
            content[start + i * ENTRY + 32:start + (i + 1) * ENTRY] = bytes(4)
    t.equal(bytes(image[:len(elf)]), bytes(elf), 'the ROM without header and addresses')
    t.check(not image[len(elf):].strip(b'\xff'), 'the rest of the ROM is 0xFF')


@test('PKD-06', 'Live: party, save block, callbacks', 'P1', 'R/q', files=['tools/headless/fixtures/v1.48-save.gz'])
def live_party(t, _):
    save, table = sav.load(env.fixture('v1.48')), dict(entries(t.rom()))
    g = t.game(save=save.write(t.path('in.sav')))
    g.continue_game()
    saved = save.block('SB1')
    count = saved[0x234]
    t.check(0 < count <= 6, f'{count} Pokemon in the file')
    t.equal(g.r8(table['config.playerPartyCount']), count, 'config.playerPartyCount')
    t.equal(g.rd(table['config.playerParty'], 100 * count), saved[0x238:0x238 + 100 * count], 'config.playerParty')
    t.equal(g.rd(g.r32(table['config.saveBlock2Ptr']), 8), save.block('SB2')[:8], 'the name at config.saveBlock2Ptr')
    t.equal(g.r32(table['TM.mainCallback2']), table['FLIGHT.cb2Overworld'] | 1, 'the callback at TM.mainCallback2 on the map')
    t.equal(g.r32(table['config.gMain'] + 4), table['FLIGHT.cb2Overworld'] | 1, 'callback2 of config.gMain on the map')


@test('PKD-07', 'Live: battle entries', 'P1', 'R/q', files=['tools/headless/parties/*_single.txt', 'tools/headless/parties/*_double.txt'])
def live_battle(t, _):
    g, table = t.game('action:single'), dict(entries(t.rom()))
    controller, mons = table['config.battlerControllerFuncs'], table['config.battleMons']
    t.equal(g.r32(controller), table['config.handleInputChooseAction'] | 1, 'the controller at the action menu')
    t.equal(g.r16(mons), mon.Mon(g.rd('gPlayerParty', 100)).species, 'species of config.battleMons[0]')
    # The fixture's Pokemon have one move each; the menu that opens next takes them from here
    g.wr(mons + 0x0C, g.rd(mons + 0x0C, 2) * 4)
    g.wr(mons + 0x24, g.rd(mons + 0x24, 1) * 4)
    g.press_until('A', lambda: g.r32(controller) == table['config.handleInputChooseMove'] | 1, 300, 30, check='the controller at the move menu')
    g.run(10)
    cursor = table['config.moveCursor']
    t.equal(g.r8(cursor), 0, 'config.moveCursor')
    g.press_until('DOWN', lambda: g.r8(cursor) == 2, 60, 12, check='config.moveCursor is 2 after DOWN')
    g.press_until('RIGHT', lambda: g.r8(cursor) == 3, 60, 12, check='config.moveCursor is 3 after RIGHT')


@test('PKD-08', 'Live: PC special and party slot', 'P1', 'R/f')
def live_menus(t, _):
    g, table = t.game('overworld:vanilla+'), dict(entries(t.rom()))
    t.equal(g.r32(table['PC.specials'] + 4 * POKEMON_STORAGE_SPECIAL), table['PC.pcFn'], f'special {POKEMON_STORAGE_SPECIAL}')
    slot = table['FLY.partyMenuSlotId']
    g.start_choose('POKEMON')
    g.wait_cb2('CB2_UpdatePartyMenu', 600)
    g.wait_task('Task_HandleChooseMonInput', 600)
    g.wait_until(lambda: not g.fading(), 300, what='party menu fade')
    t.equal(g.r8(slot), 0, 'FLY.partyMenuSlotId when the party opens')
    for key, want in ('DOWN', 1), ('DOWN', 2), ('DOWN', 3), ('UP', 2):
        g.press_until(key, lambda: g.r8(slot) == want, 40, 16, check=f'FLY.partyMenuSlotId is {want} after {key}')


@test('PKD-09', 'Function entries are callable', 'P2', 'R/f')
def callable_entries(t, _):
    g, table = t.game('overworld:vanilla+'), dict(entries(t.rom()))
    t.equal(g.call(table['FLY.flagGet'] | 1, 0x8D2), 1, 'FlagGet(FLAG_SYS_FRONTIER_PASS)')
    t.equal(g.call(table['FIELD_ITEMS.checkBagHasItem'] | 1, 1, 99), 1, 'CheckBagHasItem(ITEM_MASTER_BALL, 99)')


@test('PKD-10', 'The documented print command agrees', 'P2', 'S/q', files=[FILL_TABLE])
def print_command(t, _):
    done = subprocess.run([sys.executable, '-B', env.src(FILL_TABLE), '--print', t.rom().path], capture_output=True, text=True)
    t.equal(done.returncode, 0, f'exit code ({done.stderr[-200:]})')
    t.equal(re.findall(r'^(\S+) 0x([0-9A-F]{8})$', done.stdout, re.M), [(key, f'{address:08X}') for key, address in entries(t.rom())], 'keys and addresses')
