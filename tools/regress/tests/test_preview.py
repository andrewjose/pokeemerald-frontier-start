"""PRV: the damage forecast on the HP bars while a move is picked (section 8.5)."""
from drivers import calculator as calc
from drivers.calculator import FAST, MOVE, SLOW, mon, party
from private import Struct
from registry import test

PART = 4
FILES = ['include/constants/abilities.h']

OPTIONS, PREVIEW_OFF = '*gSaveBlock2Ptr+0x15', 0x10
MOVE_MENU, TARGET_MENU = 'HandleInputChooseMove', 'HandleInputChooseTarget'
BAR = 48  # pixels
EMPTY, ROLL = (5, 6), (3, 2)  # palette colors of the bar's two pixel rows
WALL = (300, 200, 150, 50, 200, 150)  # 140 damage from FAST's Rock Slide takes 22 of the 48 pixels, 119 takes 19


class Bar:
    """One battler's HP bar: sBars[number] and what is drawn."""

    def __init__(self, g, number):
        self.g, self.number, self.table = g, number, Struct(g, 'battle_damage_preview')

    def __getattr__(self, field):
        return self.g.r8(self.table.at(field, 0xC8 * self.number))

    def saved(self):
        return self.g.rd(self.table.at('saved', 0xC8 * self.number), 192)

    def tiles(self):
        """The bar's six tiles, found through the health box's sprite."""
        sprites = self.g.rom.addr('gSprites')
        box = self.g.r8(self.g.rom.addr('gHealthboxSpriteIds') + self.number)
        bar = self.g.r16(sprites + 0x44 * box + 0x38)  # hMain_HealthBarSpriteId
        return self.g.rd(0x06010000 + ((self.g.r16(sprites + 0x44 * bar + 4) & 0x3FF) + 2) * 32, 192)


def pixels(tiles):
    """(top, bottom) color of each of the 48 columns: pixel rows 3 and 4 of the tiles."""
    at = lambda x, row: tiles[x // 8 * 32 + row * 4 + x % 8 // 2] >> 4 * (x & 1) & 15  # noqa: E731
    return [(at(x, 3), at(x, 4)) for x in range(BAR)]


def px(hp, most):
    """CalcBarFilledPixels: at least one while there is any HP."""
    return max(1, hp * BAR // most) if hp > 0 else 0


def fight(t, moves, foe=None, me='SNORLAX', stats=FAST, kind='single', partner_moves='SPLASH'):
    """A battle at its first action menu. In a double one the foes are slots 0 and 3."""
    g = t.game('overworld:vanilla+')
    foe = foe or mon('SUICUNE', 'SPLASH', WALL)
    team = [mon(me, moves, stats)]
    if kind == 'double':
        team, foes = team + [mon('STARMIE', partner_moves, SLOW)], (foe + bytes(200) + foe).ljust(600, b'\0')
        g.debug_battle(kind, party(*team), (foes, 4))
    else:
        g.debug_battle(kind, party(*team), party(foe))
    g.run(30)
    return g


def pick(g, slot=0):
    """FIGHT, and the cursor on a move."""
    g.take_action(g.next_menu('action'))
    g.next_menu('move', 600)
    g.grid_cursor('gMoveSelectionCursor', 0, slot)


def wait_forecast(g):
    g.wait8('sForecastDrawn', 1, 120, check='the forecast is drawn')


def quiet(t, g, bars, frames):
    """In that time none of the bars is active and none changes."""
    before = [bar.tiles() for bar in bars]
    for n in range(frames):
        g.run(1)
        for bar, tiles in zip(bars, before):
            if bar.active or bar.tiles() != tiles:
                t.check(False, f'frame {n}: the bar of battler {bar.number} is {"active" if bar.active else "drawn over"}')
                return
    t.check(True, f'{len(bars)} bars stay as they are for {frames} frames')


# --- What it shows ----------------------------------------------------------

@test('PRV-01', "Forecast numbers are the calculator's", 'P0', 'R/q')
def numbers(t, _):
    g = fight(t, 'ROCK_SLIDE')
    predicted = calc.predict(g, MOVE['MOVE_ROCK_SLIDE'])
    low, high = px(WALL[0] - predicted.min, WALL[0]), px(WALL[0] - predicted.max, WALL[0])
    t.require(high < low <= BAR - 2, f'a hit that shows: {high} to {low} of {BAR} pixels are left')
    pick(g)
    wait_forecast(g)
    bar = Bar(g, 1)
    t.equal((bar.active, g.r16('sMove')), (1, MOVE['MOVE_ROCK_SLIDE']), 'active, the move')
    t.equal((bar.now, bar.afterMin, bar.afterMax), (BAR, low, high), 'pixels now, after the lowest and after the highest roll')
    t.equal([Bar(g, n).active for n in (0, 2, 3)], [0, 0, 0], 'the other bars')


@test('PRV-02', 'Forecast pixels', 'P1', 'R/f')
def drawn_pixels(t, _):
    g = fight(t, 'ROCK_SLIDE')
    bar = Bar(g, 1)
    plain = bar.tiles()
    pick(g)
    wait_forecast(g)
    now, low, high = bar.now, bar.afterMin, bar.afterMax
    t.equal(bar.saved(), plain, 'the saved tiles, against those before the menu')
    before = pixels(plain)
    want = before[:high] + [ROLL] * (low - high) + [EMPTY] * (now - low) + before[now:]
    phases = []
    for n in range(150):
        drawn = g.r8('sForecastDrawn')
        tiles = bar.tiles()
        if (pixels(tiles) if drawn else tiles) != (want if drawn else plain):
            t.check(False, f'frame {n}, forecast {"drawn" if drawn else "not drawn"}: {pixels(tiles)}')
            break
        if not phases or phases[-1][0] != drawn:
            phases.append([drawn, 0])
        phases[-1][1] += 1
        g.run(1)
    t.equal(phases[1:-1][:2], [[0, 20], [1, 40]], 'the cycle: frames without and with the forecast')


NOTHING = {
    'status move': ('TOXIC', None),
    'immune target': ('BODY_SLAM', 'GENGAR'),
    'a move that fails': ('DREAM_EATER', None),
    'Counter': ('COUNTER', None),
    'HP numbers': None,
}


@test('PRV-03', 'Not shown when there is nothing to show', 'P1', 'R/f', cases=list(NOTHING))
def nothing_to_show(t, name):
    if name != 'HP numbers':
        move, foe = NOTHING[name]
        g = fight(t, move, mon(foe, 'SPLASH', WALL) if foe else None)
        pick(g)
        quiet(t, g, [Bar(g, 0), Bar(g, 1)], 80)
        return
    g = fight(t, 'EARTHQUAKE', kind='double')
    g.press('START')  # HP numbers instead of bars, on your side
    g.run(20)
    partner = Bar(g, 2)
    pick(g)
    before = partner.tiles()
    wait_forecast(g)
    for n in range(80):
        g.run(1)
        if partner.active or partner.tiles() != before:
            t.check(False, f"frame {n}: the partner's numbers are drawn over")
            break
    t.equal([Bar(g, n).active for n in range(4)], [0, 1, 0, 1], 'active bars: both foes, not the partner')


@test('PRV-04', 'DMG PREVIEW off', 'P0', 'R/q')
def turned_off(t, _):
    g = fight(t, 'ROCK_SLIDE EARTHQUAKE BODY_SLAM SURF')
    g.set_bits8(OPTIONS, PREVIEW_OFF, PREVIEW_OFF)
    bars = [Bar(g, 0), Bar(g, 1)]
    g.take_action(g.next_menu('action'))
    g.next_menu('move', 600)
    for slot in (0, 1, 3, 2):
        g.grid_cursor('gMoveSelectionCursor', 0, slot)
        quiet(t, g, bars, 120)


@test('PRV-05', 'Targets in doubles', 'P1', 'R/f', cases=['both foes', 'Earthquake', 'one target'])
def targets(t, name):
    g = fight(t, {'both foes': 'ROCK_SLIDE', 'Earthquake': 'EARTHQUAKE', 'one target': 'BODY_SLAM'}[name], kind='double')
    active = lambda: [n for n in range(4) if Bar(g, n).active]  # noqa: E731
    pick(g)
    wait_forecast(g)
    t.equal(active(), [1, 2, 3] if name == 'Earthquake' else [1, 3], 'bars with a forecast in the move menu')
    if name == 'one target':
        g.take_move(0, 0)
        t.require(g.battler_function(0) == g.rom.fn(TARGET_MENU), 'the target menu')
        for target in (1, 3):
            if g.r8('gMultiUsePlayerCursor') != target:
                g.press_until('RIGHT', lambda: g.r8('gMultiUsePlayerCursor') == target, 200, 12, what=f'target {target}')
            g.run(2)
            wait_forecast(g)
            t.equal(active(), [target], 'the bar of the selected target alone')


OUT = {  # key, in the target menu, and the menu it leads to if it is one
    'A': ('A', False), 'B': ('B', False), 'L+R': ('L+R', False), 'SELECT': ('SELECT', False), 'target menu, A': ('A', True), 'target menu, B': ('B', True)}


@test('PRV-06', 'Every way out restores the bar', 'P1', 'R/f', cases=list(OUT))
def ways_out(t, name):
    key, in_target_menu = OUT[name]
    g = fight(t, 'BODY_SLAM EARTHQUAKE', kind='double' if in_target_menu else 'single')
    bars = [Bar(g, n) for n in range(4 if in_target_menu else 2)]
    before = [bar.tiles() for bar in bars]
    pick(g)
    if in_target_menu:
        g.take_move(0, 0)
        g.run(4)
    wait_forecast(g)
    g.run(5)
    t.require(g.r8('sForecastDrawn') == 1 and bars[1].tiles() != before[1], 'the forecast is on the bar')
    # Watched in each frame: after B in the target menu the move menu starts a new forecast at once
    for _ in range(12):
        g.run(1, key)
        if not g.r8('sShown'):
            break
    t.equal(g.r8('sShown'), 0, f'sShown after {key}')
    t.equal([bar.tiles() == tiles for bar, tiles in zip(bars, before)], [True] * len(bars), 'the bars are as they were before the menu')
    t.equal([bar.active for bar in bars], [0] * len(bars), 'active bars')


@test('PRV-07', 'Clipping', 'P2', 'R/f', cases=['False Swipe', 'one-hit KO', 'under a pixel'])
def clipping(t, name):
    if name == 'False Swipe':
        g = fight(t, 'FALSE_SWIPE', mon('SUICUNE', 'SPLASH', WALL, hp=50))
        t.check(calc.predict(g, MOVE['MOVE_FALSE_SWIPE']).min >= 50, 'the hit alone would do')
        want = px(50, WALL[0]), px(1, WALL[0]), px(1, WALL[0])
    elif name == 'one-hit KO':
        g = fight(t, 'FISSURE')
        want = BAR, 0, 0
    else:
        g = fight(t, 'TACKLE', mon('SUICUNE', 'SPLASH', SLOW, hp=998), stats=FAST[:1] + (10,) + FAST[2:])
        most = calc.predict(g, MOVE['MOVE_TACKLE']).max
        t.check(0 < most and px(998 - most, 999) == px(998, 999) == 47, f'{most} damage is under a pixel')
        want = 47, 47, 46
    pick(g)
    wait_forecast(g)
    bar = Bar(g, 1)
    t.equal((bar.now, bar.afterMin, bar.afterMax), want, 'pixels now, after the lowest and after the highest roll')
    if name == 'under a pixel':
        drawn, plain = pixels(bar.tiles()), pixels(bar.saved())
        t.equal([(x, new) for x, (old, new) in enumerate(zip(plain, drawn)) if old != new], [(46, ROLL)], 'one pale pixel')


@test('PRV-08', 'Moving the cursor changes nothing in the battle', 'P1', 'R/f')
def changes_nothing(t, _):
    g = fight(t, 'ROCK_SLIDE THUNDERBOLT TOXIC SURF', mon('JOLTEON', 'SPLASH', WALL))
    pick(g)
    g.run(10)
    before = g.unchanged_set()
    for slot in (1, 3, 2, 0) * 2:
        g.grid_cursor('gMoveSelectionCursor', 0, slot)
        g.run(70)
    after = g.unchanged_set()
    for name in before:
        t.equal(after[name], before[name], name)
