"""Walking: breadth-first path finding on the loaded map with live people (section 7.9)."""
from collections import deque

from errors import Stuck

STEPS = {'UP': (0, -1), 'DOWN': (0, 1), 'LEFT': (-1, 0), 'RIGHT': (1, 0)}
BORDER = 7


class Grid:
    """The map as it is now, in map coordinates."""

    def __init__(self, gba):
        self.width, self.height, pointer = gba.r32('gBackupMapLayout', 3)
        raw = gba.rd(pointer, 2 * self.width * self.height)
        self.cells = [raw[i] | raw[i + 1] << 8 for i in range(0, len(raw), 2)]
        self.people = set()
        objects = gba.rd('gObjectEvents', 16 * 0x24)
        for i in range(16):
            entry = objects[i * 0x24:(i + 1) * 0x24]
            if entry[0] & 1 and entry[8] != 0xFF:  # active, not the player
                self.people.add((int.from_bytes(entry[0x10:0x12], 'little', signed=True) - BORDER,
                                 int.from_bytes(entry[0x12:0x14], 'little', signed=True) - BORDER))
        self.warps, events = set(), gba.r32('gMapHeader+4')
        if events:
            count, warps = gba.r8(events + 1), gba.r32(events + 8)
            for i in range(count):
                self.warps.add((gba.s16(warps + 8 * i), gba.s16(warps + 8 * i + 2)))

    def cell(self, x, y):
        x, y = x + BORDER, y + BORDER
        return self.cells[y * self.width + x] if 0 <= x < self.width and 0 <= y < self.height else 0x0C00

    def metatile(self, x, y):
        return self.cell(x, y) & 0x3FF

    def path(self, start, goals, avoid=(), elevation=None, limit=None):
        """The shortest list of keys from START to any of GOALS, or None. Warps are avoided unless they are a goal."""
        goals = set(goals)
        avoid = (set(avoid) | self.people | self.warps) - goals
        first = elevation if elevation is not None else self.cell(*start) >> 12
        queue, seen = deque([(start, first)]), {(start, first): None}
        while queue:
            node = queue.popleft()
            (x, y), height = node
            if (x, y) in goals:
                keys = []
                while seen[node]:
                    node, key = seen[node]
                    keys.append(key)
                return keys[::-1]
            for key, (dx, dy) in STEPS.items():
                to = (x + dx, y + dy)
                cell = self.cell(*to)
                level = cell >> 12
                if cell & 0x0C00 or to in avoid or (level not in (0, 15) and height not in (0, 15) and level != height):
                    continue
                after = (to, height if level in (0, 15) else level)
                if after not in seen:
                    seen[after] = (((x, y), height), key)
                    queue.append(after)
        return None


class Route:
    def grid(self):
        return Grid(self)

    def facing(self):
        """The player's direction: DOWN, UP, LEFT, RIGHT."""
        number = self.r8('gPlayerAvatar+5')  # its object event
        return {1: 'DOWN', 2: 'UP', 3: 'LEFT', 4: 'RIGHT'}.get(self.r8(f'gObjectEvents+{0x24 * number + 0x18}') & 15)

    def standing(self):
        """Not in the middle of a tile."""
        return self.r8('gPlayerAvatar+3') != 1

    def step(self, key, max=200, run=False):
        """One tile. True if the player moved; False if something took the controls away or blocked the way."""
        before = self.position(), self.map()
        for n in range(max):
            if self.r8('sLockFieldControls') or self.r32('gMain+4') != self.rom.fn('CB2_Overworld'):
                return False
            self.run(1, key + ('+B' if run else ''))
            if (self.position(), self.map()) != before:
                self.wait_until(lambda: self.standing() or self.fading() or self.r8('sLockFieldControls'), 60, what='end of a step')
                return True
        return False

    def face(self, key):
        """Turns without walking."""
        self.wait_until(self.standing, 60, what='standing')
        if self.facing() != key:
            self.press_until(key, lambda: self.facing() == key, 120, 12, down=2, what=f'facing {key}')
            self.wait_until(self.standing, 60, what='standing')

    def walk_to(self, x, y, avoid=(), max_steps=300, run=False):
        """Walks there, planning again after every step. Stuck if a script, a battle or a wall stops it."""
        waits = 0
        for _ in range(max_steps):
            here = self.position()
            if here == (x, y):
                return
            number = self.r8('gPlayerAvatar+5')
            path = self.grid().path(here, [(x, y)], avoid, self.r8(f'gObjectEvents+{0x24 * number + 0x0B}') & 15)
            if not path:
                waits += 1
                if waits > 40:
                    raise Stuck(f'no way from {here} to {(x, y)} on map {self.map()}')
                self.run(16)  # somebody stands in the way
                continue
            if not self.step(path[0], 60, run) and not self.in_field():
                raise Stuck(f'stopped at {self.position()} on the way to {(x, y)}: a script or battle started')
        raise Stuck(f'{(x, y)} not reached in {max_steps} steps')

    def talk(self, key=None):
        """Faces KEY and presses A until a script runs."""
        if key:
            self.face(key)
        self.press_until('A', self.script_running, 200, 16, what='talking')
