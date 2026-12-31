"""The Battle Frontier's facilities, from the lobby counter to the end of a round (sections 7.7, 7.8 and 8.7 of the spec).

What all seven have in common is here, driven by a table; a facility's own file (tower.py, dome.py, ...) adds its rooms.

    f = Tower(g)                      # g: state 'lobby:tower', or anywhere on the map
    f.enter('singles', 50)            # counter, menus, Pokemon, save, out of the lobby
    f.next_battle()                   # plays one; returns gBattleOutcome, or None if the round ended first
    save = f.rest()                   # at the next menu: REST. The console has reset; the battery save's bytes
    f.resume(save)                    # power on, CONTINUE, back at the menu where it was left
    f.finish_round()                  # the battles that are left, and the lobby until the round is over
    f.check_round_end(t)              # the round-end set

Every method works from any point of a challenge: what to do next is read from the game, never remembered.
"""
import glob
import importlib
import os
import struct
import tempfile

import env
import mon
import sav
from drive import party_bytes
from errors import Stuck
from states import state

GROUP = 26
WON, LOST = 1, 2  # gBattleOutcome
SAVING, PAUSED, ROUND_WON, ROUND_LOST = 1, 2, 3, 4  # challenge status
MODES = {'singles': 0, 'doubles': 1, 'multi': 2}
CHALLENGE_MENU, LEVEL_MENU, YES_NO_MENU = 23, 24, 94
GO_ON_MENU, GO_ON_NO_RECORD_MENU, TOURNEY_MENU, TOURNEY_NO_RECORD_MENU = 103, 104, 73, 107
BATTLE_MODE, FACILITY = 0x40CE, 0x40CF  # vars
TEMP_STATUS = 0x4000  # VAR_TEMP_0: which script the lobby runs
CHOSEN_PARTNER = 0x152  # flag
BRAIN = 1022
HERE = os.path.dirname(os.path.abspath(__file__))
STRONG = 'fac_strong'  # wins every battle: see the party file

# Offsets from *gSaveBlock2Ptr (section 7.7)
STATUS, LEVEL_MODE, SELECTED, BATTLE_NUMBER, TRAINER_IDS, ACTIVE = 0xCA8, 0xCA9, 0xCAA, 0xCB2, 0xCB4, 0xCDC
BRAIN_FLAGS, POINTS, CARD_POINTS = 0xD00, 0xEB8, 0xEBA


class Info:
    """A row of section 7.8's and 7.7's tables. COUNTERS: where to stand, facing the attendant, by mode."""

    def __init__(self, number, lobby, counters, picks, streak, record, active, battles=7, per_round=7, total=None, items=True):
        self.number, self.lobby, self.counters, self.picks = number, lobby, counters, picks
        self.streak, self.record, self.active, self.battles = streak, record, active, battles
        self.per_round, self.total, self.items = per_round, total, items


TABLE = {
    'tower': Info(0, 5, {'singles': (6, 6), 'doubles': (10, 6), 'multi': (14, 6)}, {'singles': 3, 'doubles': 4, 'multi': 2},
                  0xCE0, 0xCF0, {'singles': 0, 'doubles': 14, 'multi': 16}),
    'dome': Info(1, 18, {'singles': (5, 11), 'doubles': (17, 11)}, {'singles': 3, 'doubles': 3},
                 0xD0C, 0xD14, {'singles': 2, 'doubles': 20}, battles=4, per_round=1, total=0xD1C),
    'palace': Info(2, 22, {'singles': (5, 7), 'doubles': (19, 7)}, {'singles': 3, 'doubles': 3},
                   0xDC8, 0xDD0, {'singles': 4, 'doubles': 22}),
    'arena': Info(3, 28, {'singles': (7, 8)}, {'singles': 3}, 0xDDA, 0xDDE, {'singles': 6}),
    'factory': Info(4, 31, {'singles': (4, 8), 'doubles': (14, 8)}, {'singles': 0, 'doubles': 0},
                    0xDE2, 0xDEA, {'singles': 8, 'doubles': 24}),
    'pike': Info(5, 34, {'singles': (5, 6)}, {'singles': 3}, 0xE04, 0xE08, {'singles': 10}, battles=15, per_round=14, total=0xE0C),
    'pyramid': Info(6, 25, {'singles': (7, 13)}, {'singles': 3}, 0xE1A, 0xE1E, {'singles': 12}, items=False),
}


def without_items(data):
    """Party bytes with nothing held (the Pyramid's rule)."""
    mons = mon.decode(data)
    for m in mons:
        m.item = 0
    return b''.join(bytes(m) if not m.empty else m.raw for m in mons)


class Snapshot:
    """The Frontier's save fields of one facility, mode and level: from the game (at once) or from a save file."""

    def __init__(self, info, block, mode, level):
        u8, u16, u32 = (lambda at, f=f: struct.unpack_from(f, block, at)[0] for f in ('<B', '<H', '<I'))
        at = 4 * mode + 2 * level
        self.mode, self.level = mode, level
        self.status, self.battle = u8(STATUS), u16(BATTLE_NUMBER)
        self.selected, self.trainers = struct.unpack_from('<4H', block, SELECTED), struct.unpack_from('<20H', block, TRAINER_IDS)
        self.streak, self.record = u16(info.streak + at), u16(info.record + at)
        self.total = u16(info.total + at) if info.total else None
        name = next(n for n, value in MODES.items() if value == mode)
        self.active = bool(u32(ACTIVE) >> info.active[name] + level & 1)
        self.points, self.card_points, self.brain_flags = u16(POINTS), u16(CARD_POINTS), u16(BRAIN_FLAGS)


class Facility:
    """The base of every driver. NAME is the key in TABLE."""
    NAME = None
    # What to take in the menus that come up between battles. A menu that is not here stops the driver.
    ANSWERS = {GO_ON_MENU: 0, GO_ON_NO_RECORD_MENU: 0, YES_NO_MENU: 1}
    BETWEEN = {GO_ON_MENU: 2, GO_ON_NO_RECORD_MENU: 1}  # the menus between battles, and their row for REST

    def __init__(self, g):
        self.g, self.info = g, TABLE[self.NAME]
        self.start = None          # Snapshot before the round
        self.opponent = None       # gTrainerBattleOpponent_A of the last battle
        self.statuses = []         # every challenge status seen, in order
        self.outcomes = []         # gBattleOutcome of the battles played

    # --- What the game says -------------------------------------------------
    @property
    def mode(self):
        return self.g.var(BATTLE_MODE)

    @property
    def level(self):
        """0 for LV 50, 1 for OPEN LEVEL."""
        return self.g.r8(f'*gSaveBlock2Ptr+0x{LEVEL_MODE:x}') & 3

    def status(self):
        return self.g.r8(f'*gSaveBlock2Ptr+0x{STATUS:x}')

    def snapshot(self, save=None, mode=None, level=None):
        """The facility's fields now, or in a save (bytes)."""
        block = sav.Save(save).block('SB2') if save else self.g.rd('*gSaveBlock2Ptr', 0xF2C)
        return Snapshot(self.info, block, self.mode if mode is None else mode, self.level if level is None else level)

    def in_lobby(self):
        return self.g.map() == (GROUP, self.info.lobby)

    def in_battle(self):
        return self.g.r32('gMain+4') == self.g.rom.fn('BattleMainCB2')

    def over(self):
        """Section 7.8's rule: a result was seen since the start, and the lobby has dealt with it."""
        return self.ended() and self.in_lobby() and self.g.var(TEMP_STATUS) == 0xFF and self.status() == 0

    def ended(self):
        return any(s in (ROUND_WON, ROUND_LOST) for s in self.statuses)

    def watch(self):
        """Notes a change of the challenge status."""
        now = self.status()
        if not self.statuses or self.statuses[-1] != now:
            self.statuses.append(now)

    # --- Going on -----------------------------------------------------------
    def proceed(self, until, max=20000, what=''):
        """Answers text and menus as they come until UNTIL() holds. Battles are not played here."""
        g, start = self.g, self.g.frames()
        while g.frame - start < max:
            if self.on_field():
                self.watch()
            if until():
                return
            waiting = g.text_wait()
            menu = None if waiting else g.multichoice()
            if waiting:
                g.press_until('A', lambda: g.text_wait() != waiting or until(), 400, 12, what=f'text at {waiting}')
            elif menu is not None:
                if menu not in self.ANSWERS:
                    raise Stuck(f'{self.NAME}: menu {menu} is not expected here')
                g.choose(menu, self.ANSWERS[menu])
            elif g.task('Task_HandleYesNoInput'):
                g.yes_no(self.yes_no_answer())
            elif not self.other_screen():
                g.run(1)
        raise Stuck(f'{self.NAME}: no {what or "such point"} within {max} frames (statuses {self.statuses})')

    def on_field(self):
        return self.g.r32('gMain+4') == self.g.rom.fn('CB2_Overworld')

    def yes_no_answer(self):
        """For a YES/NO box in a room of the facility."""
        return True

    def other_screen(self):
        """A facility's own screens: do one thing and return True, or return False if there is nothing to do."""
        return False

    def between(self):
        """The menu between two battles is open."""
        return self.g.multichoice() in self.BETWEEN

    def to_menu(self):
        """To the menu between battles. False if the round is over instead."""
        self.proceed(lambda: self.between() or self.over(), what='menu between battles')
        return self.between()

    def to_battle(self):
        """To the first frame of the next battle. False if the round is over instead."""
        self.proceed(lambda: self.in_battle() or self.over(), what='battle')
        if not self.in_battle():
            return False
        self.opponent = self.g.r16('gTrainerBattleOpponent_A')
        return True

    # --- The lobby ----------------------------------------------------------
    def to_lobby(self):
        if not self.in_lobby():
            self.g.debug_warp(GROUP, self.info.lobby, 0)
        self.g.wait_field()

    def load_party(self, party=STRONG):
        """A party file, or (bytes, count), without items where the facility forbids them."""
        data, count = party_bytes(party) if isinstance(party, str) else party
        self.g.load_party((data if self.info.items else without_items(data), count))

    def walk_to_counter(self, mode='singles'):
        self.g.walk_to(*self.info.counters[mode])
        self.g.face('UP')

    def enter(self, mode='singles', level=50, party=STRONG, picks=None):
        """From the map: to the counter, through the menus, and out of the lobby with the game saved.

        LEVEL: 50 or 100 (OPEN LEVEL). PARTY None keeps the one the player has. PICKS: party slots, in order.
        """
        g = self.g
        self.to_lobby()
        if party and self.info.picks[mode]:
            self.load_party(party)
        self.walk_to_counter(mode)
        self.start = self.snapshot(mode=MODES[mode], level=int(level != 50))
        self.statuses, self.outcomes = [], []
        self.ask(mode, level)
        if self.info.picks[mode]:
            self.pick(picks or range(self.info.picks[mode]))
        g.read_text(lambda: g.task('Task_HandleYesNoInput') is not None, 3000)
        counter = g.r32('gSaveCounter')
        g.yes_no(True)
        g.wait32('gSaveCounter', counter + 1, 3000, 'A')
        g.wait_until(lambda: not self.in_lobby(), 3000, 'A', 'leaving the lobby')

    def ask(self, mode='singles', level=50):
        """At the counter: CHALLENGE and the level."""
        self.g.talk('UP')
        self.g.read_text(lambda: self.g.multichoice() == CHALLENGE_MENU, 3000)
        self.g.choose(CHALLENGE_MENU, 0)
        self.g.read_text(lambda: self.g.multichoice() == LEVEL_MENU, 3000)
        self.g.choose(LEVEL_MENU, 0 if level == 50 else 1)

    def pick(self, slots):
        """On the party screen that asks who enters: ENTER for each slot, then CONFIRM."""
        g, slots = self.g, list(slots)
        g.read_text(lambda: g.r32('gMain+4') == g.rom.fn('CB2_UpdatePartyMenu'), 3000)
        g.wait_task('Task_HandleChooseMonInput', 300)
        g.wait_until(lambda: not g.fading(), 300, what='party screen fade')
        for i, slot in enumerate(slots):
            g.move_cursor(lambda: g.s8('gPartyMenu+9'), slot)
            g.press_until('A', lambda: g.task('Task_HandleSelectionMenuInput'), 300, what='ENTER menu')
            g.run(8)
            g.press_until('A', lambda: g.r8(f'gSelectedOrderFromParty+{i}') == slot + 1, 300, what=f'entering slot {slot}')
            g.wait_task('Task_HandleChooseMonInput', 120)
            g.run(4)
        g.move_cursor(lambda: g.s8('gPartyMenu+9'), 6)  # CONFIRM; the last pick has moved the cursor there
        g.press_until('A', lambda: g.r32('gMain+4') != g.rom.fn('CB2_UpdatePartyMenu'), 400, 60, what='CONFIRM')

    def first(self, mode):
        """The state first:<facility>:<mode>. A facility whose first battle isn't simply the first overrides this."""
        self.enter(mode, party=None)
        if not self.to_battle():
            raise Stuck(f'{self.NAME}: no first battle')

    # --- Battles ------------------------------------------------------------
    def next_battle(self):
        """Goes to the next battle and plays it, fast. Returns gBattleOutcome (1 won), or None if there is none left."""
        if not self.to_battle():
            return None
        return self.fight()

    def fight(self):
        """Plays the battle the game is in and returns to the map. Leaves the options at 3x and without animations."""
        self.g.set_speed(2)
        self.g.set_bits8('*gSaveBlock2Ptr+0x15', 0x04, 0x04)
        self.g.autobattle()
        self.outcomes.append(self.g.r8('gBattleOutcome') & 0x7F)
        self.g.wait_cb2('CB2_Overworld', 1200)
        return self.outcomes[-1]

    def finish_round(self):
        """Plays what is left of the challenge, to the end of the lobby's script. True if the round was won."""
        while self.next_battle() is not None:
            pass
        self.g.wait_field()
        return ROUND_WON in self.statuses

    # --- REST and CONTINUE --------------------------------------------------
    def rest(self):
        """REST at the menu between battles, YES. Returns the battery save's bytes, after the console has reset itself."""
        g = self.g
        if not self.to_menu():
            raise Stuck(f'{self.NAME}: the round was over before the REST')
        menu = g.multichoice()
        g.choose(menu, self.BETWEEN[menu])
        g.read_text(lambda: g.task('Task_HandleYesNoInput') is not None, 1200)
        g.yes_no(True)
        g.wait8(f'*gSaveBlock2Ptr+0x{STATUS:x}', PAUSED, 600)
        self.watch()
        g.wait32('gMain+4', f'!{g.rom.fn("CB2_Overworld")}', 1200)
        return g.sav()

    def power_on(self, save):
        """Off and on again with this battery save (bytes), and CONTINUE: stops at the map's first frame."""
        g = self.g
        with tempfile.NamedTemporaryFile(suffix='.sav') as f:
            f.write(save)
            f.flush()
            g.reset(f.name)
        g.to_main_menu()
        g.main_menu_choose(0)
        g.wait_cb2('CB2_Overworld', 1500)

    def resume(self, save):
        """CONTINUE after a REST, up to the menu where it was left."""
        self.power_on(save)
        self.statuses = []
        if not self.to_menu():
            raise Stuck(f'{self.NAME}: the challenge was not resumed')

    def quit(self, save=None):
        """Powers off without a REST and continues; the lobby runs its script for that. SAVE: default what the battery holds now."""
        self.power_on(save or self.g.sav())
        self.statuses = []
        self.proceed(lambda: self.in_lobby() and self.g.var(TEMP_STATUS) == 0xFF and self.status() == 0, what='end of the lobby script')
        self.g.wait_field()

    # --- The round-end set --------------------------------------------------
    def points_for(self, streak, mode, brain=False):
        """Battle Points for a round that ended at STREAK: the ROM's table by section 7.7's rule."""
        rows = self.g.rom.read('sBattlePointAwards')
        row_size = 7 * 4
        row = max(0, streak // self.info.per_round - 1)
        row = min(row, len(rows) // row_size - 1)
        return rows[row_size * row + 4 * self.info.number + mode] + (10 if brain else 0)

    def check_round_end(self, t, points=None):
        """For a won round. POINTS: what the spec says it pays; the rule must agree. Returns the Snapshot."""
        before, info, brain = self.start, self.info, self.opponent == BRAIN
        t.require(self.over(), f'the round is over (statuses {self.statuses})')
        t.equal(self.statuses[-2:], [ROUND_WON, 0], 'the last challenge statuses')
        now = self.snapshot()
        t.equal((now.mode, now.level), (before.mode, before.level), 'mode and level')
        streak = before.streak + info.per_round
        award = self.points_for(streak, before.mode, brain)
        if points is not None:
            t.equal(award, points, 'Battle Points by the rule of section 7.7')
        want = {'streak': streak, 'record': max(before.record, streak), 'points': before.points + award,
                'card_points': before.card_points + award, 'active': True, 'status': 0}
        if info.total:
            want['total'] = before.total + 1
        if not brain:
            want['battle'] = info.battles
        saved = self.snapshot(self.g.sav())
        for name, value in want.items():
            t.equal(getattr(now, name), value, f'{name} after the round')
            t.equal(getattr(saved, name), value, f'{name} in the save file')
        return now


def driver(name):
    """The driver class of a facility: DRIVER in its own file, or without one the lobby steps alone."""
    if os.path.exists(f'{HERE}/{name}.py'):
        return importlib.import_module(f'drivers.{name}').DRIVER
    return type(name.capitalize(), (Facility,), {'NAME': name})


# --- Cached states ----------------------------------------------------------
READS = [f'tools/headless/parties/{STRONG}.txt'] + sorted(os.path.relpath(p, env.ROOT) for p in glob.glob(HERE + '/*.py'))


@state('lobby', base='overworld:vanilla+', files=READS)
def lobby(game, facility):
    """In the lobby with the strong party, below the (singles) attendant, facing it."""
    made = driver(facility)(game)
    made.to_lobby()
    made.load_party()
    made.walk_to_counter()
    game.run(30)


@state('first', base=lambda argument: f'lobby:{argument.partition(":")[0]}', files=READS)
def first(game, argument):
    """The first frame of BattleMainCB2 of a challenge started through the lobby, at LV 50. '<facility>:<mode>'."""
    facility, _, mode = argument.partition(':')
    made = driver(facility)(game)
    made.first(mode)
