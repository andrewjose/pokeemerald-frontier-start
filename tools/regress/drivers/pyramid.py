"""Battle Pyramid: floors read from memory, trainers, wild Pokemon, items, and the top (section 7.9)."""
import struct

from drivers.lobby import BATTLE_NUMBER, GROUP, PAUSED, SAVING, STATUS, WON, Facility
from drivers.pike import edge
from errors import Stuck
from route import STEPS

FLOOR, TOP = (GROUP, 26), (GROUP, 27)
RANDOMS, TRAINER_FLAGS, BAG_ITEMS, BAG_COUNTS, LIGHT = 0xE22, 0xE2A, 0xE2C, 0xE54, 0xE68  # from *gSaveBlock2Ptr
EXIT_METATILE, ITEM_BALL, GONE = 0x28E, 59, 0x7FFF
LIGHT_GROWS = 0x400D   # VAR_TEMP_D: 1 from a won battle until the light has grown
BRAIN_THERE = 0x400C   # VAR_TEMP_C on the top: not 0 if Brandon is there
FLOOR_EDGE = edge(32, 32)
NO_ENCOUNTER, NO_TRAINER_SEE = 0x21, 0x22  # debug flags
BACK = {'UP': 'DOWN', 'DOWN': 'UP', 'LEFT': 'RIGHT', 'RIGHT': 'LEFT'}


class Pyramid(Facility):
    """next_battle() is a floor: WON when the next one (or the top) is reached; from the top it ends the round and returns None."""
    NAME = 'pyramid'

    def __init__(self, g):
        super().__init__(g)
        self.battles = []       # (kind, floor, light before) of every battle: kind 'trainer' or 'wild'
        self.before_battle = self.after_battle = None  # called on a battle's first frame, and when the map is back and the light has grown
        self.first_floor = None  # four numbers for floor 1; the later floors take theirs from next_floor(load)

    # --- What the game says -------------------------------------------------
    def frontier(self, offset, size=1):
        return self.g.rd(f'*gSaveBlock2Ptr+0x{offset:x}', size)

    def floor(self):
        """0 to 6, 7 on the top."""
        return self.g.r16(f'*gSaveBlock2Ptr+0x{BATTLE_NUMBER:x}')

    def light(self):
        return self.frontier(LIGHT)[0]

    def randoms(self, values=None):
        """The four numbers that make a floor; or writes them, before it is loaded."""
        if values is not None:
            self.g.wr(f'*gSaveBlock2Ptr+0x{RANDOMS:x}', struct.pack('<4H', *values))
        return struct.unpack('<4H', self.frontier(RANDOMS, 8))

    def trainer_flags(self):
        return self.frontier(TRAINER_FLAGS)[0]

    def bag(self):
        """{item: quantity} of the bag for this level."""
        items = struct.unpack('<10H', self.frontier(BAG_ITEMS + 20 * self.level, 20))
        counts = self.frontier(BAG_COUNTS + 10 * self.level, 10)
        return {item: count for item, count in zip(items, counts) if item}

    def objects(self):
        """[(local id, is an item, x, y)] of the floor's templates: trainers first, then the items that are left."""
        raw = self.g.rd('*gSaveBlock1Ptr+0xC70', 16 * 0x18)
        out = []
        for i in range(0, len(raw), 0x18):
            x, y = struct.unpack_from('<hh', raw, i + 4)
            if raw[i] and x != GONE:
                out.append((raw[i], raw[i + 1] == ITEM_BALL, x, y))
        return out

    def items(self):
        return [(n, x, y) for n, item, x, y in self.objects() if item]

    def trainer_at(self, number):
        """Where trainer NUMBER (its local id) is now: they walk about once beaten."""
        raw = self.g.rd('gObjectEvents', 16 * 0x24)
        for i in range(0, len(raw), 0x24):
            if raw[i] & 1 and raw[i + 8] == number:
                x, y = struct.unpack_from('<hh', raw, i + 0x10)
                return x - 7, y - 7
        return next(((x, y) for n, _, x, y in self.objects() if n == number), None)

    def exit(self):
        grid = self.g.grid()
        return next((x, y) for y in range(32) for x in range(32) if grid.metatile(x, y) == EXIT_METATILE)

    # --- Walking ------------------------------------------------------------
    def in_lobby(self):
        here = super().in_lobby()
        if here and self.first_floor and self.status() == SAVING:  # drawn, and not used before the warp
            self.randoms(self.first_floor)
        return here

    def between(self):
        """On a floor or the top, free to walk."""
        g = self.g
        return g.map() in (FLOOR, TOP) and g.in_field() and g.standing() and g.var(LIGHT_GROWS) == 0 and self.status() == 0

    def interrupted(self, fight=True):
        """Something took the controls: a script, a trainer who saw us, a wild Pokemon. True when we can walk on; False if the challenge
        is lost or, without FIGHT, when a battle has begun."""
        while True:
            self.proceed(lambda: self.in_battle() or self.between() or self.over(), what='end of the interruption')
            if not self.in_battle():
                return not self.over()
            if not fight:
                return False
            if self.fight() == WON:
                self.proceed(self.between, what='the map after a battle')
                if self.after_battle:
                    self.after_battle()

    def fight(self):
        g = self.g
        self.opponent = g.r16('gTrainerBattleOpponent_A')
        self.battles.append(('trainer' if g.r32('gBattleTypeFlags') & 8 else 'wild', self.floor(), self.light()))
        if self.before_battle:
            self.before_battle()
        return super().fight()

    def go(self, goals, fight=True, max_steps=400):
        """To one of GOALS, running, planned again after every step. False if stopped: see interrupted()."""
        g, goals = self.g, set(goals)
        for _ in range(max_steps):
            here = g.position()
            if here in goals:
                return True
            avoid = FLOOR_EDGE | {(x, y) for _, x, y in self.items()} if g.map() == FLOOR else ()
            path = g.grid().path(here, goals, avoid)
            if not path:
                g.run(16)  # somebody stands in the way
            elif not g.step(path[0], 60, run=True) and not self.between() and not self.interrupted(fight):
                return False
        raise Stuck(f'pyramid: none of {sorted(goals)[:4]} reached from {g.position()} on floor {self.floor() + 1} in {max_steps} steps')

    def go_beside(self, x, y, fight=True):
        """Next to a cell, facing it. False if stopped."""
        if not self.go({(x + dx, y + dy) for dx, dy in STEPS.values()}, fight):
            return False
        here = self.g.position()
        self.g.face(next(key for key, (dx, dy) in STEPS.items() if (here[0] + dx, here[1] + dy) == (x, y)))
        return True

    def pick_up(self, item):
        """An entry of items(). False if stopped on the way."""
        number, x, y = item
        if not self.go_beside(x, y):
            return False
        self.g.talk()
        self.proceed(self.between, what='the item picked up')
        return True

    def talk_to(self, number, fight=True):
        """Goes to a trainer and presses A until it speaks; beaten ones walk about. False if stopped on the way."""
        g = self.g
        for _ in range(60):
            where = self.trainer_at(number)
            if not self.go_beside(*where, fight=fight):
                return False
            if self.trainer_at(number) == where:
                for _ in range(3):
                    g.run(4, 'A')
                    g.run(8)
                    if g.script_running():
                        return True
        raise Stuck(f'pyramid: trainer {number} got away')

    def meet(self, number):
        """Walks up to a trainer, who may see us first; ends in the battle (or in one with a wild Pokemon)."""
        if self.talk_to(number, fight=False):
            self.proceed(self.in_battle, what='battle with the trainer')

    def pace(self, limit=600):
        """To and fro until a battle starts."""
        g = self.g
        (x, y), grid = g.position(), g.grid()
        taken = {(x, y) for _, x, y in self.items()} | FLOOR_EDGE
        key = next(k for k, (dx, dy) in STEPS.items() if grid.path((x, y), [(x + dx, y + dy)]) == [k]
                   and (x + dx, y + dy) not in taken and grid.metatile(x + dx, y + dy) != EXIT_METATILE)
        for n in range(limit):
            if not g.step(key if n % 2 == 0 else BACK[key], 60) and not self.between():
                self.proceed(self.in_battle, what='wild battle')
                return
        raise Stuck(f'pyramid: no wild battle in {limit} steps')

    # --- The bag ------------------------------------------------------------
    def use(self, item, slot=0):
        """USE on party slot SLOT: from the map, or at the action menu of a battle. Ends when the bag has one less."""
        g, before = self.g, self.bag()
        in_battle = self.in_battle()
        if in_battle:
            g.take_action(0, 'BAG')
        else:
            g.start_choose('PYRAMID BAG')
        g.wait_task('Task_HandlePyramidBagInput', 600)
        g.wait_until(lambda: not g.fading(), 300, what='bag fade')
        g.run(4)
        g.move_cursor(lambda: g.list_row(g.task('Task_HandlePyramidBagInput')[1][0]), list(before).index(item))
        g.press_until('A', lambda: not g.task('Task_HandlePyramidBagInput'), 300, what=f'item {item}')
        g.run(8)
        g.press_until('A', lambda: g.r32('gMain+4') == g.rom.fn('CB2_UpdatePartyMenu'), 600, 100, what='USE')
        g.wait_task('Task_HandleChooseMonInput', 300)
        g.wait_until(lambda: not g.fading(), 300, what='party screen fade')
        g.move_cursor(lambda: g.s8('gPartyMenu+9'), slot)
        g.wait_until(lambda: self.bag() != before, 900, 'A', 'the item used')
        if in_battle:
            g.wait_cb2('BattleMainCB2', 900, 'A')
            g.w8('gActionSelectionCursor', 0)  # autobattle takes what the cursor is on, and it stays on BAG
        else:
            g.wait_until(self.between, 1800, 'B', 'the map again')

    # --- The interface of every facility ------------------------------------
    def next_floor(self, load=None):
        """To the exit and up. LOAD(self) runs on the exit tile's first frame, before the next floor is made."""
        if not self.to_menu():
            return None
        if self.g.map() == TOP:
            return self.finish_top()
        floor = self.floor()
        if not self.go([self.exit()]):
            return self.outcomes[-1]
        self.g.wait_until(lambda: self.floor() == floor + 1, 300, what='the way up')
        if load:
            load(self)
        self.proceed(self.between, what=f'floor {floor + 2}')
        return WON

    next_battle = next_floor

    def climb(self, y):
        """Up the stairs in the middle of the top."""
        while self.g.position()[1] > y:
            if not self.g.step('UP') and self.g.position()[1] > y:
                raise Stuck(f'pyramid: the stairs are blocked at {self.g.position()}')

    def finish_top(self):
        """The attendant; Brandon if he is there; the lobby. None, or how the battle with Brandon ended."""
        g = self.g
        brain = g.var(BRAIN_THERE)
        self.climb(12)
        g.talk('UP')
        if not brain:
            self.proceed(self.over, what='end of the round')
            return None
        self.proceed(lambda: g.in_field() and g.standing(), what='the way to Brandon')
        self.climb(9)
        self.proceed(self.in_battle, what='battle with Brandon')
        outcome = self.fight()
        self.proceed(self.over, what='end of the round')
        return outcome

    def first(self, mode):
        """mode: 'trainer' or 'wild', on the first floor; the other kind is kept away with a debug flag."""
        self.enter(party=None)
        self.to_menu()
        flag = NO_TRAINER_SEE if mode == 'wild' else NO_ENCOUNTER
        self.g.flag(flag, 1)
        if mode == 'wild':
            self.pace()
        else:
            self.meet(1)
        self.g.flag(flag, 0)

    def rest(self):
        """START, REST, YES."""
        g = self.g
        if not self.to_menu():
            raise Stuck('pyramid: the round was over before the REST')
        g.start_choose('REST')
        g.wait8(f'*gSaveBlock2Ptr+0x{STATUS:x}', PAUSED, 1200, 'A')
        self.watch()
        g.wait32('gMain+4', f'!{g.rom.fn("CB2_Overworld")}', 1200)
        return g.sav()


DRIVER = Pyramid
