"""Rules that span all seven facilities: KEEP STREAK, the Frontier Brains, battle speed and L + R (section 8.9 of the spec)."""
import re

from battle import SEED, seed_for
from drivers.lobby import ACTIVE, BRAIN, BRAIN_FLAGS, GO_ON_MENU, GROUP, READS, SAVING, TEMP_STATUS, WON, driver
from drivers.pyramid import BAG_COUNTS, BAG_ITEMS, NO_ENCOUNTER, NO_TRAINER_SEE
from registry import test
from states import state
from test_info import ACTION_MENU, check_unchanged
from test_speed import TRANSITION_IDS, at, run_tapping, steps_hist

PART = 8
FILES = ['tools/headless/parties/fac_*.txt']
SB2 = '*gSaveBlock2Ptr+'
FACILITIES = ['Tower', 'Dome', 'Palace', 'Arena', 'Factory', 'Pike', 'Pyramid']
KEEP_STREAK = 0x2B  # flag
STREAK, RECORD = 7, 20  # before the challenge; the record is higher, so that nothing on the way may raise it
RENTS, DOME_ATTEMPTED = '0xDF2', '0xD08'  # both of singles at LV 50
HYPER_POTION, ETHER = 21, 34
DOME_ROOM = (GROUP, 21)
FIRST_WIN = {'dome': 1, 'pike': 2}  # what the first win adds to the streak (the Dome's: the tournament); 1 elsewhere


def preset_streak(f, streak, record=None):
    """In the lobby, before the challenge: the singles streak at LV 50, active."""
    g, info, bit = f.g, f.info, f.info.active['singles']
    g.w16(f'{SB2}0x{info.streak:x}', streak)
    if record is not None:
        g.w16(f'{SB2}0x{info.record:x}', record)
    g.set_bits8(f'{SB2}0x{ACTIVE + bit // 8:x}', 1 << bit % 8, 1 << bit % 8)


# --- KEEP STREAK: quitting without a REST ------------------------------------

@state('ks-challenge', base=lambda argument: f'lobby:{argument.partition(":")[0]}', files=READS)
def challenge(g, argument):
    """'<facility>:<on or off>': a challenge started at streak 7 and one battle, room or floor in. The battery holds the lobby's save."""
    facility, _, keep = argument.partition(':')
    f = driver(facility)(g)
    g.flag(KEEP_STREAK, keep == 'on')
    preset_streak(f, STREAK, RECORD)
    # What KS-04 looks at
    g.w16(SB2 + RENTS, 5)
    g.set_bits8(SB2 + DOME_ATTEMPTED, 0x01, 0)
    g.w16(f'{SB2}0x{BAG_ITEMS:x}', HYPER_POTION)
    g.w16(f'{SB2}0x{BAG_ITEMS + 2:x}', ETHER)
    g.w8(f'{SB2}0x{BAG_COUNTS:x}', 3)
    g.w8(f'{SB2}0x{BAG_COUNTS + 1:x}', 2)
    f.enter(party=None)
    f.next_battle()
    f.to_menu()


def quit_challenge(t, name, keep):
    """Power off in the challenge, CONTINUE, the lobby's script. Returns the driver."""
    f = driver(name.lower())(t.game(f'ks-challenge:{name.lower()}:{keep}'))
    saved = f.snapshot(f.g.sav())
    t.equal((saved.streak, saved.active, saved.record, saved.status), (STREAK, True, RECORD, SAVING), 'streak, active bit, record and status in the save file')
    t.check(f.snapshot().battle != saved.battle, 'the challenge had gone on since the save')
    f.quit()
    t.equal(f.statuses, [SAVING, 0], 'the challenge statuses after CONTINUE')
    return f


def after_quitting(t, name, keep, streak):
    f = quit_challenge(t, name, keep)
    now = f.snapshot()
    t.equal(now.streak, streak, 'streak')
    t.equal(now.active, streak > 0, 'active bit')
    t.equal(now.status, 0, 'challenge status')
    t.equal(f.g.var(TEMP_STATUS), 0xFF, 'VAR_TEMP_0')
    t.equal(now.record, RECORD, 'record')


@test('KS-01', 'KEEP STREAK on keeps the streak', 'P0', 'R/q', cases=FACILITIES)
def keeps(t, name):
    after_quitting(t, name, 'on', STREAK)


@test('KS-02', 'KEEP STREAK off resets it', 'P0', 'R/q', cases=FACILITIES)
def resets(t, name):
    after_quitting(t, name, 'off', 0)


def on_and_off(names):
    return [(f'{name} {keep}', (name, keep)) for name in names for keep in ('on', 'off')]


@test('KS-03', 'The next challenge starts from the right streak', 'P1', 'R/f', cases=on_and_off(FACILITIES))
def next_challenge(t, case):
    name, keep = case
    f = quit_challenge(t, name, keep)
    f.enter()
    if name == 'Dome':
        t.check(f.finish_round(), 'the tournament is won')
    else:
        t.equal(f.next_battle(), WON, 'the first win')
        t.require(f.to_menu(), 'the challenge goes on')
    start, now = STREAK if keep == 'on' else 0, f.snapshot()
    t.equal(now.streak, start + FIRST_WIN.get(f.NAME, 1), 'streak after the first win')
    t.check(now.active, 'active bit')
    t.equal(now.record, RECORD, 'record')


@test('KS-04', 'What else the quit script resets', 'P1', 'R/f', cases=on_and_off(['Factory', 'Dome', 'Pyramid']))
def also_reset(t, case):
    name, keep = case
    f = quit_challenge(t, name, keep)
    if name == 'Factory':
        t.equal(f.rents(), 5 if keep == 'on' else 0, 'rents')
    elif name == 'Dome':
        t.equal(f.g.r8(SB2 + DOME_ATTEMPTED), 0x01, 'attempted and won: singles at LV 50 was attempted')
    else:
        f.enter()
        t.require(f.to_menu(), 'the first floor')
        t.equal(f.bag(), {HYPER_POTION: 3, ETHER: 2} if keep == 'on' else {HYPER_POTION: 1, ETHER: 1}, 'the bag in the next challenge')


@test('KS-05', 'Pike and Pyramid after a REST', 'P2', 'R/f', cases=[('Pike', ('pike', 3)), ('Pyramid', ('pyramid', 2))])
def after_rest(t, case):
    name, wins = case
    f = driver(name)(t.game(f'lobby:{name}'))
    f.g.flag(KEEP_STREAK, True)
    preset_streak(f, STREAK, RECORD)
    f.enter()
    t.equal([f.next_battle() for _ in range(wins)], [WON] * wins, 'rooms or floors before the REST')
    want = STREAK + wins * FIRST_WIN.get(name, 1)
    f.resume(f.rest())
    t.equal(f.next_battle(), WON, 'the room or floor after CONTINUE')
    t.require(f.to_menu(), 'the challenge goes on')
    t.equal(f.snapshot().streak, want + FIRST_WIN.get(name, 1), 'streak before the power goes off')
    f.quit()
    now = f.snapshot()
    t.equal(f.statuses, [SAVING, 0], 'the challenge statuses after CONTINUE')
    t.equal((now.streak, now.active, now.record), (want, True, RECORD), 'streak, active bit and record')


# --- Frontier Brains ---------------------------------------------------------

BRAINS = {'Tower': (28, 35, 15), 'Dome': (4, 5, 13), 'Palace': (14, 21, 15), 'Arena': (21, 28, 12), 'Factory': (14, 21, 14),
          'Pike': (14, 28, 11), 'Pyramid': (14, 21, 16)}  # streak before and after the round, Battle Points


@test('BRN-01', 'Frontier Brain as the last battle', 'P2', 'R/f', cases=FACILITIES)
def brain(t, name):
    before, after, points = BRAINS[name]
    f = driver(name.lower())(t.game(f'lobby:{name.lower()}'))
    silver, gold = (0x8C4 + 2 * f.info.number + i for i in (0, 1))
    preset_streak(f, before)
    t.equal((f.g.flag(silver), f.snapshot(mode=0, level=0).brain_flags), (False, 0), 'silver symbol and Brain flags before')
    f.enter()
    t.check(f.finish_round(), 'the round is won')
    t.equal(f.opponent, BRAIN, 'gTrainerBattleOpponent_A at the start of the last battle')
    end = f.check_round_end(t, points)
    t.equal((end.streak, end.points), (after, points), 'streak and Battle Points')
    t.equal((f.g.flag(silver), f.g.flag(gold)), (True, False), 'silver and gold symbol')
    t.check(f.g.r32(f'{SB2}0x{BRAIN_FLAGS:x}'), 'SB2+0xD00, the Brains battled, is not 0')


@state('brn-draw', base='lobby:tower', files=READS)
def before_brain(g, _):
    """The Tower's battle with Anabel, right before the game draws its transition."""
    f = driver('tower')(g)
    preset_streak(f, BRAINS['Tower'][0])
    f.enter(party=None)
    for _ in range(6):
        f.next_battle()
    f.to_menu()
    g.choose(GO_ON_MENU, 0)
    run_tapping(g, 'GetSpecialBattleTransition')


def transition_at_speed(t, name, table, index, opponent=None):
    """From the draw of a transition (state NAME) into the battle, at 1x and at 3x: entry INDEX of TABLE runs, sooner at 3x, and the
    first menu looks the same."""
    want, seen = t.rom().read(table)[index], {}
    for speed, setting in ('1x', 0), ('3x', 2):
        g = at(t, name, speed=setting, seed=seed_for(index))
        if opponent:
            t.equal(g.r16('gTrainerBattleOpponent_A'), opponent, 'gTrainerBattleOpponent_A')
        g.wait_task('Task_BattleTransition', 10)
        t.equal(g.task('Task_BattleTransition')[1][1], want, f'the transition that runs at {speed}')
        frames = g.wait_cb2('BattleMainCB2', 1500, check=f'the battle starts at {speed}')
        g.w32('gRngValue', SEED)
        g.wait_until(lambda: g.battler_function(0) == g.rom.fn(ACTION_MENU), 3000, 'A', check=f'the first action menu at {speed}')
        g.run(40)
        seen[speed] = frames, g.cmd('hashpal'), g.cmd('hashvram')
        g.close()
    t.check(seen['3x'][0] < seen['1x'][0], f'the transition takes {seen["3x"][0]} frames at 3x, {seen["1x"][0]} at 1x')
    t.equal(seen['3x'][1:], seen['1x'][1:], 'palette and video memory at the first menu')


@test('BRN-02', 'Entering the Brain battle at speed', 'P2', 'R/f')
def brain_at_speed(t, _):
    transition_at_speed(t, 'brn-draw:', 'sBattleTransitionTable_BattleFrontier', 0, BRAIN)


# --- Battle speed, and L + R --------------------------------------------------

FIRST_BATTLES = [('Tower doubles', 'first:tower:doubles'), ('Dome', 'first:dome:singles'), ('Factory', 'first:factory:singles'),
                 ('Pike single room', 'first:pike:single'), ('Pike wild room', 'first:pike:wild'),
                 ('Pyramid trainer', 'first:pyramid:trainer'), ('Pyramid wild', 'first:pyramid:wild')]
LIMITS = {'2x': 0.85, '3x': 0.80, '1x with R': 0.80}  # length of the battle against 1x


@test('XFC-01', 'Same battle at every speed, from the first battle frame', 'P0', 'R/q', cases=FIRST_BATTLES)
def same_battle(t, name):
    runs, records = {}, {}
    for tag, speed, keys in ('1x', 0, ''), ('2x', 1, ''), ('3x', 2, ''), ('1x with R', 0, 'R'):
        g = at(t, name, speed=speed)
        run = g.recorded_battle(t.path(tag.replace(' ', '-')), keys=keys)
        t.record((run.result, run.frames, run.cries))
        runs[tag], records[tag] = run, g.rd('sBattleRecords', g.rom.size('sBattleRecords'))
        g.close()
    plain = runs['1x']
    t.check(len(plain.menus) >= 4 and set(records['1x']) != {0xFF}, f'{len(plain.menus)} menus and messages, and recorded choices, to compare')
    for tag, limit in LIMITS.items():
        t.equal(g.speedcmp({0: plain, 1: runs[tag]}, thresholds=False), [], f'what battle_speed.py finds at {tag}')
        t.check(runs[tag].frames <= limit * plain.frames, f'{tag} takes {runs[tag].frames / plain.frames:.2f} of 1x, at most {limit}')
        t.equal(records[tag], records['1x'], f'the recorded choices at {tag}')


@test('XFC-02', "L+R in each facility's first battle", 'P1', 'R/f',
      cases=[(name, f'first:{name.lower()}:{mode}') for name, mode in (('Tower', 'singles'), ('Dome', 'singles'), ('Palace', 'singles'), ('Arena', 'singles'),
                                                                       ('Pike', 'single'), ('Pyramid', 'trainer'))])
def info_changes_nothing(t, name):
    g = t.game(name)
    g.next_menu('action')
    check_unchanged(t, g)


@state('xfc-draw', base=lambda facility: f'lobby:{facility}', files=READS)
def before_transition(g, facility):
    """The first trainer battle of a Dome or Pyramid challenge, right before the game draws its transition."""
    f = driver(facility)(g)
    f.enter(party=None)
    if facility == 'dome':
        f.proceed(lambda: g.map() == DOME_ROOM, what='the battle room')
    else:
        f.to_menu()
        for flag in NO_ENCOUNTER, NO_TRAINER_SEE:  # nobody but the trainer we talk to starts a battle
            g.flag(flag, 1)
        f.talk_to(1, fight=False)
        for flag in NO_ENCOUNTER, NO_TRAINER_SEE:
            g.flag(flag, 0)
    run_tapping(g, 'GetSpecialBattleTransition')


ENTRIES = {'Dome': ['LOGO_WIGGLE', 'SQUARES', 'SQUARES_SCROLL', 'SQUARES_SPIRAL'], 'Pyramid': ['SQUARES', 'SQUARES_SCROLL', 'SQUARES_SPIRAL']}


@test('XFC-03', 'Dome and Pyramid transitions at speed', 'P1', 'R/f', files=[TRANSITION_IDS],
      cases=[(f'{name} {entry}', (name, i)) for name, entries in ENTRIES.items() for i, entry in enumerate(entries)])
def transitions(t, case):
    name, index = case
    ids = re.findall(r'^    (B_TRANSITION_\w+)', t.read(TRANSITION_IDS), re.M)  # an enum from 0
    table = f'sBattleTransitionTable_Battle{name}'
    t.equal([ids[n] for n in t.rom().read(table)], ['B_TRANSITION_FRONTIER_' + entry for entry in ENTRIES[name]], "the game's table")
    transition_at_speed(t, f'xfc-draw:{name.lower()}', table, index)


@test('XFC-04', 'Pyramid battles are eligible for speed', 'P1', 'T/f', cases=[('trainer', 'first:pyramid:trainer'), ('wild', 'first:pyramid:wild')])
def pyramid_is_eligible(t, name):
    g = at(t, name, speed=2)
    g.autobattle()
    t.check(g.r32('gBattleSpeedStats') > 0, 'frames counted by the statistics build')
    t.check(steps_hist(g)[3] > 0, f'frames of 0, 1, 2 and 3 steps at 3x: {steps_hist(g)}')
