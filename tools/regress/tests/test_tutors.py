"""Part 2: the move tutors' house: two tutors, the move relearner and the move deleter (sections 7.10 and 8.3 of the spec)."""
from drive import make_party
from mon import Mon
from states import state

from registry import test

PART = 2
FILES = ['tools/headless/parties/tutor_*.txt']

HOUSE = 26, 49
STAND = {'left': ((3, 5), 'LEFT'), 'right': ((5, 5), 'RIGHT'), 'relearner': ((3, 4), 'UP'), 'deleter': ((5, 4), 'UP')}
# What each tutor teaches, in the order of the list, with the price in Battle Points when FREE TUTORS is off
TEACHES = {'left': [('SOFT_BOILED', 16), ('SEISMIC_TOSS', 24), ('DREAM_EATER', 24), ('MEGA_PUNCH', 24), ('MEGA_KICK', 48), ('BODY_SLAM', 48),
                    ('ROCK_SLIDE', 48), ('COUNTER', 48), ('THUNDER_WAVE', 48), ('SWORDS_DANCE', 48)],
           'right': [('DEFENSE_CURL', 16), ('SNORE', 24), ('MUD_SLAP', 24), ('SWIFT', 24), ('ICY_WIND', 24), ('ENDURE', 48), ('PSYCH_UP', 48),
                     ('ICE_PUNCH', 48), ('THUNDER_PUNCH', 48), ('FIRE_PUNCH', 48)]}
TUTOR_COSTS_BP, HEART_SCALE = 0x29, 111
POINTS = '*gSaveBlock2Ptr+0xEB8'
LIST = 'ScrollableMultichoice_ProcessInput'


@state('house', base='overworld:vanilla+')
def house(g, _):
    g.debug_warp(*HOUSE)


@state('tutor', base='house')
def tutor(g, who):
    """In front of somebody in the house: left, right, relearner, deleter."""
    (x, y), key = STAND[who]
    g.walk_to(x, y)
    g.face(key)
    g.run(20)


def move_id(name):
    return make_party.MOVES[f'MOVE_{name}']


def moves(g):
    """The moves of the first Pokemon, without empty slots at the end; with the gaps, if there are any."""
    known = Mon(g.rd('gPlayerParty', 100)).moves
    while known and not known[-1]:
        known.pop()
    return known


def visit(t, who, party='tutor_one', costs=False, points=0):
    """In front of WHO with this party; COSTS: FREE TUTORS is off."""
    g = t.game(f'tutor:{who}')
    g.load_party(party)
    g.flag(TUTOR_COSTS_BP, costs)
    g.w16(POINTS, points)
    return g


# --- Talking to them ----------------------------------------------------------

def at_party(g):
    return g.r32('gMain+4') == g.rom.fn('CB2_UpdatePartyMenu') and g.task('Task_HandleChooseMonInput') and not g.fading()


def at_list(g):
    return g.task(LIST) is not None


def pick_move(g, who, name):
    """Talks, takes NAME from the tutor's list and says YES to the offer."""
    g.talk()
    g.read_text(lambda: at_list(g), 2000)
    take_from_list(g, [n for n, _ in TEACHES[who]].index(name))


def take_from_list(g, row):
    g.run(4)
    g.move_cursor(lambda: g.list_row(g.task(LIST)[1][14]), row)
    g.press_until('A', lambda: not at_list(g), 200, what=f'row {row} of the list')


def pick_pokemon(g, check=None):
    """Reads on to the party menu and takes the first Pokemon."""
    g.read_text(lambda: at_party(g), 1500, check=check)
    g.press_until('A', lambda: not at_party(g), 200, what='the first Pokemon')


def answer(g, task, yes):
    """A YES/NO box of the party menu, whose input task is TASK."""
    g.wait_task(task, 900, 'A')
    g.run(8)
    g.move_cursor(g.menu_cursor, 0 if yes else 1)
    g.press_until('A', lambda: not g.task(task), 200, what=task)


def learn(g, who, name):
    """The whole visit, up to walking away."""
    pick_move(g, who, name)
    g.yes_no()
    pick_pokemon(g, check=f'the tutor goes on to teach {name}')
    g.wait_field(3000, 'A')


# --- The tutors ---------------------------------------------------------------

@test('TUT-01', 'Free tutors teach for nothing', 'P0', 'R/q', cases=[('left', ('left', 'MEGA_PUNCH')), ('right', ('right', 'MUD_SLAP'))])
def free_tutor(t, case):
    who, name = case
    g = visit(t, who)
    t.equal(moves(g), [move_id('TACKLE')], 'moves before')
    learn(g, who, name)
    t.equal(moves(g), [move_id('TACKLE'), move_id(name)], 'moves after')
    t.equal(g.r16(POINTS), 0, 'Battle Points')


@test('TUT-02', 'All 20 tutor moves', 'P2', 'R/f', cases=[(name.replace('_', ' '), (who, name)) for who in TEACHES for name, _ in TEACHES[who]])
def every_tutor_move(t, case):
    """The learner is the first species, by number, whose tutor learnset in the ROM has the move."""
    who, name = case
    rom, number = t.rom(), move_id(name)
    bit = 1 << rom.words(rom.addr('gTutorMoves'), 30, 'H').index(number)
    species = {n: s for s, n in make_party.SPECIES.items() if s.startswith('SPECIES_')}
    learner = next(s for s in range(1, 412) if s in species and rom.words(rom.addr('sTutorLearnsets') + 4 * s, 1)[0] & bit)
    data = make_party.pokemon(species[learner][len('SPECIES_'):], 50, ['TACKLE'], [180, 120, 100, 100, 120, 100])
    g = visit(t, who, (data.ljust(600, b'\0'), 1), points=99)
    learn(g, who, name)
    mon = Mon(g.rd('gPlayerParty', 100))
    t.equal(mon.moves, [move_id('TACKLE'), number, 0, 0], f'moves of {species[learner]}')
    t.equal(mon.pp[1], rom.read(rom.addr('gBattleMoves') + 12 * number, 12)[4], 'PP of the new move')
    t.equal(g.r16(POINTS), 99, 'Battle Points')


@test('TUT-03', 'FREE TUTORS off charges BP', 'P0', 'R/q', cases=[
    (f'{who}, {"enough" if enough else "one short"}', (who, name, enough)) for who, name in (('left', 'BODY_SLAM'), ('right', 'MUD_SLAP')) for enough in (True, False)])
def tutor_charges(t, case):
    who, name, enough = case
    price = dict(TEACHES[who])[name]
    g = visit(t, who, costs=True, points=price if enough else price - 1)
    if enough:
        learn(g, who, name)
        t.equal(moves(g), [move_id('TACKLE'), move_id(name)], 'moves after')
        t.equal(g.r16(POINTS), 0, 'Battle Points after paying')
        return
    pick_move(g, who, name)
    g.yes_no()
    g.read_text(lambda: at_list(g), 1500, check='with too few points the tutor asks for another move')
    g.run(4)
    g.press_until('B', lambda: not at_list(g), 200, what='leaving the list')
    g.wait_field(2000, 'A')
    t.equal(moves(g), [move_id('TACKLE')], 'moves after')
    t.equal(g.r16(POINTS), price - 1, 'Battle Points')


@test('TUT-04', 'Cancelling costs nothing', 'P2', 'R/f', cases=['yes/no', 'party menu', 'replace a move'])
def cancelling(t, where):
    g = visit(t, 'left', 'tutor_four', costs=True, points=99)
    before = moves(g)
    pick_move(g, 'left', 'BODY_SLAM')
    if where == 'yes/no':
        g.yes_no(False)
        g.read_text(lambda: at_list(g), 1500)
        g.run(4)
        g.press_until('B', lambda: not at_list(g), 200, what='leaving the list')
    else:
        g.yes_no()
        if where == 'party menu':
            g.read_text(lambda: at_party(g), 1500)
            g.press_until('B', lambda: not at_party(g), 200, what='leaving the party menu')
        else:
            pick_pokemon(g)
            answer(g, 'Task_HandleReplaceMoveYesNoInput', False)
            answer(g, 'Task_HandleStopLearningMoveYesNoInput', True)
    g.wait_field(3000, 'A')
    t.equal(moves(g), before, 'moves')
    t.equal(g.r16(POINTS), 99, 'Battle Points')


# --- The move relearner and the move deleter ----------------------------------

def forgotten(rom, mon, level):
    """What the relearner can teach: level-up moves up to LEVEL that MON doesn't know, each once, in the learnset's order."""
    address, out = rom.words(rom.addr('gLevelUpLearnsets') + 4 * mon.species, 1)[0], []
    while (entry := rom.words(address, 1, 'H')[0]) != 0xFFFF:
        if entry >> 9 <= level and entry & 0x1FF not in mon.moves + out:
            out.append(entry & 0x1FF)
        address += 2
    return out


@test('TUT-05', 'Move relearner is free', 'P1', 'R/f')
def move_relearner(t, _):
    g = visit(t, 'relearner')
    items = g.r16('*gSaveBlock1Ptr+0x560', 120)[::2] + g.r16('*gSaveBlock1Ptr+0x5D8', 60)[::2]
    t.check(HEART_SCALE not in items, 'no Heart Scale in the bag')
    choices = forgotten(t.rom(), Mon(g.rd('gPlayerParty', 100)), 50)
    t.require(len(choices) > 5, f'{len(choices)} moves to relearn')
    g.talk()
    pick_pokemon(g)
    main = lambda: g.r32('gMain+4') == g.rom.fn('CB2_MoveRelearnerMain')  # noqa: E731
    g.read_text(main, 900, check='the move relearner opens')
    phase = lambda: g.r8('*sMoveRelearnerStruct')  # noqa: E731
    g.wait_until(lambda: phase() == 4, 300, what='the list of moves')
    g.move_cursor(lambda: sum(g.r16('sMoveRelearnerMenuState', 2)), 4)
    g.press_until('A', lambda: phase() != 4, 200, what='the fifth move')
    g.wait_until(lambda: phase() == 9, 600, what='YES/NO')
    g.run(8)
    g.press_until('A', lambda: phase() != 9, 200, what='YES')
    g.wait_until(lambda: not main(), 1500, 'A', what='leaving the relearner')
    t.equal(moves(g), [move_id('TACKLE'), choices[4]], 'moves after')
    g.read_text(lambda: at_party(g), 1500)  # it asks for the next Pokemon
    g.press_until('B', lambda: not at_party(g), 200, what='leaving the party menu')
    g.wait_field(1500)
    t.equal(g.r16('*gSaveBlock1Ptr+0x560', 120)[::2] + g.r16('*gSaveBlock1Ptr+0x5D8', 60)[::2], items, 'items in the bag')


@test('TUT-06', 'Move deleter', 'P1', 'R/f', cases=['two moves', 'one move'])
def move_deleter(t, case):
    g = visit(t, 'deleter', 'tutor_two' if case == 'two moves' else 'tutor_one')
    before = Mon(g.rd('gPlayerParty', 100))
    g.talk()
    g.read_text(lambda: g.task('Task_HandleYesNoInput'), 1500)
    g.yes_no()
    pick_pokemon(g)
    choosing = lambda: g.task('Task_HandleReplaceMoveInput') is not None  # noqa: E731
    if case == 'one move':
        g.read_text(lambda: choosing() or g.in_field(), 2000)
        t.check(not choosing(), 'the only move is refused')
        t.equal(moves(g), [move_id('TACKLE')], 'moves after')
        return
    g.read_text(choosing, 1500, check='the deleter asks for a move')
    g.wait_until(lambda: not g.fading(), 300, what='fade')
    g.run(20)
    g.press_until('A', lambda: not choosing(), 300, what='the first move')
    g.yes_no()
    g.wait_field(3000, 'A')
    after = Mon(g.rd('gPlayerParty', 100))
    t.equal(after.moves, [before.moves[1], 0, 0, 0], 'moves after')
    t.equal(after.pp, [before.pp[1], 0, 0, 0], 'PP after')
