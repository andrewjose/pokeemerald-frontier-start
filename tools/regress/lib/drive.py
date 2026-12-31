"""Driving the game outside battles. Every press waits for a state and checks its effect (rule D2)."""
import os
import sys

import env
import text
from errors import Fail, Stuck

sys.path.insert(0, os.path.join(env.ROOT, 'tools', 'headless'))
import make_party  # noqa: E402

PRESETS = {'vanilla': 0, 'vanilla+': 1, 'modern': 2}
STYLES = ('RECOMMENDED', 'OFFENSE', 'STALL', 'SPEED', 'TRICK ROOM', 'RAIN DANCE', 'SUN', 'SAND')
PRESET_MENU, STYLE_MENU = 116, 114
START_ACTIONS = {'POKEDEX': 0, 'POKEMON': 1, 'BAG': 2, 'POKENAV': 3, 'PLAYER': 4, 'SAVE': 5, 'OPTION': 6, 'EXIT': 7,
                 'REST': 10, 'RETIRE': 11, 'PYRAMID BAG': 12}
NAME, TRAINER_ID = 'TESTER', 0x12345678  # the pinned identity (state preset-menu)


def party_bytes(name):
    """(600 bytes, count) of a party file in tools/headless/parties/."""
    return make_party.party(os.path.join(env.ROOT, 'tools/headless/parties', f'{name}.txt'))


class Drive:
    # --- What is going on ---------------------------------------------------
    def fading(self):
        return bool(self.r8('gPaletteFade+7') & 0x80)

    def script_running(self):
        return self.r8('sGlobalScriptContextStatus') != 2

    def in_field(self):
        """On the map, no script, controls free."""
        return (self.r32('gMain+4') == self.rom.fn('CB2_Overworld') and self.r8('sLockFieldControls') == 0
                and self.r8('sGlobalScriptContextStatus') == 2 and not self.fading())

    def wait_field(self, max=1200, keys='', check=None):
        return self.wait_until(self.in_field, max, keys, 'free to walk', check)

    def free_roam(self):
        """The spec's 'free roam' after a new game."""
        return (self.r8('sGlobalScriptContextStatus') == 2 and self.r8('sLockFieldControls') == 0
                and self.r8('gPlayerPartyCount') == 6 and self.r32('gMain+4') == self.rom.fn('CB2_Overworld'))

    def text_wait(self):
        """What the text is waiting at, or None: (character pointer, printer state) or ('button',)."""
        pointer, active = self.r32('sTextPrinters'), self.r8('sTextPrinters+0x1B', 2)
        if active[0] and 1 <= active[1] <= 3:
            return pointer, active[1]
        if self.r8('sGlobalScriptContext+1') == 2 and self.r32('sGlobalScriptContext+4') == self.rom.fn('WaitForAorBPress'):
            return ('button',)
        return None

    def read_text(self, until, max=6000, keys='A', check=None):
        """Presses A at each text wait until UNTIL() holds; returns how many waits were answered."""
        presses = 0
        for _ in range(max):
            if until():
                return presses
            waiting = self.text_wait()
            if not waiting:
                self.run(1)
                continue
            presses += 1
            self.press_until(keys, lambda: self.text_wait() != waiting or until(), 400, 12, what=f'text at {waiting}')
        if check:
            raise Fail(f'{check}: not within {max} steps')
        raise Stuck('text went on for too long')

    # --- Menus --------------------------------------------------------------
    def multichoice(self):
        """The id of the open multichoice menu, or None."""
        task = self.task('Task_HandleMultichoiceInput')
        return task[1][7] if task else None

    def menu_cursor(self):
        return self.s8('sMenu@menu.o+2')

    def wait_multichoice(self, menu, max=1200, keys='', check=None):
        self.wait_task_data('Task_HandleMultichoiceInput', 7, menu, max, keys, check)
        self.run(4)  # it ignores keys for a moment (sProcessInputDelay)

    def move_cursor(self, read, to, max=60, forward='DOWN', back='UP'):
        """Presses until read() == to, checking each step."""
        for _ in range(max):
            now = read()
            if now == to:
                return
            self.press_until(forward if now < to else back, lambda: read() != now, 200, 12, what=f'cursor from {now} to {to}')
            self.run(2)
        raise Stuck(f'the cursor never reached {to}')

    def choose(self, menu, row, max=1200, keys=''):
        """Waits for a multichoice menu, moves to ROW and takes it."""
        self.wait_multichoice(menu, max, keys)
        self.move_cursor(self.menu_cursor, row)
        self.press_until('A', lambda: self.multichoice() != menu, 300, what=f'choosing row {row} of menu {menu}')

    def yes_no(self, yes=True, max=1200):
        """Answers a script's YES/NO box (whatever its default is)."""
        self.wait_task('Task_HandleYesNoInput', max)
        self.run(8)
        self.move_cursor(self.menu_cursor, 0 if yes else 1)
        self.press_until('A', lambda: not self.task('Task_HandleYesNoInput'), 300, what='YES/NO')

    def list_row(self, task_id):
        """The selected row of a list menu, from its task id."""
        return sum(self.r16(self.rom.addr('gTasks') + 40 * task_id + 8 + 0x18, 2))

    # --- New game (section 7.5) ---------------------------------------------
    def to_title(self, check=None):
        self.wait_task('Task_TitleScreenPhase3', 3000, 'START', check)

    def to_main_menu(self, check=None):
        if not self.task('Task_TitleScreenPhase3'):
            self.to_title(check)
        self.wait_task('Task_HandleMainMenuInput', 1200, 'START', check)
        self.wait_until(lambda: not self.fading(), 300, what='main menu fade')
        self.run(2)

    def main_menu_choose(self, row):
        cursor = lambda: (self.task('Task_HandleMainMenuInput') or (0, [0, -1]))[1][1]  # noqa: E731
        for _ in range(8):
            now = cursor()
            if now == row:
                break
            self.press('DOWN' if now < row else 'UP')
            self.wait_task('Task_HandleMainMenuInput', 120)
        self.press_until('A', lambda: not self.task('Task_HandleMainMenuInput'), 300, what=f'main menu row {row}')

    def name_player(self, gender=0, typed=None, check=None, watch=None):
        """From 'NEW GAME' taken to the name's YES/NO. TYPED: letters to enter on the naming screen, else the default name."""
        self.wait_task('Task_NewGameBirchSpeech_ChooseGender', 1500, check=check)
        self.run(4)
        if gender:
            self.press_until('DOWN', lambda: self.menu_cursor() == 1, 120, what='GIRL')
            self.wait_task('Task_NewGameBirchSpeech_SlideInNewGenderSprite', 300)
            self.wait_task('Task_NewGameBirchSpeech_ChooseGender', 300)
        self.press_until('A', lambda: not self.task('Task_NewGameBirchSpeech_ChooseGender'), 300, what='gender')
        self.wait_cb2('CB2_NamingScreen', 1500, 'A', check)
        self.wait_until(lambda: not self.fading(), 300, what='naming screen fade')
        screen = self.r32('sNamingScreen')
        self.wait8(screen + 0x1E10, 2, 300)  # its state: STATE_HANDLE_INPUT. A key pressed earlier is lost.
        if typed is not None:
            self.type_name(typed)
        cursor = self.naming_cursor()
        self.press_until('START', lambda: self.s16(cursor) == 8 and self.s16(cursor + 2) == 2, 120, what='jumping to OK')
        self.wait32('gMain+4', f'!{self.rom.fn("CB2_NamingScreen")}', 900, 'A', check)
        self.wait_task('Task_NewGameBirchSpeech_ProcessNameYesNoMenu', 1500, 'A', check)
        self.run(4)

    def naming_cursor(self):
        """Where the naming screen keeps its cursor's column and row: data[0] and [1] of the cursor's sprite."""
        return self.rom.addr('gSprites') + 0x44 * self.r8(self.r32('sNamingScreen') + 0x1E23) + 0x2E

    def type_name(self, letters):
        """Capital letters and spaces on the naming screen's first page, key by key."""
        screen, cursor = self.r32('sNamingScreen'), self.naming_cursor()
        keys = self.rom.read('sKeyboardChars')[32:64]  # KEYBOARD_LETTERS_UPPER: 4 rows of 8
        for i, code in enumerate(text.encode(letters)[:-1]):
            row, column = divmod(keys.index(code), 8)
            self.move_cursor(lambda: self.s16(cursor + 2), row)
            self.move_cursor(lambda: self.s16(cursor), column, forward='RIGHT', back='LEFT')
            self.press_until('A', lambda: self.r8(screen + 0x1800 + i) == code, 120, what=f'typing {letters[i]}')
            self.run(12)  # the key's animation

    def confirm_name(self):
        self.press_until('A', lambda: not self.task('Task_NewGameBirchSpeech_ProcessNameYesNoMenu'), 300, what='name YES')

    def new_game(self, preset='vanilla+', style=0, gender=0, typed=None, check=None, row=0, stop=None, pin=False):
        """Boot to free roam. STOP: 'preset' or 'style' returns with that menu open. Returns {'before': presses up to the first menu}."""
        self.to_main_menu(check)
        self.main_menu_choose(row)
        self.name_player(gender, typed, check)
        return self.start_playing(preset, style, check, stop, pin)

    def start_playing(self, preset='vanilla+', style=0, check=None, stop=None, pin=False):
        """The rest of new_game, from the name's YES/NO."""
        self.confirm_name()
        self.wait_cb2('CB2_Overworld', 1500, check=check)
        presses = {'before': self.read_text(lambda: self.multichoice() is not None, 6000, check=check)}
        self.wait_multichoice(PRESET_MENU, 60, check=check)
        if pin:
            self.pin_identity()
        if stop == 'preset':
            return presses
        self.choose(PRESET_MENU, PRESETS[preset])
        self.wait_multichoice(STYLE_MENU, 900, check=check)
        if stop == 'style':
            return presses
        self.choose(STYLE_MENU, style)
        self.wait_until(self.free_roam, 1500, what='free roam', check=check)
        return presses

    def pin_identity(self, name=NAME, trainer_id=TRAINER_ID, gender=0):
        """Rule D8: a fixed player, so nothing depends on the name or ID a new game draws."""
        self.wr('*gSaveBlock2Ptr', text.encode(name, 8) + bytes([gender]))
        self.w32('*gSaveBlock2Ptr+0xA', trainer_id)

    # --- START menu, saving, CONTINUE ---------------------------------------
    def start_menu(self, check=None):
        """Opens it and returns the list of its actions."""
        ready = lambda: self.r32('gMenuCallback') == self.rom.fn('HandleStartMenuInput') and self.r8('sLockFieldControls') == 1 and not self.fading()  # noqa: E731
        self.press_until('START', ready, 400, 24, what='START menu', check=check)
        return self.r8('sCurrentStartMenuActions', self.r8('sNumStartMenuActions'))

    def start_choose(self, action):
        """Opens the START menu and takes an entry, by name (START_ACTIONS)."""
        actions = self.start_menu()
        self.move_cursor(lambda: self.r8('sStartMenuCursorPos'), actions.index(START_ACTIONS[action]))
        self.press_until('A', lambda: self.r32('gMenuCallback') != self.rom.fn('HandleStartMenuInput'), 200, what=action)

    def save_game(self):
        """Saves through the START menu; returns the battery save's bytes."""
        counter = self.r32('gSaveCounter')
        self.start_choose('SAVE')
        self.wait32('gSaveCounter', counter + 1, 3000, 'A')
        self.wait_field(2000, 'A')
        self.run(4)
        return self.sav()

    def continue_game(self, check=None):
        """From power-on to walking about, with the save the emulator holds."""
        self.to_main_menu(check)
        self.main_menu_choose(0)
        self.wait_cb2('CB2_Overworld', 1500, check=check)
        self.wait_field(1500, check=check)

    # --- Places -------------------------------------------------------------
    def map(self):
        """(group, number)"""
        raw = self.rd('*gSaveBlock1Ptr+4', 2)
        return raw[0], raw[1]

    def position(self):
        return self.s16('*gSaveBlock1Ptr'), self.s16('*gSaveBlock1Ptr+2')

    def flag(self, number, value=None):
        """Reads an event flag, or sets it."""
        address, bit = f'*gSaveBlock1Ptr+0x{0x1270 + number // 8:x}', 1 << number % 8
        if value is None:
            return bool(self.r8(address) & bit)
        self.set_bits8(address, bit, bit if value else 0)

    def var(self, number, value=None):
        address = f'*gSaveBlock1Ptr+0x{0x139C + 2 * (number - 0x4000):x}'
        if value is None:
            return self.r16(address)
        self.w16(address, value)

    def debug_menu(self, *path):
        """R + START, then a row in each menu: ((task, row), ...). The task is waited for before moving."""
        self.wait_field()
        opened = lambda: bool(self.task('DebugTask_HandleMenuInput_Main'))  # noqa: E731
        for _ in range(10):
            self.run(2, 'R')
            self.run(4, 'R+START')
            self.run(20)
            if opened():
                break
            if not self.in_field():
                self.press('B')
                self.wait_field()
        else:
            raise Stuck('R + START does not open the debug menu')
        for name, row in path:
            self.debug_row(name, row)

    def debug_row(self, name, row, submenu=None):
        """Takes a row of the debug menu whose input task is NAME."""
        task_id, _ = self.wait_task(name, 300)[1], None
        self.run(2)
        data = self.task(name)[1]
        before = (task_id, data[0], self.debug_submenu())
        self.move_cursor(lambda: self.list_row(self.task(name)[1][0]), row)
        def gone():
            now = self.task(name)
            return not now or (now[0], now[1][0], self.debug_submenu()) != before
        self.press_until('A', gone, 300, what=f'{name} row {row}')

    def debug_submenu(self):
        pointer = self.r32('sDebugBattleData')
        return self.r8(pointer) if pointer else None

    def debug_warp(self, group, number, warp=0):
        """The debug menu's warp to a map's warp point."""
        self.debug_menu(('DebugTask_HandleMenuInput_Main', 0), ('DebugTask_HandleMenuInput_Utilities', 2))
        for function, value in (('DebugAction_Util_Warp_SelectMapGroup', group), ('DebugAction_Util_Warp_SelectMap', number),
                                ('DebugAction_Util_Warp_SelectWarp', warp)):
            self.wait_task(function, 200)
            self.run(2)
            digit = lambda i, f=function: (self.task(f) or (0, [0] * 16))[1][i]  # noqa: E731
            for place in range(3):
                want = value // 10 ** place % 10
                if not value // 10 ** place:
                    break
                if place:
                    self.press_until('RIGHT', lambda: digit(4) == place, 200, what='digit')
                    self.run(2)
                for _ in range(want):
                    now = digit(3)
                    self.press_until('UP', lambda: digit(3) != now, 200, what='number')
                    self.run(2)
            if digit(3) != value:
                raise Stuck(f'{function}: {digit(3)} instead of {value}')
            self.press_until('A', lambda f=function: not self.task(f), 200, what=function)
        self.wait_until(lambda: self.map() == (group, number) and self.in_field(), 1500, what=f'map {group}.{number}')
        self.run(30)

    # --- Parties ------------------------------------------------------------
    def load_party(self, name, side='gPlayerParty'):
        """A party file (or its bytes and count) into gPlayerParty or gEnemyParty."""
        data, count = party_bytes(name) if isinstance(name, str) else name
        self.wr(side, data)
        if side == 'gPlayerParty':
            self.w8('gPlayerPartyCount', count)
        return data, count
