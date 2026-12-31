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
from errors import Stuck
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


@test('SPX-06', 'R in L=A mode', 'P1', 'R/f')
def l_equals_a(t, _):
    plain = played(t, 'spx-start:single', 'plain')
    trace = t.path('cb2.txt')

    def prepare(g):
        g.w8(BUTTON_MODE, 2)
        g.cmd(f'trace32 gMain+4 {trace}')
    run = played(t, 'spx-start:single', 'held', keys='R', prepare=prepare)
    same_battle(t, run, plain, menus=False)
    t.check(run.frames <= LIMIT[3] * plain.frames, f'it takes {run.frames / plain.frames:.2f} of 1x, at most {LIMIT[3]}')
    with open(trace) as f:
        seen = {int(line, 16) for line in f}
    t.check(t.rom().fn('BattleMainCB2') in seen, 'the callbacks were traced')
    t.check(t.rom().fn('CB2_BattleInfo') not in seen, 'the info screen never opened')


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


@test('SPX-14', 'The yes/no and move-switch menus stay at 1x', 'P2', 'R/f')
def menus_by_hand(t, _):
    results = [by_hand(t, name, speed) for name, speed in (('1x', 0), ('3x', 2))]
    t.equal(results[1], results[0], 'the result, against the same choices at 1x')


def by_hand(t, name, speed):
    """Plays with style SHIFT: puts the moves in another order at the first move menu, answers every 'switch?' with B."""
    g = at(t, 'spx-start:moves', speed=speed)
    g.set_bits8('*gSaveBlock2Ptr+0x15', 0x02, 0)
    choose_action = g.rom.fn('HandleInputChooseAction@battle_controller_player.o')
    choose_move, switch_moves = g.rom.fn('HandleInputChooseMove'), g.rom.fn('HandleMoveSwitching')
    asked, reordered = 0, False

    def tap(key):
        """The shortest press; then long enough for a second one to show, if the game took it twice."""
        g.run(1, key)
        g.run(20)

    def script_asks():  # not a controller's menu, so `battle` doesn't know it
        return g.r8('*gBattlescriptCurrInstr') == YES_NO_BOX and g.r8('gBattleCommunication') == 1

    def over():
        return not g.r8('gMain+0x439') & 2

    def reorder():
        moves = [move for move, _ in g.moves_of(0)]
        # SELECT picks up the move under the cursor and points at the first other one; SELECT or A swaps the two
        for keys, target, order in (('SELECT SELECT', 1, (1, 0, 2, 3)), ('SELECT DOWN A', 0, (1, 2, 0, 3))):
            pick, *walk, drop = keys.split()
            tap(pick)
            t.equal(g.battler_function(0), switch_moves, f'{name}: {pick} picks a move up')
            t.equal(g.r8('gMultiUsePlayerCursor'), target, f'{name}: the other move')
            if walk:
                tap(*walk)
                t.equal(g.r8('gMultiUsePlayerCursor'), target + 2, f'{name}: the other move after DOWN')
            tap(drop)
            t.equal(g.battler_function(0), choose_move, f'{name}: {drop} swaps them and chooses nothing')
            t.equal([m for m, _ in g.moves_of(0)], [moves[i] for i in order], f'{name}: the moves after {keys}')

    def to_next_menu():
        """A only for a message that waits for it, once it has waited a while."""
        waited = 0
        for _ in range(6000):
            if over() or script_asks() or g.battler_function(0) in (choose_action, choose_move):
                return
            waited = waited + 1 if g.r8('sTextPrinters+0x1B') and 1 <= g.r8('sTextPrinters+0x1C') <= 3 else 0
            g.run(1, 'A' if waited % 48 >= 44 else '')
        raise Stuck('no menu, no "switch?" and no end of the battle')

    while True:
        to_next_menu()
        if over():
            break
        g.run(20)
        if script_asks():
            asked += 1
            where = g.r32('gBattlescriptCurrInstr')
            tap('B')
            t.check(g.r32('gBattlescriptCurrInstr') != where, f'{name}: one B answers "switch?" number {asked}')
            t.equal(g.r8('gBattleCommunication+1'), 1, f'{name}: the answer is NO')
        elif g.battler_function(0) == choose_action:
            g.take_action(0)
        else:
            if not reordered:
                reorder()
                reordered = True
            g.take_move(0, g.r8('gMoveSelectionCursor'))
    result = g.rd('gRngValue', 4), g.rd('gPlayerParty', 600), g.rd('gEnemyParty', 600), g.r8('gBattleOutcome')
    t.equal(result[3], 1, f'{name}: gBattleOutcome (1 is won)')
    t.equal(asked, 3, f'{name}: times the game asked')
    return result
