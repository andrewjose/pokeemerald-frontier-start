"""Playing battles, comparing them at different speeds, and the set of memory that looking must not change."""
import sys
import os

import env
from errors import Stuck

sys.path.insert(0, os.path.join(env.ROOT, 'tools', 'headless'))
import battle_speed  # noqa: E402

SPEED = '*gSaveBlock2Ptr+0x15'
KINDS = {'single': (1, 'player_single', 'enemy_single'), 'double': (2, 'player_double', 'enemy_double'),
         'multi': (3, 'player_double', 'enemy_double'), 'sound': (1, 'player_sound', 'enemy_sound')}
ACTIONS = {'FIGHT': 0, 'BAG': 1, 'POKEMON': 2, 'RUN': 3}
SEED = 0x1234ABCD
MULTIPLIER, INCREMENT, INVERSE = 1103515245, 24691, 0xEEB9EB65

# Section 8.5's "unchanged set": what opening a screen or moving a cursor must leave alone
UNCHANGED = ('gBattleMons gPlayerParty gEnemyParty gDisableStructs gStatuses3 gSideStatuses gSideTimers gWishFutureKnock gProtectStructs '
             'gSpecialStatuses gBattleWeather gBattleTypeFlags gHitMarker gMoveResultFlags gBattleMoveDamage gCurrentMove gBattlerAttacker '
             'gBattlerTarget gCritMultiplier gBattleMovePower gLastUsedAbility gBattleCommunication gBattleControllerExecFlags '
             'gBattlerPartyIndexes gAbsentBattlerFlags gActionSelectionCursor gMoveSelectionCursor sBattleRecords gRngValue gRng2Value '
             'sRandCount').split()


def previous(value, draws=1):
    """The seed that becomes VALUE after so many draws."""
    for _ in range(draws):
        value = (value - INCREMENT) * INVERSE & 0xFFFFFFFF
    return value


def following(value, draws=1):
    for _ in range(draws):
        value = (value * MULTIPLIER + INCREMENT) & 0xFFFFFFFF
    return value


def seed_for(roll, draws=1):
    """What to write to gRngValue so that the DRAWS-th Random() from now returns ROLL (rule D3)."""
    return previous((roll & 0xFFFF) << 16, draws)


class BattlePlayer:
    # --- Starting -----------------------------------------------------------
    def debug_battle(self, kind='single', player=None, enemy=None, rules=1, seed=SEED, speed=None, text=None, set_style=True,
                     to='action', prepare=None):
        """From the field, through the debug menu, to the first frame of the battle ('start') or its first menu ('action').

        PLAYER and ENEMY: party file names or (bytes, count). PREPARE(self) runs just before the battle is started.
        """
        entry, default_player, default_enemy = KINDS[kind]
        self.debug_menu(('DebugTask_HandleMenuInput_Main', 3))
        for row in (entry, 10, 8):  # kind; AI flags: continue; terrain: Building
            self.debug_row('DebugTask_HandleMenuInput_Battle', row)
        self.wait_task('DebugTask_HandleMenuInput_Battle', 200)
        self.load_party(player or default_player)
        self.load_party(enemy or default_enemy, 'gEnemyParty')
        self.w8('gDebugFrontierRules', rules)
        if set_style:
            self.set_bits8(SPEED, 0x02, 0x02)  # no "switch POKeMON?" prompt
        if speed is not None:
            self.set_speed(speed)
        if text is not None:
            self.set_bits8('*gSaveBlock2Ptr+0x14', 0x07, text)
        if prepare:
            prepare(self)
        self.debug_row('DebugTask_HandleMenuInput_Battle', 6)
        self.wait_cb2('BattleMainCB2', 1500)
        if seed is not None:
            self.w32('gRngValue', seed)
        if to == 'action':
            self.next_menu('action')

    def set_speed(self, speed):
        """0, 1, 2 for 1x, 2x, 3x."""
        self.set_bits8(SPEED, 0xC0, speed << 6)

    # --- Menus --------------------------------------------------------------
    def battle(self, max=6000):
        """Until the player must act: (state, battler). States: action move target switch yesno party bag end other."""
        fields = self._battle(max)
        return fields['state'], int(fields['battler'])

    def _battle(self, max):
        from gba import Timeout
        try:
            return dict(f.split('=') for f in self.cmd(f'battle {max}').split())
        except Timeout as error:
            raise Stuck(f'no menu and no end of the battle ({error})')

    def next_menu(self, want, max=6000):
        """The next menu must be of this kind; returns the battler."""
        state, battler = self.battle(max)
        if state != want:
            raise Stuck(f'the battle is at {state!r}, not {want!r}')
        return battler

    def battler_function(self, battler):
        return self.r32(self.rom.addr('gBattlerControllerFuncs') + 4 * battler)

    def leave_menu(self, key, battler, what):
        before = self.battler_function(battler)
        self.press_until(key, lambda: self.battler_function(battler) != before or self.r32('gMain+4') != self.rom.fn('BattleMainCB2'),
                         400, 30, what=what)

    def grid_cursor(self, array, battler, to):
        """The 2 x 2 action and move menus."""
        read = lambda: self.r8(self.rom.addr(array) + battler)  # noqa: E731
        for bit, keys in ((1, ('RIGHT', 'LEFT')), (2, ('DOWN', 'UP'))):
            if (read() ^ to) & bit:
                self.press_until(keys[0] if to & bit else keys[1], lambda b=bit: not (read() ^ to) & b, 200, 12, what=f'{array} to {to}')

    def take_action(self, battler, action='FIGHT'):
        self.grid_cursor('gActionSelectionCursor', battler, ACTIONS[action])
        self.leave_menu('A', battler, action)

    def take_move(self, battler, slot):
        self.grid_cursor('gMoveSelectionCursor', battler, slot)
        self.leave_menu('A', battler, f'move {slot}')

    def take_target(self, battler, target=None):
        if target is not None:
            self.press_until('RIGHT', lambda: self.r8('gMultiUsePlayerCursor') == target, 300, 12, what=f'target {target}') \
                if self.r8('gMultiUsePlayerCursor') != target else None
        self.leave_menu('A', battler, 'target')

    def attack(self, slot=0, target=None, max=6000):
        """At the action menu: FIGHT, a move, and a target if the game asks. Returns the battler."""
        battler = self.next_menu('action', max)
        self.take_action(battler)
        self.next_menu('move', 600)
        self.take_move(battler, slot)
        if self.r32('gMain+4') == self.rom.fn('BattleMainCB2') and self.battler_function(battler) == self.rom.fn('HandleInputChooseTarget'):
            self.take_target(battler, target)
        return battler

    def moves_of(self, battler):
        """[(move, PP)] of a battler now."""
        base = self.rom.addr('gBattleMons') + 0x58 * battler
        return list(zip(self.r16(base + 0x0C, 4), self.r8(base + 0x24, 4)))

    def send_out(self, slot, max=600):
        """On the battle's party screen: this slot, SHIFT or SEND OUT."""
        cursor = lambda: self.s8('gPartyMenu+9')  # noqa: E731
        self.run(20)
        self.move_cursor(cursor, slot)
        self.press_until('A', lambda: self.task('Task_HandleSelectionMenuInput') is not None, 300, what='party action menu')
        self.run(8)
        self.press_until('A', lambda: self.r32('gMain+4') != self.rom.fn('CB2_UpdatePartyMenu') or not self.task('Task_HandleSelectionMenuInput'),
                         400, 30, what='SEND OUT')
        self.wait_cb2('BattleMainCB2', max, 'A')

    def next_healthy(self):
        """The first party screen slot that can be sent out."""
        order = self.rd('gBattlePartyCurrentOrder', 3)
        slots = [n for b in order for n in (b >> 4, b & 15)]
        out = {self.r16('gBattlerPartyIndexes', 4)[i] for i in range(0, self.r8('gBattlersCount'), 2)}
        party = self.rd('gPlayerParty', 600)
        for screen, index in enumerate(slots):
            hp = int.from_bytes(party[100 * index + 0x56:100 * index + 0x58], 'little')
            if hp and index not in out and any(party[100 * index:100 * index + 8]):
                return screen
        raise Stuck('nobody left to send out')

    def play(self, pick=None, max=60000, at_action=None):
        """Plays to the end. PICK(battler) -> move slot (default: the first with PP). Returns gBattleOutcome."""
        start = self.frames()
        while self.frame - start < max:
            state, battler = self.battle(max)
            if state == 'end':
                return self.r8('gBattleOutcome')
            if state == 'action':
                if at_action:
                    at_action(battler)
                self.take_action(battler)
            elif state == 'move':
                moves = self.moves_of(battler)
                slot = pick(battler) if pick else next((i for i, (m, pp) in enumerate(moves) if m and pp), 0)
                self.take_move(battler, slot)
            elif state == 'target':
                self.take_target(battler)
            elif state == 'party':
                self.send_out(self.next_healthy())
            elif state == 'switch':
                self.leave_menu('B', battler, 'move switching')
            else:
                self.press('B')
            self.frames()
        raise Stuck(f'the battle did not end in {max} frames')

    def autobattle(self, max=60000, file='', info=False, keys=''):
        """gbarun's fixed-choice player: (frames). FILE gets the menu and message hashes."""
        from gba import Timeout
        try:
            return int(self.cmd(f'autobattle {max} {file} {"info" if info else ""} {"keys=" + keys if keys else ""}').split('=')[1])
        except Timeout as error:
            raise Stuck(f'the battle did not end ({error})')

    # --- Comparing ----------------------------------------------------------
    def recorded_battle(self, folder, max=60000, info=False, keys=''):
        """Plays the battle with every trace of battle_speed.py and returns its Battle (result, cries, menus, frames)."""
        os.makedirs(folder, exist_ok=True)
        stats = self.rom.has('gBattleSpeedStats')
        script = battle_speed.play(type('Bench', (), {'stats': stats}), max).replace('@OUT@', folder)
        frames = 0
        for line in script.splitlines():
            if line.startswith('autobattle'):
                frames = self.autobattle(max, line.split()[2], info, keys)
            elif line and not line.startswith('mark'):
                self.cmd(line)
        return battle_speed.Battle(type('Bench', (), {'stats': stats}), folder, {'start': 0, 'end': frames})

    @staticmethod
    def speedcmp(runs, thresholds=True):
        """battle_speed.py's comparison: {speed: Battle} -> what is wrong."""
        return battle_speed.compare(runs, thresholds)

    def unchanged_set(self):
        """{name: bytes} of the memory that looking at a screen must not change."""
        return {name: self.rd(self.rom.addr(name), self.rom.size(name)) for name in UNCHANGED if self.rom.has(name)}

    def open_info(self, check=None):
        """L + R at a battle menu, until the screen is up."""
        self.wait_until(lambda: self.r32('gMain+4') == self.rom.fn('CB2_BattleInfo') and not self.fading(), 300, 'L+R', 'info screen', check)
        self.run(4)

    def close_info(self, key='B', back='BattleMainCB2', check=None):
        self.wait_until(lambda: self.r32('gMain+4') == self.rom.fn(back) and not self.fading(), 400, key, 'closing the info screen', check)
