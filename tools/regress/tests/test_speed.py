"""SPX: battle speed and hold R, against absolute limits and on the paths battle_speed.py leaves out (section 8.6)."""
import os
import re
import tempfile

import battle_speed
import env
import gba
import make_party
import states
import test_legacy
from battle import SEED, seed_for
from errors import Fail, Stuck
from registry import test
from states import state

PART = 5
PARTY = 'tools/headless/parties/{}.txt'
FILES = [PARTY.format(p) for p in ('player_single', 'player_double', 'enemy_single', 'enemy_double', 'spx_weak', 'spx_moves', 'player_tower')]

SECOND_SEED = battle_speed.SEEDS[1]
LIMIT = {2: 0.80, 3: 0.75}  # length of a battle with R held against 1x, by the speed it then has
BUTTON_MODE, BOOST = '*gSaveBlock2Ptr+0x13', '*gSaveBlock2Ptr+0x16'
SPEEDS = [('1x', 0), ('2x', 1), ('3x', 2)]
STATS_SIZE, STEPS_HIST, LOST_STARTS = 0x72, 0x0C, 0x6E  # struct BattleSpeedStats
PROMPT, PROMPT_TILES, PROMPT_SIZE, PLAIN = 0x0600C4EA, 0x06000C00, 0x380, [0x0F] * 7
YES_NO_BOX = 0x67  # the battle script command that asks YES or NO


# --- States: all are the exact frame (or instruction) a battle or transition starts at. `at` loads them without running a frame.

BATTLES = {'single': {}, 'double': {'kind': 'double'}, 'outside': {'rules': 0}, 'lost': {'player': 'spx_weak'}, 'moves': {'player': 'spx_moves'}}


@state('spx-start', base='overworld:vanilla+', files=FILES)
def start(g, name):
    """A debug battle's first frame of BattleMainCB2, at 1x."""
    g.debug_battle(speed=0, to='start', **BATTLES[name])


def run_tapping(g, function, max=6000):
    """Taps A until FUNCTION is about to run; stops there."""
    for _ in range(0, max, 24):
        for frames, key in (4, 'A'), (20, ''):
            try:
                return g.cmd(f'runto {function} {frames} {key}')
            except gba.Timeout:
                pass
    raise Stuck(f'{function} was not called in {max} frames')


@state('spx-draw', base='overworld:vanilla+', files=FILES)
def draw(g, _):
    """The Tower's first singles battle, right before the game draws its transition: battle_speed.py's way from the counter."""
    script = battle_speed.facility_battle('Tower single').replace(battle_speed.FROM_OVERWORLD, '')
    script = script[:script.index('shot @OUT@/before.ppm')]
    with tempfile.TemporaryDirectory() as folder:
        with open(folder + '/player_tower.bin', 'wb') as f:
            f.write(make_party.party(os.path.join(env.ROOT, PARTY.format('player_tower')))[0])
        g.script(script.replace('@TOP@', folder))
    run_tapping(g, 'GetSpecialBattleTransition')


@state('spx-playback', base='spx-draw')
def playback(g, _):
    """A recording of that battle (both at 3x), at the playback's first frame; the calls are those of battle_speed.py's test_playback."""
    g.set_speed(2)
    g.wait_cb2('BattleMainCB2', 1500)
    g.w32('gRngValue', SEED)
    g.autobattle()
    g.wait_cb2('CB2_Overworld', 3000)
    g.run(5)
    g.w32('gMain', 0)
    g.w32('gMain+4', g.rom.fn('MoveRecordedBattleToSaveData'))
    g.run(90)
    g.w32('gMain+4', g.rom.fn('PlayRecordedBattle'))
    g.wait_cb2('BattleMainCB2', 1500)


def at(t, name, kind=None, speed=None, seed=None):
    g = t.game(rom_kind=kind)
    g.load_state(states.path_of(g.rom, name))
    if speed is not None:
        g.set_speed(speed)
    if seed is not None:
        g.w32('gRngValue', seed)
    return g


def boost(g, times):
    """OPTION > R BOOST: 2 or 3."""
    g.set_bits8(BOOST, 1, times == 2)


# --- Results ----------------------------------------------------------------

def played(t, name, tag, speed=0, keys='', kind=None, seed=None, prepare=None, g=None):
    """battle_speed.py's Battle for one automatic battle: result hash, frames, cries, menus."""
    g = g or at(t, name, kind, speed, seed)
    if prepare:
        prepare(g)
    run = g.recorded_battle(t.path(tag), keys=keys)
    t.record((run.result, run.frames, run.cries))
    g.close()
    return run


def steps_hist(g):
    """How many frames took 0, 1, 2 and 3 steps."""
    return g.r32(g.rom.addr('gBattleSpeedStats') + STEPS_HIST, 4)


@test('SPX-01', 'The 50 cases on the statistics ROM', 'P1', 'T/f', alone=True, timeout=5400, files=test_legacy.FILES)
def statistics_rom(t, _):
    seen, output = test_legacy.battle_speed(t.rom().path, t.path('stats'), os.cpu_count())
    t.require(seen, f'battle_speed.py printed no result: {output.strip()[-300:]}')
    t.equal(sorted(seen), sorted(row[0] for row in test_legacy.NAMES), 'the cases it ran')
    t.check('(statistics build)' in output, 'it saw a statistics build, so it checked dropped frames')
    for name, (status, message) in seen.items():
        t.check(status == 'PASS', f'{name}: {message}')


@test('SPX-02', 'Steps per frame are what the setting says', 'P0', 'T/q', cases=SPEEDS)
def steps_per_frame(t, speed):
    def stats(speed):
        g = at(t, 'spx-start:single', speed=speed)
        g.wr('gBattleSpeedStats', bytes(STATS_SIZE))
        g.autobattle()
        return steps_hist(g), g.r16(g.rom.addr('gBattleSpeedStats') + LOST_STARTS)
    (_, one, two, three), lost = stats(speed)
    t.log.write(f'# frames with 1, 2, 3 steps: {one}, {two}, {three}; lost sound starts: {lost}\n')
    t.check(one, f'{one} frames took one step (want some: menus)')
    if speed == 0:
        t.equal((two, three), (0, 0), 'frames with two and three steps at 1x')
        return
    if speed == 1:
        t.check(two, f'{two} frames took two steps (want some)')
        t.equal(three, 0, 'frames with three steps at 2x')
    else:
        t.check(three, f'{three} frames took three steps (want some)')
    _, plain = stats(0)
    t.check(lost <= plain, f'{lost} sounds were replaced before they started, {plain} at 1x')


@test('SPX-03', 'Not eligible means not counted', 'P1', 'T/f', cases=['outside the Frontier', 'recorded playback'])
def not_counted(t, case):
    if case == 'recorded playback':
        g = at(t, 'spx-playback:')
        g.wr('gBattleSpeedStats', bytes(STATS_SIZE))  # the battle that was recorded did count
    else:
        g = t.game('overworld:vanilla+')
        g.debug_battle(rules=0, speed=2, to='start')
    t.equal(g.r8('*gSaveBlock2Ptr+0x15') >> 6, 2, 'the speed setting (2 is 3x)')
    frames = g.autobattle()
    t.check(frames > 1000, f'the battle took {frames} frames')
    t.equal(g.r32('gBattleSpeedStats'), 0, 'frames the statistics counted')


@test('SPX-04', 'R gives the larger of the two speeds', 'P1', 'R+T/f',
      cases=[(f'{base}x, boost {more}x', (base, more)) for base in (1, 2, 3) for more in (2, 3)])
def larger_speed(t, case):
    base, more = case
    plain = played(t, 'spx-start:single', '1x')
    held = played(t, 'spx-start:single', 'held', base - 1, 'R', prepare=lambda g: boost(g, more))
    t.equal(held.result, plain.result, 'the result, against 1x without R')
    ratio, limit = held.frames / plain.frames, LIMIT[max(base, more)]
    t.check(ratio <= limit, f'it takes {ratio:.2f} of 1x, at most {limit}')
    g = at(t, 'spx-start:single', 'T', base - 1)
    boost(g, more)
    g.wr('gBattleSpeedStats', bytes(STATS_SIZE))
    g.autobattle(keys='R')
    hist = steps_hist(g)
    t.equal(max(i for i, n in enumerate(hist) if n), max(base, more), f'the most steps a frame took ({hist})')


def same_battle(t, run, plain, menus=True):
    t.equal(run.result, plain.result, 'the result (random numbers, outcome, parties)')
    t.equal(run.cries, plain.cries, 'cries')
    t.equal(run.lost_cries, 0, 'lost cries')
    if menus:
        t.check(len(plain.menus) > 10, f'{len(plain.menus)} menus and messages')
        t.equal(run.menus, plain.menus, 'what each menu and message looks like')


@test('SPX-05', 'Pressing and releasing R mid-battle', 'P1', 'R/f')
def on_and_off(t, _):
    plain = played(t, 'spx-start:double', 'plain', seed=SECOND_SEED)
    run = played(t, 'spx-start:double', 'held', keys='R/97', seed=SECOND_SEED)
    same_battle(t, run, plain)
    t.check(run.frames < plain.frames, f'R did something: {run.frames} frames against {plain.frames}')


class ByHand:
    """A battle played press by press, every press one frame long. CONFIRM is the button that says yes; HELD is held outside the menus."""

    def __init__(self, t, g, who, confirm='A', held=''):
        self.t, self.g, self.who, self.confirm, self.held = t, g, who, confirm, held
        self.frames, self.answered = 0, 0  # outside the menus
        self.counts = g.rom.has('gBattleSpeedStats')
        self.action = g.rom.fn('HandleInputChooseAction@battle_controller_player.o')
        self.move = g.rom.fn('HandleInputChooseMove')

    def now(self):
        """What the player's controller is doing."""
        return self.g.battler_function(0)

    def over(self):
        return not self.g.r8('gMain+0x439') & 2

    def tap(self, key, after=20):
        """The shortest press; then long enough for a second one to show, if the game took it twice."""
        self.g.run(1, key)
        self.g.run(after)

    def one_step(self, what, do=None):
        """A menu is open: on the statistics ROM, no frame of it (or of DO()) may take a second step."""
        before = steps_hist(self.g) if self.counts else None
        do() if do else self.g.run(20)
        if self.counts:
            counted = [b - a for a, b in zip(before, steps_hist(self.g))]
            self.t.check(counted[1] >= 20 and counted[2:] == [0, 0], f'{self.who}: every frame of {what} takes one step: {counted[1:]} frames took 1, 2, 3')

    def to_menu(self, *others):
        """To the action or the move menu, one of the other controller functions, or the end. Answers messages that wait for a button."""
        g, waited = self.g, 0
        for _ in range(6000):
            if self.over() or self.now() in (self.action, self.move, *others) or script_asks(g):
                return
            waiting = g.r8('sTextPrinters+0x1B') and 1 <= g.r8('sTextPrinters+0x1C') <= 3
            waited = waited + 1 if waiting else 0
            if waited > 200:
                raise Fail(f'{self.who}: {self.confirm} answers a message that waits for a button, {self.held or "nothing"} held')
            press = waited and waited % 24 == 0  # it has waited a while, and again if the game dropped the press
            g.run(1, '+'.join(k for k in (self.held, self.confirm if press else '') if k))
            self.frames += 1
            if press:
                g.run(1, self.held)
                self.frames += 1
                self.answered += not (g.r8('sTextPrinters+0x1B') and 1 <= g.r8('sTextPrinters+0x1C') <= 3)
        raise Stuck('no menu, no question and no end of the battle')

    def take(self):
        """At the action or the move menu: one press takes what the cursor is on, FIGHT or a move, and only that."""
        menu = self.now()
        self.g.run(1, self.confirm)
        self.g.wait_until(lambda: self.now() != menu, 30, check=f'{self.who}: one {self.confirm} is enough at the {"action" if menu == self.action else "move"} menu')
        if menu == self.action:
            self.to_menu()
            self.g.run(20)
            self.t.equal(self.now(), self.move, f'{self.who}: and it chooses FIGHT, not a move as well')

    def result(self):
        g = self.g
        return g.rd('gRngValue', 4), g.rd('gPlayerParty', 600), g.rd('gEnemyParty', 600), g.r8('gBattleOutcome')


def script_asks(g):
    """A YES/NO question of the battle script: not a controller's menu."""
    return g.r8('*gBattlescriptCurrInstr') == YES_NO_BOX and g.r8('gBattleCommunication') == 1


@test('SPX-06', 'R in L=A mode', 'P1', 'R/f')
def l_equals_a(t, _):
    runs = {}
    for who, mode, confirm, held in ('A alone', 0, 'A', ''), ('L and R', 2, 'L', 'R'):
        g = at(t, 'spx-start:moves')
        g.w8(BUTTON_MODE, mode)
        trace = t.path(f'cb2-{mode}.txt')
        g.cmd(f'trace32 gMain+4 {trace}')
        hand, looked = ByHand(t, g, who, confirm, held), set()
        while True:
            hand.to_menu()
            if hand.over():
                break
            g.run(20, held)
            menu = hand.now()
            if held and menu not in looked:
                looked.add(menu)
                look_with_l(t, g, hand)
            g.run(20)  # R is let go
            hand.take()
        runs[who] = hand
        t.equal(g.r8('gBattleOutcome'), 1, f'{who}: gBattleOutcome (1 is won)')
        t.check(hand.answered, f'{who}: {hand.answered} messages that wait for a button were answered with {confirm}, {held or "nothing"} held')
        g.cmd('trace_off')
        with open(trace) as f:
            screens = [int(line, 16) for line in f]
        info = t.rom().fn('CB2_BattleInfo')
        opened = sum(b == info != a for a, b in zip(screens, screens[1:]))
        t.equal(opened, len(looked), f'{who}: times the info screen opened')
    plain, run = runs['A alone'], runs['L and R']
    t.equal(run.result(), plain.result(), 'the result (random numbers, parties, outcome)')
    t.check(run.frames <= LIMIT[3] * plain.frames, f'outside the menus it takes {run.frames / plain.frames:.2f} of 1x, at most {LIMIT[3]}')


def look_with_l(t, g, hand):
    """L while R is held is L+R, so it must not choose: the info screen opens and the menu is as it was."""
    def menu():
        return hand.now(), g.r8('gActionSelectionCursor'), g.r8('gMoveSelectionCursor'), g.r8('gBattleCommunication', 8), g.rd('gRngValue', 4)
    before, name = menu(), 'action' if hand.now() == hand.action else 'move'
    g.run(1, 'L+R')
    g.wait_cb2('CB2_BattleInfo', 120, 'R', check=f'L with R held opens the info screen at the {name} menu')
    g.wait_until(lambda: not g.fading(), 120, what='info screen fade')
    g.close_info(check='B closes it')
    g.wait_until(lambda: hand.now() == before[0], 120, check=f'the {name} menu is back')
    t.equal(menu(), before, f'the {name} menu after it: nothing was chosen')


@test('SPX-07', 'R does nothing where speed is off', 'P1', 'R/f', cases=[('outside the Frontier', 'spx-start:outside'), ('recorded playback', 'spx-playback:')])
def nothing_to_boost(t, name):
    plain, held = (played(t, name, tag, keys=keys) for tag, keys in (('plain', ''), ('held', 'R')))
    t.equal(held.frames, plain.frames, 'frames')
    same_battle(t, held, plain)


@test('SPX-08', 'A stored speed of 3 runs at 1x in battle', 'P1', 'R/f')
def stray_speed(t, _):
    plain, stray = (played(t, 'spx-start:single', f'speed{speed}', speed) for speed in (0, 3))
    t.equal(stray.frames, plain.frames, 'frames')
    same_battle(t, stray, plain)


# --- The HOLD R prompt ------------------------------------------------------

def message(g):
    """To the first battle message, with the message box on the screen."""
    g.wait_until(lambda: g.r8('sTextPrinters+0x1B') and g.r16(PROMPT) != 0, 600, what='the first message')


@test('SPX-09', 'HOLD R prompt: all seven cells and the art', 'P1', 'R/q',
      cases=[('1x, boost 3x', (1, 3)), ('1x, boost 2x', (1, 2)), ('2x, boost 3x', (2, 3))])
def prompt(t, case):
    speed, more = case
    g = at(t, 'spx-start:single', speed=speed - 1)
    boost(g, more)
    message(g)
    first = 0x60 if more == 2 else 0x6E
    for keys, tile in ('', first), ('R', first + 7), ('', first):
        g.run(4, keys)
        t.equal(g.r16(PROMPT, 7), list(range(tile, tile + 7)), f'the cells {"with R held" if keys else "without R"}')
    art = t.rom().read('sBoostPromptGfx')
    t.equal(len(art), PROMPT_SIZE, 'size of sBoostPromptGfx')
    t.check(len({art[i:i + 0xE0] for i in range(0, PROMPT_SIZE, 0xE0)}) == 4, 'four different pictures')
    t.equal(g.rd(PROMPT_TILES, PROMPT_SIZE), art, 'the tiles in video memory')


@test('SPX-10', 'No prompt when R would not help', 'P1', 'R/f',
      cases=[('3x, boost 2x', ('spx-start:single', 2, 2)), ('3x, boost 3x', ('spx-start:single', 2, 3)),
             ('outside the Frontier', ('spx-start:outside', 0, 3)), ('recorded playback', ('spx-playback:', 0, 3))])
def no_prompt(t, case):
    name, speed, more = case
    g = at(t, name, speed=speed)
    boost(g, more)
    message(g)
    seen, printing = set(), 0
    for n in range(200):
        g.run(1, 'R' if n >= 150 else '')
        seen.add(tuple(g.r16(PROMPT, 7)))
        printing += g.r8('sTextPrinters+0x1B')
    t.check(printing > 50, f'a message was being printed or waited in {printing} of 200 frames')
    t.equal(sorted(seen), [tuple(PLAIN)], "the prompt's cells, in 200 frames")


# --- Transitions ------------------------------------------------------------

TRANSITIONS = ('LOGO_WIGGLE LOGO_WAVE SQUARES SQUARES_SCROLL CIRCLES_MEET CIRCLES_CROSS CIRCLES_ASYMMETRIC_SPIRAL CIRCLES_SYMMETRIC_SPIRAL '
               'CIRCLES_MEET_IN_SEQ CIRCLES_CROSS_IN_SEQ CIRCLES_ASYMMETRIC_SPIRAL_IN_SEQ CIRCLES_SYMMETRIC_SPIRAL_IN_SEQ').split()
TRANSITION_IDS = 'include/battle_transition.h'


@test('SPX-11', 'Every Frontier transition works at speed', 'P1', 'R/f', cases=[(name, i) for i, name in enumerate(TRANSITIONS)], files=[TRANSITION_IDS])
def transition(t, index):
    ids = re.findall(r'^    (B_TRANSITION_\w+)', t.read(TRANSITION_IDS), re.M)  # an enum from 0
    want = ids.index('B_TRANSITION_FRONTIER_' + TRANSITIONS[index])
    t.equal(t.rom().read('sBattleTransitionTable_BattleFrontier')[index], want, f"entry {index} of the game's table")
    seen = {}
    for name, speed in ('1x', 0), ('3x', 2):
        g = at(t, 'spx-draw:', speed=speed, seed=seed_for(index))
        g.wait_task('Task_BattleTransition', 10)
        t.equal(g.task('Task_BattleTransition')[1][1], want, f'the transition that runs at {name}')
        frames = g.wait_cb2('BattleMainCB2', 1500, check=f'the battle starts at {name}')
        g.w32('gRngValue', SEED)
        g.wait_until(lambda: g.battler_function(0) == g.rom.fn('HandleInputChooseAction@battle_controller_player.o'), 3000, 'A',
                     check=f'the first action menu at {name}')
        g.run(40)
        seen[name] = frames, g.cmd('hashpal'), g.cmd('hashvram')
        g.close()
    t.check(seen['3x'][0] < seen['1x'][0], f'the transition takes {seen["3x"][0]} frames at 3x, {seen["1x"][0]} at 1x')
    t.equal(seen['3x'][1:], seen['1x'][1:], 'palette and video memory at the first menu')


@test('SPX-12', 'Circles transition shows no half-drawn logo', 'P2', 'R/f')
def no_half_logo(t, _):
    def pictures(speed):
        g = at(t, 'spx-draw:', speed=speed, seed=seed_for(TRANSITIONS.index('CIRCLES_MEET')))
        g.cmd('frameskip 0')
        g.run(2)
        out = []
        while g.task('Task_BattleTransition') and len(out) < 600:
            out.append(b''.join(g.shot()))
            g.run(1)
        return out
    plain, fast = pictures(0), pictures(2)
    t.check(len(set(plain)) > 60, f'{len(set(plain))} different pictures at 1x')
    t.check(30 < len(fast) < 0.8 * len(plain), f'{len(fast)} frames at 3x, {len(plain)} at 1x')
    strange = [i for i, picture in enumerate(fast) if picture not in set(plain)]
    t.equal(strange, [], 'frames at 3x that show something 1x never shows')


# --- Losing, and the menus the automatic player avoids ----------------------

@test('SPX-13', 'A lost battle is the same at every speed', 'P1', 'R/f')
def lost(t, _):
    runs = {speed: played(t, 'spx-start:lost', name, speed) for name, speed in SPEEDS}
    for name, speed in SPEEDS:
        t.equal(runs[speed].outcome, 2, f'gBattleOutcome at {name} (2 is lost)')
    t.equal(battle_speed.compare(runs), [], 'what battle_speed.py finds')


@test('SPX-14', 'The yes/no and move-switch menus stay at 1x', 'P2', 'R+T/f')
def menus_by_hand(t, _):
    plain = by_hand(t, '1x', 0)
    for name, kind in ('3x', 'R'), ('3x, statistics ROM', 'T'):
        t.equal(by_hand(t, name, 2, kind), plain, f'the result at {name}, against the same choices at 1x')
        forfeit(t, name, kind)


def by_hand(t, name, speed, kind='R'):
    """Plays with style SHIFT: puts the moves in another order at the first move menu, answers every 'switch?' with B."""
    g = at(t, 'spx-start:moves', kind, speed)
    g.set_bits8('*gSaveBlock2Ptr+0x15', 0x02, 0)
    hand, switch_moves = ByHand(t, g, name), g.rom.fn('HandleMoveSwitching')
    asked, reordered = 0, False

    def reorder():
        moves = [move for move, _ in g.moves_of(0)]
        # SELECT picks up the move under the cursor and points at the first other one; SELECT or A swaps the two
        for keys, target, order in (('SELECT SELECT', 1, (1, 0, 2, 3)), ('SELECT DOWN A', 0, (1, 2, 0, 3))):
            pick, *walk, drop = keys.split()
            hand.tap(pick)
            t.equal(hand.now(), switch_moves, f'{name}: {pick} picks a move up')
            t.equal(g.r8('gMultiUsePlayerCursor'), target, f'{name}: the other move')
            hand.one_step('the move-switch menu')
            if walk:
                hand.tap(*walk)
                t.equal(g.r8('gMultiUsePlayerCursor'), target + 2, f'{name}: the other move after DOWN')
            hand.tap(drop)
            t.equal(hand.now(), hand.move, f'{name}: {drop} swaps them and chooses nothing')
            t.equal([m for m, _ in g.moves_of(0)], [moves[i] for i in order], f'{name}: the moves after {keys}')

    while True:
        hand.to_menu()
        if hand.over():
            break
        if script_asks(g):  # the script's own box
            hand.one_step('the "switch?" box')
            asked += 1
            where = g.r32('gBattlescriptCurrInstr')
            hand.tap('B')
            t.check(g.r32('gBattlescriptCurrInstr') != where, f'{name}: one B answers "switch?" number {asked}')
            t.equal(g.r8('gBattleCommunication+1'), 1, f'{name}: the answer is NO')
            continue
        hand.one_step('the action menu' if hand.now() == hand.action else 'the move menu')
        if hand.now() == hand.move and not reordered:
            hand.one_step('putting the moves in another order', reorder)
            reordered = True
        hand.take()
    t.equal(g.r8('gBattleOutcome'), 1, f'{name}: gBattleOutcome (1 is won)')
    t.equal(asked, 3, f'{name}: times the game asked')
    return hand.result()


def forfeit(t, name, kind):
    """RUN in a Tower battle asks "forfeit?", the one YES/NO box of the player's controller. NO leaves everything as it was."""
    g = at(t, 'spx-draw:', kind, 2)
    g.wait_cb2('BattleMainCB2', 1500)
    hand, asks = ByHand(t, g, name), g.rom.fn('PlayerHandleYesNoInput@battle_controller_player.o')
    hand.to_menu()
    g.run(20)
    t.equal(hand.now(), hand.action, f'{name}: the first menu of the Tower battle')
    seed = g.rd('gRngValue', 4)
    for key, cursor in ('DOWN', 2), ('RIGHT', 3):
        hand.tap(key)
        t.equal(g.r8('gActionSelectionCursor'), cursor, f'{name}: the action cursor after {key}')
    hand.tap('A')
    hand.to_menu(asks)
    g.run(20)
    t.equal((hand.now(), g.r8('gMultiUsePlayerCursor')), (asks, 1), f'{name}: RUN asks, with the cursor on NO, and the A that took RUN answers nothing')

    def answer():
        for key, cursor in ('UP', 0), ('DOWN', 1):
            hand.tap(key)
            t.equal((hand.now(), g.r8('gMultiUsePlayerCursor')), (asks, cursor), f'{name}: {key} moves to {"NO" if cursor else "YES"}')
    hand.one_step('the YES/NO box', answer)
    g.run(1, 'A')
    g.wait_until(lambda: hand.now() == hand.action, 120, check=f'{name}: one A says NO, and the action menu is back')
    g.run(60)
    t.equal((hand.now(), g.r8('gActionSelectionCursor'), g.rd('gRngValue', 4), hand.over()), (hand.action, 3, seed, False), f'{name}: and it does nothing more')


@test('SPX-15', 'The "switch?" question is a menu like the others', 'P1', 'T/f', cases=[('3x', (2, '')), ('1x, R held', (0, 'R'))])
def switch_question(t, case):
    speed, held = case
    g = at(t, 'spx-start:moves', speed=speed)
    g.set_bits8('*gSaveBlock2Ptr+0x15', 0x02, 0)
    hand = ByHand(t, g, 'by hand')
    while not script_asks(g):
        hand.to_menu()
        if hand.over():
            raise Stuck('the game never asked')
        if not script_asks(g):
            g.run(20)
            hand.take()
    g.run(1)
    before = steps_hist(g)
    g.run(20, held)
    t.equal([b - a for a, b in zip(before, steps_hist(g))][1:], [20, 0, 0], '20 frames of "switch?", by their steps: 1, 2, 3')
    t.equal(g.r16(PROMPT, 7), PLAIN, 'no HOLD R tab at the question')
    g.run(1, 'B')
    if not speed:  # with 3x as the speed, R gives nothing and there is no tab at all
        g.wait_until(lambda: g.r16(PROMPT, 7) != PLAIN, 120, check='the tab is back after the answer')
