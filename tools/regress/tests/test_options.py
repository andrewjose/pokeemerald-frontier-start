"""Part 2: the OPTION menu and INSTANT text (section 8.3 of the spec)."""
import env
import private
import sav
from battle import SEED
from states import state
from text import Font, Window, read_window

from registry import test

PART = 2
FILES = ['tools/regress/offsets/private/option_menu.json']

# The menu's rows, top to bottom (docs/3-technical.md)
ROWS = ('TEXT SPEED', 'BATTLE SCENE', 'BATTLE SPEED', 'R BOOST', 'BATTLE STYLE', 'SOUND', 'BUTTON MODE', 'FRAME', 'L+R INFO', 'INFO START',
        'DMG PREVIEW', 'EDIT MENU', 'FREE TUTORS', 'FACTORY IVS', 'FACTORY GLITCH', 'KEEP STREAK', 'GUIDE', 'CANCEL')
TOP_WINDOW_ITEMS = 16  # the rows in WIN_OPTIONS; GUIDE and CANCEL are in WIN_BOTTOM
# Where each row is stored (sections 7.2 and 7.3): save block, offset, mask, and how many choices it has
STORED = {'TEXT SPEED': ('SB2', 0x14, 0x07, 4), 'FRAME': ('SB2', 0x14, 0xF8, 20), 'SOUND': ('SB2', 0x15, 0x01, 2), 'BATTLE STYLE': ('SB2', 0x15, 0x02, 2),
          'BATTLE SCENE': ('SB2', 0x15, 0x04, 2), 'DMG PREVIEW': ('SB2', 0x15, 0x10, 2), 'INFO START': ('SB2', 0x15, 0x20, 2),
          'BATTLE SPEED': ('SB2', 0x15, 0xC0, 3), 'R BOOST': ('SB2', 0x16, 0x01, 2), 'BUTTON MODE': ('SB2', 0x13, 0xFF, 3),
          'L+R INFO': ('SB1', 0x1274, 0x80, 2), 'EDIT MENU': ('SB1', 0x1275, 0x01, 2), 'FREE TUTORS': ('SB1', 0x1275, 0x02, 2),
          'FACTORY IVS': ('SB1', 0x1275, 0x04, 2), 'KEEP STREAK': ('SB1', 0x1275, 0x08, 2),
          'FACTORY GLITCH': ('SB1', 0x1275, 0x10, 2)}
VANILLA_PLUS = {**dict.fromkeys(STORED, 0), 'TEXT SPEED': 2, 'FRAME': 1, 'SOUND': 1}  # the preset of the state the tests start from
INPUT, GUIDE = 'Task_OptionMenuProcessInput', 'Task_OptionMenuGuide'
FAST, INSTANT = 2, 3


# --- What is stored -----------------------------------------------------------

def field(byte, mask):
    return (byte & mask) // (mask & -mask)


def stored(g):
    """{row: value} in the save blocks in RAM."""
    blocks = {'SB2': (0x13, g.rd('*gSaveBlock2Ptr+0x13', 4)), 'SB1': (0x1274, g.rd('*gSaveBlock1Ptr+0x1274', 2))}
    return {row: field(blocks[block][1][offset - blocks[block][0]], mask) for row, (block, offset, mask, _) in STORED.items()}


def store(g, row, value):
    block, offset, mask, _ = STORED[row]
    g.set_bits8(f'*gSaveBlock{block[2]}Ptr+0x{offset:x}', mask, value * (mask & -mask))


def page_breaks(text):
    """How many presses a text needs: one for each \\p and \\l, and one to close the box."""
    return text.count(0xFB) + text.count(0xFA) + 1


# --- The menu -----------------------------------------------------------------

def open_option(g):
    """From the field, or from the START menu that OPTION returns to."""
    g.start_choose('OPTION')
    g.wait_task(INPUT, 600)
    g.run(2)


def menu(g):
    """The menu task's data, or None while the menu doesn't take keys."""
    task = g.task(INPUT)
    return task and task[1]


def shown(g):
    """{row: the choice that the menu shows}; 0 is the leftmost, but for R BOOST, whose left choice is 1."""
    data = menu(g)
    return {**{row: data[slot] for row, slot in private.table('option_menu')['slots'].items()}, 'R BOOST': g.r8('sBoost2x')}


def as_shown(values):
    """What the menu must show for stored values. ON is KEEP STREAK's left choice, and its flag means on."""
    return {**values, 'KEEP STREAK': 1 - values['KEEP STREAK']}


def go(g, row):
    g.move_cursor(lambda: menu(g)[0], ROWS.index(row))


def turn(g, row, key='RIGHT', times=1):
    """Changes the choice of the row the cursor is on."""
    for _ in range(times):
        before = shown(g)[row]
        g.press_until(key, lambda: shown(g)[row] != before, 200, 12, what=f'{key} on {row}')
        g.run(2)


def leave(g, key='B', check=None):
    """Out of the menu, back to the START menu on the map."""
    g.press_until(key, lambda: not g.task(INPUT), 200, what='leaving OPTION')
    g.wait_cb2('CB2_Overworld', 600, check=check)


@state('option', base='overworld:vanilla+')
def option(g, _):
    """The OPTION menu, cursor on its first row."""
    open_option(g)


SINGLE = ['TEXT SPEED', 'BATTLE SCENE', 'BATTLE STYLE', 'SOUND', 'BUTTON MODE', 'L+R INFO', 'INFO START', 'DMG PREVIEW', 'EDIT MENU',
          'FREE TUTORS', 'FACTORY IVS', 'FACTORY GLITCH', 'KEEP STREAK', 'BATTLE SPEED', 'R BOOST']


@test('OPT-01', 'Each row changes its own bit and nothing else', 'P0', 'R/q', cases=SINGLE)
def own_bit(t, row):
    g = t.game('option')
    t.equal(stored(g), VANILLA_PLUS, 'options before')
    t.equal(shown(g), as_shown(VANILLA_PLUS), 'the menu before')
    go(g, row)
    turn(g, row)
    leave(g)
    changed = {**VANILLA_PLUS, row: VANILLA_PLUS[row] + 1 if STORED[row][3] > 2 else 1 - VANILLA_PLUS[row]}
    t.equal(stored(g), changed, f'options after RIGHT on {row}')
    open_option(g)
    t.equal(shown(g), as_shown(changed), 'the menu, opened again')
    go(g, row)
    turn(g, row, 'LEFT')
    leave(g)
    t.equal(stored(g), VANILLA_PLUS, f'options after LEFT on {row}')


@test('OPT-02', 'Multi-value rows cycle and wrap', 'P1', 'R/f', cases=['TEXT SPEED', 'BUTTON MODE', 'FRAME'])
def cycle(t, row):
    g = t.game('option')
    start, count = VANILLA_PLUS[row], STORED[row][3]
    for presses in range(1, count + 2):
        go(g, row)
        turn(g, row)
        leave(g)
        t.equal(stored(g)[row], (start + presses) % count, f'stored after {presses} x RIGHT')
        if presses <= count:
            open_option(g)
    store(g, row, 0)
    open_option(g)
    go(g, row)
    turn(g, row, 'LEFT')
    leave(g)
    t.equal(stored(g)[row], count - 1, 'stored after LEFT from 0')


@test('OPT-03', 'All options survive save and reload', 'P0', 'R/q')
def save_and_reload(t, _):
    g = t.game('option')
    chosen = {'TEXT SPEED': 3, 'FRAME': 6, 'SOUND': 0, 'BATTLE STYLE': 1, 'BATTLE SCENE': 1, 'DMG PREVIEW': 1, 'INFO START': 1, 'BATTLE SPEED': 2,
              'R BOOST': 1, 'BUTTON MODE': 2, 'L+R INFO': 1, 'EDIT MENU': 1, 'FREE TUTORS': 1, 'FACTORY IVS': 1, 'FACTORY GLITCH': 1,
              'KEEP STREAK': 1}
    for row in (r for r in ROWS if r in STORED):
        t.require(chosen[row] != VANILLA_PLUS[row], f'{row} gets a new value')
        go(g, row)
        turn(g, row, times=(chosen[row] - VANILLA_PLUS[row]) % STORED[row][3])
    leave(g)
    t.equal(stored(g), chosen, 'options after the menu')
    save = sav.Save(g.save_game())
    blocks = {name: save.block(name) for name in ('SB1', 'SB2')}
    t.equal({row: field(blocks[block][offset], mask) for row, (block, offset, mask, _) in STORED.items()}, chosen, 'options in the save file')
    g.reset(save.write(t.path('options.sav')))
    g.to_main_menu()
    t.equal(g.r16('gSaveFileStatus'), 1, 'gSaveFileStatus at the main menu')
    g.main_menu_choose(0)
    g.wait_cb2('CB2_Overworld', 1500, check='CONTINUE reaches the map')
    t.equal(stored(g), chosen, 'options after CONTINUE')


@test('OPT-04', 'CANCEL saves too', 'P1', 'R/f')
def cancel(t, _):
    g = t.game('option')
    go(g, 'BATTLE STYLE')
    turn(g, 'BATTLE STYLE')
    go(g, 'CANCEL')
    leave(g, 'A', check='A on CANCEL leaves OPTION')
    t.equal(stored(g), {**VANILLA_PLUS, 'BATTLE STYLE': 1}, 'options after A on CANCEL')


@test('OPT-05', 'Scrolling', 'P2', 'R/f')
def scrolling(t, _):
    g = t.game('option')
    for row in range(len(ROWS)):
        if row:
            g.press_until('DOWN', lambda: menu(g)[0] != row - 1, 200, what='DOWN')
            g.run(1)
        t.equal((menu(g)[0], g.r16('sScrollTop')), (row, max(0, row - 6)), f'row and first visible row at {ROWS[row]}')
    g.press_until('DOWN', lambda: menu(g)[0] != 17, 200, what='DOWN on CANCEL')
    t.equal((menu(g)[0], g.r16('sScrollTop')), (0, 0), 'DOWN on CANCEL: row and first visible row')
    g.press_until('UP', lambda: menu(g)[0] != 0, 200, what='UP on the first row')
    t.equal((menu(g)[0], g.r16('sScrollTop')), (17, 11), 'UP on the first row: row and first visible row')


@test('OPT-06', 'FRAME redraws at once (fix in the next version)', 'P1', 'R/q', cases=[(f'TYPE{(1 + n) % 20 + 1}', n) for n in range(1, 21)])
def frame_redraws(t, presses):
    g = t.game('option')
    go(g, 'FRAME')
    turn(g, 'FRAME', times=presses)
    g.run(2)  # and turn() waited 2: four frames
    number = (1 + presses) % 20
    t.equal(shown(g)['FRAME'], number, 'the frame chosen')
    tiles, palette = t.rom().words(t.rom().addr('sWindowFrames') + 8 * number, 2)
    t.equal(g.rd(0x06000800, 0x120), t.rom().read(tiles, 0x120), 'tiles of the frame in VRAM')
    t.equal(g.rd(0x050000E0, 32), t.rom().read(palette, 32), 'palette of the frame')


@test('OPT-07', 'The CANCEL row is drawn', 'P1', 'R/f')
def cancel_drawn(t, _):
    g = t.game('option')
    g.press_until('UP', lambda: menu(g)[0] == 17, 200, what='UP on the first row')
    g.run(4)
    t.check(len(set(g.rd(0x0600B540, 0x680))) > 1, 'the row has text in its tiles')
    for y in range(2):
        t.equal(g.r16(0x0600E884 + 64 * y, 26), [0x13AA + 26 * y + x for x in range(26)], f'tilemap of the row, line {y}')


@test('OPT-08', 'GUIDE panel', 'P1', 'R/q')
def guide_panel(t, _):
    g, printer = t.game('option'), t.rom().addr('sTextPrinters') + 2 * 0x24
    first = t.rom().addr('gText_FrontierGuide')
    text = t.rom().read('gText_FrontierGuide')
    pages = page_breaks(text)
    go(g, 'GUIDE')
    g.press_until('A', lambda: g.task(GUIDE), 200, check='A on GUIDE opens the panel')

    def waiting():
        """At a page break or at the end: the character pointer and the printer's state."""
        active, state = g.r8(printer + 0x1B, 2)
        return (g.r32(printer), active and state) if not active or 1 <= state <= 3 else None
    presses = 0
    while g.task(GUIDE) and presses < pages + 5:
        g.wait_until(waiting, 600, what='the end of a page')
        here = waiting()
        t.check(first < here[0] <= first + len(text), f'page {presses + 1}: the printer is inside gText_FrontierGuide')
        for key in ('UP', 'DOWN', 'LEFT', 'RIGHT'):
            g.press(key)
        t.equal((waiting(), g.task(GUIDE) and g.task(GUIDE)[1][0], g.r16('sScrollTop')), (here, 16, 10), f'page {presses + 1} after the D-pad')
        presses += 1
        g.press_until('A', lambda: not g.task(GUIDE) or waiting() != here, 200, what='turning a page')
    t.equal(presses, pages, 'presses until the panel closed')
    g.run(4)
    t.require(menu(g), 'the menu takes keys again')
    t.equal(menu(g)[0], 16, 'the row after the panel')
    leave(g)
    t.equal(stored(g), VANILLA_PLUS, 'options after the panel')


@test('OPT-09', 'OPTION from the title screen', 'P1', 'R/f', files=['tools/headless/fixtures/v1.48-save.gz'])
def from_title(t, _):
    g = t.game(save=sav.load(env.fixture('v1.48')).write(t.path('in.sav')))

    def enter():
        g.wait_task('Task_HandleMainMenuInput', 1200)
        g.wait_until(lambda: not g.fading(), 300, what='main menu fade')
        g.main_menu_choose(2)
        g.wait_task(INPUT, 600, check='row 2 of the main menu opens OPTION')
        g.run(2)
    g.to_main_menu()
    enter()
    for row, value in (('BATTLE SPEED', 2), ('R BOOST', 1)):
        go(g, row)
        turn(g, row, times=(value - shown(g)[row]) % STORED[row][3])
    g.press_until('B', lambda: not g.task(INPUT), 200, what='leaving OPTION')
    t.equal(g.r8('*gSaveBlock2Ptr+0x15') & 0xC0, 0x80, 'battle speed stored')
    t.equal(g.r8('*gSaveBlock2Ptr+0x16') & 1, 1, 'R BOOST stored')
    enter()
    t.equal((shown(g)['BATTLE SPEED'], shown(g)['R BOOST']), (2, 1), 'BATTLE SPEED and R BOOST, opened again')


@test('OPT-10', 'A stray text speed does not break text', 'P2', 'R/f')
def stray_text_speed(t, _):
    g = t.game('overworld:vanilla+')
    store(g, 'TEXT SPEED', 5)
    t.equal(g.call('GetPlayerTextSpeedDelay'), t.rom().read('sTextSpeedFrameDelays')[1], 'delay for text speed 5')
    t.equal(stored(g), {**VANILLA_PLUS, 'TEXT SPEED': 1}, 'options after the call')
    store(g, 'TEXT SPEED', 5)  # and the menu itself, with nothing before it to put it right
    open_option(g)
    leave(g, check='OPTION opens and closes')
    g.press_until('B', g.in_field, 300, check='the START menu closes')


@test('OPT-11', 'Every row shows its own label', 'P1', 'R/q')
def labels(t, _):
    """Text is placed with a u8 y: a row at 256 or lower in its window would be drawn over the first ones."""
    g = t.game('option')
    font = Font(g.rom, 'gFontNormalLatin', 13)
    windows = {number: Window(g, number) for number in (1, 3)}  # WIN_OPTIONS, WIN_BOTTOM
    for row, label in enumerate(ROWS):
        number, y = (1, row) if row < TOP_WINDOW_ITEMS else (3, row - TOP_WINDOW_ITEMS)
        got = read_window(g, number, 8, 16 * y + 1, 104, [(2, 3)], font, windows[number])
        t.equal(font.canon(got), font.canon(label), f'label of row {row}')


# --- INSTANT text (TXT) -------------------------------------------------------

def printing(g):
    """True while a text prints; False when it waits for a button or is finished."""
    active, printer_state = g.r8('sTextPrinters+0x1B', 2)
    return bool(active) and not 1 <= printer_state <= 3


@state('sign', base='overworld:vanilla+')
def sign(g, _):
    """In front of the Battle Factory's sign, whose text is one page."""
    g.walk_to(16, 44)
    g.face('UP')
    g.run(20)


@test('TXT-01', 'INSTANT prints a page at once', 'P0', 'R/q')
def instant_page(t, _):
    g = t.game('sign')
    g.snap()

    def read(speed):
        """In how many passes of the game's loop the text was drawn, and the window's pixels at its end.

        Not frames: the first two passes draw the box, and drawing a page in one go keeps the CPU busy for longer than a frame."""
        g.back()
        store(g, 'TEXT SPEED', speed)
        g.press_until('A', lambda: g.r8('sTextPrinters+0x1B'), 200, down=1, what='the sign')
        passes = [g.r32('sTextPrinters')]  # the character it is at
        while printing(g) and len(passes) < 300:
            g.run_to('RunTasks')  # once in each pass
            passes.append(g.r32('sTextPrinters'))
        window = Window(g, 0)
        g.run(4)  # the copy to VRAM waits for a VBlank
        bg = g.r8('gWindows')
        vram = 0x06000000 + (g.r16(0x04000008 + 2 * bg) >> 2 & 3) * 0x4000 + 32 * (g.r16('gWindows+6') & 0x3FF)
        t.equal(g.rd(vram, len(window.tiles)), window.tiles, f'VRAM shows the window at text speed {speed}')
        return sum(a != b for a, b in zip(passes, passes[1:])), window.tiles
    fast, instant = read(FAST), read(INSTANT)
    t.check(fast[0] > 50, f'at FAST the text takes a pass for each character ({fast[0]})')
    t.equal(instant[0], 1, 'passes of the loop that drew the text at INSTANT')
    t.equal(instant[1], fast[1], 'the pixels at INSTANT and at FAST')


@state('birch')
def birch(g, _):
    """A new game's name is confirmed and the map is about to load."""
    g.to_main_menu()
    g.main_menu_choose(0)
    g.name_player()
    g.confirm_name()
    g.wait_cb2('CB2_Overworld', 1500)


@test('TXT-02', 'INSTANT keeps page breaks', 'P1', 'R/f')
def instant_page_breaks(t, _):
    g = t.game('birch')
    g.snap()
    # Everything up to the preset menu's question, which needs no press
    texts = [t.rom().read(name, 1200).split(b'\xff')[0] for name in ('gText_FrontierGuide', 'ArchetypeSelect_Text_PresetInfo')]

    def presses(speed):
        g.back()
        store(g, 'TEXT SPEED', speed)
        g.wait_until(lambda: g.r8('sTextPrinters+0x1B'), 900, what='the guide')
        count = g.read_text(lambda: g.multichoice() is not None)
        t.equal(stored(g)['TEXT SPEED'], speed, 'the text speed is still the one written')
        return count
    for speed in (FAST, INSTANT):
        t.equal(presses(speed), sum(map(page_breaks, texts)), f'presses at text speed {speed}')


@test('TXT-03', 'INSTANT in battle changes no result', 'P1', 'R/f', files=['tools/headless/parties/*_single.txt'])
def instant_battle(t, _):
    g, runs = t.game('overworld:vanilla+'), []
    g.snap()
    for speed in (FAST, INSTANT):
        g.back()
        g.debug_battle('single', seed=SEED, speed=0, text=speed, to='start')
        runs.append(g.recorded_battle(t.path(f'text{speed}')))
    menus = [[line for line in run.menus if not line.startswith('message')] for run in runs]  # whether a message is seen mid-print is chance
    t.check(len(menus[0]) > 4 and runs[0].outcome in (1, 2), f'a whole battle: {len(menus[0])} menus, outcome {runs[0].outcome}')
    t.equal(runs[1].result, runs[0].result, 'result at INSTANT and at FAST')
    t.equal(menus[1], menus[0], 'menus at INSTANT and at FAST')
    t.check(runs[1].frames < runs[0].frames, f'INSTANT is shorter: {runs[1].frames} and {runs[0].frames} frames')


@test('TXT-04', 'INSTANT prints battle messages at once', 'P1', 'R/q')
def instant_battle_messages(t, _):
    g = t.game('action:single')
    chooses = t.rom().fn('HandleInputChooseAction@battle_controller_player.o')
    g.snap()

    def turn_messages(speed):
        """One turn: the texts shown, and for each time the printer was seen starting, the frames it took."""
        g.back()
        store(g, 'TEXT SPEED', speed)
        g.attack(0)
        texts, took, since = [], [], None
        for frame in range(4000):
            if g.battler_function(0) == chooses:
                return texts, took
            now = g.rd('gDisplayedStringBattle', 120).split(b'\xff')[0]
            if printing(g):
                since = frame if since is None else since
            elif since is not None:
                took.append(frame - since)
                since = None
            if not texts or texts[-1] != now:
                texts.append(now)
            g.run(1)
        t.require(False, 'the turn ends')
    fast, instant = turn_messages(FAST), turn_messages(INSTANT)
    t.check(len(fast[0]) > 3 and max(fast[1], default=0) > 2, f'at FAST messages take a while: {fast[1]} frames')
    t.equal(instant[0], fast[0], 'the messages of the turn')
    t.check(instant[1], 'at INSTANT messages were seen printing')
    t.check(max(instant[1], default=0) <= 2, f'at INSTANT every message is done in at most 2 frames: {instant[1]}')
