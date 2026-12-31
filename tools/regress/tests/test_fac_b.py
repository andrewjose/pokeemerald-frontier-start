"""Battle Factory, Pike and Pyramid (section 8.8 of the spec)."""
import random
import re

import mon
import text
from drive import party_bytes
from drivers.factory import Factory
from drivers.lobby import READS, STRONG, WON
from drivers.pc import PARTY_EDIT, party_actions, wait_party_menu
from drivers.pike import NORMAL_ROOM, THREE_PATHS, WILD_ROOM, Pike
from drivers.pyramid import FLOOR, LIGHT, NO_ENCOUNTER, NO_TRAINER_SEE, TOP, TRAINER_FLAGS, Pyramid
from errors import Fail, Stuck
from private import Struct
from registry import test
from route import STEPS
from states import state
from test_fac_a import check_progress, progress, rest_and_continue

PART = 7
FILES = ['tools/headless/parties/fac_*.txt']
SB2 = '*gSaveBlock2Ptr+'
INFO_OFF, FACTORY_IVS_VANILLA, FACTORY_GLITCH = 0x27, 0x2A, 0x2C  # flags


# --- Battle Factory: states --------------------------------------------------

@state('factory-rentals', base='lobby:factory', files=READS)
def rentals_state(game, _):
    """The rental screen of a LV 50 singles challenge, ready for keys."""
    f = Factory(game)
    f.enter()
    f.to_rentals()


@state('factory-question', base='factory-rentals', files=READS)
def question_state(game, _):
    """After the first battle, GO ON taken: 'swap a POKeMON?'. The team is made of slots 0, 2 and 4."""
    f = Factory(game)
    if f.next_battle() != WON:
        raise Fail('the first Factory battle was not won')
    f.to_question()


@state('factory-swap', base='factory-question', files=READS)
def swap_state(game, _):
    """The swap screen, on your side, ready for keys."""
    game.yes_no(True)
    Factory(game).at_swap(1200)


# --- Battle Factory ----------------------------------------------------------

def rent_and_check(t, f, picks, already=0):
    """Takes the rest of PICKS and YES: rentalMons and the party are the picked records, in the order picked."""
    offered = f.offered()
    f.rent_all(picks[already:])
    rentals, party = f.rentals(), mon.decode(f.g.rd('gPlayerParty', 300))
    t.equal(len({o['id'] for o in offered}), 6, 'different Pokemon on offer')
    for i, slot in enumerate(picks):
        want = mon.Mon(offered[slot]['mon'])
        t.equal((rentals[i].id, rentals[i].personality, rentals[i].ivs, rentals[i].ability),
                (offered[slot]['id'], want.pid, want.ivs[1], want.ability), f'rental {i}, picked at slot {slot}: id, personality, IV, ability')
        t.equal((party[i].pid, party[i].fields()), (want.pid, want.fields()), f'party slot {i}')
    t.equal(f.g.r8('gPlayerPartyCount'), 3, 'party count')


@test('FAC-01', 'Renting three Pokemon', 'P0', 'R/q')
def rent_three(t, _):
    rent_and_check(t, Factory(t.game('factory-rentals')), (0, 2, 4))


@test('FAC-02', 'Factory round with one swap', 'P0', 'R/q')
def factory_round(t, _):
    f = Factory(t.game('lobby:factory'))
    f.enter()
    t.equal(f.next_battle(), WON, 'outcome of battle 1')
    f.swap = 1, 0
    t.equal(f.next_battle(), WON, 'outcome of battle 2')
    t.check(f.swap is None, 'a Pokemon was swapped after battle 1')
    t.check(f.finish_round(), 'the round is won')
    t.equal(f.outcomes, [WON] * 7, 'outcomes of the battles')
    f.check_round_end(t, 3)
    t.equal(f.g.r16(SB2 + '0xDE2'), 7, 'streak at 0xDE2')
    t.check(f.g.r32(SB2 + '0xCDC') >> 8 & 1, 'active bit 8')
    t.equal(f.g.r16(SB2 + '0xDF2'), 2, 'rents: the first team and the swap')


def swap_and_check(t, f, own=1, foe=0, given=False):
    """Swaps from your side of the swap screen, or from the foe's if OWN is GIVEN already: the right Pokemon moves, whole, and nothing else changes."""
    g, rentals = f.g, f.rentals()
    ours, theirs = g.rd('gPlayerParty', 300), g.rd('gEnemyParty', 300)
    f.swap = own, foe
    if not given:
        f.give(own)
    f.take(foe)
    after, want = f.rentals(), mon.Mon(theirs[100 * foe:100 * foe + 100])
    want.friendship = 0
    for i in range(3):
        t.equal(after[i], rentals[3 + foe] if i == own else rentals[i], f'rental {i} after the swap')
        got = f.swapped[100 * i:100 * i + 100]
        t.equal(got, bytes(want) if i == own else ours[100 * i:100 * i + 100], f'party slot {i} after the swap')
    t.check(rentals[own] != rentals[3 + foe], 'the two were different')


@test('FAC-03', 'A swap moves the right Pokemon', 'P0', 'R/q')
def swap_moves(t, _):
    swap_and_check(t, Factory(t.game('factory-swap')))


@test('FAC-04', 'Keeping the team', 'P1', 'R/f')
def keep_team(t, _):
    g = t.game('factory-question')
    f = Factory(g)
    rentals, party = f.rentals(), g.rd('gPlayerParty', 300)
    g.press_until('B', lambda: not g.task('Task_HandleYesNoInput'), 300)
    g.wait_cb2('BattleMainCB2', 4000, 'A', check='the next battle starts')
    t.equal(f.rentals()[:3], rentals[:3], 'your rentals')
    t.equal(g.rd('gPlayerParty', 300), party, 'your party')
    t.equal(g.r16(SB2 + '0xCB2'), 1, 'battle number')


@test('FAC-05', 'L+R on the rental screen', 'P0', 'R/q', cases=[('0 picked', 0), ('1 picked', 1), ('2 picked', 2)])
def info_on_rentals(t, picked):
    g = t.game('factory-rentals')
    f, info, screen = Factory(g), Struct(g, 'battle_info_screen'), Factory(g).select_screen
    for slot in (0, 2, 4)[:picked]:
        f.rent_one(slot)
    f.at_rentals()
    g.move_cursor(lambda: screen.cursorPos, 3, forward='RIGHT', back='LEFT')

    def now():
        return screen.cursorPos, screen.selectingMonsState, [o['raw'] for o in f.offered()]
    before, order = now(), [o['picked'] for o in f.offered()]
    t.equal(sorted(order), [0] * (6 - picked) + list(range(1, picked + 1)), 'order of the picks on the rental screen')
    g.open_info('L+R opens the info screen')
    t.equal((info.inBattle, info.numSides, info.count, info.cursor), (0, 1, 6, 3), 'in battle, sides, Pokemon, cursor')
    t.equal(list(g.rd(info.at('picks'), 6)), order, 'picks shown on the info screen')
    g.press_until('DOWN', lambda: info.cursor == 4, 200, check='DOWN moves the info cursor')
    g.press('A')
    t.equal(info.damageView, 0, 'no damage view outside a battle')
    g.press('L')
    t.equal(info.side, 0, 'side: there is only one')
    t.equal(g.cb2(), 'CB2_BattleInfo', 'the screen after A and L')
    g.close_info(back='CB2_SelectScreen', check='B goes back to the rentals')
    f.at_rentals('the rental screen takes keys again')
    t.equal(now(), before, 'cursor, state and records of the rental screen')
    rent_and_check(t, f, (0, 2, 4), picked)


def trainer_title(rom, number):
    """'CLASS NAME' of a Frontier trainer, from the ROM's tables."""
    raw = rom.read(f'gBattleFrontierTrainers+{52 * number}', 12)
    kind = rom.read(f'gFacilityClassToTrainerClass+{raw[0]}', 1)[0]
    return f'{text.decode(rom.read(f"gTrainerClassNames+{13 * kind}", 13))} {text.decode(raw[4:12])}'


@test('FAC-06', 'L+R on the swap screen', 'P0', 'R/q', cases=['your side', 'foe side', 'action button'])
def info_on_swap(t, case):
    g = t.game('factory-swap')
    f, info, screen = Factory(g), Struct(g, 'battle_info_screen'), Factory(g).swap_screen
    if case == 'foe side':
        f.give(1)
    f.swap_cursor(3 if case == 'action button' else 2)

    def now():
        return screen.cursorPos, screen.inEnemyScreen, screen.actionsCount
    before, foes_first = now(), case == 'foe side'
    battle, trainers = g.r16(SB2 + '0xCB2'), g.r16(SB2 + '0xCB4', 7)
    t.equal((before[1], battle), (int(foes_first), 1), 'side of the swap screen, battle number')
    t.check(trainers[0] != trainers[1] == g.r16('gTrainerBattleOpponent_A'), 'the next opponent is known already, and is another')
    g.open_info('L+R opens the info screen')
    t.equal((info.inBattle, info.numSides), (0, 2), 'in battle, sides')
    t.equal(g.r32(info.at('parties'), 2), [t.rom().addr('gEnemyParty'), t.rom().addr('gPlayerParty')], 'parties')
    t.equal(list(g.rd(info.at('asHealed'), 2)), [1, 0], 'shown as healed')
    t.equal(text.decode(g.rd(info.at('titles'), 32)), trainer_title(t.rom(), trainers[0]), 'title of the foe side: who was just beaten')
    side = int(not foes_first)
    t.equal(info.side, side, 'the side that is open')
    for other in (1 - side, side):
        g.press_until('L', lambda: info.side == other, 200, check=f'L turns to side {other}')
    g.close_info(back='Swap_CB2', check='B goes back to the swap')
    f.at_swap(check='the swap screen takes keys again')
    t.equal(now(), before, 'cursor, side and actions of the swap screen')
    swap_and_check(t, f, given=foes_first)


@test('FAC-07', 'L+R INFO off on both screens', 'P1', 'R/f', cases=[('rental', 'factory-rentals'), ('swap', 'factory-swap')])
def info_off(t, name):
    g = t.game(name)
    task = 'Select_Task_HandleChooseMons' if name == 'factory-rentals' else 'Swap_Task_HandleChooseMons'
    g.snap()
    g.flag(INFO_OFF, 1)
    for frame in range(90):  # 30 held, then time for a fade that should not come
        g.run(1, 'L+R' if frame < 30 else '')
        t.require(g.cb2() != 'CB2_BattleInfo' and g.task(task), f'nothing opens, frame {frame}')
    g.back()
    g.open_info('with the flag clear the same keys open it')


# The IVs of section 7.9's table at the first battle: streak 14 is the third row, 35 the sixth
@test('FAC-08', 'FACTORY IVS, both settings', 'P0', 'R/q', cases=[
    ('a clear', (14, 35, 0, 9)), ('a set', (14, 35, 1, 21)), ('b clear', (35, 14, 0, 21)), ('b set', (35, 14, 1, 9))])
def factory_ivs(t, parameters):
    factory, tower, flag, want = parameters
    foe_ivs(t, 50, {'0xDE2': factory, '0xCE0': tower}, 1 << 8 | 1 << 0, flag, want)


@test('FAC-09', 'Vanilla setting reads the LV 50 Tower streak at Open level', 'P2', 'R/f')
def factory_ivs_open(t, _):
    foe_ivs(t, 100, {'0xDE4': 14, '0xCE0': 35, '0xCE2': 0}, 1 << 9 | 1 << 0, 1, 21)


def foe_ivs(t, level, streaks, active, flag, want):
    """Streaks are written before the counter; the first foe's IVs are read where the game keeps them for the swap."""
    g = t.game('lobby:factory')
    for offset, value in streaks.items():
        g.w16(SB2 + offset, value)
    g.w32(SB2 + '0xCDC', g.r32(SB2 + '0xCDC') | active)
    g.flag(FACTORY_IVS_VANILLA, flag)
    f = Factory(g)
    f.enter('singles', level)
    t.equal(f.next_battle(), WON, 'outcome of battle 1')
    t.require(f.to_menu(), 'the menu between battles opens')
    t.equal([g.r8(SB2 + offset) for offset in ('0xE9C', '0xEA8', '0xEB4')], [want] * 3, 'IVs of the beaten party')


@test('FAC-10', 'Factory doubles round', 'P1', 'R/f')
def factory_doubles(t, _):
    f = Factory(t.game('lobby:factory'))
    f.enter('doubles')
    t.check(f.finish_round(), 'the round is won')
    f.check_round_end(t, 4)
    t.equal(f.g.r16(SB2 + '0xDE6'), 7, 'streak at 0xDE6')
    t.check(f.g.r32(SB2 + '0xCDC') >> 24 & 1, 'active bit 24')


@test('FAC-11', 'Factory REST and continue', 'P1', 'R/f')
def factory_rest(t, _):
    rest_and_continue(t, Factory(t.game('lobby:factory')), 3, also=lambda f: f.rentals())


# --- Battle Pike --------------------------------------------------------------

BATTLE_DOUBLE, BATTLE_TRAINER, BATTLE_PIKE = 1 << 0, 1 << 3, 1 << 20  # gBattleTypeFlags


def slow_and_soft():
    """The strong party, but its first Pokemon moves last and feels what hits it: rooms leave marks on it."""
    data, count = party_bytes(STRONG)
    first = bytearray(data[:100])
    for offset, value in ((0x5C, 100), (0x5E, 1), (0x62, 100)):  # Defense, Speed, Sp. Def
        first[offset:offset + 2] = value.to_bytes(2, 'little')
    return bytes(first) + data[100:], count


def conditions(g):
    """[(HP, maximum, status)] of the three in the challenge."""
    return [(m.hp, m.stat('maxhp'), m.status) for m in mon.decode(g.rd('gPlayerParty', 300))]


def pike(t, party=None):
    p = Pike(t.game('lobby:pike'))
    p.enter(party=party)
    return p


RUNS = {'every type': 'single npc status heal wild part double'.split(), 'hard, then single': ['hard'] + ['single'] * 6}


@test('PIK-01', 'Pike run, every room type', 'P0', 'R/q', cases=list(RUNS))
def pike_rooms(t, case):
    p, streak, before = pike(t, slow_and_soft()), 0, None
    g = p.g
    for number, kind in enumerate(RUNS[case]):
        fought = len(p.battles)
        t.equal(p.next_room(kind, number % 3, inside=Pike.pace if kind == 'wild' else None), WON, f'room {number + 1}, {kind}')
        streak += 2
        t.equal(p.rooms[-1], (kind, WILD_ROOM if kind == 'wild' else NORMAL_ROOM), f'type and map of room {number + 1}')
        flags = [f for _, f in p.battles[fought:]]
        if kind in ('single', 'hard', 'double'):
            t.equal([f & (BATTLE_TRAINER | BATTLE_DOUBLE | BATTLE_PIKE) for f in flags], [BATTLE_TRAINER | (kind == 'double')],
                    f'battles of room {number + 1}, {kind}')
        elif kind == 'wild':
            t.check(flags and all(f & BATTLE_PIKE and not f & BATTLE_TRAINER for f in flags), f'wild battles with the Pike flag: {flags}')
        else:
            t.equal(flags, [], f'battles of room {number + 1}, {kind}')
        if number < 6:
            now = p.snapshot()
            t.equal((now.streak, now.battle), (streak, streak + 1), f'streak and battle number after room {number + 1}')
        after = conditions(g)
        if kind == 'status':
            t.check(any(status for _, _, status in after), f'somebody has a status: {after}')
        if kind == 'heal':
            t.check(any(hp < most or status for hp, most, status in before), f'somebody needed healing: {before}')
            t.equal(after, [(most, most, 0) for _, most, _ in before], 'HP and status after the full heal')
        before = after
    g.wait_field()
    p.check_round_end(t, 1)
    t.equal((g.r16(SB2 + '0xE04'), g.r16(SB2 + '0xE0C')), (14, 1), 'streak at 0xE04, total at 0xE0C')
    t.check(g.r32(SB2 + '0xCDC') >> 10 & 1, 'active bit 10')


@test('PIK-02', 'Pike run, rooms as the game picks them', 'P1', 'R/f')
def pike_as_it_comes(t, _):
    p = pike(t)
    p.g.w32('gRngValue', 0x1234ABCD)  # in the corridor
    won = p.finish_round()  # always the center door
    t.check(len(p.rooms) == 7 or not won, f'rooms: {p.rooms}')
    if won:
        p.check_round_end(t, 1)
    else:
        now = p.snapshot()
        t.check(p.over(), f'the round is over (statuses {p.statuses})')
        t.equal((now.status, now.active), (0, False), 'status and active bit after a loss')


@test('PIK-03', 'HP carries between rooms', 'P1', 'R/f')
def pike_hp(t, _):
    p = pike(t, slow_and_soft())
    left = []
    p.next_room('single', inside=lambda p: left.extend(conditions(p.g)))
    t.require(left[0][0] < left[0][1], f'the first Pokemon was hurt in room 1: {left}')
    p.to_menu()
    p.open_door('npc')
    t.equal(conditions(p.g), left, 'HP and status in room 2')


@test('PIK-04', 'Pike REST and continue', 'P1', 'R/f')
def pike_rest(t, _):
    p = pike(t, slow_and_soft())
    g = p.g
    for kind in ('single', 'npc', 'single'):
        t.equal(p.next_room(kind), WON, f'{kind} room')
    before, party = p.snapshot(), conditions(g)
    t.equal((before.streak, before.battle), (6, 7), 'streak and battle number after 3 doors')
    t.check(any(hp < most for hp, most, _ in party), f'somebody is hurt: {party}')
    t.require(p.to_menu(), 'the menu in the three-path room opens')
    g.walk_to(5, 10)  # next to the attendant, so that the REST takes no more steps: the game counts one when it is over
    g.run(20)  # a step takes 16 frames
    remembered = progress(p)
    save = p.rest()
    p.resume(save)
    after = p.snapshot()
    t.equal(p.statuses, [2, 1, 99], 'challenge status after CONTINUE')
    t.equal(g.map(), THREE_PATHS, 'map')
    for name in ('level', 'battle', 'streak', 'selected', 'trainers', 'points', 'active'):
        t.equal(getattr(after, name), getattr(before, name), f'{name} after CONTINUE')
    check_progress(t, p, remembered, save)
    t.equal(conditions(g), party, 'HP and status of the party')
    t.equal(p.next_room('npc'), WON, 'the next room')


def actions_of_first(g):
    """START, POKEMON, A on the first one: the actions offered; back to the map."""
    g.start_choose('POKEMON')
    wait_party_menu(g)
    actions = party_actions(g, 0)
    g.wait_until(g.in_field, 1500, 'B', 'the map again')
    return actions


@test('PIK-05', 'No EDIT inside the Pike', 'P1', 'R/f')
def pike_no_edit(t, _):
    p = Pike(t.game('lobby:pike'))
    t.check(PARTY_EDIT in actions_of_first(p.g), 'EDIT is offered in the lobby')
    p.enter()
    p.to_menu()
    actions = actions_of_first(p.g)
    t.check(0 in actions and PARTY_EDIT not in actions, f'SUMMARY but no EDIT in the three-path room: {actions}')


# --- Battle Pyramid -----------------------------------------------------------

HYPER_POTION, ETHER = 21, 34
LOST = 2  # gBattleOutcome
SEED = 0x1234ABCD


@state('pyramid-floor', base='lobby:pyramid', files=READS)
def floor_state(game, _):
    """The first floor, free to walk; the first Pokemon is slow and soft, and its first move has 5 PP left."""
    p = Pyramid(game)
    p.enter(party=slow_and_soft())
    p.to_menu()
    first = mon.Mon(game.rd('gPlayerParty', 100))
    first.pp[0] = 5
    game.wr('gPlayerParty', bytes(first))


def pyramid(t, encounters=True, trainers=True):
    """On the first floor. A debug flag keeps wild Pokemon away, or trainers from seeing the player."""
    p = Pyramid(t.game('pyramid-floor'))
    p.start, p.statuses = p.snapshot(), [0]
    p.g.flag(NO_ENCOUNTER, not encounters)
    p.g.flag(NO_TRAINER_SEE, not trainers)
    return p


def dim(p):
    """A light that is neither a new floor's 32 nor the top's 200, so that the next floor has to set its own."""
    p.g.w8(f'{SB2}0x{LIGHT:x}', 76)


def start_wild(p):
    """A wild battle on this floor, won."""
    p.pace()
    return p.interrupted()


@test('PYR-01', 'Clean route on fixed floors', 'P0', 'R/q', cases=[(f'set {n}', n) for n in (1, 2, 3)])
def clean_route(t, number):
    draw = random.Random(number)
    floors = [[draw.randrange(0x10000) for _ in range(4)] for _ in range(7)]
    p = Pyramid(t.game('lobby:pyramid'))
    g = p.g
    p.first_floor = floors[0]
    p.enter()
    p.to_menu()
    g.flag(NO_ENCOUNTER, 1)
    g.flag(NO_TRAINER_SEE, 1)
    for floor in range(7):
        t.equal((p.floor(), p.randoms()), (floor, tuple(floors[floor])), 'floor and its random numbers')
        g.w8(f'{SB2}0x{TRAINER_FLAGS:x}', 0x55)  # so that clearing it shows
        dim(p)  # and so that setting it shows: it is 32 already
        streak, start, drawn = g.r16(SB2 + '0xE1A'), g.frames(), []

        def load(p):
            drawn.append((p.randoms(), p.trainer_flags()))
            p.randoms(floors[floor + 1])
        t.equal(p.next_floor(load if floor < 6 else None), WON, f'floor {floor + 1}')
        t.check(g.frames() - start <= 2000, f'floor {floor + 1} within 2000 frames: {g.frame - start}')
        t.equal((g.r16(SB2 + '0xE1A') - streak, p.floor()), (1, floor + 1), 'rise of the streak, floor number')
        if floor < 6:
            t.check(drawn[0][0] != tuple(floors[floor]), 'new random numbers')
            t.equal(drawn[0][1], 0, 'trainer flags')
            t.equal((g.map(), p.light()), (FLOOR, 32), 'map and light')
    t.equal((g.map(), g.position(), p.light()), (TOP, (17, 17), 200), 'map, position and light at the top')
    t.equal(p.battles, [], 'battles')


def items_near(p, reach=3):
    """The items at most so many cells off the way to the exit, the nearest first."""
    grid, here = p.g.grid(), p.g.position()
    way, (x, y) = [here], here
    for key in grid.path(here, [p.exit()]) or []:
        x, y = x + STEPS[key][0], y + STEPS[key][1]
        way.append((x, y))
    off = [(min(abs(x - a) + abs(y - b) for a, b in way), n, x, y) for n, x, y in p.items()]
    return [item[1:] for item in sorted(off) if item[0] <= reach]


def use_potion(t, p):
    """In a battle, at the action menu, once the first Pokemon is hurt."""
    g, before = p.g, p.bag()
    if HYPER_POTION not in before or p.used_potion or not 0 < g.r16('gPlayerParty+0x56') < 900 or g.r16('gBattlerPartyIndexes'):
        return
    g.next_menu('action')
    hp = g.r16('gPlayerParty+0x56')
    p.use(HYPER_POTION)
    p.used_potion = True
    t.equal(g.r16('gPlayerParty+0x56'), min(900, hp + 200), 'HP after the Hyper Potion')
    t.equal(p.bag().get(HYPER_POTION, 0), before[HYPER_POTION] - 1, 'Hyper Potions left')


def use_ether(t, p):
    """From the START menu's bag, on the first Pokemon's first move."""
    before = p.bag()
    p.use(ETHER)
    t.equal(mon.Mon(p.g.rd('gPlayerParty', 100)).pp[0], 15, 'PP of the first move, 5 before the Ether')
    t.equal(p.bag().get(ETHER, 0), before[ETHER] - 1, 'Ethers left')


@test('PYR-02', 'A real Pyramid run', 'P0', 'R/q')
def pyramid_run(t, _):
    p = pyramid(t)
    p.g.w32('gRngValue', SEED)
    p.used_potion, picked = False, 0
    p.before_battle = lambda: use_potion(t, p)
    use_ether(t, p)
    p.meet(1)
    t.require(p.interrupted(), 'the first trainer is beaten')
    while p.g.map() == FLOOR:
        while items_near(p):
            t.require(p.pick_up(items_near(p)[0]), 'on the way to an item')
            picked += 1
        if p.floor() == 6 and 'wild' not in [kind for kind, _, _ in p.battles]:
            start_wild(p)
        t.require(p.next_floor() == WON, f'floor {p.floor()} is passed')
    p.finish_round()
    kinds = {kind for kind, _, _ in p.battles}
    if kinds != {'trainer', 'wild'} or not picked or not p.used_potion:
        raise Stuck(f'the run had battles {kinds}, {picked} items, potion used: {p.used_potion}')
    t.equal(set(p.outcomes), {WON}, 'outcomes of the battles')
    p.check_round_end(t, 5)
    t.equal(p.g.r16(SB2 + '0xE1A'), 7, 'streak at 0xE1A')
    t.check(p.g.r32(SB2 + '0xCDC') >> 12 & 1, 'active bit 12')


@test('PYR-03', 'Light radius', 'P0', 'R/q')
def light(t, _):
    p = pyramid(t)
    g = p.g
    t.equal(p.light(), 32, 'light at the start of floor 1')
    p.after_battle = lambda: t.equal(p.light(), min(120, p.battles[-1][2] + 4), f'light after a {p.battles[-1][0]} battle at {p.battles[-1][2]}')
    p.meet(1)
    p.interrupted()
    start_wild(p)
    t.check({kind for kind, _, _ in p.battles} == {'trainer', 'wild'}, f'a trainer and a wild Pokemon: {p.battles}')
    for value in (113, 118, 120):  # 117; the limit; at the limit
        g.w8(f'{SB2}0xE68', value)
        start_wild(p)
    g.flag(NO_ENCOUNTER, 1)
    g.flag(NO_TRAINER_SEE, 1)
    for floor in range(2, 8):
        dim(p)
        t.equal(p.next_floor(), WON, f'the way to floor {floor}')
        t.equal(p.light(), 32, f'light at the start of floor {floor}')
    dim(p)
    p.next_floor()
    t.equal((g.map(), p.light()), (TOP, 200), 'map and light at the top')


@test('PYR-04', 'A beaten trainer stays beaten', 'P1', 'R/f')
def beaten_trainer(t, _):
    p = pyramid(t, encounters=False)
    g, met = p.g, []
    p.before_battle = lambda: met.append(g.r16('gTrainerBattleOpponent_A'))
    t.equal(p.trainer_flags(), 0, 'trainer flags before')
    p.meet(1)
    t.require(p.interrupted(), 'the trainer is beaten')
    first = g.r16(SB2 + '0xCB4')
    t.check(first in met and p.trainer_flags() & 1, f'the bit of trainer 1 ({first}) is set after battles with {met}')
    for _ in range(4):  # up to it, a word, and past it: any of the others may see us, this one must not fight
        t.require(p.talk_to(1), 'walking up to the beaten trainer')
        g.read_text(lambda: p.in_battle() or p.between(), 1200)
        t.check(not p.in_battle(), 'only words from a beaten trainer')
        x, y = g.position()
        grid = g.grid()
        spots = [(a, b) for a in range(x - 4, x + 5) for b in range(y - 4, y + 5) if abs(a - x) + abs(b - y) == 4
                 and 0 <= a < 32 and 0 <= b < 32 and grid.path((x, y), [(a, b)])]
        t.require(p.go([min(spots, key=lambda s: len(grid.path((x, y), [s])))]), 'walking past')
    t.equal(met.count(first), 1, 'battles with trainer 1')
    t.equal(bin(p.trainer_flags()).count('1'), len(set(met)), 'bits set, one for each trainer fought')


@test('PYR-05', 'Pyramid bag', 'P1', 'R/f')
def pyramid_bag(t, _):
    p = pyramid(t, encounters=False, trainers=False)
    g = p.g
    t.equal(p.bag(), {HYPER_POTION: 1, ETHER: 1}, 'bag at the entry')
    before, (number, x, y) = p.bag(), p.items()[0]
    p.pick_up((number, x, y))
    gained = {i: n - before.get(i, 0) for i, n in p.bag().items() if n != before.get(i, 0)}
    t.equal(list(gained.values()), [1], 'one more of one item')
    where = f'*gSaveBlock1Ptr+0x{0xC70 + 0x18 * (number - 1):x}'
    t.equal((g.r8(where), g.r16(where + '+4', 2)), (number, [0x7FFF, 0x7FFF]), "the item ball's template")
    use_ether(t, p)
    g.w16('gPlayerParty+0x56', 300)
    g.flag(NO_ENCOUNTER, 0)
    p.used_potion = False
    p.before_battle = lambda: use_potion(t, p)
    start_wild(p)
    t.check(p.used_potion, 'the potion was used in a battle')


@test('PYR-06', 'Held items are refused', 'P1', 'R/f', cases=['held items', 'no items'])
def held_items(t, case):
    p = Pyramid(t.game('overworld:vanilla+' if case == 'held items' else 'lobby:pyramid'))
    g = p.g
    p.to_lobby()
    p.walk_to_counter()
    held, saves = [m.item for m in mon.decode(g.rd('gPlayerParty', 600)) if not m.empty], g.r32('gSaveCounter')
    if case == 'no items':
        t.check(not any(held), 'nothing is held')
        p.enter(party=None)
        t.check(p.to_menu(), 'the challenge starts')
        t.equal((g.map(), p.floor()), (FLOOR, 0), 'map and floor')
        return
    t.check(len([i for i in held if not i]) < 3, f'fewer than three Pokemon without an item: {held}')
    p.ask()
    want = t.rom().read('BattleFrontier_BattlePyramidLobby_Text_NotEnoughValidMonsLv50', 24)
    said = []

    def refused():
        said.append(g.rd('gStringVar4', 24) == want)
        return g.in_field() or g.r32('gMain+4') == t.rom().fn('CB2_UpdatePartyMenu')
    g.read_text(refused, 3000)
    t.check(any(said), 'the attendant says that there are not enough Pokemon')
    t.check(g.in_field() and p.in_lobby(), 'the talk is over, in the lobby')
    t.equal((p.status(), g.r32('gSaveCounter')), (0, saves), 'challenge status, saves')
    t.check(not p.snapshot().active, 'no active streak')


@test('PYR-07', 'Pyramid REST and continue', 'P1', 'R/f')
def pyramid_rest(t, _):
    p = pyramid(t)
    g = p.g
    g.flag(NO_TRAINER_SEE, 1)
    for floor in (2, 3):
        g.flag(NO_ENCOUNTER, 1)
        t.equal(p.next_floor(), WON, f'the way to floor {floor}')
    g.flag(NO_ENCOUNTER, 0)
    t.require(start_wild(p), 'a wild battle is won')
    g.flag(NO_ENCOUNTER, 1)

    def now():
        s = p.snapshot()
        return {'map': g.map(), 'floor': p.floor(), 'position': g.position(), 'random numbers': p.randoms(), 'bag': p.bag(), 'light': p.light(),
                'streak': s.streak, 'trainers': s.trainers, 'selected': s.selected, 'active': s.active, 'party': conditions(g), 'objects': p.objects()}
    before = now()
    t.equal((before['floor'], before['light'], before['streak']), (2, 36, 2), 'floor, light and streak before the REST')
    remembered = progress(p)
    save = p.rest()
    p.resume(save)
    after = now()
    for name, value in before.items():
        t.equal(after[name], value, f'{name} after CONTINUE')
    check_progress(t, p, remembered, save, saves=1)  # the START menu's REST is a save like SAVE, the lobbies' menu saves without counting
    t.equal(p.next_floor(), WON, 'the way to floor 4')
    t.equal(p.floor(), 3, 'floor')


@test('PYR-08', 'Losing in the Pyramid', 'P2', 'R/f')
def pyramid_loss(t, _):
    p = pyramid(t, encounters=False)
    g = p.g
    t.equal(p.next_floor(), WON, 'the way to floor 2')

    def weaken():
        g.next_menu('action')
        address = t.rom().addr('gBattleMons')
        for offset, value in ((0x28, 1), (0x02, 1), (0x08, 1), (0x06, 1)):  # HP, Attack, Sp. Atk, Speed
            g.w16(address + offset, value)
        for slot in (1, 2):
            g.w16(f'gPlayerParty+{100 * slot + 0x56}', 0)
    points = p.snapshot().points
    p.before_battle = weaken
    p.meet(1)
    t.check(not p.interrupted(), 'the challenge is over')
    t.equal(p.outcomes[-1], LOST, 'outcome')
    now = p.snapshot()
    t.equal((p.statuses[-2:], now.status, now.active, p.light()), ([4, 0], 0, False, 0), 'last statuses, status, active bit, light')
    t.equal((now.record, now.points), (1, points), 'record and Battle Points')


@test('PYR-09', 'No EDIT on a floor, and the debug menu still opens', 'P1', 'R/f')
def pyramid_no_edit(t, _):
    p = pyramid(t, encounters=False, trainers=False)
    actions = actions_of_first(p.g)
    t.check(0 in actions and PARTY_EDIT not in actions, f'SUMMARY but no EDIT on a floor: {actions}')
    try:
        p.g.debug_menu()
    except Stuck as error:
        raise Fail(f'R + START opens the debug menu: {error}')
    t.check(p.g.task('DebugTask_HandleMenuInput_Main'), 'R + START opens the debug menu')


IV_TABLE = [(3, 6), (6, 9), (9, 12), (12, 15), (15, 18), (21, 31), (31, 31), (31, 31)]  # sFixedIVTable: (battles 1 to 6, battle 7)


RANDOM = 32  # USE_RANDOM_IVS: a caller that gets more than 31 draws each IV


@test('FAC-12', 'Factory IV lookup stays inside its table', 'P1', 'R/q', cases=[('FIXED', 0), ('VANILLA', 1)])
def iv_lookup(t, glitch):
    g = t.game('overworld:vanilla+')
    g.flag(FACTORY_GLITCH, glitch)
    for challenge in (*range(12), 255):
        want = (RANDOM, 0) if glitch and challenge == 8 else IV_TABLE[min(challenge, 7)]
        t.equal(tuple(g.call('GetFactoryMonFixedIV', challenge, last) for last in (0, 1)), want, f'IVs after {challenge} challenges won, before and in the last battle')


def iv_kinds(mons):
    """'31' for a Pokemon with that number in every IV, 'random' for one with different IVs."""
    return [str(m.ivs[0]) if len(set(m.ivs)) == 1 else 'random' for m in mons]


@test('FAC-13', 'FACTORY GLITCH in a challenge', 'P1', 'R/f', cases=[('FIXED', 0), ('VANILLA', 1)])
def glitch_in_challenge(t, glitch):
    g = t.game('lobby:factory')
    odd, last = ('random', '0') if glitch else ('31', '31')
    g.flag(FACTORY_GLITCH, glitch)
    g.w32(SB2 + '0xCDC', g.r32(SB2 + '0xCDC') | 1 << 8)
    g.w16(SB2 + '0xDF2', 15)  # rents: the first of the six is a better one
    g.snap()
    for streak, want in ((49, [odd] + ['31'] * 5), (56, ['31'] + [odd] * 5)):
        g.back()
        g.w16(SB2 + '0xDE2', streak)
        f = Factory(g)
        f.enter()
        f.to_rentals()
        t.equal(iv_kinds(mon.Mon(o['mon']) for o in f.offered()), want, f'IVs of the rentals at a streak of {streak}')
    t.require(f.to_battle(), 'the first battle starts')
    t.equal(iv_kinds(mon.decode(g.rd('gEnemyParty', 300))), [odd] * 3, 'IVs of the first opponent')
    t.equal(f.next_battle(), WON, 'outcome of battle 1')
    t.require(f.to_menu(), 'the menu between battles opens')
    g.w16(SB2 + '0xCB2', 6)
    t.require(f.to_battle(), 'the last battle starts')
    t.equal(iv_kinds(mon.decode(g.rd('gEnemyParty', 300))), [last] * 3, 'IVs of the last opponent')


@test('FAC-14', 'FACTORY GLITCH leaves Noland alone', 'P1', 'R/f')
def glitch_noland(t, _):
    """His IVs are those of two rounds on. He comes at 21, 42 and every 21 after that, never in the round where that is the ninth."""
    g = t.game('lobby:factory')
    g.flag(FACTORY_GLITCH, 1)
    g.w8(SB2 + '0xCA9', 0)
    g.var(0x40CE, 0)
    g.var(0x40CF, 4)
    for symbols, flags in ((0, (0, 0)), (1, (1, 0)), (2, (1, 1))):
        g.flag(0x8CC, flags[0])
        g.flag(0x8CD, flags[1])
        for streak in range(42, 49):
            g.w16(SB2 + '0xDE2', streak)
            t.equal(g.call('GetFrontierBrainStatus'), 0, f'Noland with {symbols} symbols at a streak of {streak}')
    for streak, want in ((20, '15'), (41, '31'), (62, '31'), (83, '31'), (42, 'random')):  # the last shows that the option was read
        g.w16(SB2 + '0xDE2', streak)
        g.call('FillFactoryBrainParty')
        t.equal(iv_kinds(mon.decode(g.rd('gEnemyParty', 300))), [want] * 3, f"IVs of Noland's team at a streak of {streak}")
