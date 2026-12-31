"""Battle Pike: doors, rooms, and the attendant (section 7.9)."""
from drivers.lobby import GROUP, PAUSED, STATUS, WON, Facility
from errors import Stuck

THREE_PATHS, NORMAL_ROOM, FINAL_ROOM, WILD_ROOM = ((GROUP, number) for number in (36, 37, 38, 39))
RUNNING = 99  # the challenge status between the corridor and the last room
HINT = 0xE10  # from *gSaveBlock2Ptr: door in bits 0 to 2, type in bits 3 to 6
DOORS = [(2, 3), (6, 3), (10, 3)]  # left, center, right
START, EXIT = (6, 10), (4, 3)
TYPES = 'single heal npc status part wild hard double brain'.split()
HINT_DRAWN = 0x4005  # VAR_TEMP_5: 255 when the player may walk to a door
ENTERED = 0x4000     # VAR_TEMP_0 in a room: its script has begun


def edge(width, height):
    """The ring of cells around a map: they look free, but nobody can walk there."""
    return {(x, y) for x in range(-1, width + 1) for y in range(-1, height + 1) if x in (-1, width) or y in (-1, height)}


WILD_ROOM_EDGE = edge(9, 20)


class Pike(Facility):
    """next_battle() is a door and its room: WON when the room is behind you, None when the round is over."""
    NAME = 'pike'

    def __init__(self, g):
        super().__init__(g)
        self.rooms = []    # (type, map) of the rooms entered
        self.battles = []  # (room type, gBattleTypeFlags) of the battles fought

    def room_type(self):
        """The game's own record of the room, by name."""
        return TYPES[self.g.r8('sRoomType@battle_pike.o')]

    # --- The three-path room ------------------------------------------------
    def between(self):
        g = self.g
        return g.map() == THREE_PATHS and g.in_field() and g.standing() and g.var(HINT_DRAWN) == 255 and self.status() == RUNNING

    def open_door(self, kind=None, door=1):
        """Takes a door. KIND: that door becomes the hinted one, with a room of this type behind it (not before a Brain door)."""
        g = self.g
        if kind:
            g.set_bits8(f'*gSaveBlock2Ptr+0x{HINT:x}', 0x7F, door | TYPES.index(kind) << 3)
        x, y = DOORS[door]
        g.walk_to(x, y + 1)
        g.step('UP')
        g.wait_until(lambda: g.map() in (NORMAL_ROOM, WILD_ROOM), 900, what='the room behind the door')
        g.wait_until(lambda: self.on_field() and g.var(ENTERED) and not g.fading(), 900, what="the room's script")
        self.rooms.append((self.room_type(), g.map()))

    # --- Rooms --------------------------------------------------------------
    def settle(self):
        """Lets a room's script run, with the battles it starts. False if it led to another map: the round is lost."""
        g, here = self.g, self.g.map()
        while True:
            self.proceed(lambda: self.in_battle() or g.map() != here or g.in_field() and g.standing(), what="end of the room's script")
            if not self.in_battle():
                return g.map() == here
            if self.fight() != WON:
                self.proceed(self.over, what='end of a lost round')

    def fight(self):
        self.opponent = self.g.r16('gTrainerBattleOpponent_A')
        self.battles.append((self.room_type(), self.g.r32('gBattleTypeFlags')))
        return super().fight()

    def leave_room(self):
        """To the exit and through it; wild Pokemon on the way are fought. False if the round is lost."""
        g, here = self.g, self.g.map()
        for _ in range(60):
            if not self.settle():
                return False
            if self.room_type() == 'part' and (4, 4) in g.grid().people:  # the healer stands before the exit
                g.walk_to(4, 5)
                g.talk('UP')
                continue
            try:
                g.walk_to(*EXIT, avoid=WILD_ROOM_EDGE)
            except Stuck:
                if g.in_field():
                    raise
                continue
            g.wait_until(lambda: g.map() != here, 900, what='leaving the room')
            return True
        raise Stuck(f'the exit of map {here} was not reached')

    def pace(self, limit=200):
        """Walks to and fro in the wild room until a battle starts."""
        g = self.g
        for n in range(limit):
            x, y = g.position()
            key = 'UP' if y > 17 else 'LEFT' if x > 3 else 'RIGHT'  # row 17 is free, and away from the entrance
            if not g.step(key, 60) and not g.in_field():
                g.wait_until(self.in_battle, 900, what='wild battle')
                return
        raise Stuck(f'no wild battle in {limit} steps')

    # --- The interface of every facility ------------------------------------
    def next_room(self, kind=None, door=1, inside=None):
        """A door, its room (INSIDE(self) runs when its script is over) and the way out. WON, LOST, or None if the round is over."""
        if not self.to_menu():
            return None
        self.open_door(kind, door)
        if self.settle() and inside:
            inside(self)
        if not self.leave_room():
            return self.outcomes[-1]
        self.proceed(lambda: self.between() or self.over(), what='three paths or the lobby')
        return WON

    next_battle = next_room

    def first(self, mode):
        """mode: 'single' or 'wild', the kind of room."""
        self.enter(party=None)
        self.to_menu()
        self.open_door('wild' if mode == 'wild' else 'single')
        if mode == 'wild':
            self.settle()
            self.pace()
        else:
            self.proceed(self.in_battle, what='battle of the room')

    def rest(self):
        """At the start of the three-path room: the attendant, no 'go on?', yes 'save and quit?'."""
        g = self.g
        if not self.to_menu():
            raise Stuck('pike: the round was over before the REST')
        g.walk_to(5, 10)
        g.talk('LEFT')
        for answer in (False, True):
            g.read_text(lambda: g.task('Task_HandleYesNoInput') is not None, 1200)
            g.yes_no(answer)
        g.wait8(f'*gSaveBlock2Ptr+0x{STATUS:x}', PAUSED, 600)
        self.watch()
        g.wait32('gMain+4', f'!{g.rom.fn("CB2_Overworld")}', 1200)
        return g.sav()


DRIVER = Pike
