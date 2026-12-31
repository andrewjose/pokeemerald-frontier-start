"""The party menu's and the PC's screens: opening them, their action lists, and choosing from those."""
import struct

from errors import Stuck

STORAGE, SLOTS, BOXES, IN_BOX = 0x83D0, 4, 14, 30  # struct PokemonStorage: its size, where the boxes start
# enums of src/party_menu.c and src/pokemon_storage_system.c
PARTY_EDIT = 19
PC_STORE, PC_WITHDRAW, PC_EDIT = 1, 2, 39
AREA_BOX, AREA_PARTY, AREA_BUTTONS = 0, 1, 3
ACCESS_PC = 8  # row of the debug menu
# struct PokemonStorageSystemData: menuItems (7 of text pointer, id) and menuItemsCount, laid out with the ROM's own compiler
MENU_ITEMS, MENU_COUNT = 0xC74, 0xCAC


def slot_at(box, slot):
    return SLOTS + 80 * (IN_BOX * box + slot)


def settle(g):
    """To the point where the game has done its work for the frame. GetMonData and SetMonData decrypt a Pokemon in place while they
    work, and a long redraw spans several frames: a Pokemon read at any other moment may be half decrypted."""
    g.run_to('MapMusicMain', 120)  # AgbMain calls it after the callbacks, last before it waits


def storage(g):
    """The PC's 33744 bytes."""
    settle(g)
    return g.rd('*gPokemonStoragePtr', STORAGE)


def party(g):
    """The party's 600 bytes."""
    settle(g)
    return g.rd('gPlayerParty', 600)


def slots(data):
    """{(box, slot): 80 bytes}"""
    return {(b, s): data[slot_at(b, s):slot_at(b, s) + 80] for b in range(BOXES) for s in range(IN_BOX)}


# --- The party menu ---------------------------------------------------------

def wait_party_menu(g, max=900, check=None):
    g.wait_task('Task_HandleChooseMonInput', max, check=check)
    g.wait_until(lambda: not g.fading(), 300, what='party menu fade')


def party_actions(g, slot, check=None):
    """In the party menu: takes a slot and returns its action list, which is then open."""
    g.move_cursor(lambda: g.s8('gPartyMenu+9'), slot)
    g.press_until('A', lambda: g.task('Task_HandleSelectionMenuInput'), 300, what=f'party slot {slot}', check=check)
    g.run(2)
    return g.r8('*sPartyMenuInternal+0xF', g.r8('*sPartyMenuInternal+0x18'))


def take_action(g, row, gone):
    """Moves the open list's cursor to ROW and takes it; GONE() tells that the game took it."""
    g.move_cursor(g.menu_cursor, row)
    g.press_until('A', gone, 300, what=f'action {row}')


# --- The PC -----------------------------------------------------------------

def pc_ready(g):
    """The PC waits for a cursor key."""
    return bool(g.task('Task_PokeStorageMain')) and g.r8('*sStorage') == 0 and not g.fading()


def wait_pc(g, max=1200, check=None):
    g.wait_until(lambda: pc_ready(g), max, what='the PC screen', check=check)
    g.run(2)


def open_pc(g, check=None):
    """The debug menu's Access PC: the MOVE POKEMON mode, in the current box."""
    g.debug_menu(('DebugTask_HandleMenuInput_Main', ACCESS_PC))
    g.wait_cb2('CB2_PokeStorage', 900, check=check)
    wait_pc(g)


def pc_cursor(g):
    return g.s8('sCursorArea'), g.s8('sCursorPosition')


def pc_press(g, key):
    """One step of the PC's cursor."""
    before = pc_cursor(g)
    g.press_until(key, lambda: pc_cursor(g) != before, 200, what=f'{key} from {before} in the PC')
    wait_pc(g, 200)


def pc_box_slot(g, slot):
    """Moves the cursor to a slot of the open box, from another slot of it."""
    while pc_cursor(g) != (AREA_BOX, slot):
        area, now = pc_cursor(g)
        if area != AREA_BOX:
            raise Stuck(f'the PC cursor is in area {area}')
        pc_press(g, 'DOWN' if slot // 6 > now // 6 else 'UP' if slot // 6 < now // 6 else 'RIGHT' if slot > now else 'LEFT')


def pc_party(g):
    """From a box slot to the party panel."""
    while pc_cursor(g)[0] != AREA_BUTTONS:
        pc_press(g, 'DOWN')
    g.move_cursor(lambda: g.s8('sCursorPosition'), 0, forward='RIGHT', back='LEFT')
    wait_pc(g, 200)
    g.press_until('A', lambda: not g.task('Task_PokeStorageMain'), 200, what='PARTY POKEMON')
    wait_pc(g)
    if pc_cursor(g)[0] != AREA_PARTY:
        raise Stuck('the party panel did not open')


def pc_actions(g, check=None):
    """Takes the Pokemon under the cursor and returns its action list, which is then open."""
    g.press_until('A', lambda: g.task('Task_OnSelectedMon') and g.r8('*sStorage') == 2, 300, what='a Pokemon in the PC', check=check)
    g.run(2)
    count, raw, texts = g.r8(f'*sStorage+{MENU_COUNT}'), g.rd(f'*sStorage+{MENU_ITEMS}', 56), g.rom.words('sMenuTexts', PC_EDIT + 1)
    items = [struct.unpack_from('<II', raw, 8 * i) for i in range(count)] if count <= 7 else []
    if not items or any(number > PC_EDIT or text != texts[number] for text, number in items):
        raise Stuck('the PC menu is not where MENU_ITEMS says')
    return [number for _, number in items]


def pc_take(g, actions, action):
    take_action(g, actions.index(action), lambda: not g.task('Task_OnSelectedMon'))
