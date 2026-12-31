"""Battle Tower, Dome, Palace and Arena: whole rounds through the lobby (section 8.7 of the spec)."""
import struct

import mon
import sav
from drivers.arena import Arena
from drivers.dome import OPPONENT_INFO, TOURNEY_TREE, Dome
from drivers.lobby import CHOSEN_PARTNER, GO_ON_MENU, GO_ON_NO_RECORD_MENU, LOST, ROUND_LOST, TEMP_STATUS, TOURNEY_MENU, TOURNEY_NO_RECORD_MENU, WON, YES_NO_MENU
from drivers.palace import Palace
from drivers.tower import Tower
from registry import test

PART = 6
LOBBY_REPORTER = 0x396  # FLAG_HIDE_BATTLE_TOWER_REPORTER: the Tower's lobby sets or clears it when it loads
FILES = ['tools/headless/parties/fac_*.txt']


def round_of(t, driver, mode, points, level=50, party='fac_strong'):
    """A won round from streak 0, and the round-end set. POINTS: what section 7.7 says it pays."""
    f = driver(t.game(f'lobby:{driver.NAME}'))
    f.enter(mode, level, party)
    t.check(f.finish_round(), 'the round is won')
    t.equal(f.outcomes, [WON] * f.info.battles, 'outcomes of the battles')
    return f, f.check_round_end(t, points)


STATISTICS, FLAGS, VARS = 0x159C, 0x1270, 0x139C  # from *gSaveBlock1Ptr


def progress(f, save=None):
    """What the game remembers outside the Frontier's fields, now or in a save file: {name: values}. The temporary vars (0x4000 to 0x400F) read as 0."""
    if save:
        save = sav.Save(save)
    sb2, sb1 = (save.block(name) if save else f.g.rd(f'*gSaveBlock{name[2]}Ptr', size) for name, size in (('SB2', 0xB0), ('SB1', 0x1700)))
    key = struct.unpack_from('<I', sb2, 0xAC)[0]
    return {'game statistics': [v ^ key for v in struct.unpack_from('<64I', sb1, STATISTICS)],
            'flags': [sb1[FLAGS + i // 8] >> i % 8 & 1 for i in range(8 * (VARS - FLAGS))],
            'vars': [0] * 0x10 + list(struct.unpack_from('<240H', sb1, VARS + 0x20))}


def check_progress(t, f, before, save, saves=0):
    """After a REST and CONTINUE. BEFORE: progress() at the menu where the REST was taken. SAVES: how many the game counts for it."""
    before['game statistics'][0] += saves
    for where, now in ('in the save file', progress(f, save)), ('after CONTINUE', progress(f)):
        changed = {name: [(i, old, new) for i, (old, new) in enumerate(zip(before[name], now[name])) if old != new] for name in before}
        if where == 'after CONTINUE':  # a lobby decides on loading whether the reporter is there, and draws who else is (0x4010 to 0x401F: their looks)
            changed['flags'] = [c for c in changed['flags'] if c[0] != LOBBY_REPORTER]
            changed['vars'] = [c for c in changed['vars'] if c[0] >= 0x20]
        for name in before:
            t.record(now[name])
            t.equal(changed[name], [], f'{name} (number, before, now) {where}')


def rest_and_continue(t, f, points, wins=2, also=None):
    """Wins, REST, power off, CONTINUE: everything is as it was; then the round ends as any other. ALSO(f): more to compare."""
    f.enter('singles')
    for _ in range(wins):
        t.equal(f.next_battle(), WON, 'outcome')
    t.require(f.to_menu(), 'the menu between battles opens')
    before, extra, remembered = f.snapshot(), also and also(f), progress(f)
    t.equal((before.battle, before.status), (wins, 1), 'battle number and status before the REST')
    save = f.rest()
    saved = f.snapshot(save, before.mode, before.level)
    f.resume(save)
    after = f.snapshot()
    t.equal(f.statuses, [2, 1], 'challenge status after CONTINUE')
    for name in ('mode', 'level', 'battle', 'streak', 'trainers', 'selected', 'points', 'active'):
        t.equal(getattr(after, name), getattr(before, name), f'{name} after CONTINUE')
        t.equal(getattr(saved, name), getattr(before, name), f'{name} in the save file')
    check_progress(t, f, remembered, save)
    if also:
        t.equal(also(f), extra, 'the rest after CONTINUE')
    t.check(f.finish_round(), 'the round is won')
    t.equal(f.outcomes, [WON] * f.info.battles, 'outcomes of the battles')
    f.check_round_end(t, points)


# --- Battle Tower ------------------------------------------------------------

@test('TWR-01', 'Tower singles round', 'P0', 'R/q')
def tower_singles(t, case):
    f, _ = round_of(t, Tower, 'singles', 1)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xCE0'), 7, 'streak at 0xCE0')
    t.check(f.g.r32('*gSaveBlock2Ptr+0xCDC') & 1, 'active bit 0')


@test('TWR-02', 'Tower doubles round', 'P0', 'R/q')
def tower_doubles(t, case):
    f, _ = round_of(t, Tower, 'doubles', 2)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xCE4'), 7, 'streak at 0xCE4')
    t.check(f.g.r32('*gSaveBlock2Ptr+0xCDC') & 1 << 14, 'active bit 14')


@test('TWR-03', 'Tower multi round with an NPC partner', 'P0', 'R/q')
def tower_multi(t, case):
    f = Tower(t.game('lobby:tower'))
    f.enter('multi')
    for number in range(1, 8):
        t.equal(f.next_battle(), WON, f'outcome of battle {number}')
        t.check(f.g.flag(CHOSEN_PARTNER), f'flag 0x152 (a partner was chosen) after battle {number}')
    t.check(f.finish_round(), 'the round is won')
    f.check_round_end(t, 3)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xCE8'), 7, 'streak at 0xCE8')
    t.check(f.g.r32('*gSaveBlock2Ptr+0xCDC') & 1 << 16, 'active bit 16')


def level_100_party(g):
    """The OFFENSE team at level 100, from box 1 of the PC, with the strong party's stats: (bytes, count)."""
    for i in range(6):
        g.call('BoxMonToMon', g.r32('gPokemonStoragePtr') + 4 + 80 * (6 + i), g.rom.addr('gPlayerParty') + 100 * i)
    data = bytearray(g.rd('gPlayerParty', 600))
    for i in range(6):
        struct.pack_into('<7H', data, 100 * i + 0x56, 900, 900, *[700] * 5)
    return bytes(data), 6


@test('TWR-04', 'Open level', 'P2', 'R/f')
def tower_open(t, case):
    f = Tower(t.game('lobby:tower'))
    party = level_100_party(f.g)
    t.equal([(m.level, m.valid) for m in mon.decode(party[0])], [(100, True)] * 6, 'levels of the party')
    f.enter('singles', 100, party)
    t.equal(f.g.r8('*gSaveBlock2Ptr+0xCA9') & 3, 1, 'level mode during the challenge')
    t.check(f.finish_round(), 'the round is won')
    f.check_round_end(t, 1)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xCE2'), 7, 'streak at 0xCE2')
    t.check(f.g.r32('*gSaveBlock2Ptr+0xCDC') & 2, 'active bit 1')


def lose(g):
    """At an action menu of a single battle: nobody else can fight, and this one falls at the first hit."""
    active, mon_0 = g.r16('gBattlerPartyIndexes'), g.rom.addr('gBattleMons')
    for slot in range(g.r8('gPlayerPartyCount')):
        if slot != active:
            g.w16(g.rom.addr('gPlayerParty') + 100 * slot + 0x56, 0)
    g.w16(mon_0 + 0x28, 1)
    for stat in (0x02, 0x06, 0x08):  # Attack, Speed, Sp. Atk
        g.w16(mon_0 + stat, 1)


@test('TWR-05', 'Losing ends the streak', 'P1', 'R/f')
def tower_lost(t, case):
    f = Tower(t.game('lobby:tower'))
    g = f.g
    f.enter('singles')
    t.equal([f.next_battle(), f.next_battle()], [WON, WON], 'the first two battles')
    t.require(f.to_battle(), 'the third battle starts')
    t.check(f.snapshot().active, 'the active bit is set during the challenge')
    g.set_speed(2)
    t.equal(g.play(at_action=lambda battler: lose(g)), LOST, 'outcome of the third battle')
    t.check(not f.finish_round(), 'the round is lost')
    t.require(f.over(), f'the round is over (statuses {f.statuses})')
    t.equal(f.statuses[-2:], [ROUND_LOST, 0], 'the last challenge statuses')
    t.equal(g.var(TEMP_STATUS), 0xFF, 'VAR_TEMP_0')
    for where, end in (('in the game', f.snapshot()), ('in the save file', f.snapshot(g.sav()))):
        t.equal((end.status, end.active), (0, False), f'status and active bit {where}')
        t.check(end.record >= f.start.record, f'record {where}: {end.record}, before {f.start.record}')
        t.equal(end.points, f.start.points, f'Battle Points {where}')


@test('TWR-06', 'REST and continue', 'P0', 'R/q')
def tower_rest(t, case):
    rest_and_continue(t, Tower(t.game('lobby:tower')), 1)


@test('TWR-07', 'RECORD between battles', 'P1', 'R/f')
def tower_record(t, case):
    f = Tower(t.game('lobby:tower'))
    g = f.g
    f.enter('singles')
    t.equal(f.next_battle(), WON, 'outcome')
    t.require(f.to_menu(), 'the menu between battles opens')
    t.equal(g.multichoice(), GO_ON_MENU, 'the menu')
    t.equal(g.r8('*gSaveBlock2Ptr+0xCA9') & 8, 0, 'recording disabled, before')
    g.choose(GO_ON_MENU, 1)
    g.read_text(lambda: g.multichoice() == YES_NO_MENU, 1200)
    g.wait_multichoice(YES_NO_MENU)
    t.equal(g.menu_cursor(), 1, 'the prompt starts on NO')
    g.choose(YES_NO_MENU, 0)
    g.read_text(lambda: g.multichoice() is not None, 3000)
    t.equal(g.multichoice(), GO_ON_NO_RECORD_MENU, 'the menu after recording')
    t.equal(g.r8('*gSaveBlock2Ptr+0xCA9') & 8, 8, 'recording disabled, after')
    sector = g.sav()[31 * 0x1000:]
    t.equal(int.from_bytes(sector[:4], 'little'), 0xB39D, 'start of sector 31')
    t.check(len(set(sector[4:0xF80])) > 16, 'sector 31 holds data')


@test('TWR-08', 'A second round continues the streak', 'P2', 'R/f')
def tower_second_round(t, case):
    f, _ = round_of(t, Tower, 'singles', 1)
    f.enter('singles')
    t.equal((f.start.streak, f.start.points), (7, 1), 'streak and Battle Points at the start of the second round')
    t.check(f.finish_round(), 'the second round is won')
    end = f.check_round_end(t, f.g.rom.read('sBattlePointAwards')[28])  # its second row
    t.equal((end.streak, end.record), (14, 14), 'streak and record')


# --- Battle Dome -------------------------------------------------------------

def dome_flags(f):
    """SB2+0xD08: attempted and won, by mode and level."""
    return f.g.r8('*gSaveBlock2Ptr+0xD08')


@test('DOM-01', 'Dome singles tournament', 'P0', 'R/q')
def dome_singles(t, case):
    f, _ = round_of(t, Dome, 'singles', 1)
    t.equal((f.g.r16('*gSaveBlock2Ptr+0xD0C'), f.g.r16('*gSaveBlock2Ptr+0xD1C')), (1, 1), 'streak at 0xD0C, championships at 0xD1C')
    t.equal(dome_flags(f), 0x05, 'attempted and won: singles, LV 50')


@test('DOM-02', 'Dome doubles tournament', 'P1', 'R/f')
def dome_doubles(t, case):
    f, _ = round_of(t, Dome, 'doubles', 1)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xD10'), 1, 'streak at 0xD10')
    t.equal(dome_flags(f), 0x50, 'attempted and won: doubles, LV 50')


@test('DOM-03', 'Dome REST and continue', 'P1', 'R/f')
def dome_rest(t, case):
    rest_and_continue(t, Dome(t.game('lobby:dome')), 1, wins=1, also=lambda f: f.g.rd('*gSaveBlock2Ptr+0xD24', 64))


@test('DOM-04', 'Dome info screens', 'P2', 'R/f')
def dome_screens(t, case):
    f = Dome(t.game('lobby:dome'))
    f.enter('singles')
    for menu in (TOURNEY_NO_RECORD_MENU, TOURNEY_MENU):
        t.require(f.to_menu(), 'the menu before a battle opens')
        t.equal(f.g.multichoice(), menu, 'the menu')
        f.look(OPPONENT_INFO, check=f'OPPONENT INFO from menu {menu}')
        f.look(TOURNEY_TREE, check=f'TOURNEY TREE from menu {menu}')
        t.equal(f.next_battle(), WON, 'the battle after it')


# --- Battle Palace -----------------------------------------------------------

@test('PAL-01', 'Palace singles round', 'P0', 'R/q')
def palace_singles(t, case):
    f, _ = round_of(t, Palace, 'singles', 4)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xDC8'), 7, 'streak at 0xDC8')
    t.check(f.g.r32('*gSaveBlock2Ptr+0xCDC') & 1 << 4, 'active bit 4')


@test('PAL-02', 'Palace doubles round', 'P1', 'R/f')
def palace_doubles(t, case):
    f, _ = round_of(t, Palace, 'doubles', 5)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xDCC'), 7, 'streak at 0xDCC')
    t.check(f.g.r32('*gSaveBlock2Ptr+0xCDC') & 1 << 22, 'active bit 22')


@test('PAL-03', 'Palace REST and continue', 'P1', 'R/f')
def palace_rest(t, case):
    rest_and_continue(t, Palace(t.game('lobby:palace')), 4)


@test('PAL-04', 'Palace has no move menu, so no preview', 'P2', 'R/f')
def palace_menus(t, case):
    g = t.game('first:palace:singles')
    action, move = (g.rom.fn(name) for name in ('HandleInputChooseAction@battle_controller_player.o', 'HandleInputChooseMove'))
    seen, preview, turns, start = set(), False, 0, g.frames()
    g.set_speed(2)
    while g.r8('gMain+0x439') & 2:
        t.require(g.frame - start < 30000, 'the battle ends')
        now = g.battler_function(0)
        seen.add(now)
        preview |= g.r8('sShown') != 0
        if now == action:
            turns += 1
            if turns == 1:
                g.run(20)
                g.open_info(check='L+R opens the info screen at the action menu')
                g.close_info()
                g.wait_until(lambda: g.battler_function(0) == action, 300, what='the action menu again')
            for n in range(400):  # not take_action: it doesn't look at every frame
                if g.battler_function(0) != action:
                    break
                g.run(1, 'A' if 20 <= n and n % 20 < 4 else '')
        else:
            g.run(1, 'A' if g.frame % 48 < 4 else '')
    t.check(turns > 1, f'{turns} action menus')
    t.check(move not in seen, 'the move menu never opens')
    t.check(not preview, 'the damage preview is never shown')
    t.equal(g.r8('gBattleOutcome'), WON, 'outcome')


# --- Battle Arena ------------------------------------------------------------

@test('ARE-01', 'Arena round', 'P0', 'R/q')
def arena_round(t, case):
    f, _ = round_of(t, Arena, 'singles', 1)
    t.equal(f.g.r16('*gSaveBlock2Ptr+0xDDA'), 7, 'streak at 0xDDA')
    t.check(f.g.r32('*gSaveBlock2Ptr+0xCDC') & 1 << 6, 'active bit 6')


@test('ARE-02', 'A judged bout', 'P1', 'R/f', cases=[('1x', 0), ('3x', 2)])
def arena_judges(t, speed):
    f = Arena(t.game('lobby:arena'))
    f.enter('singles', party='fac_weak')
    t.require(f.to_battle(), 'the first battle starts')
    f.g.set_speed(speed)
    outcome, bouts = f.fight_watching()
    t.record(bouts)
    judged = [i for i, bout in enumerate(bouts[:-1]) if bout['judged']]
    t.require(judged, f'the judges decide a bout before the last: {bouts}')
    for i in judged:
        t.equal(bouts[i]['turns'], 3, f'turns of bout {i + 1}, which the judges decided')
        t.equal(sum(a != b for a, b in zip(bouts[i]['pair'], bouts[i + 1]['pair'])), 1, f'Pokemon replaced after bout {i + 1}')
    if outcome == WON:
        t.check(f.to_menu(), 'the challenge goes on after a win')
        t.equal(f.snapshot().streak, 1, 'streak after a win')
    else:
        t.check(not f.finish_round() and ROUND_LOST in f.statuses, f'the round is lost (outcome {outcome})')
        t.check(not f.snapshot().active, 'the active bit is clear after a loss')


@test('ARE-03', 'Arena REST and continue', 'P1', 'R/f')
def arena_rest(t, case):
    rest_and_continue(t, Arena(t.game('lobby:arena')), 1)
