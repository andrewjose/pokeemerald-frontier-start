"""INF: the battle info screen that L + R opens at the action and the move menu (section 8.5), and XF-08."""
import fcntl
import hashlib
import json
import os
import struct

import env
import text
from drivers import calculator as calc
from drivers.calculator import MOVE, battler
from drive import party_bytes
from errors import Stuck
from mon import NATURES, STATS, Dex, Mon
from private import Struct
from registry import test

PART = 4
FILES = ['include/constants/abilities.h', 'tools/headless/parties/calc_*.txt', 'tools/headless/parties/*_single.txt', 'tools/headless/parties/*_double.txt']

ACTION_MENU, MOVE_MENU = 'HandleInputChooseAction@battle_controller_player.o', 'HandleInputChooseMove'
OPTIONS, BUTTON_MODE = '*gSaveBlock2Ptr+0x15', '*gSaveBlock2Ptr+0x13'
START_YOURS = 0x20  # optionsInfoStartYours
L_EQUALS_A = 2
FLAG_OPT_INFO_SCREEN_OFF = 0x27
FOE, YOURS = 0, 1
PIXELS = 'tools/regress/fixtures/pixel_hashes.json'


def info(g):
    return Struct(g, 'battle_info_screen')


def shown(s, side=None):
    """The party slot on show (or selected on a side)."""
    side = s.side if side is None else side
    return s.gba.r8(s.at('slots', 6 * side + s.gba.r8(s.at('cursor', side))))


def controller(g, number=0):
    return g.r32(g.rom.addr('gBattlerControllerFuncs') + 4 * number)


def wait_menu(g, menu, number=0, check=None):
    g.wait32(f'gBattlerControllerFuncs+{4 * number}', f'{menu}|1', 600, check=check)


def open_screen(g, keys='L+R'):
    """A single press of 4 frames, and the screen must come up."""
    g.run(4, keys)
    g.wait_until(lambda: g.r32('gMain+4') == g.rom.fn('CB2_BattleInfo') and not g.fading(), 200, check=f'{keys} opens the info screen')
    g.run(2)
    return info(g)


def close_screen(g, keys='B', menu=ACTION_MENU, number=0):
    g.run(4, keys)
    g.wait_until(lambda: g.r32('gMain+4') == g.rom.fn('BattleMainCB2'), 200, check=f'{keys} closes the info screen')
    wait_menu(g, menu, number, check='the menu is back')


def to_move_menu(g):
    g.take_action(g.next_menu('action'))
    g.next_menu('move', 600)
    g.run(10)


def press(g, key, read, want, what):
    """One key that must change something the test can read."""
    g.press_until(key, lambda: read() == want, 60, 20, check=what)
    g.run(12)  # drawing a page takes a few frames


def tour(g, s, targets=3):
    """Both sides, both views, three targets, and the other Pokemon of each side."""
    damage = lambda: s.damageView  # noqa: E731
    for side in (FOE, YOURS):
        press(g, 'RIGHT', lambda: g.r8(s.at('cursor', side)), (g.r8(s.at('cursor', side)) + 1) % g.r8(s.at('count', side)), 'RIGHT: the next Pokemon')
        press(g, 'A', damage, 1, 'A: the damage view')
        for _ in range(targets):
            other = s.at('cursor', side ^ 1)
            press(g, 'SELECT', lambda: g.r8(other), (g.r8(other) + 1) % g.r8(s.at('count', side ^ 1)), 'SELECT: the next target')
        press(g, 'A', damage, 0, 'A: the stats view')
        press(g, 'R', lambda: s.side, side ^ 1, 'R: the other side')


# --- Opening and closing ----------------------------------------------------

@test('INF-01', 'Opens on the foe and closes', 'P0', 'R/q')
def opens_on_foe(t, _):
    g = t.game('action:single')
    s = open_screen(g)
    t.require(s.base() != 0, 'sInfo is there')
    t.equal((s.inBattle, s.side), (1, FOE), 'inBattle, side')
    t.equal(shown(s), g.r16('gBattlerPartyIndexes+2'), 'the slot on show is the foe that is out')
    close_screen(g)
    t.equal(s.base(), 0, 'sInfo after closing')


@test('INF-02', 'Opens from the move menu', 'P1', 'R/q')
def from_move_menu(t, _):
    g = t.game('action:single')
    g.wr(battler(0, 0x0C), struct.pack('<4H', *[MOVE['MOVE_' + m] for m in ('TACKLE', 'SURF', 'PSYCHIC', 'BLIZZARD')]) + bytes(8))
    g.wr(battler(0, 0x24), bytes([10] * 4))
    to_move_menu(g)
    g.grid_cursor('gMoveSelectionCursor', 0, 3)
    s = open_screen(g)
    close_screen(g, menu=MOVE_MENU)
    t.equal(g.r8('gMoveSelectionCursor'), 3, 'the move that was highlighted')
    t.equal(s.base(), 0, 'sInfo after closing')


@test('INF-03', 'INFO START = YOURS', 'P1', 'R/f', cases=['single', 'double'])
def start_yours(t, kind):
    g = t.game(f'action:{kind}')
    g.set_bits8(OPTIONS, START_YOURS, START_YOURS)
    menu = 0
    if kind == 'double':
        g.attack(0, 1)
        menu = g.next_menu('action')
        t.equal(menu, 2, "the menu of your second Pokemon")
        g.run(10)
    s = open_screen(g)
    t.equal(s.side, YOURS, 'side')
    t.equal(g.r8('gBattlerInMenuId'), menu, 'gBattlerInMenuId')
    t.equal(shown(s), g.r16(f'gBattlerPartyIndexes+{2 * menu}'), 'the slot on show is the Pokemon being given a command')
    close_screen(g, number=menu)


@test('INF-04', 'Controls', 'P1', 'R/f')
def controls(t, _):
    g = t.game('action:double')
    s = open_screen(g)
    dex_icons = g.rom.words('gMonIconTable', g.rom.size('gMonIconTable') // 4)

    def target_icon():
        number = s.targetIconId
        return dex_icons.index(g.r32(g.rom.addr('gSprites') + 0x44 * number + 0x0C)) if number < 64 else None

    def selected(side):
        """The species of the Pokemon selected on a side."""
        party = 'gPlayerParty' if side == YOURS else 'gEnemyParty'
        return Mon(g.rd(g.rom.addr(party) + 100 * shown(s, side), 100)).species

    for side in (FOE, YOURS):
        count, cursor = g.r8(s.at('count', side)), s.at('cursor', side)
        t.check(count >= 4, f'{count} Pokemon to go through on side {side}')
        for key, step in (('RIGHT', 1), ('LEFT', -1), ('DOWN', 1), ('UP', -1)):
            for _ in range(count + 1):
                press(g, key, lambda: g.r8(cursor), (g.r8(cursor) + step) % count, f'{key}: one further, with wrap')
        press(g, 'L' if side == FOE else 'R', lambda: s.side, side ^ 1, 'L and R: the other side')
    press(g, 'SELECT', lambda: s.side, YOURS, 'SELECT in the stats view: the other side')
    t.equal(s.targetIconId, 64, 'no target icon in the stats view')
    press(g, 'A', lambda: s.damageView, 1, 'A: the damage view')
    foe = s.at('cursor', FOE)
    species = set()
    for _ in range(3):
        species.add(selected(FOE))
        t.equal(target_icon(), selected(FOE), "the species of the target's icon")
        press(g, 'SELECT', lambda: g.r8(foe), (g.r8(foe) + 1) % g.r8(s.at('count', FOE)), 'SELECT in the damage view: the next target')
    t.equal(len(species), 3, 'different targets')
    t.equal(s.side, YOURS, 'SELECT did not change the side')
    close_screen(g, 'START')


@test('INF-05', 'The view is remembered', 'P2', 'R/f')
def view_remembered(t, _):
    g = t.game('action:single')
    g.w8('sDamageViewLastUsed', 0)
    s = open_screen(g)
    t.equal(s.damageView, 0, 'damageView the first time')
    press(g, 'A', lambda: s.damageView, 1, 'A: the damage view')
    close_screen(g)
    s = open_screen(g)
    t.equal(s.damageView, 1, 'damageView the second time')


@test('INF-06', 'Header names (v1.35)', 'P1', 'R/f', cases=['single', 'multi', 'Tower singles'], files=['tools/headless/parties/player_tower.txt'])
def header_names(t, kind):
    if kind == 'Tower singles':
        from test_harness import legacy_tower
        g = t.game('overworld:vanilla+')
        legacy_tower(t, g)
        g.next_menu('action')
    else:
        g = t.game(f'action:{kind}')
        g.w16('gTrainerBattleOpponent_A', 1)  # the debug menu's trainers have no names: SAWYER, and GABBY AND TY
        g.w16('gTrainerBattleOpponent_B', 51)
    g.run(10)

    def opponent(which):
        """(class, name), from the ROM's tables."""
        number = g.r16(f'gTrainerBattleOpponent_{which}')
        if kind == 'Tower singles':
            row = g.rom.read(g.rom.addr('gBattleFrontierTrainers') + 52 * number, 12)
            trainer_class, name = g.rom.read('gFacilityClassToTrainerClass')[row[0]], row[4:]
        else:
            row = g.rom.read(g.rom.addr('gTrainers') + 40 * number, 16)
            trainer_class, name = row[1], row[4:]
        return g.rom.read(g.rom.addr('gTrainerClassNames') + 13 * trainer_class, 13).split(b'\xff')[0], name.split(b'\xff')[0]

    s = open_screen(g)
    titles = [g.rd(s.at('titles', 32 * side), 32).split(b'\xff')[0] for side in (FOE, YOURS)]
    a = opponent('A')
    want = a[1] + text.encode(' & ')[:-1] + opponent('B')[1] if kind == 'multi' else a[0] + b'\0' + a[1]
    t.check(len(a[1]) > 2, f'the opponent has a name: {text.decode(a[1])!r}')
    t.equal(text.decode(titles[FOE]), text.decode(want[:31]), "the foe's title")
    t.equal(titles[FOE], want[:31], "the foe's title, as bytes")
    t.equal(titles[YOURS], g.rd('*gSaveBlock2Ptr', 8).split(b'\xff')[0], 'your title')


# --- It changes nothing -----------------------------------------------------

KNOWN_CHANGED = ('gLastUsedAbility',)  # BUG-08: only XF-08 looks at it, until the bug is decided


def look_around(g):
    """From an action menu: the unchanged set before, after the whole tour, and after as many frames without it."""
    g.run(60)
    g.snap()
    start, before = g.frames(), g.unchanged_set()
    s = open_screen(g)
    tour(g, s)
    close_screen(g)
    after, frames = g.unchanged_set(), g.frames() - start
    g.back()
    g.run(frames)
    return before, after, g.unchanged_set()


def check_unchanged(t, g):
    """INF-07's steps and check, in any battle that is at its action menu (XFC-02 too)."""
    before, after, control = look_around(g)
    compared = [name for name in before if name not in KNOWN_CHANGED]
    t.equal((len(before), len(compared)), (31, 30), 'pieces of memory in the unchanged set, and those compared')
    for name in compared:
        t.equal(after[name], before[name], f'{name} after the screen, against before')
        t.equal(after[name], control[name], f'{name} after the screen, against as many frames without it')


@test('INF-07', 'Opening changes nothing in the battle', 'P0', 'R/q')
def changes_nothing(t, _):
    check_unchanged(t, t.game('action:double'))


@test('XF-08', 'Looking at a benched Pokemon leaves the last used ability alone', 'P2', 'R/f', xfail='BUG-08')
def last_used_ability(t, _):
    before, after, control = (seen['gLastUsedAbility'] for seen in look_around(t.game('action:double')))
    if control != before:  # a FAIL here must come from the screen alone
        raise Stuck('gLastUsedAbility changes at the menu without the screen')
    t.known_bug(after == before, f'gLastUsedAbility after the screen: got {after.hex()}, before {before.hex()}')


@test('INF-08', 'A whole battle is the same with the screen opened every turn', 'P0', 'R/q')
def whole_battle(t, _):
    seen = []
    for name in ('plain', 'info'):
        g = t.game('overworld:vanilla+')
        g.debug_battle('single', to='start')
        played = g.recorded_battle(t.path(name), info=name == 'info')
        seen.append((played, g.rd('sBattleRecords', g.rom.size('sBattleRecords'))))
        g.close()
    (plain, records), (opened, records_opened) = seen
    t.check(opened.frames > plain.frames + 200, f'the screen was opened: {plain.frames} frames without, {opened.frames} with it')
    t.equal(opened.result, plain.result, 'the result: random numbers, outcome, both parties')
    t.equal(opened.cries, plain.cries, 'cries')
    t.equal(records_opened, records, 'the recorded choices')


@test('INF-09', 'No memory leak', 'P1', 'R/f')
def no_leak(t, _):
    g = t.game('action:single')

    def free():
        """The sizes of the heap's free blocks (struct MemBlock)."""
        start = at = g.rom.addr('gHeap')
        sizes = []
        while True:
            used, magic, size, _, after = struct.unpack('<HHIII', g.rd(at, 16))
            t.require(magic == 0xA3A3, f'a memory block at 0x{at:08x}')
            sizes += [] if used else [size]
            at = after
            if at == start:
                return sizes
    before = free()
    for _ in range(20):
        open_screen(g)
        close_screen(g)
    after = free()
    t.check(sum(before) > 0x1000, f'{sum(before)} bytes free before')
    t.equal(sum(after), sum(before), 'free memory after 20 times')


@test('INF-10', 'The battle screen comes back intact', 'P1', 'R/f')
def picture_back(t, _):
    """All three pictures are taken 40 frames after the menu takes over, so that everything that bounces is in the same phase."""
    g = t.game('overworld:vanilla+')
    g.debug_battle('single')
    pictures, hashes = [], []
    for n in range(3):
        g.run(40)
        hashes.append((g.cmd('hashpal'), g.cmd('hashvram')))
        pictures.append(g.shot())
        if n < 2:
            open_screen(g)
            close_screen(g)
    t.equal(hashes[2], hashes[1], 'palettes and VRAM after the second time, against the first')
    t.equal([y for y in range(160) if pictures[1][y] != pictures[0][y]], [], 'lines of the picture that differ from before')


# --- When it must not open --------------------------------------------------

def refuses(t, g, menu, frames=30):
    """L + R held, and nothing happens in that time or after it."""
    g.run(1)
    for n in range(frames + 30):
        g.run(1, 'L+R' if n < frames else '')
        if g.r32('gMain+4') != g.rom.fn('BattleMainCB2') or controller(g) != g.rom.fn(menu) or info(g).base():
            t.check(False, f'frame {n} of L + R: {g.cb2()}, controller {g.rom.at(controller(g))}')
            return
    t.check(True, f'{menu} stays for {frames} frames of L + R')


@test('INF-11', 'L+R INFO off', 'P0', 'R/q', cases=['action menu', 'move menu'])
def turned_off(t, where):
    g = t.game('action:single')
    g.flag(FLAG_OPT_INFO_SCREEN_OFF, 1)
    if where == 'move menu':
        to_move_menu(g)
    refuses(t, g, ACTION_MENU if where == 'action menu' else MOVE_MENU)
    g.flag(FLAG_OPT_INFO_SCREEN_OFF, 0)  # and it is the flag that did it
    open_screen(g)


@test('INF-12', 'Off in recorded and link battles', 'P1', 'R/f', cases=[('recorded', (3, 0x01)), ('link', (0, 0x02))])
def other_battles(t, where):
    byte, bit = where
    g = t.game('action:single')
    g.set_bits8(f'gBattleTypeFlags+{byte}', bit, bit)
    refuses(t, g, ACTION_MENU)
    g.set_bits8(f'gBattleTypeFlags+{byte}', bit, 0)
    open_screen(g)


# --- L=A --------------------------------------------------------------------

@test('INF-13', 'L=A mode', 'P1', 'R/f', cases=['a', 'b', 'c', 'd', 'e', 'f'])
def l_equals_a(t, name):
    """a: L, then R. b: L alone, held. c: L let go after 2 frames. d: R, then L. e: as a, move menu. f: as b, at 3x."""
    g = t.game('action:single')
    g.w8(BUTTON_MODE, L_EQUALS_A)
    g.set_speed(2 if name == 'f' else 0)
    menu = ACTION_MENU
    if name == 'e':
        g.press_until('A', lambda: controller(g) == g.rom.fn(MOVE_MENU), 200, 60, what='the move menu')
        menu = MOVE_MENU
    g.run(10)
    same_menu = lambda: controller(g) == g.rom.fn(menu)  # noqa: E731
    if name in 'ade':
        for _ in range(3):
            g.run(1, 'R' if name == 'd' else 'L')
            t.check(same_menu(), 'nothing is chosen by the first key')
        open_screen(g)
        close_screen(g, menu=menu)
        t.equal((g.r8('gActionSelectionCursor'), g.r8('gMoveSelectionCursor')), (0, 0), 'the cursors')
        g.run(30)
        t.check(same_menu(), 'nothing was chosen')
        return
    for _ in range(3):
        g.run(1, 'L')
        if g.r16('gMain+0x28') & 0x200:  # heldKeysRaw: the game sees L
            break
    if name == 'c':
        g.run(1, 'L')
        t.check(same_menu(), 'nothing is chosen while L is down')
        g.run(1)
        t.check(not same_menu(), 'letting go of L chooses FIGHT')
    else:
        for n in range(1, 5):
            g.run(1, 'L')
            t.check(same_menu(), f'nothing is chosen {n} frames after the press')
        g.run(1, 'L')
        t.check(not same_menu(), 'the held-back A chooses FIGHT on the fifth frame')
    g.wait32('gBattlerControllerFuncs', f'{MOVE_MENU}|1', 10, check='the move menu follows')


@test('INF-14', 'L in the screen under L=A', 'P1', 'R/f')
def l_in_screen(t, _):
    g = t.game('action:single')
    g.w8(BUTTON_MODE, L_EQUALS_A)
    s = open_screen(g)
    view = s.damageView
    for side in (YOURS, FOE):
        press(g, 'L', lambda: s.side, side, 'L: the other side')
        t.equal(s.damageView, view, 'damageView')


@test('INF-15', 'Works while R boosts', 'P1', 'R/f')
def while_boosting(t, _):
    g = t.game('action:single')
    g.set_speed(0)
    g.set_bits8('*gSaveBlock2Ptr+0x16', 0x01, 0)  # R BOOST 3x
    g.run(20, 'R')
    g.run(4, 'L+R')
    opened = lambda: g.r32('gMain+4') == g.rom.fn('CB2_BattleInfo') and not g.fading()  # noqa: E731
    for _ in range(200):
        if opened():
            break
        g.run(1, 'R')
    t.require(opened(), 'L opens the screen while R is held')
    g.run(4, 'R')
    g.run(4, 'R+B')
    for _ in range(200):
        g.run(1, 'R')
        if controller(g) == g.rom.fn(ACTION_MENU) and g.r32('gMain+4') == g.rom.fn('BattleMainCB2') and not info(g).base():
            break
    t.equal(g.rom.at(controller(g)), ACTION_MENU.split('@')[0], 'the menu after B, with R still held')
    g.run(20, 'R')
    t.equal(g.r8(0x0600C4EA), 0x0F, 'the HOLD R cell is a plain border')


# --- What it shows ----------------------------------------------------------

LEFT, RIGHT = 1, 2  # windows
COLORS = ((2, 3), (12, 3), (4, 5), (8, 9), (6, 7), (10, 11))  # (text, shadow) of sColor_*, but for the header's
ROW = lambda n: 2 + 12 * n  # noqa: E731
MOVE_ROWS = [77 + 12 * n for n in range(4)]
SHOWN_STATS = ('hp', 'atk', 'def', 'spa', 'spd', 'spe')  # sStatDisplayOrder
STAGES = {FOE: (6, 8, 5, 12, 0, 6, 7, 3), YOURS: (6, 4, 11, 6, 9, 1, 2, 10)}  # HP (unused), Atk, Def, Spe, SpA, SpD, accuracy, evasion
IVS = {FOE: (30, 29, 28, 27, 26, 25), YOURS: (31, 7, 14, 21, 5, 19)}
EVS = {FOE: (4, 200, 36, 60, 100, 48), YOURS: (252, 12, 84, 20, 116, 8)}


class Page:
    """The text of one panel, read once from its pixels."""

    def __init__(self, g, window):
        g.run(12)
        self.g, self.number, self.window, self.font = g, window, text.Window(g, window), text.Font(g.rom)

    def at(self, x0, y, x1):
        return text.read_window(self.g, self.number, x0, y, x1, COLORS, self.font, self.window)

    def same(self, t, x0, y, x1, want, what):
        got = self.at(x0, y, x1)
        t.check(self.font.canon(got) == self.font.canon(want), f'{what}: the screen shows {got!r}, want {want!r}')


def mixed_party(name, side):
    """A calc_ party with IVs, EVs, PP Ups and used PP: distinct numbers, so that a swapped row or column shows. Each slot has its own."""
    data, count = party_bytes(name)
    mons = [Mon(data[i:i + 100]) for i in range(0, 100 * count, 100)]
    for i, one in enumerate(mons):
        one.ivs = [iv - i for iv in IVS[side]]
        one.evs = [ev + i for ev in EVS[side]]
        one.ppups, one.pp = 0b11100100, [3 + i, 4 + i, 5 + i, 6 + i]
    return b''.join(map(bytes, mons)).ljust(600, b'\0'), count


def mixed_battle(t, kind='single'):
    """The battle of INF-16 to INF-19 at its first menu, and the parties as Mons: {side: [Mon]}."""
    g = t.game('overworld:vanilla+')
    parties = {FOE: mixed_party('calc_foes', FOE), YOURS: mixed_party('calc_yours', YOURS)}
    g.debug_battle(kind, parties[YOURS], parties[FOE])
    for number, side in ((0, YOURS), (1, FOE)):
        g.wr(battler(number, 0x18), bytes(STAGES[side]))
    g.w8('sDamageViewLastUsed', 0)
    g.w16('gTrainerBattleOpponent_A', 1)  # SAWYER: the debug menu's trainer has no name
    g.run(30)
    return g, {side: [Mon(data[i:i + 100]) for i in range(0, 100 * count, 100)] for side, (data, count) in parties.items()}


def switch_side(g, s):
    press(g, 'L', lambda: s.side, s.side ^ 1, 'L: the other side')


@test('INF-16', 'Screen text (pixel hash)', 'P2', 'R/f', cases=['stats view', 'damage view'], files=[PIXELS])
def pixel_hash(t, view):
    """Compares the three windows' pixels with a hash that a person blessed. Notices a changed layout; what the text says is INF-17 to INF-19."""
    g, _ = mixed_battle(t)
    s = open_screen(g)
    switch_side(g, s)
    if view == 'damage view':
        press(g, 'A', lambda: s.damageView, 1, 'A: the damage view')
    g.run(12)
    digest = hashlib.sha256()
    for number in range(3):
        digest.update(text.Window(g, number).tiles)
    got, picture = digest.hexdigest()[:16], t.path('picture.ppm')
    g.shot(picture)
    with open(env.src(PIXELS), 'r+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        blessed = json.load(f)
        if os.environ.get('REGRESS_BLESS'):
            blessed[view] = got
            f.seek(0)
            f.write(json.dumps(blessed, indent=1) + '\n')
            f.truncate()
    if not blessed.get(view):
        t.skip('no reference yet: look at picture.ppm in the report\'s INF-16 folder, then run  bash tools/regress/run.sh --only INF-16 --bless')
    t.equal(got, blessed[view], f'hash of the text in the {view} (see picture.ppm)')


@test('INF-17', 'Stats view shows the right numbers', 'P0', 'R/q')
def stats_view(t, _):
    g, parties = mixed_battle(t)
    s = open_screen(g)
    signed = lambda byte: f'{byte - 6:+d}' if byte != 6 else '0'  # noqa: E731
    for side in (FOE, YOURS):
        t.equal((s.side, shown(s)), (side, 0), 'side and slot')
        page, one, who = Page(g, RIGHT), parties[side][0], 'yours' if side else 'the foe'
        for row, stat in enumerate(SHOWN_STATS, 1):
            i, y = STATS.index(stat), ROW(row)
            page.same(t, 0, y, 22, stat.upper(), f'{who}, label of row {row}')
            page.same(t, 24, y, 47, str(one.stat('maxhp' if stat == 'hp' else stat)), f'{who}, {stat}')
            page.same(t, 50, y, 67, str(one.ivs[i]), f'{who}, IV of {stat}')
            page.same(t, 70, y, 93, str(one.evs[i]), f'{who}, EV of {stat}')
            page.same(t, 96, y, 115, '' if stat == 'hp' else signed(STAGES[side][i]), f'{who}, stage of {stat}')
        y = ROW(7) + 3
        page.same(t, 22, y, 39, signed(STAGES[side][6]), f'{who}, accuracy stage')
        page.same(t, 58, y, 74, signed(STAGES[side][7]), f'{who}, evasion stage')
        page.same(t, 76, y, 115, f'EVs {sum(one.evs)}', f'{who}, EV total')
        if side == FOE:
            switch_side(g, s)


def percent_range(low, high, hp):
    """FormatPercentRange: percent of max HP, the low end rounded down and the high end up."""
    low, high = min(999, low * 100 // hp), min(999, -(-high * 100 // hp))
    return str(low) if low == high else f'{low}-{high}'


@test('INF-18', 'Damage view shows the calculator\'s numbers for the right pair', 'P1', 'R/q', cases=['first target', 'after SELECT'])
def damage_view(t, name):
    g, parties = mixed_battle(t, 'double')
    slots = g.r16('gBattlerPartyIndexes', 4)
    moves = parties[YOURS][0].moves

    def rows(slot):
        """The damage and the critical column that the calculator's answers make, for your first Pokemon against a foe."""
        number = next((n for n in (1, 3) if slots[n] == slot), calc.BENCH)
        out = []
        for move in moves:
            r = calc.predict(g, move, target=number, target_slot=slot)
            hp = parties[FOE][slot].stat('maxhp')
            word = {calc.STATUS: '-', calc.IMMUNE: 'IMMUNE', calc.FAILS: 'FAILS', calc.VARIES: 'VARIES', calc.OHKO: 'OHKO'}.get(r.kind)
            hits = f'x{r.minHits}' + (f'-{r.maxHits}' if r.maxHits > r.minHits else '')
            out.append((word or percent_range(r.min, r.max, hp),
                        '' if word else percent_range(r.critMin, r.critMax, hp) if r.hasCrit else hits if r.maxHits > 1 else ''))
        return out

    want = {slot: rows(slot) for slot in (0, 1)}
    t.check(want[0] != want[1], f'the two targets give different rows: {want[0]} and {want[1]}')
    s = open_screen(g)
    switch_side(g, s)
    press(g, 'A', lambda: s.damageView, 1, 'A: the damage view')
    if name == 'after SELECT':
        press(g, 'SELECT', lambda: g.r8(s.at('cursor', FOE)), 1, 'SELECT: the next target')
    target = shown(s, FOE)
    t.equal((shown(s, YOURS), target), (0, 1 if name == 'after SELECT' else 0), 'the slots of attacker and target')
    page = Page(g, RIGHT)
    for y, move, (damage, crit) in zip(MOVE_ROWS, moves, want[target]):
        label = text.decode(Dex(g.rom).move_name(move))
        page.same(t, 0, y, 41, damage, f'{label}, DMG%')
        page.same(t, 73, y, 115, crit, f'{label}, CRIT% or hits')


@test('INF-19', 'Left panel shows the right Pokemon', 'P1', 'R/f')
def left_panel(t, _):
    g, parties = mixed_battle(t)
    g.w8(battler(1, 0x4C), 0x40)  # paralysis
    g.w16(battler(1, 0x28), 123)
    dex, s = Dex(g.rom), open_screen(g)
    for side in (FOE, YOURS):
        page, one, who = Page(g, LEFT), parties[side][0], 'yours' if side else 'the foe'
        hp = 123 if side == FOE else one.hp
        page.same(t, 0, ROW(0), 70, text.decode(dex.species_name(one.species)), f'{who}, species')
        page.same(t, 76, ROW(0), 107, f'Lv{one.level}', f'{who}, level')
        page.same(t, 44, ROW(1), 118, NATURES[one.nature], f'{who}, nature')
        page.same(t, 44, ROW(2), 118, text.decode(dex.ability_name(dex.species(one.species)['abilities'][one.ability])), f'{who}, ability')
        page.same(t, 44, ROW(3), 118, text.decode(dex.item_name(one.item)), f'{who}, item')
        page.same(t, 44, ROW(4), 84, f'{hp}/{one.stat("maxhp")}', f'{who}, HP')
        page.same(t, 92, ROW(4), 118, 'PAR' if side == FOE else '', f'{who}, status')
        for i, (y, move) in enumerate(zip(MOVE_ROWS, one.moves)):
            most = dex.move(move)['pp']
            most += most * (one.ppups >> 2 * i & 3) * 20 // 100
            page.same(t, 0, y, 88, text.decode(dex.move_name(move)), f'{who}, move {i + 1}')
            page.same(t, 90, y, 118, f'{one.pp[i]}/{most}', f'{who}, PP of move {i + 1}')
        if side == FOE:
            switch_side(g, s)
