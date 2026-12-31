"""Battle Tower, Dome, Palace and Arena: whole rounds through the lobby (section 8.7 of the spec)."""
from drivers.lobby import WON
from drivers.tower import Tower
from registry import test

PART = 6
FILES = ['tools/headless/parties/fac_*.txt']


def round_of(t, driver, mode, points, level=50, party='fac_strong'):
    """A won round from streak 0, and the round-end set. POINTS: what section 7.7 says it pays."""
    f = driver(t.game(f'lobby:{driver.NAME}'))
    f.enter(mode, level, party)
    t.check(f.finish_round(), 'the round is won')
    t.equal(f.outcomes, [WON] * f.info.battles, 'outcomes of the battles')
    return f, f.check_round_end(t, points)


def rest_and_continue(t, f, points, wins=2, also=None):
    """Wins, REST, power off, CONTINUE: everything is as it was; then the round ends as any other. ALSO(f): more to compare."""
    f.enter('singles')
    for _ in range(wins):
        t.equal(f.next_battle(), WON, 'outcome')
    t.require(f.to_menu(), 'the menu between battles opens')
    before, extra = f.snapshot(), also and also(f)
    t.equal((before.battle, before.status), (wins, 1), 'battle number and status before the REST')
    save = f.rest()
    saved = f.snapshot(save, before.mode, before.level)
    f.resume(save)
    after = f.snapshot()
    t.equal(f.statuses, [2, 1], 'challenge status after CONTINUE')
    for name in ('mode', 'level', 'battle', 'streak', 'trainers', 'selected', 'points', 'active'):
        t.equal(getattr(after, name), getattr(before, name), f'{name} after CONTINUE')
        t.equal(getattr(saved, name), getattr(before, name), f'{name} in the save file')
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


@test('TWR-06', 'REST and continue', 'P0', 'R/q')
def tower_rest(t, _):
    rest_and_continue(t, Tower(t.game('lobby:tower')), 1)
