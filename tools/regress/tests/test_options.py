"""Part 2: the OPTION menu and INSTANT text (section 8.3 of the spec)."""
import private
from states import state

from registry import test

PART = 2
FILES = ['tools/regress/offsets/private/option_menu.json']

# The menu's rows, top to bottom (docs/3-technical.md)
ROWS = ('TEXT SPEED', 'BATTLE SCENE', 'BATTLE SPEED', 'R BOOST', 'BATTLE STYLE', 'SOUND', 'BUTTON MODE', 'FRAME', 'L+R INFO', 'INFO START',
        'DMG PREVIEW', 'EDIT MENU', 'FREE TUTORS', 'FACTORY IVS', 'KEEP STREAK', 'GUIDE', 'CANCEL')
# Where each row is stored (sections 7.2 and 7.3): save block, offset, mask, and how many choices it has
STORED = {'TEXT SPEED': ('SB2', 0x14, 0x07, 4), 'FRAME': ('SB2', 0x14, 0xF8, 20), 'SOUND': ('SB2', 0x15, 0x01, 2), 'BATTLE STYLE': ('SB2', 0x15, 0x02, 2),
          'BATTLE SCENE': ('SB2', 0x15, 0x04, 2), 'DMG PREVIEW': ('SB2', 0x15, 0x10, 2), 'INFO START': ('SB2', 0x15, 0x20, 2),
          'BATTLE SPEED': ('SB2', 0x15, 0xC0, 3), 'R BOOST': ('SB2', 0x16, 0x01, 2), 'BUTTON MODE': ('SB2', 0x13, 0xFF, 3),
          'L+R INFO': ('SB1', 0x1274, 0x80, 2), 'EDIT MENU': ('SB1', 0x1275, 0x01, 2), 'FREE TUTORS': ('SB1', 0x1275, 0x02, 2),
          'FACTORY IVS': ('SB1', 0x1275, 0x04, 2), 'KEEP STREAK': ('SB1', 0x1275, 0x08, 2)}
VANILLA_PLUS = {**dict.fromkeys(STORED, 0), 'TEXT SPEED': 2, 'FRAME': 1, 'SOUND': 1}  # the preset of the state the tests start from
INPUT = 'Task_OptionMenuProcessInput'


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
          'FREE TUTORS', 'FACTORY IVS', 'KEEP STREAK', 'BATTLE SPEED', 'R BOOST']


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
