"""The damage calculator, asked with stub calls, and the same move played for real with chosen random numbers (section 7.10)."""
import struct
from collections import namedtuple

import make_party
from battle import seed_for
from errors import Stuck
from mon import Mon

HIT, STATUS, IMMUNE, FAILS, VARIES, OHKO = range(6)  # enum of include/battle_info_damage.h
SUPER_EFFECTIVE, NOT_VERY_EFFECTIVE, NO_EFFECT = 0x02, 0x04, 0x01 | 0x08 | 0x20  # MOVE_RESULT_*
Result = namedtuple('Result', 'kind effectiveness hasCrit cantKO minHits maxHits min max critMin critMax')
SCRATCH = 0x0203F900  # behind the call stub: two DamageCalcMon, a DamageCalcResult
BENCH = 4  # MAX_BATTLERS_COUNT: "not in battle"
ACCURACY, CRIT, ROLL, END = 'Cmd_accuracycheck', 'Cmd_critcalc', 'Cmd_adjustnormaldamage', 'Cmd_end'

ALWAYS = {ACCURACY: seed_for(0), CRIT: seed_for(1)}  # hits, and no critical hit, unless a test says otherwise

# Pokemon of the battles: hard hitting and first, or slow and hard to knock out
FAST, SLOW = (400, 300, 150, 400, 300, 150), (999, 200, 150, 50, 200, 150)
MOVE, ITEM, ABILITY = make_party.MOVES, make_party.ITEMS, make_party.constants('abilities.h', 'ABILITY_')
STAGES = ('hp', 'atk', 'def', 'spe', 'spa', 'spd', 'acc', 'eva')


def mon(species, moves, stats, level=100, item='NONE', **fields):
    """100 bytes of a party Pokemon. FIELDS: anything lib/mon.py's Mon has (ivs, evs, ability, friendship, hp, ...)."""
    made = Mon(make_party.pokemon(species, level, moves.split(), stats, item))
    for name, value in fields.items():
        setattr(made, name, value)
    return bytes(made)


def party(*mons):
    """What debug_battle takes."""
    return b''.join(mons).ljust(600, b'\0'), len(mons)


def by_hand(power, attack=FAST[1] * 110 // 100):
    """CalculateBaseDamage without its last + 2, for level 100 against 150 in defense. In a debug battle the badges add 10 percent."""
    return 42 * power * attack // SLOW[2] // 50


def battler(number, offset=0):
    """Where a field of gBattleMons[number] is."""
    return f'gBattleMons+0x{0x58 * number + offset:x}'


def stage(number, stat, value):
    return battler(number, 0x18 + STAGES.index(stat)), struct.pack('B', 6 + value)


def status(number, value):
    return battler(number, 0x4C), struct.pack('<I', value)


def poke(g, *writes):
    for address, data in writes:
        g.wr(address, data)


def hp(g, number):
    return g.r16(battler(number, 0x28))


# --- The calculator ---------------------------------------------------------

def load(g, attacker=0, target=1, attacker_slot=0, target_slot=0):
    """DamageCalc_InitMon for both. For a Pokemon that is not in battle give BENCH and its party slot."""
    for i, (number, slot) in enumerate(((attacker, attacker_slot), (target, target_slot))):
        side = number & 1 if number < BENCH else i
        g.call('DamageCalc_InitMon', SCRATCH + 0x60 * i, 'gEnemyParty' if side else 'gPlayerParty', slot, side, number)


def ask(g, move):
    """DamageCalc_Move's answer for the two that are loaded."""
    g.call('DamageCalc_Move', SCRATCH, SCRATCH + 0x60, move, SCRATCH + 0xC0)
    return Result(*struct.unpack('<6B2x4i', g.rd(SCRATCH + 0xC0, 24)))


def predict(g, move, **who):
    """What the calculator says now, without the frames that asking takes. WHO: as for load."""
    g.snap(7)
    load(g, **who)
    result = ask(g, move)
    g.back(7)
    return result


# --- The real move ----------------------------------------------------------

def command(g):
    """The battle script command that runs next. At 1x, one runs in each frame."""
    if not hasattr(g, 'commands'):
        table = g.rom.words('gBattleScriptingCommandsTable', g.rom.size('gBattleScriptingCommandsTable') // 4)
        g.commands = [g.rom.at(address) for address in table]
    return g.commands[g.r8('*gBattlescriptCurrInstr')]


def draw(g, name, seed):
    """Runs the command NAME, which is next, with gRngValue at SEED. Nothing else can draw in between."""
    g.run_to(name, 300)  # a message may be on its way out before it
    g.w32('gRngValue', seed)
    g.run(1)


def choose(g, slot=0, target=None):
    """Takes a move at the action menu, at 1x: at 3x its script would be on its way before the press ends."""
    g.set_speed(0)
    g.attack(slot, target)


def start_script(g, number, move):
    """After the choices: until this battler's own move script is about to begin."""
    for _ in range(8):
        g.run_to('HandleAction_UseMove', 600)
        g.run(1)
        if g.r8('gBattlerAttacker') == number:
            if g.r16('gCurrentMove') != move:
                raise Stuck(f'battler {number} uses move {g.r16("gCurrentMove")}, not {move}')
            return
    raise Stuck(f'battler {number} never moved')


def follow(g, stops, rolls=None, seen=None, max=4000):
    """Runs the script until a command of STOPS is next. ROLLS: {command: seed}. SEEN: collects the damage of each hit."""
    rolls, before, still = {**ALWAYS, **(rolls or {})}, None, 0
    for _ in range(max):
        name = command(g)
        before, still = name, still + 1 if name == before else 0
        if name in stops:
            return name
        if name in rolls:
            draw(g, name, rolls[name])
            if name == ROLL and seen is not None:
                seen.append(g.r32('gBattleMoveDamage'))
        else:
            g.run(1, 'A' if still > 60 and still % 24 < 4 and g.text_wait() else '')
    raise Stuck(f'the move script never came to {stops}')


def play_turn(g, move, slot=0, rolls=None):
    """A whole turn whose first mover is the player's battler 0; ends at the next action menu."""
    choose(g, slot)
    start_script(g, 0, move)
    follow(g, (END,), rolls)
    g.next_menu('action')


def same_damage(t, g, move, predicted, number=0, crit=False):
    """The move, chosen already, does what was PREDICTED: the maximum, all 16 rolls, the minimum, the effectiveness."""
    t.equal(predicted.kind, HIT, 'the calculator says it hits')
    start_script(g, number, move)
    where = follow(g, (ROLL, END), {CRIT: seed_for(0 if crit else 1)})
    t.require(where == ROLL, 'the move comes to its random roll')
    low, high = (predicted.critMin, predicted.critMax) if crit else (predicted.min, predicted.max)
    t.equal(g.r32('gBattleMoveDamage'), high, 'damage before the roll, against the calculator\'s maximum')
    flags = g.r8('gMoveResultFlags')
    t.equal(flags & (SUPER_EFFECTIVE | NOT_VERY_EFFECTIVE), predicted.effectiveness, 'effectiveness')
    t.equal(flags & NO_EFFECT, 0, 'flags of a miss or an immunity')
    g.snap(6)
    real = []
    for roll in range(16):
        g.back(6)
        draw(g, ROLL, seed_for(roll))
        real.append(g.r32('gBattleMoveDamage'))
    t.equal(real, [max(1, high * (100 - roll) // 100) for roll in range(16)], 'the 16 rolls')
    t.equal(min(real), low, 'the smallest roll, against the calculator\'s minimum')
