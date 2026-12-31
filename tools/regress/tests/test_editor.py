"""EDT: the Pokemon editor, EDIT in the party menu and the PC (section 8.4)."""
import re

import mon
import private
import sav
import text
from drive import party_bytes
from drivers import pc
from mon import NATURES, Mon
from registry import test
from states import state

PART = 3
PARTY = 'tools/headless/parties/edit_party.txt'
FILES = [PARTY, 'tools/regress/offsets/private/pokemon_editor.json']
SNORLAX, PIKACHU, STARMIE, GENGAR = range(4)  # slots of the party file: 1 in 8 female, 1 in 2, no gender, PP Ups
PP_UPS = {GENGAR: (2, 1, 3, 0)}
NAVIGATE, NUMBER, LIST, PROMPT = range(4)  # sEd->state
SHOWN = (0, 1, 2, 4, 5, 3)  # the IV and EV rows are HP, Atk, Def, Sp. Atk, Sp. Def, Speed; the data has Speed fourth
EDIT_OFF = 0x28  # option flag
STATS_AT = 100 - 12  # of a Pokemon's bytes: from max HP on, all computed


# --- Driver -----------------------------------------------------------------

def fixture(rom):
    """The party file with experience for its levels, real PP, IVs, a ball and stats to match."""
    dex, out = mon.Dex(rom), b''
    for slot, m in enumerate(mon.decode(party_bytes('edit_party')[0])):
        m.exp = dex.exp(dex.species(m.species)['growth'], m.level)
        m.ivs, m.friendship, m.ball, m.metgame, m.metlevel = [21 + slot, 5, 12, 27, 17, 8], 70, 4, 3, 5
        ups = PP_UPS.get(slot, (0, 0, 0, 0))
        m.ppups, m.pp = join_ups(ups), [max_pp(dex, move, n) for move, n in zip(m.moves, ups)]
        stats = dex.stats(m)
        m.hp = stats['maxhp']
        m.party = m.party[:8] + b''.join(stats[name].to_bytes(2, 'little') for name in mon.PARTY_STATS)
        out += bytes(m)
    return out, 6


def join_ups(ups):
    return sum(n << 2 * i for i, n in enumerate(ups))


def split_ups(value):
    return [value >> 2 * i & 3 for i in range(4)]


def max_pp(dex, move, ups):
    base = dex.move(move)['pp'] if move else 0
    return base + base * 20 * ups // 100


def edit_from_party(g, slot, check=None):
    """START menu, POKEMON, a slot, EDIT."""
    g.start_choose('POKEMON')
    pc.wait_party_menu(g)
    actions = pc.party_actions(g, slot)
    pc.take_action(g, actions.index(pc.PARTY_EDIT), lambda: not g.task('Task_HandleSelectionMenuInput'))
    return Editor(g).wait(check)


@state('editor', base='overworld:vanilla+', files=[PARTY, 'tools/regress/drivers/pc.py'])
def editor_state(game, slot):
    """The fixture party, and the editor open on a slot."""
    game.load_party(fixture(game.rom))
    edit_from_party(game, int(slot))


class Editor:
    """The open editor, by its cells' names."""

    def __init__(self, g):
        self.g, self.ed = g, private.Struct(g, 'pokemon_editor')
        self.cells = dict(self.ed.info['cells'])
        for name, count in (('MOVE', 4), ('PP', 4), ('IV', 6), ('EV', 6)):
            self.cells.update({f'{name}{i + 1}': self.cells[f'{name}1'] + i for i in range(count)})
        raw = g.rom.read('sCells')
        self.steps = [dict(zip(('UP', 'DOWN', 'LEFT', 'RIGHT'), raw[8 * i + 4:8 * i + 8])) for i in range(len(self.cells))]
        self.dex = mon.Dex(g.rom)

    def wait(self, check=None):
        self.g.wait_cb2('CB2_Editor', 900, check=check)
        self.g.wait_until(lambda: self.g.task('Task_EditorInput') and not self.g.fading(), 300, what='the editor takes input')
        self.g.run(2)
        return self

    def mon(self):
        return Mon(self.g.rd(self.ed.at('work'), 100))

    def go(self, name):
        """The cursor to a cell, on the shortest way the cells' neighbors allow."""
        to, start = self.cells[name], self.ed.cursor
        ways, queue = {start: []}, [start]
        for cell in queue:
            for key, near in self.steps[cell].items():
                if near < len(self.steps) and near not in ways:
                    ways[near] = ways[cell] + [(key, near)]
                    queue.append(near)
        for key, cell in ways[to]:
            self.g.press_until(key, lambda: self.ed.cursor == cell, 120, what=f'{key} to cell {cell}')
        self.g.run(2)
        return self

    def tap(self, key):
        """One press with no visible effect to wait for: long enough for the slowest redraw."""
        self.g.press(key, 4, 12)
        return self

    def toggle(self, name):
        """A on a cell that changes at once. The Pokemon after it."""
        self.go(name)
        before = bytes(self.g.rd(self.ed.at('work'), 100))
        self.g.press_until('A', lambda: self.g.rd(self.ed.at('work'), 100) != before, 60, 40, what=name, check=f'A on {name} changes the Pokemon')
        self.g.run(4)
        return self.mon()

    def open_list(self, name):
        """A on a cell with a list; returns the list's ids."""
        self.go(name)
        self.g.press_until('A', lambda: self.ed.state == LIST, 300, 60, what=f'the list of {name}')
        self.g.run(4)
        return self.g.r16(self.g.r32(self.ed.at('pickIds')), self.g.r16(self.ed.at('pickCount')))

    def pick(self, name, value):
        """Takes a value from a cell's list. The Pokemon after it."""
        self.take(self.open_list(name).index(value))
        return self.mon()

    def take(self, row):
        """In an open list: to a row and A."""
        cursor = lambda: self.g.r16(self.ed.at('pickCursor'))  # noqa: E731
        while cursor() != row:
            now = cursor()
            key = 'RIGHT' if row - now >= 8 else 'LEFT' if now - row >= 8 else 'DOWN' if row > now else 'UP'
            self.g.press_until(key, lambda: cursor() != now, 120, 24, what=f'{key} in the list')
        self.g.run(2)
        self.g.press_until('A', lambda: self.ed.state == NAVIGATE, 300, 60, what='the choice')
        self.g.run(4)

    def number(self, name, keys):
        """A on a number cell, KEYS, A. The Pokemon after it."""
        self.go(name)
        self.g.press_until('A', lambda: self.ed.state == NUMBER, 120, what=f'editing {name}')
        self.g.run(4)
        for key in keys:
            self.tap(key)
        self.g.press_until('A', lambda: self.ed.state == NAVIGATE, 120, what=f'{name} done')
        self.g.run(2)
        return self.mon()

    def leave(self, key='START', back=None):
        """START (saves) or B, and back to the screen before: the party menu unless BACK waits for another."""
        self.g.press_until(key, lambda: not self.g.r32('sEd'), 400, 90, what=f'leaving with {key}')
        (back or pc.wait_party_menu)(self.g)


def open_editor(t, slot):
    return Editor(t.game(f'editor:{slot}'))


# --- Checks -----------------------------------------------------------------

def everything(m):
    """All of a Pokemon but its personality's own effects: decrypted data and the plain bytes around it."""
    return {**m.fields(), 'otid': m.otid, 'nickname': m.nickname, 'language': m.language, 'flags': m.flags, 'otname': m.otname, 'markings': m.markings,
            'unknown': m.unknown, 'filler': m.filler, 'otgender': m.otgender}


def check_same(t, before, after, what, *but):
    """Nothing changed except the fields named, and personality only if it is one of them."""
    a, b = everything(before), everything(after)
    if 'pid' not in but:
        a['pid'], b['pid'] = before.pid, after.pid
    for name in a:
        if name not in but:
            t.equal(b[name], a[name], f'{what}: {name} as before')


def check_sound(t, dex, m, what, level=None):
    """A valid checksum, and level and stats that follow from the rest."""
    t.check(m.valid, f'{what}: checksum')
    t.equal(m.level, level or dex.level(m), f'{what}: level')
    t.equal(dex.stored_stats(m), dex.stats(m), f'{what}: stats')


def traits(dex, m):
    return {'nature': NATURES[m.nature], 'gender': dex.gender(m), 'shiny': m.shiny}


def check_traits(t, dex, before, after, what, **changed):
    """A change of personality: the four substructs byte for byte, and only the traits meant to change."""
    t.equal(after.sub, before.sub, f'{what}: decrypted substructs')
    check_same(t, before, after, what, 'pid')
    t.equal(traits(dex, after), {**traits(dex, before), **changed}, f'{what}: nature, gender, shiny')
    check_sound(t, dex, after, what)


def other_gender(dex, m):
    return {mon.MALE: mon.FEMALE, mon.FEMALE: mon.MALE}[dex.gender(m)]


def heap_free(g):
    """Free bytes on the heap: its blocks are a header of flag, magic, size, previous, next, then SIZE bytes."""
    start = block = g.rom.addr('gHeap')
    free = 0
    while True:
        flag, size, _, following = g.r32(block, 4)
        free += 0 if flag & 0xFFFF else size
        if following == start:
            return free
        block = following


# --- Getting in and out -----------------------------------------------------

@test('EDT-01', 'EDIT opens from the party menu and B leaves', 'P0', 'R/q')
def open_and_leave(t, _):
    g = t.game('overworld:vanilla+')
    t.equal(g.r32('sEd'), 0, 'sEd before')
    before = g.rd('gPlayerParty', 600)
    g.start_choose('POKEMON')
    pc.wait_party_menu(g)
    free = heap_free(g)
    actions = pc.party_actions(g, 0)
    t.require(pc.PARTY_EDIT in actions, f'EDIT is in the action list: {actions}')
    pc.take_action(g, actions.index(pc.PARTY_EDIT), lambda: not g.task('Task_HandleSelectionMenuInput'))
    editor = Editor(g).wait(check='EDIT opens the editor')
    ed = editor.ed
    t.check(ed.base(), 'sEd is allocated')
    # The table of offsets against what the editor must hold now, and against keys
    t.equal((ed.mode, ed.state, ed.cursor, ed.slot), (0, NAVIGATE, 1, 0), 'mode, state, cursor, slot')
    t.equal(g.rd(ed.at('work'), 100), before[:100], 'the Pokemon being edited')
    t.equal(g.rd(ed.at('orig'), 100), before[:100], 'the copy to go back to')
    editor.go('NATURE')
    t.equal(g.r16(ed.at('pickCount')), 0, 'no list yet')
    ids = editor.open_list('NATURE')
    t.equal(sorted(ids), list(range(25)), 'the list of natures')
    t.equal(ids[g.r16(ed.at('pickCursor'))], Mon(before[:100]).nature, 'the list opens on the present nature')
    g.press_until('B', lambda: ed.state == NAVIGATE, 120, what='closing the list')
    g.run(4)
    editor.leave('B')
    t.equal(g.rd('gPlayerParty', 600), before, 'the party after B')
    t.equal(g.r32('sEd'), 0, 'sEd after')
    t.equal(heap_free(g), free, 'free heap, as before')


@test('EDT-02', 'EDIT from the PC', 'P1', 'R/f')
def edit_from_pc(t, _):
    g = t.game('overworld:vanilla+')
    before, party = pc.slots(pc.storage(g)), g.rd('gPlayerParty', 600)
    pc.open_pc(g)
    pc.pc_box_slot(g, 0)
    actions = pc.pc_actions(g)
    t.require(pc.PC_EDIT in actions, f'EDIT is in the action list: {actions}')
    g.move_cursor(g.menu_cursor, actions.index(pc.PC_EDIT))
    g.run(4, 'A')
    g.wait_task('Task_EditMon', 60, check='EDIT starts Task_EditMon')
    editor = Editor(g).wait(check='EDIT opens the editor')
    t.equal((editor.ed.mode, editor.ed.boxId, editor.ed.slot), (1, 0, 0), 'mode, box, slot')
    old = editor.mon()
    level = editor.dex.level(old)
    new = editor.number('LEVEL', ['UP'])
    t.equal(new.level, level + 1, 'level in the editor')
    editor.leave('START', pc.wait_pc)
    after = pc.slots(pc.storage(g))
    m = Mon(after.pop((0, 0)))
    t.equal(m.exp, editor.dex.exp(editor.dex.species(m.species)['growth'], level + 1), 'experience in the box')
    t.check(m.valid, 'checksum')
    check_same(t, Mon(before.pop((0, 0))), m, 'box 0 slot 0', 'exp')
    t.equal(after, before, 'all other slots')
    t.equal(g.rd('gPlayerParty', 600), party, 'the party')


@test('EDT-03', 'Save prompt', 'P1', 'R/f', cases=['B then A', 'B then SELECT', 'B then B', 'START'])
def save_prompt(t, case):
    editor = open_editor(t, SNORLAX)
    g, before = editor.g, editor.g.rd('gPlayerParty', 600)
    changed = editor.number('LEVEL', ['UP'])
    t.equal(changed.level, 51, 'level in the editor')
    if case == 'START':
        editor.leave('START')
    else:
        g.press_until('B', lambda: editor.ed.state == PROMPT, 120, what='B', check='B with a change asks')
        t.equal(g.rd('gPlayerParty', 600), before, 'the party while the question is open')
        g.run(4)
        if case == 'B then B':
            g.press_until('B', lambda: editor.ed.state == NAVIGATE, 120, check='B goes back to editing')
            g.run(60)
            t.check(g.r32('sEd') and g.task('Task_EditorInput'), 'the editor is still open')
            t.equal(editor.mon().raw, changed.raw, 'the change is still there')
            t.equal(g.rd('gPlayerParty', 600), before, 'nothing is saved')
            return
        editor.leave('A' if case == 'B then A' else 'SELECT')
    want = before if case == 'B then SELECT' else changed.raw + before[100:]
    t.equal(g.rd('gPlayerParty', 600), want, 'the party afterwards')


@test('EDT-10', 'EDIT MENU off hides EDIT', 'P0', 'R/q', cases=['party', 'PC'])
def option_off(t, case):
    g = t.game('overworld:vanilla+')
    for off in (False, True):  # first with EDIT, so that an unreadable list can't pass
        g.snap()
        g.flag(EDIT_OFF, off)
        if case == 'party':
            g.start_choose('POKEMON')
            pc.wait_party_menu(g)
            found = pc.PARTY_EDIT in pc.party_actions(g, 0)
        else:
            pc.open_pc(g)
            found = pc.PC_EDIT in pc.pc_actions(g)
        t.equal(found, not off, f'EDIT in the {case} list with EDIT MENU {"off" if off else "on"}')
        g.back()


LAYOUTS = 'include/constants/layouts.h'


@test('EDT-11', 'No EDIT in the Pyramid or Pike (unit)', 'P1', 'R/f', cases=['Pyramid', 'Pike'], files=[LAYOUTS])
def not_in_facility(t, case):
    kinds = {'Pyramid': ('PYRAMID_FLOOR', 'PYRAMID_TOP'), 'Pike': ('PIKE_THREE_PATH_ROOM', 'PIKE_ROOM_NORMAL', 'PIKE_ROOM_WILD_MONS')}[case]
    g = t.game('overworld:vanilla+')
    for kind in (None, *kinds):
        g.snap()
        if kind:
            g.w16('gMapHeader+0x12', int(re.search(rf'#define LAYOUT_BATTLE_FRONTIER_BATTLE_{kind} (\d+)', t.read(LAYOUTS))[1]))
        g.start_choose('POKEMON')
        pc.wait_party_menu(g)
        t.equal(pc.PARTY_EDIT in pc.party_actions(g, 0), not kind, f'EDIT in the action list, layout {kind or "of the map"}')
        g.back()


@test('EDT-13', 'Debug menu entries open the editor', 'P2', 'R/f', cases=['party edit', 'give Pokemon (new)'])
def from_debug_menu(t, case):
    g = t.game('overworld:vanilla+')
    before, party = pc.slots(pc.storage(g)), g.rd('gPlayerParty', 600)
    if case == 'party edit':
        g.debug_menu(('DebugTask_HandleMenuInput_Main', 5), ('DebugTask_HandleMenuInput_PkmCreator', 1))
        editor = Editor(g).wait(check='Party edit opens the editor')
        t.equal((editor.ed.mode, editor.ed.slot), (0, 0), 'mode, slot')
        t.equal(editor.mon().raw, party[:100], 'the first Pokemon of the party')
        editor.leave('B', lambda g: g.wait_field())
        t.equal(g.rd('gPlayerParty', 600), party, 'the party')
        return
    g.debug_menu(('DebugTask_HandleMenuInput_Main', 4), ('DebugTask_HandleMenuInput_Give', 3))
    editor = Editor(g).wait(check='Give Pokemon opens the editor')
    t.equal(editor.ed.mode, 2, 'mode')
    made = editor.mon()
    editor.leave('START', lambda g: g.wait_field())
    after = pc.slots(pc.storage(g))
    changed = [place for place in after if after[place] != before[place]]
    free = next(place for place, raw in before.items() if not any(raw))
    t.equal(changed, [free], 'the slots that changed: the first empty one')
    given = Mon(after[free])
    t.check(given.valid, 'checksum')
    t.equal((given.otid, given.otname), (g.r32('*gSaveBlock2Ptr+0xA'), g.rd('*gSaveBlock2Ptr', 7)), 'OT ID and name')
    check_same(t, made, given, 'the new Pokemon', 'metlevel')
    t.equal(given.metlevel, made.level, 'met level')
    t.equal(g.rd('gPlayerParty', 600), party, 'the full party')


@test('EDT-14', 'L and R move to the next Pokemon', 'P2', 'R/f')
def neighbors(t, _):
    editor = open_editor(t, SNORLAX)
    g, party = editor.g, editor.g.rd('gPlayerParty', 600)
    g.w8('gLastViewedMonIndex', 5)  # so that the 0 at the end is the editor's
    for key, slot in (('R', 1), ('L', 0)):
        g.press_until(key, lambda: editor.ed.slot == slot, 120, 60, check=f'{key} moves to slot {slot}')
        g.run(4)
        t.equal(editor.mon().raw, party[100 * slot:][:100], f'the Pokemon shown after {key}')
    editor.leave('B')
    t.equal(g.r8('gLastViewedMonIndex'), 0, 'gLastViewedMonIndex')
    t.equal(g.s8('gPartyMenu+9'), 0, 'the party menu\'s cursor')
    t.equal(g.rd('gPlayerParty', 600), party, 'the party')


# --- Personality ------------------------------------------------------------

THREE = {'50% female': PIKACHU, '12.5% female': SNORLAX, 'genderless': STARMIE}
RATIOS = {'50% female': 127, '12.5% female': 31, 'genderless': mon.GENDERLESS}


@test('EDT-04', 'Nature, gender and shiny change only the personality', 'P0', 'R/q',
      cases=[(f'{kind}, {what}', (kind, what)) for kind in THREE for what in ('nature and shiny', 'gender')])
def personality(t, case):
    kind, what = case
    editor = open_editor(t, THREE[kind])
    dex, old = editor.dex, editor.mon()
    t.equal(dex.species(old.species)['gender'], RATIOS[kind], 'the gender ratio of the fixture')
    if what == 'nature and shiny':
        nature = (old.nature + 7) % 25
        new = editor.pick('NATURE', nature)
        check_traits(t, dex, old, new, 'nature', nature=NATURES[nature])
        for turn in ('shiny', 'shiny again'):
            old, new = new, editor.toggle('SHINY')
            check_traits(t, dex, old, new, turn, shiny=not old.shiny)
    elif kind == 'genderless':
        editor.go('GENDER').tap('A').g.run(30)
        t.equal(editor.mon().raw, old.raw, 'the Pokemon after A on GENDER')
        t.equal(editor.ed.state, NAVIGATE, 'state')
    else:
        for turn in ('gender', 'gender again'):
            new = editor.toggle('GENDER')
            check_traits(t, dex, old, new, turn, gender=other_gender(dex, old))
            old = new


@test('EDT-05', 'Every nature with shiny and gender', 'P2', 'R/f',
      cases=[(f'{name}, {"shiny" if shiny else "not shiny"}, {"female" if female else "male"}', (nature, shiny, female))
             for nature, name in enumerate(NATURES) for shiny in (True, False) for female in (True, False)])
def every_personality(t, case):
    nature, shiny, female = case
    gender = mon.FEMALE if female else mon.MALE
    editor = open_editor(t, SNORLAX)
    dex, first = editor.dex, editor.mon()
    # Each trait is set by a change to it: one that already holds is changed away from first
    now = first
    if now.shiny == shiny:
        now = editor.toggle('SHINY')
    if dex.gender(now) == gender:
        now = editor.toggle('GENDER')
    if now.nature == nature:
        now = editor.pick('NATURE', (nature + 1) % 25)
    for name, act, change in (('nature', lambda: editor.pick('NATURE', nature), {'nature': NATURES[nature]}),
                              ('gender', lambda: editor.toggle('GENDER'), {'gender': gender}),
                              ('shiny', lambda: editor.toggle('SHINY'), {'shiny': shiny})):
        before, now = now, act()
        check_traits(t, dex, before, now, name, **change)
    t.equal(now.sub, first.sub, 'decrypted substructs since the start')
    t.equal(traits(dex, now), {'nature': NATURES[nature], 'gender': gender, 'shiny': shiny}, 'nature, gender, shiny at the end')


# --- Numbers ----------------------------------------------------------------

@test('EDT-06', 'Number fields keep their limits', 'P1', 'R/f', cases=['IV', 'EV', 'level', 'friendship'])
def limits(t, case):
    editor = open_editor(t, SNORLAX)
    dex, old = editor.dex, editor.mon()

    def edit(cell, keys, what, **want):
        """Edits a number; only the fields of WANT may differ, and hold these values."""
        before, after = editor.mon(), editor.number(cell, keys)
        for name, value in want.items():
            t.equal(getattr(after, name), value, f'{what}: {name}')
        check_same(t, before, after, what, *want)
        check_sound(t, dex, after, what)
        return after

    if case == 'IV':
        ivs = list(old.ivs)
        for row, stat in enumerate(SHOWN):
            for keys, value in ((['L'], 0), (['DOWN', 'LEFT'], 0), (['R'], 31), (['UP', 'RIGHT'], 31), (['L', 'RIGHT', 'UP'], 11)):
                ivs[stat] = value
                edit(f'IV{row + 1}', keys, f'IV of {mon.STATS[stat]} after {"+".join(keys)}', ivs=ivs)
    elif case == 'EV':
        t.equal(old.evs, [0] * 6, 'EVs of the fixture')
        for keys, evs in ((('EV1', ['R']), [252, 0, 0, 0, 0, 0]), (('EV1', ['UP']), [255, 0, 0, 0, 0, 0]), (('EV1', ['UP', 'RIGHT']), [255, 0, 0, 0, 0, 0]),
                          (('EV2', ['RIGHT'] * 6 + ['UP'] * 2), [255, 200, 0, 0, 0, 0]), (('EV3', ['RIGHT']), [255, 200, 32, 0, 0, 0]),
                          (('EV3', ['RIGHT']), [255, 200, 55, 0, 0, 0]), (('EV3', ['UP', 'RIGHT', 'R']), [255, 200, 55, 0, 0, 0]),
                          (('EV6', ['UP', 'RIGHT', 'R']), [255, 200, 55, 0, 0, 0]), (('EV2', ['L']), [255, 0, 55, 0, 0, 0]), (('EV2', ['DOWN']), [255, 0, 55, 0, 0, 0])):
            edit(*keys, f'{keys[0]} after {"+".join(keys[1])}', evs=evs)
    elif case == 'level':
        growth = dex.species(old.species)['growth']
        for keys, level in ((['L'], 1), (['DOWN', 'LEFT'], 1), (['R'], 100), (['UP', 'RIGHT'], 100), (['LEFT', 'DOWN'], 89)):
            after = edit('LEVEL', keys, f'level after {"+".join(keys)}', exp=dex.exp(growth, level))
            t.equal(after.level, level, f'level after {"+".join(keys)}')
    else:
        for keys, value in ((['L'], 0), (['DOWN', 'LEFT'], 0), (['R'], 255), (['UP', 'RIGHT'], 255), (['LEFT', 'DOWN'], 244)):
            edit('FRIEND', keys, f'friendship after {"+".join(keys)}', friendship=value)


# --- Lists ------------------------------------------------------------------

@test('EDT-07', 'Species change', 'P1', 'R/f', cases=['default name', 'custom name'])
def species(t, case):
    editor = open_editor(t, SNORLAX if case == 'default name' else PIKACHU)
    dex, old = editor.dex, editor.mon()
    default = text.decode(old.nickname) == text.decode(dex.species_name(old.species))
    t.equal(default, case == 'default name', 'the fixture has its species\' name')
    target = species_id(t, 'SWAMPERT' if default else 'SALAMENCE')
    growth = dex.species(target)['growth']
    t.check(growth != dex.species(old.species)['growth'], 'the two species grow differently')
    new = editor.pick('SPECIES', target)
    t.equal(new.species, target, 'species')
    t.equal(new.level, old.level, 'level')
    t.equal(new.exp, dex.exp(growth, old.level), 'experience')
    t.equal(text.decode(new.nickname), text.decode(dex.species_name(target) if default else old.nickname), 'nickname')
    t.equal(dex.gender(new), dex.gender(old), 'gender, which both species can have')
    t.equal((new.nature, new.shiny), (old.nature, old.shiny), 'nature and shiny')
    check_same(t, old, new, 'species', 'species', 'exp', 'nickname', 'pid', 'ability')
    check_sound(t, dex, new, 'species')


def species_id(t, name):
    from make_party import SPECIES
    return SPECIES[f'SPECIES_{name}']


def move_id(name):
    from make_party import MOVES
    return MOVES[f'MOVE_{name}']


def check_moves(t, editor, before, want, what):
    """WANT: [(move, PP, PP Ups)], packed; everything else as before."""
    after = editor.mon()
    want = want + [(0, 0, 0)] * (4 - len(want))
    t.equal(list(zip(after.moves, after.pp, split_ups(after.ppups))), want, f'{what}: moves, PP, PP Ups')
    check_same(t, before, after, what, 'moves', 'pp', 'ppups')
    check_sound(t, editor.dex, after, what)
    return after


@test('EDT-08', 'Moves', 'P1', 'R/f', cases=['new move', 'clear', 'known move'])
def moves(t, case):
    editor = open_editor(t, GENGAR)
    dex, old = editor.dex, editor.mon()
    known = list(zip(old.moves, old.pp, split_ups(old.ppups)))
    t.equal([ups for _, _, ups in known], list(PP_UPS[GENGAR]), 'PP Ups of the fixture')
    if case == 'new move':
        for slot, name in ((0, 'SLUDGE_BOMB'), (2, 'PSYCHIC')):
            move = move_id(name)
            t.check(dex.move(move)['pp'] != dex.move(known[slot][0])['pp'], 'the new move has another base PP')
            editor.open_list(f'MOVE{slot + 1}')
            t.equal(editor.ed.pickShowAll, 0, 'the list shows what it can learn')
            g = editor.g
            editor.take(g.r16(g.r32(editor.ed.at('pickIds')), g.r16(editor.ed.at('pickCount'))).index(move))
            known[slot] = move, max_pp(dex, move, known[slot][2]), known[slot][2]
            check_moves(t, editor, old, known, name)
    elif case == 'clear':
        for slot in (1, 2, 0):
            ids = editor.open_list(f'MOVE{slot + 1}')
            t.equal(ids[0], 0, 'the list starts with "-"')
            editor.take(0)
            del known[slot]
            check_moves(t, editor, old, known, f'after "-" on move {slot + 1}')
        ids = editor.open_list('MOVE1')
        t.check(len(ids) > 1 and 0 not in ids, 'no "-" for the last move')
    else:
        editor.pick('MOVE1', known[2][0])
        known[0], known[2] = known[2], known[0]
        check_moves(t, editor, old, known, 'moves 1 and 3 changed places')


HIDDEN_POWERS = {'FIGHTING': 1, 'FIRE': 10, 'GRASS': 12, 'ICE': 15}  # include/constants/pokemon.h


@test('EDT-09', 'Max IVs and Hidden Power type', 'P1', 'R/f', cases=['MAX IV', *HIDDEN_POWERS])
def hidden_power(t, case):
    editor = open_editor(t, SNORLAX)
    dex, old = editor.dex, editor.mon()
    t.check(all(v < 30 for v in old.ivs), 'no IV of the fixture is near 31')
    new = editor.toggle('MAXIV')
    t.equal(new.ivs, [31] * 6, 'IVs after MAX IV')
    check_same(t, old, new, 'MAX IV', 'ivs')
    check_sound(t, dex, new, 'MAX IV')
    if case == 'MAX IV':
        return
    kind = HIDDEN_POWERS[case]
    names = editor.open_list('HPTYPE')
    t.equal(names, list(range(16)), 'the list of types')
    editor.take(kind - 1 - (kind > 9))  # the list leaves out NORMAL and ???
    new = editor.mon()
    t.equal(new.hidden_power, (kind, 70), 'Hidden Power type and power from the IVs')
    t.check(set(new.ivs) <= {30, 31}, f'every IV is 30 or 31: {new.ivs}')
    check_same(t, old, new, case, 'ivs')
    check_sound(t, dex, new, case)


@test('EDT-15', 'The other cells: ability, item, ball, nickname, PP Ups', 'P1', 'R/f', cases=['ABILITY', 'ITEM', 'BALL', 'NICK', 'PP'])
def other_cells(t, case):
    editor = open_editor(t, SNORLAX)
    g, dex, old = editor.g, editor.dex, editor.mon()
    before = g.rd('gPlayerParty', 600)
    if case == 'ABILITY':
        t.check(dex.species(old.species)['abilities'][1], 'the species has two abilities')
        want = {'ability': old.ability ^ 1}
        editor.toggle('ABILITY')
    elif case == 'ITEM':
        want = {'item': item_id('CHOICE_BAND')}
        editor.pick('ITEM', want['item'])
    elif case == 'BALL':
        want = {'ball': item_id('LUXURY_BALL')}
        editor.pick('BALL', want['ball'])
    elif case == 'NICK':
        want = {'nickname': 'ZIGGY'}
        editor.go('NICK')
        g.press_until('A', lambda: not g.task('Task_EditorInput'), 120, what='A on the nickname')
        g.wait_cb2('CB2_NamingScreen', 900)
        g.wait_until(lambda: not g.fading(), 300, what='naming screen fade')
        g.wait_task('Task_NamingScreen', 300)
        g.run(20)
        g.type_name('ZIGGY')
        g.run(4, 'START')  # to OK
        g.run(12)
        g.wait_cb2('CB2_Editor', 900, 'A', check='OK leads back to the editor')
        editor.wait()
    else:
        t.equal(split_ups(old.ppups)[0], 0, 'PP Ups of the first move')
        want = {'ppups': old.ppups | 1, 'pp': [max_pp(dex, old.moves[0], 1), *old.pp[1:]]}
        editor.toggle('PP1')
    editor.leave('START')
    party = g.rd('gPlayerParty', 600)
    new = Mon(party[:100])
    for name, value in want.items():
        got = getattr(new, name)
        t.equal(text.decode(got) if name == 'nickname' else got, value, name)
    check_same(t, old, new, case, *want)
    check_sound(t, dex, new, case)
    t.equal(party[100:], before[100:], 'the other five Pokemon')


def item_id(name):
    from make_party import ITEMS
    return ITEMS[f'ITEM_{name}']


# --- Afterwards -------------------------------------------------------------

@test('EDT-12', 'An edit survives save and reload', 'P1', 'R/f')
def survives(t, _):
    editor = open_editor(t, GENGAR)
    g, dex, old = editor.g, editor.dex, editor.mon()
    nature, move = (old.nature + 3) % 25, move_id('SLUDGE_BOMB')
    editor.pick('NATURE', nature)
    edited = editor.pick('MOVE1', move)
    t.equal((edited.nature, edited.moves), (nature, [move, *old.moves[1:]]), 'nature and moves in the editor')
    editor.leave('START')
    g.wait_field(900, 'B')
    party = g.rd('gPlayerParty', 600)
    t.equal(party[100 * GENGAR:][:100], edited.raw, 'the edited Pokemon in the party')
    save = g.save_game()
    t.equal(sav.Save(save).block('SB1')[0x238:0x238 + 600], party, 'the party in the save file')
    g.reset(t.write('edited.sav', save))
    g.continue_game(check='CONTINUE leads back to the field')
    t.equal(g.rd('gPlayerParty', 600), party, 'the party after CONTINUE')
    check_sound(t, dex, Mon(party[100 * GENGAR:][:100]), 'after CONTINUE')
