"""Battle Factory, Pike and Pyramid (section 8.8 of the spec), and the Factory's IV lookup (XF-06)."""
import re
import subprocess

import mon
import text
from drivers.factory import Factory
from drivers.lobby import READS, WON
from errors import Fail
from private import Struct
from registry import test
from states import state
from test_fac_a import rest_and_continue

PART = 7
FILES = ['tools/headless/parties/fac_*.txt', 'tools/regress/offsets/private/*.json']
SB2 = '*gSaveBlock2Ptr+'
INFO_OFF, FACTORY_IVS_VANILLA = 0x27, 0x2A  # flags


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


def swap_and_check(t, f, own=1, foe=0):
    """Swaps from your side of the swap screen: the right Pokemon moves, whole, and nothing else changes."""
    g, rentals = f.g, f.rentals()
    ours, theirs = g.rd('gPlayerParty', 300), g.rd('gEnemyParty', 300)
    f.swap = own, foe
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
    if foes_first:
        rentals = f.rentals()
        f.take(0)
        t.equal(f.rentals()[:3], [rentals[0], rentals[3], rentals[2]], 'rentals after the swap')
    else:
        swap_and_check(t, f)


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


SOURCE = 'src/battle_factory.c'


@test('XF-06', 'Factory IV lookup stays inside its table', 'P2', 'S/q', xfail='BUG-06', files=[SOURCE, 'include/config.h', 'Makefile'])
def iv_lookup(t, _):
    """What the preprocessor leaves of GetFactoryMonFixedIV, with the build's own switches."""
    body = re.search(r'^u8 GetFactoryMonFixedIV\(.*?^}', t.read(SOURCE), re.S | re.M)[0]
    switches = re.findall(r'-D\w*BUGFIX\S*', t.read('Makefile'))
    compiled = subprocess.run(['arm-none-eabi-cpp', '-P', '-DMODERN=1', *switches, '-'], input=t.read('include/config.h') + body, check=True,
                              capture_output=True, text=True).stdout
    found = re.findall(r'if \(challengeNum (>=?) ARRAY_COUNT\(sFixedIVTable\)\)', compiled)
    if len(found) != 1:
        raise ValueError(f'{len(found)} range checks found: the function was rewritten')
    t.equal(found[0], '>=', 'comparison of the row with the number of rows')
