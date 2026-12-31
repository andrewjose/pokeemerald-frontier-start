"""CALC: the damage calculator against the damage the game then does (section 8.5), and XF-04.

Each case is a battle of its own: the calculator is asked at the action menu, then the move is used for real with chosen
random numbers (drivers/calculator.py).
"""
import struct
from types import SimpleNamespace

from battle import following, seed_for
from drivers import calculator as calc
from drivers.calculator import (ABILITY, END, FAILS, FAST, HIT, IMMUNE, ITEM, MOVE, OHKO, ROLL, SLOW, STATUS, VARIES, battler, by_hand, mon, party,
                                stage, status)
from registry import test

PART = 4
FILES = ['include/constants/abilities.h']

RAIN, SUN, HAIL = 0x01, 0x20, 0x80  # B_WEATHER_*
REFLECT, LIGHT_SCREEN = 1, 2  # SIDE_STATUS_*
POISON, BURN, PARALYSIS = 0x08, 0x10, 0x40  # STATUS1_*
FLAG_BADGE01_GET = 0x867


def case(moves, me='SNORLAX', foe='SUICUNE', foe_moves='SPLASH', mine=None, its=None, before=(), do=(), undo=(), crit=False, **want):
    """One battle. The first of MOVES is the one compared. MINE and ITS: other fields of the two Pokemon.
    BEFORE: move slots really used in the turns before. DO: written to the battle's memory at the menu. UNDO: written on top of that
    to take a modifier away again, for PERCENT. WANT: more about the result (hand, percent, kind, effect, power, damage, hits)."""
    return SimpleNamespace(moves=moves, me=me, foe=foe, foe_moves=foe_moves, mine=mine or {}, its=its or {}, before=before, do=do, undo=undo, crit=crit, **want)


def weather(kind):
    return 'gBattleWeather', struct.pack('<H', kind)


def side(number, kind):
    return f'gSideStatuses+{2 * number}', struct.pack('<H', kind)


def item(number, name):
    return battler(number, 0x2E), struct.pack('<H', ITEM['ITEM_' + name])


def ability(number, name):
    return battler(number, 0x20), bytes([ABILITY['ABILITY_' + name]])


def begin(t, c):
    """The battle of a case at the menu where its move will be chosen; returns the game and the move."""
    g = t.game('overworld:vanilla+')
    g.debug_battle('single', party(mon(c.me, c.moves, FAST, **c.mine)), party(mon(c.foe, c.foe_moves, SLOW, **c.its)), speed=2)
    for slot in c.before:
        calc.play_turn(g, MOVE['MOVE_' + c.moves.split()[slot]], slot)
        g.set_speed(2)
    calc.poke(g, *c.do)
    return g, MOVE['MOVE_' + c.moves.split()[0]]


def compare(t, c):
    g, move = begin(t, c)
    predicted = calc.predict(g, move)
    calc.choose(g)
    calc.same_damage(t, g, move, predicted, crit=c.crit)
    return g, predicted


def cases(table):
    return [(name, SimpleNamespace(name=name, **vars(c))) for name, c in table.items()]


# --- Moves that go through the damage formula -------------------------------

BASICS = {  # hand: the maximum, or the critical one, from the formula
    'physical no STAB': case('ROCK_SLIDE', hand=by_hand(75) + 2),
    'special STAB': case('THUNDERBOLT', 'RAICHU', 'SNORLAX', hand=(by_hand(95) + 2) * 15 // 10),
    'critical hit through +2 Defense': case('ROCK_SLIDE', do=[stage(1, 'def', 2)], crit=True, hand=(by_hand(75) + 2) * 2),
    'rain with a Water move': case('SURF', 'RAICHU', 'SNORLAX', do=[weather(RAIN)], hand=by_hand(95) * 15 // 10 + 2),
}


@test('CALC-01', 'Predicted damage equals real damage: basics', 'P0', 'R/q', cases=cases(BASICS))
def basics(t, c):
    predicted = compare(t, c)[1]
    t.equal(predicted.critMax if c.crit else predicted.max, c.hand, 'the maximum, by hand')
    t.check(c.hand >= 100, 'the hit is hard enough for each percent of the roll to show')


MODIFIERS = {  # percent: what the modifier does to the maximum
    'Choice Band': case('ROCK_SLIDE', do=[item(0, 'CHOICE_BAND')], undo=[item(0, 'NONE')], percent=150),
    'burn': case('ROCK_SLIDE', do=[status(0, BURN)], undo=[status(0, 0)], percent=50),
    'Guts with burn': case('ROCK_SLIDE', 'MACHAMP', do=[status(0, BURN)], undo=[status(0, 0)], percent=150),
    'Huge Power': case('ROCK_SLIDE', 'AZUMARILL', mine={'ability': 1}, undo=[ability(0, 'NONE')], percent=200),
    'Reflect': case('ROCK_SLIDE', do=[side(1, REFLECT)], undo=[side(1, 0)], percent=50),
    'Light Screen': case('SURF', do=[side(1, LIGHT_SCREEN)], foe='SNORLAX', undo=[side(1, 0)], percent=50),
    '+2 Attack': case('ROCK_SLIDE', do=[stage(0, 'atk', 2)], undo=[stage(0, 'atk', 0)], percent=200),
    '-2 Attack with a critical hit': case('ROCK_SLIDE', do=[stage(0, 'atk', -2)], undo=[stage(0, 'atk', 0)], crit=True, percent=100),
    'sun with a Fire move': case('FLAMETHROWER', foe='SNORLAX', do=[weather(SUN)], undo=[weather(0)], percent=150),
    'sun with a Water move': case('SURF', foe='SNORLAX', do=[weather(SUN)], undo=[weather(0)], percent=50),
    'Cloud Nine in rain': case('SURF', 'GOLDUCK', 'SNORLAX', mine={'ability': 1}, do=[weather(RAIN)], undo=[weather(0)], percent=100),
    'Thick Fat': case('FLAMETHROWER', foe='SNORLAX', its={'ability': 1}, undo=[ability(1, 'NONE')], percent=50),
}


@test('CALC-02', 'The same for modifiers', 'P1', 'R/f', cases=cases(MODIFIERS))
def modifiers(t, c):
    g, move = begin(t, c)
    predicted = calc.predict(g, move)
    g.snap(5)
    calc.poke(g, *c.undo)
    plain = calc.predict(g, move)
    g.back(5)
    with_it, without = (predicted.critMax, plain.critMax) if c.crit else (predicted.max, plain.max)
    t.check(abs(with_it - without * c.percent / 100) <= 4, f'the modifier makes {c.percent} percent of {without}: {with_it}')
    calc.choose(g)
    calc.same_damage(t, g, move, predicted, crit=c.crit)


@test('CALC-03', 'Badge boost only where the game gives it', 'P1', 'R/f', cases=['outside the Frontier', 'Battle Tower'],
      files=['tools/headless/parties/player_tower.txt'])
def badge_boost(t, name):
    g = t.game('overworld:vanilla+')
    if name == 'Battle Tower':
        from test_harness import legacy_tower
        legacy_tower(t, g)
        g.next_menu('action')
        # Who the opponent is depends on the way to the battle room: make them harmless, and the player's Pokemon first
        calc.poke(g, (battler(0, 6), struct.pack('<H', 999)), (battler(1, 0x0C), struct.pack('<4H', MOVE['MOVE_SPLASH'], 0, 0, 0)),
                  ability(1, 'NONE'), item(1, 'NONE'))
    else:
        g.debug_battle('single', party(mon('SNORLAX', 'ROCK_SLIDE', FAST)), party(mon('SUICUNE', 'SPLASH', SLOW)), rules=0, speed=2)
    move = g.r16(battler(0, 0x0C))
    predicted = calc.predict(g, move)
    g.snap(5)
    for badge in range(8):
        t.check(g.flag(FLAG_BADGE01_GET + badge), f'badge {badge + 1} is there')
        g.flag(FLAG_BADGE01_GET + badge, 0)
    without = calc.predict(g, move)
    g.back(5)
    if name == 'Battle Tower':
        t.equal(predicted, without, 'the prediction with the badges, against the one without')
    else:
        t.equal((predicted.max, without.max), (by_hand(75) + 2, by_hand(75, FAST[1]) + 2), 'the maximum with and without badges, by hand')
    calc.choose(g)
    calc.same_damage(t, g, move, predicted)


TYPES = {
    '4x': case('ROCK_SLIDE', foe='CHARIZARD', effect=calc.SUPER_EFFECTIVE, kind=HIT),
    '1/4x': case('GIGA_DRAIN', foe='SKARMORY', effect=calc.NOT_VERY_EFFECTIVE, kind=HIT),
    'immune by type': case('BODY_SLAM', foe='GENGAR', kind=IMMUNE),
    'Levitate': case('EARTHQUAKE', foe='WEEZING', kind=IMMUNE),
    'Foresight on a Ghost': case('BODY_SLAM FORESIGHT', foe='GENGAR', before=[1], effect=0, kind=HIT),
    'Wonder Guard': case('SURF', foe='SHEDINJA', kind=IMMUNE),
    'Struggle': case('STRUGGLE', foe='GENGAR', effect=0, kind=HIT),
}


@test('CALC-04', 'Type chart', 'P1', 'R/f', cases=cases(TYPES))
def type_chart(t, c):
    g, move = begin(t, c)
    predicted = calc.predict(g, move)
    t.equal(predicted.kind, c.kind, 'kind')
    if c.kind == HIT:
        t.equal(predicted.effectiveness, c.effect, 'effectiveness')
        calc.choose(g)
        calc.same_damage(t, g, move, predicted)
    else:
        flags = harmless(t, g, move)
        t.check(flags & calc.NO_EFFECT, f'the real move has no effect (gMoveResultFlags 0x{flags:02x})')


def harmless(t, g, move):
    """The real move takes no HP from the foe; returns gMoveResultFlags at its end."""
    before = calc.hp(g, 1)
    calc.choose(g)
    calc.start_script(g, 0, move)
    calc.follow(g, (END,))
    t.check(calc.hp(g, 1) >= before, f"the foe's HP does not fall ({before} to {calc.hp(g, 1)})")
    return g.r8('gMoveResultFlags')


SCRIPTED = {  # power: the one the move must have, for the maximum by hand where nothing else changes it
    'Hidden Power Dark 70': case('HIDDEN_POWER', mine={'ivs': [31] * 6}),
    'Hidden Power Fighting 39': case('HIDDEN_POWER', foe='SNORLAX', mine={'ivs': [30, 30, 30, 30, 28, 28]}, effect=calc.SUPER_EFFECTIVE),
    'Return at friendship 0': case('RETURN', 'MACHAMP', mine={'friendship': 0}),
    'Return at friendship 255': case('RETURN', 'MACHAMP', mine={'friendship': 255}, power=102),
    'Frustration': case('FRUSTRATION', 'MACHAMP', mine={'friendship': 0}, power=102),
    'Flail at 1 HP': case('FLAIL', 'MACHAMP', mine={'hp': 1}, power=200),
    'Flail at a quarter': case('FLAIL', 'MACHAMP', mine={'hp': 100}, power=80),
    'Flail at full HP': case('FLAIL', 'MACHAMP', power=20),
    'Eruption at half HP': case('ERUPTION', foe='SNORLAX', mine={'hp': 200}, power=75),
    'Low Kick on Pikachu': case('LOW_KICK', foe='PIKACHU', power=20),
    'Low Kick on Vaporeon': case('LOW_KICK', foe='VAPOREON', power=60),
    'Low Kick on Suicune': case('LOW_KICK', foe='SUICUNE', power=100),
    'Weather Ball in sun': case('WEATHER_BALL', 'MACHAMP', 'STEELIX', do=[weather(SUN)], effect=calc.SUPER_EFFECTIVE),
    'Weather Ball in rain': case('WEATHER_BALL', 'MACHAMP', 'STEELIX', do=[weather(RAIN)], effect=calc.SUPER_EFFECTIVE),
    'Weather Ball in hail': case('WEATHER_BALL', 'MACHAMP', 'SALAMENCE', do=[weather(HAIL)], effect=calc.SUPER_EFFECTIVE),
    'Facade when poisoned': case('FACADE', 'STEELIX', do=[status(0, POISON)], power=140),
    'SmellingSalt on paralysis': case('SMELLING_SALT', 'STEELIX', do=[status(1, PARALYSIS)], power=120),
    'Rollout turn 2 after Defense Curl': case('ROLLOUT DEFENSE_CURL', before=[1], power=60),
    'Fury Cutter on its third use': case('FURY_CUTTER', before=[0, 0], power=40),
    'Stomp on Minimize': case('STOMP SPLASH', 'STEELIX', foe_moves='MINIMIZE', before=[1], power=130),
    'Earthquake on Dig': case('EARTHQUAKE SPLASH', foe_moves='DIG', before=[1], power=200),
    'Surf on Dive': case('SURF SPLASH', foe='SNORLAX', foe_moves='DIVE', before=[1], power=190),
}


@test('CALC-05', 'Moves whose power is set by script', 'P1', 'R/f', cases=cases(SCRIPTED))
def scripted_power(t, c):
    g, predicted = compare(t, c)
    if hasattr(c, 'effect'):
        t.equal(predicted.effectiveness, c.effect, 'effectiveness of the type it takes')
    if hasattr(c, 'power'):
        near(t, predicted.max, c.power)
    if c.name.startswith('Rollout'):
        # The second turn has no menu: the calculator is asked before the turn starts
        calc.follow(g, (END,))
        g.wait32('gBattleMainFunc', 'HandleTurnActionSelectionState|1', 3000)
        predicted = calc.predict(g, MOVE['MOVE_ROLLOUT'])
        near(t, predicted.max, 120)
        calc.same_damage(t, g, MOVE['MOVE_ROLLOUT'], predicted)


def near(t, got, power):
    """Doubling the damage instead of the power moves the maximum a little."""
    want = by_hand(power) + 2
    t.check(abs(got - want) <= 2, f'the maximum is that of power {power}: {got}, by hand {want}')


# --- Moves that don't -------------------------------------------------------

FIXED = {
    'Seismic Toss': case('SEISMIC_TOSS', damage=(100, 100)),
    'Sonic Boom': case('SONIC_BOOM', damage=(20, 20)),
    'Dragon Rage': case('DRAGON_RAGE', damage=(40, 40)),
    'Super Fang': case('SUPER_FANG', damage=(499, 499)),
    'Endeavor': case('ENDEAVOR', mine={'hp': 100}, damage=(899, 899)),
    'Psywave': case('PSYWAVE', damage=(50, 150)),
    'Fissure on a lower level': case('FISSURE', its={'level': 90}, kind=OHKO),
    'Fissure on Sturdy': case('FISSURE', foe='DONPHAN', kind=FAILS),
}


@test('CALC-06', 'Fixed damage and one-hit KOs', 'P1', 'R/f', cases=cases(FIXED))
def fixed_damage(t, c):
    g, move = begin(t, c)
    predicted = calc.predict(g, move)
    if hasattr(c, 'kind'):
        t.equal(predicted.kind, c.kind, 'kind')
        if c.kind == FAILS:
            harmless(t, g, move)
            return
    else:
        t.equal((predicted.kind, predicted.min, predicted.max), (HIT, *c.damage), 'kind, minimum, maximum')
    calc.choose(g)
    calc.start_script(g, 0, move)
    if c.name == 'Psywave':
        t.equal(calc.follow(g, ('Cmd_psywavedamageeffect', END)), 'Cmd_psywavedamageeffect', 'the move comes to its roll')
        g.snap(6)
        real = []
        for roll in range(11):
            g.back(6)
            calc.draw(g, 'Cmd_psywavedamageeffect', seed_for(roll))
            real.append(g.r32('gBattleMoveDamage'))
        t.equal(real, [50 + 10 * roll for roll in range(11)], 'its 11 rolls')
        return
    t.equal(calc.follow(g, ('Cmd_attackanimation', END), {'Cmd_tryKO': seed_for(0)}), 'Cmd_attackanimation', 'the move hits')
    t.equal(g.r32('gBattleMoveDamage'), 999 if c.name.startswith('Fissure') else c.damage[0], 'the real damage')


KINDS = {
    'Toxic': case('TOXIC', kind=STATUS),
    'Volt Absorb': case('THUNDERBOLT', foe='JOLTEON', kind=IMMUNE),
    'Water Absorb': case('SURF', foe='VAPOREON', kind=IMMUNE),
    'Flash Fire': case('FLAMETHROWER', foe='FLAREON', kind=IMMUNE),
    'Soundproof': case('HYPER_VOICE', foe='ELECTRODE', kind=IMMUNE),
    'Damp': case('SELF_DESTRUCT', foe='GOLDUCK', kind=FAILS),
    'Dream Eater on an awake target': case('DREAM_EATER', kind=FAILS),
    'Snore awake': case('SNORE', kind=FAILS),
    'Spit Up with no Stockpile': case('SPIT_UP', kind=FAILS),
    'Counter': case('COUNTER', kind=VARIES),
    'Mirror Coat': case('MIRROR_COAT', kind=VARIES),
    'Bide': case('BIDE', kind=VARIES),
}


@test('CALC-07', 'Result kinds', 'P1', 'R/f', cases=cases(KINDS))
def result_kinds(t, c):
    g, move = begin(t, c)
    t.equal(calc.predict(g, move).kind, c.kind, 'kind')
    if c.kind in (IMMUNE, FAILS):
        calc.poke(g, (battler(1, 0x28), struct.pack('<H', 500)))  # room for an absorbing ability to heal
        harmless(t, g, move)


def two_rolls(first, second):
    """A seed after which Random() & 3 gives FIRST, then SECOND."""
    return next(s for s in range(1 << 16) if following(s) >> 16 & 3 == first and following(s, 2) >> 16 & 3 == second)


MULTI_HIT = {
    'Fury Swipes': case('FURY_SWIPES', 'STEELIX', hits=(2, 5)),
    'Double Kick': case('DOUBLE_KICK', hits=(2, 2)),
    'Twineedle': case('TWINEEDLE', hits=(2, 2)),
    'Triple Kick': case('TRIPLE_KICK', hits=(3, 3)),
    'Beat Up': case('BEAT_UP', hits=(3, 3)),
}


@test('CALC-08', 'Multi-hit moves', 'P2', 'R/f', cases=cases(MULTI_HIT))
def multi_hit(t, c):
    """The fewest hits at the lowest roll add up to the calculator's minimum, the most at the highest to its maximum."""
    g = t.game('overworld:vanilla+')
    team = [mon(c.me, c.moves, FAST)]
    if c.name == 'Beat Up':  # one that fainted and one with a status problem don't take part
        team += [mon('TAUROS', 'SPLASH', FAST), mon('MACHAMP', 'SPLASH', FAST, hp=0), mon('GENGAR', 'SPLASH', FAST, status=BURN),
                 mon('ONIX', 'SPLASH', FAST)]
    g.debug_battle('single', party(*team), party(mon(c.foe, 'SPLASH', SLOW)), speed=2)
    move = MOVE['MOVE_' + c.moves]
    predicted = calc.predict(g, move)
    t.equal((predicted.kind, predicted.minHits, predicted.maxHits, predicted.hasCrit), (HIT, *c.hits, 0), 'kind, fewest and most hits, critical hits')
    calc.choose(g)
    calc.start_script(g, 0, move)
    g.snap(6)
    for count, roll, want, what in ((c.hits[0], 15, predicted.min, 'minimum'), (c.hits[1], 0, predicted.max, 'maximum')):
        g.back(6)
        hits = []
        calc.follow(g, (END,), {ROLL: seed_for(roll), 'Cmd_setmultihitcounter': two_rolls(3, 3) if count == 5 else two_rolls(0, 0)}, hits)
        t.equal(len(hits), count, f'real hits, for the {what}')
        t.equal(sum(hits), want, f'real hits {hits}: their sum, against the {what}')
        if c.name not in ('Triple Kick', 'Beat Up'):
            t.check(all(predicted.min / c.hits[0] <= hit <= predicted.max / c.hits[1] for hit in hits), f'each of {hits} lies in the range of one hit')


@test('CALC-09', 'Bench Pokemon and doubles', 'P2', 'R/f', cases=['attacker on the bench', 'defender on the bench', 'spread move, two foes', 'spread move, one foe'])
def bench_and_doubles(t, name):
    g = t.game('overworld:vanilla+')
    slide = MOVE['MOVE_ROCK_SLIDE']
    lead, wall = mon('SNORLAX', 'ROCK_SLIDE EARTHQUAKE', FAST), mon('SUICUNE', 'SPLASH', SLOW)
    if name == 'attacker on the bench':
        other = mon('GOLEM', 'ROCK_SLIDE', (400, 280, 150, 390, 300, 150), item='CHOICE_BAND')
        g.debug_battle('single', party(lead, other), party(wall), speed=2)
        predicted = calc.predict(g, slide, attacker=calc.BENCH, attacker_slot=1)
        g.take_action(0, 'POKEMON')
        g.next_menu('party')
        g.send_out(1)
        g.next_menu('action')
        t.equal(g.r16('gBattlerPartyIndexes'), 1, 'the Pokemon that is out now')
    elif name == 'defender on the bench':
        g.debug_battle('single', party(lead), party(mon('MAGIKARP', 'SPLASH', (1, 10, 10, 10, 10, 10)), wall), speed=2)
        predicted = calc.predict(g, slide, target=calc.BENCH, target_slot=1)
        calc.choose(g, 1)
        g.next_menu('action')
        t.equal(g.r16('gBattlerPartyIndexes+2'), 1, 'the foe that is out now')
    else:
        # In a debug double battle the foes are slots 0 and 3
        weak = mon('SUICUNE', 'SPLASH', (1, 10, 10, 60, 10, 10))
        foes = wall + bytes(200) + (wall if name.endswith('two foes') else weak)
        g.debug_battle('double', party(lead, mon('STARMIE', 'SPLASH', FAST[:3] + (300,) + FAST[4:])), (foes.ljust(600, b'\0'), 4), speed=2)
        t.equal([g.r16(battler(n)) for n in (1, 3)], [calc.make_party.SPECIES['SPECIES_SUICUNE']] * 2, 'the foes')
        full = by_hand(75) + 2
        if name.endswith('one foe'):
            halved = calc.predict(g, slide)
            calc.choose(g, 0)
            calc.choose(g, 0)
            g.next_menu('action')
            t.equal(g.r8('gAbsentBattlerFlags'), 0x08, 'the second foe is gone')
            t.check(abs(halved.max - full / 2) <= 2, f'while both were there the maximum was half: {halved.max} of {full}')
        predicted = calc.predict(g, slide)
        want = full if name.endswith('one foe') else full / 2
        t.check(abs(predicted.max - want) <= 2, f'the maximum: {predicted.max}, by hand {want}')
    calc.choose(g, 0)
    if 'spread' in name:
        calc.choose(g, 0)  # the partner's Splash
    calc.same_damage(t, g, slide, predicted)


@test('CALC-10', 'The calculator leaves no trace', 'P0', 'R/q')
def no_trace(t, _):
    moves = ('TACKLE THUNDERBOLT SURF EXPLOSION HIDDEN_POWER WEATHER_BALL ROLLOUT TRIPLE_KICK MAGNITUDE FISSURE BEAT_UP FLAMETHROWER').split()
    g = t.game('overworld:vanilla+')
    g.debug_battle('single', party(mon('SNORLAX', 'TACKLE', FAST), mon('RAICHU', 'THUNDERBOLT', FAST)), party(mon('JOLTEON', 'SPLASH', SLOW)))
    g.run(30)
    generator = 'gRngValue', 'gRng2Value', 'sRandCount'
    draws = [g.rd(name, g.rom.size(name)) for name in generator]
    flags = f'0x{g.r32("*gBattleResources+4"):x}'
    written = {'gCurrentMove': (2, 33), 'gBattlerAttacker': (1, 1), 'gBattlerTarget': (1, 0), 'gBattleMovePower': (2, 77), 'gCritMultiplier': (1, 2),
               'gLastUsedAbility': (1, ABILITY['ABILITY_SHADOW_TAG']), flags: (4, 5)}  # 5: with Flash Fire's bit, which a bench Pokemon loses
    for attacker in (0, calc.BENCH):
        calc.load(g, attacker=attacker, attacker_slot=attacker and 1)
        for address, (size, value) in written.items():
            g.wr(address, value.to_bytes(size, 'little'))
        for name in moves:
            result = calc.ask(g, MOVE['MOVE_' + name])
            if name == 'THUNDERBOLT':
                t.equal(result.kind, IMMUNE, 'Thunderbolt into Volt Absorb')
            for address, (size, value) in written.items():
                t.equal(int.from_bytes(g.rd(address, size), 'little'), value, f'{"the resource flags" if address == flags else address} after {name}')
    t.equal([g.rd(name, g.rom.size(name)) for name in generator], draws, 'gRngValue, gRng2Value, sRandCount')


@test('XF-04', 'Brick Break through Reflect: predicted equals real', 'P2', 'R/f', xfail='BUG-04')
def brick_break(t, _):
    g, move = begin(t, case('BRICK_BREAK SPLASH', 'STEELIX', foe_moves='REFLECT', before=[1]))
    t.check(g.r16('gSideStatuses+2') & REFLECT, 'Reflect is up on the foe\'s side')
    predicted = calc.predict(g, move)
    t.equal(predicted.kind, HIT, 'the calculator says it hits')
    calc.choose(g)
    calc.start_script(g, 0, move)
    calc.follow(g, (ROLL,), {calc.CRIT: seed_for(1)})
    real = g.r32('gBattleMoveDamage')
    t.check(real == predicted.max or abs(real - 2 * predicted.max) <= 4, f'the real maximum is the predicted one or twice that: {real}, {predicted.max}')
    t.known_bug(real == predicted.max, f'damage before the roll: predicted {predicted.max}, real {real}')
