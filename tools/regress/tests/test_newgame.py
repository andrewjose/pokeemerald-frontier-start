"""TTL, NG, PRE, STY, MNU: title screen, new game, presets, styles, menus (section 8.2); XF-03 and XF-05 (section 9)."""
import json
import re
import zlib

import battle
import env
import sav
import text
from drive import PRESET_MENU, PRESETS, STYLE_MENU, STYLES, TRAINER_ID
from errors import Fail, Stuck
from mon import Dex, Mon, decode
from registry import test

PART = 1

# --- What a new game holds (section 7.5) ------------------------------------
FRONTIER_WEST = (26, 4)
FACTORY_LOBBY = (26, 31)
START_POSITION, START_LOCATION = 0x0028001A, 0x00FF041A  # x 26, y 40; map 26.4, no warp
POTION, FLY = 13, 19
OTHER_NAME, OTHER_ID = 'OTHER', 0x00C0FFEE
STORY_FLAGS = [  # (offset in SaveBlock1, mask)
    (0x137C, 0x17), (0x1382, 0x40), (0x1385, 0x01), (0x1388, 0x01), (0x138A, 0x04), (0x138C, 0x10), (0x127A, 0x04), (0x1292, 0x04),
    (0x1293, 0x02), (0x12D8, 0x10), (0x12D9, 0x04)]
POCKETS = {  # name: (offset in SaveBlock1, slots, contents)
    'items': (0x560, 30, [(item, 99) for item in (84, 68, 63, 64, 65, 66, 67, 70)]),
    'key items': (0x5D8, 30, []),
    'balls': (0x650, 16, [(1, 99)]),
    'TMs and HMs': (0x690, 64, [(item, 99) for item in range(289, 339)] + [(item, 1) for item in range(339, 347)]),
    'berries': (0x790, 46, [(item, 900) for item in range(133, 176)])}
BADGE_1 = 0x867  # FLAG_BADGE01_GET; the other seven follow

# A preset's settings: SB2+0x13, the u16 at 0x14 without map zoom, bit 0 of 0x16, and the masked flag bytes at SB1+0x1274 and 0x1275
SETTINGS = ('button mode', 'options at 0x14', 'R BOOST 2x', 'L+R INFO off', 'other option flags')
PRESET_ROWS = {'vanilla': (0, 0x1001, 0, 0x80, 0x07), 'vanilla+': (0, 0x010A, 0, 0, 0), 'modern': (0, 0x430B, 0, 0, 0x08)}

STYLE_TEAMS = {  # style: (box, slots, species)
    'RECOMMENDED': (12, (0, 1, 2, 7, 8, 9), (408, 400, 285, 397, 143, 245)),
    'OFFENSE': (0, range(6), (397, 94, 214, 121, 400, 135)),
    'STALL': (1, range(6), (227, 242, 197, 195, 362, 319)),
    'SPEED': (3, range(6), (142, 51, 169, 101, 302, 215)),
    'TRICK ROOM': (4, range(6), (362, 233, 336, 105, 321, 355)),
    'RAIN DANCE': (5, range(6), (297, 230, 141, 171, 310, 73)),
    'SUN': (6, range(6), (38, 3, 6, 71, 334, 391)),
    'SAND': (7, range(6), (248, 334, 319, 208, 345, 391))}


def settings(g):
    first, options, boost = g.r8('*gSaveBlock2Ptr+0x13'), g.r16('*gSaveBlock2Ptr+0x14'), g.r8('*gSaveBlock2Ptr+0x16')
    info, others = g.r8('*gSaveBlock1Ptr+0x1274', 2)
    return first, options & 0xF7FF, boost & 1, info & 0x80, others & 0x0F


def poke_settings(g, buttons, options, boost, info, others):
    g.w8('*gSaveBlock2Ptr+0x13', buttons)
    g.w16('*gSaveBlock2Ptr+0x14', options)
    g.set_bits8('*gSaveBlock2Ptr+0x16', 0x01, boost)
    g.set_bits8('*gSaveBlock1Ptr+0x1274', 0x80, info)
    g.set_bits8('*gSaveBlock1Ptr+0x1275', 0x0F, others)


def check_settings(t, g, preset):
    for name, got, want in zip(SETTINGS, settings(g), PRESET_ROWS[preset]):
        t.equal(got, want, f'{preset.upper()}: {name}')


# --- Title screen -----------------------------------------------------------

def banner_halves(g):
    """[(x, y, tile number)] of the two halves of the version banner, left and right."""
    sprites, halves = g.rd('gSprites', 64 * 0x44), []
    for side in ('Left', 'Right'):
        callback = g.rom.fn(f'SpriteCB_VersionBanner{side}').to_bytes(4, 'little')
        found = [s for s in (sprites[i:i + 0x44] for i in range(0, len(sprites), 0x44)) if s[0x3E] & 1 and s[0x1C:0x20] == callback]
        if len(found) != 1:
            raise Fail(f'{len(found)} sprites are the {side.lower()} half of the banner')
        halves.append((int.from_bytes(found[0][0x20:0x22], 'little'), int.from_bytes(found[0][0x22:0x24], 'little'),
                       int.from_bytes(found[0][4:6], 'little') & 0x3FF))
    return halves


@test('TTL-01', 'Banner sprites in place', 'P1', 'R/q')
def banner_place(t, _):
    left, right = banner_halves(t.game('title'))
    t.equal(left[:2], (90, 82), 'left half')
    t.equal(right[:2], (154, 82), 'right half')
    t.equal(right[2] - left[2], 128, "tiles from the left half's first to the right half's")


def lz77(data):
    """What the BIOS's LZ77UnComp makes of DATA."""
    size, at, out = int.from_bytes(data[1:4], 'little'), 4, bytearray()
    while len(out) < size:
        flags, at = data[at], at + 1
        for bit in range(7, -1, -1):
            if len(out) >= size:
                break
            if flags >> bit & 1:
                length, back = (data[at] >> 4) + 3, ((data[at] & 15) << 8 | data[at + 1]) + 1
                at += 2
                for _ in range(length):
                    out.append(out[-back])
            else:
                out.append(data[at])
                at += 1
    return bytes(out[:size])


@test('TTL-02', "Banner art is the ROM's", 'P1', 'R/q')
def banner_art(t, _):
    g = t.game('title')
    left, _ = banner_halves(g)
    art = lz77(t.rom().read('gTitleScreenEmeraldVersionGfx'))
    t.equal(len(art), 0x2000, 'size of the art')
    t.equal(g.rd(0x06010000 + 32 * left[2], 0x2000), art, 'tiles in video memory')
    t.equal(g.rd('gPlttBufferUnfaded+0x200', 64), t.rom().read('gTitleScreenEmeraldVersionPal', 64), 'colors')


def png_rows(data):
    """(width, height, bit depth, color type, rows of palette indices) of an indexed, not interlaced PNG."""
    at, chunks = 8, {}
    while at < len(data):
        size, kind = int.from_bytes(data[at:at + 4], 'big'), data[at + 4:at + 8]
        chunks[kind] = chunks.get(kind, b'') + data[at + 8:at + 8 + size]
        at += size + 12
    header = chunks[b'IHDR']
    width, height, depth, color = int.from_bytes(header[:4], 'big'), int.from_bytes(header[4:8], 'big'), header[8], header[9]
    raw, rows, above = zlib.decompress(chunks[b'IDAT']), [], bytes(width)
    if (depth, color, header[12]) != (8, 3, 0):
        return width, height, depth, color, []
    for y in range(height):
        line = raw[y * (width + 1):(y + 1) * (width + 1)]
        row = bytearray()
        for x, value in enumerate(line[1:]):
            a, b, c = row[x - 1] if x else 0, above[x], above[x - 1] if x else 0
            paeth = min((abs(b - c), 0, a), (abs(a - c), 1, b), (abs(a + b - 2 * c), 2, c))[2]
            row.append(value + (0, a, b, (a + b) // 2, paeth)[line[0]] & 0xFF)
        rows.append(bytes(row))
        above = row
    return width, height, depth, color, rows


@test('TTL-03', 'Banner image geometry', 'P2', 'S/q', files=['graphics/title_screen/emerald_version.png'])
def banner_geometry(t, _):
    with open(env.src('graphics/title_screen/emerald_version.png'), 'rb') as f:
        width, height, depth, color, rows = png_rows(f.read())
    t.equal((width, height, depth, color), (128, 64, 8, 3), 'width, height, bit depth, color type (3: indexed)')

    def box(first, last):
        inside = [(x, y) for y, row in enumerate(rows) for x, value in enumerate(row) if first <= value <= last]
        xs, ys = [x for x, _ in inside], [y for _, y in inside]
        return min(xs), min(ys), max(xs), max(ys)
    t.equal({value for row in rows for value in row if value >= 16}, set(range(16, 22)), 'colors of BATTLE FRONTIER')
    left, top, right, bottom = box(16, 21)
    t.check(right - left + 1 >= 118 and bottom - top + 1 >= 13, f'BATTLE FRONTIER is {right - left + 1} x {bottom - top + 1}, at least 118 x 13')
    old_left, _, old_right, _ = box(1, 15)
    t.check(abs((left + right) - (old_left + old_right)) <= 2, f'its center is x {(left + right) / 2}, that of EMERALD VERSION {(old_left + old_right) / 2}')


# --- New game ---------------------------------------------------------------

@test('NG-01', 'New game reaches free roam', 'P0', 'R/q')
def reaches_free_roam(t, _):
    g = t.game()
    g.new_game(check='the new game goes on')
    t.check(g.free_roam(), 'free roam')
    frames = g.frames()
    t.check(frames <= 6000, f'{frames} frames, at most 6000')


SKIPPED = ('WaitForSpriteFadeInWelcome', 'ThisIsAPokemon', 'MainSpeech', 'SlidePlatformAway2', 'AreYouReady')


@test('NG-02', "Birch's speech is skipped", 'P0', 'R/q')
def speech_skipped(t, _):
    g = t.game()
    g.to_main_menu()
    traces = [t.path(f'task{i}.txt') for i in range(16)]
    for i, path in enumerate(traces):  # every slot's function, after every frame
        g.cmd(f'trace32 {g.rom.addr("gTasks") + 40 * i} {path}')
    try:
        g.main_menu_choose(0)
        g.wait_task('Task_NewGameBirchSpeech_ChooseGender', 300, check='boy or girl is asked')
        g.name_player()
        g.start_playing()
    finally:
        g.cmd('trace_off')
        seen = set()
        for path in traces:
            with open(path) as f:
                seen.update(int(line, 16) for line in f)
        t.check(g.rom.fn('Task_HandleMainMenuAPressed') in seen, 'the trace saw NEW GAME taken')
        for name in SKIPPED:
            t.check(g.rom.fn(f'Task_NewGameBirchSpeech_{name}') not in seen, f'{name} never runs')


@test('NG-03', 'Gender and name', 'P1', 'R/f', cases=['boy, default', 'boy, AB', 'girl, default', 'girl, AB'])
def gender_and_name(t, case):
    who, _, name = case.partition(', ')
    girl, typed = who == 'girl', None if name == 'default' else name
    g = t.game()
    g.new_game(gender=girl, typed=typed, stop='preset')
    t.equal(g.r8('*gSaveBlock2Ptr+8'), int(girl), 'gender')
    got = text.decode(g.rd('*gSaveBlock2Ptr', 8))
    if typed:
        t.equal(got, typed, 'name')
        return
    table = 'sFemalePresetNames' if girl else 'sMalePresetNames'
    defaults = [text.decode(t.rom().read(pointer, 8)) for pointer in t.rom().words(table, t.rom().size(table) // 4)]
    t.record(got)
    t.check(got in defaults, f'{got} is one of {defaults}')


@test('NG-04', 'NO at the name check goes back', 'P2', 'R/f')
def name_refused(t, _):
    g = t.game()
    g.to_main_menu()
    g.main_menu_choose(0)
    g.name_player()
    g.press_until('B', lambda: not g.task('Task_NewGameBirchSpeech_ProcessNameYesNoMenu'), 300, what='name NO')
    g.wait_task('Task_NewGameBirchSpeech_ChooseGender', 600, check='boy or girl is asked again')
    g.name_player(gender=1, check='the second name is asked')
    g.start_playing(check='the new game goes on')
    t.check(g.free_roam(), 'free roam')
    t.equal(g.r8('*gSaveBlock2Ptr+8'), 1, 'the second answer counts: gender')


@test('NG-05', 'Story flags', 'P0', 'R/q')
def story_flags(t, _):
    g = t.game('overworld:vanilla+')
    for offset, mask in STORY_FLAGS:
        t.equal(g.r8(f'*gSaveBlock1Ptr+0x{offset:x}') & mask, mask, f'flags 0x{mask:02x} at SB1+0x{offset:x}')


@test('NG-06', 'All eight badges', 'P0', 'R/q')
def badges(t, _):
    first, others = t.game('overworld:vanilla+').r8('*gSaveBlock1Ptr+0x137C', 2)
    t.equal(first & 0x80, 0x80, 'badge 1')
    t.equal(others & 0x7F, 0x7F, 'badges 2 to 8')


@test('NG-07', 'Pokedex, vars, money', 'P1', 'R/q')
def pokedex_and_money(t, _):
    g = t.game('overworld:vanilla+')
    t.equal(g.r8('*gSaveBlock2Ptr+0x18', 3), [0, 1, 0xDA], 'Pokedex order, mode, national magic')
    t.equal(g.r16('*gSaveBlock1Ptr+0x1428'), 0x302, 'VAR_NATIONAL_DEX')
    t.equal(g.r16('*gSaveBlock1Ptr+0x153C'), 1, 'VAR_HAS_ENTERED_BATTLE_FRONTIER')
    t.equal(g.r32('*gSaveBlock1Ptr+0x490') ^ g.r32('*gSaveBlock2Ptr+0xAC'), 3000, 'money')


@test('NG-08', 'Start position', 'P0', 'R/q')
def start_position(t, _):
    g = t.game('overworld:vanilla+')
    t.equal(g.r32('*gSaveBlock1Ptr'), START_POSITION, 'position')
    t.equal(g.r32('*gSaveBlock1Ptr+4'), START_LOCATION, 'location')


def item_slots(g, offset, slots, key=0):
    """[(item, quantity)] of SaveBlock1's item slots at OFFSET; an empty slot is (0, 0)."""
    values = g.r16(f'*gSaveBlock1Ptr+0x{offset:x}', 2 * slots)
    return [(item, quantity ^ key if item else 0) for item, quantity in zip(values[::2], values[1::2])]


@test('NG-09', 'Starting items', 'P0', 'R/q')
def starting_items(t, _):
    g = t.game('overworld:vanilla+')
    key = g.r16('*gSaveBlock2Ptr+0xAC')
    for name, (offset, slots, contents) in POCKETS.items():
        t.equal(item_slots(g, offset, slots, key), contents + [(0, 0)] * (slots - len(contents)), name)


@test('NG-10', 'PC items untouched', 'P2', 'R/q')
def pc_items(t, _):
    g = t.game('overworld:vanilla+')
    t.equal(item_slots(g, 0x498, 50), [(POTION, 1)] + [(0, 0)] * 49, "the PC's items")


GUIDE_SOURCE, SCRIPT_SOURCE = 'src/option_menu.c', 'data/scripts/ArchetypeSelect.inc'


def waits(source):
    """How often a message stops for a button: at each page break and scroll, and at its end."""
    return len(re.findall(r'\\[pl]', source)) + 1


@test('NG-11', 'The guide is shown, then the menus', 'P1', 'R/q', files=[GUIDE_SOURCE, SCRIPT_SOURCE])
def guide_then_menus(t, _):
    guide_source = re.search(r'const u8 gText_FrontierGuide\[\] = _\((.*?)\);', t.read(GUIDE_SOURCE), re.S)[1]
    preset_source = re.search(r'^ArchetypeSelect_Text_PresetInfo:\n(.*?)\n\n', t.read(SCRIPT_SOURCE), re.S | re.M)[1]
    guide = t.rom().read('gText_FrontierGuide')
    g = t.game()
    g.to_main_menu()
    g.main_menu_choose(0)
    g.name_player()
    g.confirm_name()
    g.wait_cb2('CB2_Overworld', 1500)
    presses, order = {'guide': 0, 'settings': 0}, []
    while True:
        g.wait_until(lambda: g.text_wait() or g.multichoice() is not None, 1200, check='a text or a menu')
        if g.multichoice() is not None:
            break
        if not order:
            t.check(not g.task('Task_MapNamePopUpWindow'), 'no map name at the first text')
        section = 'guide' if g.rd('gStringVar4', len(guide)) == guide else 'settings'
        if section not in order:
            order.append(section)
        presses[section] += 1
        waiting = g.text_wait()
        g.press_until('A', lambda: g.text_wait() != waiting or g.multichoice() is not None, 400, 12, what=f'text at {waiting}')
    t.equal(order, ['guide', 'settings'], 'texts in order (the guide equals gText_FrontierGuide)')
    t.equal(presses['guide'], waits(guide_source), "presses for the guide, from its source")
    t.equal(presses['settings'], waits(preset_source), 'presses for the presets text, from its source')
    t.check(not g.task('Task_MapNamePopUpWindow'), 'no map name at the first menu')
    t.equal(g.multichoice(), PRESET_MENU, 'the first menu')
    g.choose(PRESET_MENU, PRESETS['vanilla+'])
    g.wait_until(lambda: g.multichoice() is not None, 900, check='a second menu')
    t.equal(g.multichoice(), STYLE_MENU, 'the second menu')


@test('NG-12', 'Menu defaults and B', 'P1', 'R/q', cases=['presets', 'styles'])
def menu_defaults(t, case):
    menu, state, default, last = (PRESET_MENU, 'preset-menu', 1, 2) if case == 'presets' else (STYLE_MENU, 'style-menu:vanilla+', 0, 7)
    g = t.game(state)
    before = settings(g)
    t.equal((g.menu_cursor(), g.s8('sMenu@menu.o+4')), (default, last), 'cursor, last row')
    # From another row, so that the cursor shows that B was taken and the menu is a new one
    g.press_until('DOWN', lambda: g.menu_cursor() == default + 1, 120, what='DOWN')
    g.press_until('B', lambda: g.multichoice() == menu and g.menu_cursor() == default, 300, 90, check='B asks again')
    g.run(30)
    t.equal(g.multichoice(), menu, 'the menu after B')
    t.equal(settings(g), before, 'the options after B')
    t.equal(g.r8('gPlayerPartyCount'), 0, 'no party yet')


@test('NG-13', 'New game over an existing save resets options', 'P1', 'R/f', files=['tools/headless/fixtures/v1.48-save.gz'])
def resets_options(t, _):
    g = t.game(save=sav.load(env.fixture('v1.48')).write(t.path('v1.48.sav')))
    g.continue_game()
    poke_settings(g, 2, 0xB699, 1, 0x80, 0x0F)
    if any(a == b for a, b in zip(settings(g), PRESET_ROWS['vanilla+'])):
        raise Stuck('a setting already has the value of VANILLA+')
    saved = sav.Save(g.save_game())
    if saved.block('SB2')[0x13:0x16] != bytes([2, 0x99, 0xB6]):
        raise Stuck('the changed options are not in the save')
    g.reset(saved.write(t.path('changed.sav')))
    g.new_game('vanilla+', row=1)
    check_settings(t, g, 'vanilla+')


@test('NG-14', 'Running works at once', 'P2', 'R/f')
def running_works(t, _):
    g = t.game('overworld:vanilla+')
    x, y = g.position()
    on_the_way = {(x + i, y) for i in range(1, 5)}
    beside = on_the_way | {(i, j + d) for i, j in on_the_way for d in (-1, 1)}  # who could step onto it
    g.wait_until(lambda: not g.grid().people & beside, 1200, what='nobody on the way', every=8)
    g.snap()

    def frames(keys):
        g.back()
        start = g.frames()
        while g.position()[0] < x + 4 or not g.standing():
            g.run(1, keys if g.position()[0] < x + 4 else '')
            if g.frame - start > 400:
                raise Fail(f'{keys} does not walk 4 tiles in 400 frames')
        return g.frames() - start
    walking, running = frames('RIGHT'), frames('RIGHT+B')
    t.record((walking, running))
    t.check(running < walking, f'4 tiles take {walking} frames, with B held {running}')


def disobedience(g, before=None):
    """What IsMonDisobedient says of the player's Pokemon when its first roll is 255: (r0, random numbers drawn, frames)."""
    g.back()
    if before:
        before()
    g.w8('gBattlerAttacker', 0)
    g.w32('gRngValue', battle.seed_for(255, 3))
    frames, drawn = g.frames(), g.r32('sRandCount')
    return g.call('IsMonDisobedient'), g.r32('sRandCount') - drawn, g.frames() - frames


def ready_to_roll(g):
    """Snaps the action menu, after checking rule D3 here: a call's own first roll comes third, after the two of the frame's VBlank."""
    g.snap()
    g.w32('gRngValue', battle.seed_for(255, 3))
    if g.call('Random') != 255:
        raise Stuck("unconfirmed assumption: gRngValue's third draw is not the call's first (rule D3)")


@test('NG-15', 'Pokemon of another trainer obey (v1.46)', 'P1', 'R/q', files=['tools/headless/parties/*_single.txt'])
def others_obey(t, _):
    g = t.game('overworld:vanilla+')

    def be_someone_else(g):
        g.pin_identity(OTHER_NAME, OTHER_ID)
    g.debug_battle('single', rules=0, prepare=be_someone_else)
    if g.r32('gBattleMons+0x54') != TRAINER_ID or g.r32('*gSaveBlock2Ptr+0xA') != OTHER_ID:
        raise Stuck("the Pokemon is not another trainer's")
    ready_to_roll(g)
    result, drawn, frames = disobedience(g)
    t.equal(result, 0, 'IsMonDisobedient with eight badges')
    g.back()
    start = g.r32('sRandCount')
    g.run(frames)
    t.equal(drawn, g.r32('sRandCount') - start, f'random numbers drawn, as in {frames} frames without the call')

    def lose_badges():
        for flag in range(BADGE_1 + 1, BADGE_1 + 8):
            g.flag(flag, False)
    t.check(disobedience(g, lose_badges)[0] != 0, 'with one badge the same Pokemon does not obey (or this test could not see it)')


@test('NG-16', 'HMs work in the field (v1.46)', 'P1', 'R/f')
def fly_in_the_field(t, _):
    g = t.game('overworld:vanilla+')
    first = Mon(g.rd('gPlayerParty', 100))
    first.moves[0] = FLY
    g.wr('gPlayerParty', bytes(first))
    g.start_choose('POKEMON')
    g.wait_cb2('CB2_UpdatePartyMenu', 600)
    g.wait_until(lambda: not g.fading(), 300, what='party menu fade')
    g.press_until('A', lambda: g.task('Task_HandleSelectionMenuInput'), 300, what="the first Pokemon's actions")
    actions = g.r8('*sPartyMenuInternal+15', g.r8('*sPartyMenuInternal+24'))
    fields = [row for row, action in enumerate(actions) if action >= 20]  # MENU_FIELD_MOVES
    t.require(len(fields) == 1, f'one field move among the actions {actions}')
    g.move_cursor(g.menu_cursor, fields[0])
    g.press_until('A', lambda: not g.task('Task_HandleSelectionMenuInput'), 300, what='FLY')
    g.wait_cb2('CB2_OpenFlyMap', 300, check='the fly map opens')
    t.check(True, 'the fly map opens')


DOORS = {  # lobby: (side of the Frontier, door)
    'BattlePike': ('West', (42, 27)), 'BattleDome': ('West', (19, 17)), 'BattleFactory': ('West', (11, 38)), 'BattleTower': ('East', (16, 14)),
    'BattleArena': ('East', (39, 29)), 'BattlePalace': ('East', (45, 56)), 'BattlePyramid': ('East', (58, 14))}
MAP_FILE = 'data/maps/BattleFrontier_{}/map.json'


@test('NG-17', 'All seven facility doors lead to their lobbies', 'P1', 'S/q',
      files=[MAP_FILE.format(name) for name in ('OutsideWest', 'OutsideEast', *(f'{facility}Lobby' for facility in DOORS))])
def facility_doors(t, _):
    maps = {name: json.loads(t.read(MAP_FILE.format(name))) for name in ('OutsideWest', 'OutsideEast', *(f'{f}Lobby' for f in DOORS))}
    for facility, (side, place) in DOORS.items():
        outside, lobby = maps[f'Outside{side}'], maps[f'{facility}Lobby']
        doors = [(i, w) for i, w in enumerate(outside['warp_events']) if w['dest_map'] == lobby['id']]
        t.equal([((w['x'], w['y']), w['dest_warp_id']) for _, w in doors], [(place, '0')], f'{facility}: door, and the warp it leads to')
        back = lobby['warp_events'][0]
        t.equal((back['dest_map'], back['dest_warp_id']), (outside['id'], str(doors[0][0]) if doors else None), f'{facility}: the way out')


@test('NG-18', 'A facility door opens from the start position', 'P1', 'R/f')
def factory_door(t, _):
    g = t.game('overworld:vanilla+')
    try:
        g.walk_to(11, 39)
    except Stuck as error:
        raise Fail(f'the way to the Battle Factory: {error}')
    t.equal((g.map(), g.r8('sLockFieldControls')), (FRONTIER_WEST, 0), 'in front of the door: map, controls locked')
    g.step('UP')
    g.wait_until(lambda: g.map() == FACTORY_LOBBY, 600, check='the door leads into the lobby')
    g.wait_field(check='free to walk in the lobby')
    t.equal(g.r32('*gSaveBlock1Ptr+4'), 0x00001F1A, 'location')
    t.equal(g.position(), (9, 11), 'position')


# --- Settings presets -------------------------------------------------------

def choose_preset(t, preset, poked, keys):
    """Every setting is changed first: a new game already has VANILLA+'s, so a menu that does nothing would go unnoticed."""
    g = t.game('preset-menu')
    poke_settings(g, *poked)
    if any(a == b for a, b in zip(settings(g), PRESET_ROWS[preset])):
        raise Stuck(f'a setting already has the value of {preset.upper()}')
    for key in keys:
        row = g.menu_cursor()
        g.press_until(key, lambda: g.menu_cursor() != row, 120, what=key)
    g.press_until('A', lambda: g.multichoice() != PRESET_MENU, 300, what='A')
    g.wait_multichoice(STYLE_MENU, 900)
    check_settings(t, g, preset)


@test('PRE-01', 'Preset VANILLA, every field', 'P0', 'R/q')
def preset_vanilla(t, _):
    choose_preset(t, 'vanilla', (2, 0x670A, 1, 0, 0x08), ['UP'])


@test('PRE-02', 'Preset VANILLA+, every field', 'P0', 'R/q')
def preset_vanilla_plus(t, _):
    choose_preset(t, 'vanilla+', (2, 0x7601, 1, 0x80, 0x0F), [])


@test('PRE-03', 'Preset MODERN, every field', 'P0', 'R/q')
def preset_modern(t, _):
    choose_preset(t, 'modern', (2, 0x3401, 1, 0x80, 0x07), ['DOWN'])


@test('PRE-04', 'An out-of-range preset index means VANILLA+', 'P2', 'R/f')
def preset_out_of_range(t, _):
    g = t.game('overworld:modern')
    g.w16('gSpecialVar_0x8004', 7)
    g.call('ApplySettingsPreset')
    check_settings(t, g, 'vanilla+')


# --- Fighting styles --------------------------------------------------------

def meaningful(box_mon):
    """The 80 bytes without what follows the nickname's end: the game leaves whatever was in memory there."""
    end = box_mon.index(text.EOS, 8, 18) if text.EOS in box_mon[8:18] else 18
    return box_mon[:end] + bytes(18 - end) + box_mon[18:]


def check_style(t, g, style):
    """The party is the style's team at level 50, a copy of its box, with the stats the formula gives."""
    box, slots, species = STYLE_TEAMS[style]
    t.equal(g.r8('gPlayerPartyCount'), 6, 'party size')
    raw = g.rd('gPlayerParty', 600)
    party, dex = decode(raw), Dex(t.rom())
    t.equal([m.species for m in party], list(species), 'species')
    for i, (mon, slot) in enumerate(zip(party, slots)):
        t.check(mon.valid, f'slot {i}: checksum')
        t.equal((mon.level, mon.metlevel, dex.level(mon)), (50, 50, 50), f'slot {i}: level, met level, level by experience')
        boxed, copy = g.rd(f'*gPokemonStoragePtr+{4 + 80 * (30 * box + slot)}', 80), raw[100 * i:100 * i + 80]
        if style != 'RECOMMENDED':  # that one is copied from the box; the others are built again, by the code that made the box's
            boxed, copy = meaningful(boxed), meaningful(copy)
        t.equal(copy, boxed, f'slot {i}: the same as box {box}, slot {slot}')
        t.equal(dex.stored_stats(mon), dex.stats(mon, 50), f'slot {i}: stats')
        t.equal((mon.hp, mon.status), (mon.stat('maxhp'), 0), f'slot {i}: HP, status')


def take_style(t, style):
    g = t.game('style-menu:vanilla+')
    g.choose(STYLE_MENU, STYLES.index(style))
    g.wait_until(g.free_roam, 1500, what='free roam')
    check_style(t, g, style)


@test('STY-01', 'RECOMMENDED party', 'P0', 'R/q')
def recommended_party(t, _):
    take_style(t, 'RECOMMENDED')


@test('STY-02', 'The other seven styles', 'P1', 'R/f', cases=STYLES[1:])
def other_styles(t, style):
    take_style(t, style)


@test('STY-03', 'The style menu wraps', 'P2', 'R/f')
def style_menu_wraps(t, _):
    g = t.game('style-menu:vanilla+')
    g.press_until('UP', lambda: g.menu_cursor() != 0, 120, check='UP moves the cursor from the first row')
    t.equal(g.menu_cursor(), 7, 'the row after UP')
    g.press_until('A', lambda: g.multichoice() != STYLE_MENU, 300, what='A')
    g.wait_until(g.free_roam, 1500, what='free roam')
    check_style(t, g, 'SAND')


TOWER_LOBBY, TOWER_BATTLE_ROOM = (26, 5), (26, 8)


@test('STY-04', "A new game's party may enter at LV 50 (v1.22)", 'P1', 'R/f')
def may_enter_the_tower(t, _):
    g = t.game('overworld:vanilla+')
    party = g.rd('gPlayerParty', 600)
    g.debug_warp(*TOWER_LOBBY)
    # Singles: the same way and answers as facility_battle('Tower single') in tools/headless/battle_speed.py
    for key, count in (('UP', 3), ('LEFT', 6)):
        for _ in range(count):
            if not g.step(key):
                raise Stuck(f'the way to the attendant is blocked at {g.position()}')
    g.talk('UP')
    g.wait_cb2('CB2_UpdatePartyMenu', 6000, 'A', check='the attendant asks for the three Pokemon')
    g.wait_until(lambda: not g.fading(), 300, what='party menu fade')
    for pick in range(3):
        g.move_cursor(lambda: g.s8('gPartyMenu+9'), pick)
        g.press_until('A', lambda: g.task('Task_HandleSelectionMenuInput'), 300, what='actions')
        g.press_until('A', lambda: g.r8(f'gSelectedOrderFromParty+{pick}') == pick + 1, 300, check=f'Pokemon {pick + 1} may enter')
        g.wait_until(lambda: not g.task('Task_HandleSelectionMenuInput'), 60, what='back to the party')
    t.equal(g.r8('gSelectedOrderFromParty', 3), [1, 2, 3], 'chosen')
    g.wait_cb2('CB2_Overworld', 900, 'A', check='CONFIRM is accepted')
    g.wait_until(lambda: g.map() == TOWER_BATTLE_ROOM, 6000, 'A', check='into the battle room')
    t.equal(g.r8('gPlayerPartyCount'), 3, 'party size in the challenge')
    t.equal(g.rd('gPlayerParty', 80), party[:80], 'the first Pokemon')


@test('STY-05', 'Style labels and order', 'P2', 'S/q')
def style_labels(t, _):
    rom = t.rom()
    entries, count = rom.words(rom.addr('sMultichoiceLists') + 8 * STYLE_MENU, 2)
    labels = [text.decode(rom.read(rom.words(entries + 8 * i, 1)[0], 24)) for i in range(count & 0xFF)]
    t.equal(labels, list(STYLES), 'labels')


# --- START menu and debug menu ----------------------------------------------
DEBUG_TASK = 'DebugTask_HandleMenuInput_Main'


@test('MNU-01', 'START menu is the original (v1.42)', 'P1', 'R/q')
def original_start_menu(t, _):
    g = t.game('overworld:vanilla+')
    t.equal(g.start_menu('the START menu opens'), list(range(8)), 'POKEDEX, POKEMON, BAG, POKENAV, player, SAVE, OPTION, EXIT')


@test('MNU-02', 'R + START opens the debug menu', 'P1', 'R/q')
def debug_menu_opens(t, _):
    g = t.game('overworld:vanilla+')
    position = g.position(), g.map()
    g.run(2, 'R')
    g.run(4, 'R+START')
    g.wait_task(DEBUG_TASK, 60, check='R + START opens the debug menu')
    g.run(8)
    g.press_until('B', lambda: not g.task(DEBUG_TASK), 200, check='B closes the debug menu')
    g.wait_field(120, check='free to walk after the debug menu')
    t.equal((g.position(), g.map()), position, 'position, map')
    g.start_menu('START alone opens the START menu')
    t.check(not g.task(DEBUG_TASK), 'START alone does not open the debug menu')


@test('MNU-03', 'START alone, or R alone, does not open it', 'P2', 'R/f', cases=['START', 'R'])
def debug_menu_needs_both(t, key):
    g = t.game('overworld:vanilla+')
    active = 0
    for frame in range(90):
        g.run(1, key if frame < (4 if key == 'START' else 30) else '')
        active += g.task(DEBUG_TASK) is not None
    t.equal(active, 0, f'frames with the debug menu after {key}')
    t.equal(g.r8('sLockFieldControls'), int(key == 'START'), 'controls locked: by the START menu only')


# --- Suspected bugs (section 9)
LEGENDARY_BOX = 8


@test('XF-03', 'Mew and Deoxys from the PC obey', 'P2', 'R/f', cases=[('Mew', (5, 151)), ('Deoxys', (21, 410))], xfail='BUG-03',
      files=['tools/headless/parties/*_single.txt'])
def boxed_mythicals_obey(t, case):
    slot, species = case
    g = t.game('overworld:vanilla+')

    def take_from_box(g):
        source = g.address('*gPokemonStoragePtr') + 4 + 80 * (30 * LEGENDARY_BOX + slot)
        g.call('BoxMonToMon', source, g.rom.addr('gPlayerParty'))
        if g.rd('gPlayerParty', 80) != g.rd(source, 80) or Mon(g.rd('gPlayerParty', 100)).species != species:
            raise Stuck(f'box {LEGENDARY_BOX}, slot {slot} is not species {species}')
    g.debug_battle('single', rules=0, prepare=take_from_box)
    if g.r16('gBattleMons') != species or g.r32('gBattleMons+0x54') != g.r32('*gSaveBlock2Ptr+0xA'):
        raise Stuck("the player's own Mew or Deoxys is not in the battle")
    ready_to_roll(g)
    answer = disobedience(g)[0]
    t.check(answer in (0, 1), f'IsMonDisobedient gives 0 or 1: {answer}')
    t.known_bug(answer == 0, f"IsMonDisobedient for the player's own species {species}: got {answer}, want 0")


@test('XF-05', 'A new game has a heal location at the Frontier', 'P2', 'R/q', xfail='BUG-05')
def heal_location(t, _):
    g = t.game('overworld:vanilla+')
    t.equal(g.r32('*gSaveBlock1Ptr+4'), START_LOCATION, 'location')
    t.known_bug(any(g.rd('*gSaveBlock1Ptr+0x1C', 8)), 'SB1+0x1C (last heal location) is not all zero')
