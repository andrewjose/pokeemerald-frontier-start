"""BOX: the 225 preset Pokemon in the PC, from the baked data to the save file (section 8.4); XF-01 and XF-02 (section 9)."""
import re
import struct
import subprocess
from collections import Counter

import env
import mon
import sav
import text
from drivers import pc
from drive import STYLE_MENU
from errors import Stuck
from mon import Mon
from registry import test

PART = 3
HEADER, FILLERS = 'src/data/preset_boxes.h', 'src/preset_parties.c'
FILES = [HEADER]
BAKED_ID = 0x8AAE56E6
MET_FRONTIER, ENGLISH, EMERALD, POKE_BALL, HAS_SPECIES = 58, 2, 3, 4, 2
NAMES = ['OFFENSE', 'STALL', 'BALANCED', 'SPEED', 'TRICKRM', 'RAIN', 'SUN', 'SAND', 'LGD LV50', 'LGD L100', 'FIGHTERS', 'FIGHTS 2', 'SAMPLES', 'FIGHT100']
# Section 7.5: per box, (slots, level) from slot 0 up
LAYOUT = {**{b: [(6, 50), (6, 100)] for b in range(8)}, 8: [(23, 50)], 9: [(23, 100)], 10: [(30, 50)], 11: [(3, 50)], 12: [(10, 50), (10, 100)], 13: [(30, 100)]}
LEVELS = {(b, s): level for b, parts in LAYOUT.items() for s, level in enumerate(level for count, level in parts for _ in range(count))}


def array(source, name):
    """The numbers of an initializer in the header, a list per inner brace."""
    body = re.search(re.escape(name) + r'(?:\[[^\]]*\])+ = \{\n(.*?)\n\};', source, re.S)[1]
    return [[int(v, 0) for v in row.split(',')] for row in re.findall(r'\{([^}]*)\}', body)]


def baked(t):
    """{(box, slot): Mon} as preset_boxes.h has them, and the list of (box, slot) in its order."""
    source = t.read(HEADER)
    places = [tuple(p) for p in array(source, 'sBakedBoxSlots')]
    mons = [Mon(struct.pack('<20I', *words)) for words in array(source, 'sBakedBoxMons')]
    if len(places) != len(mons):
        raise Stuck(f'{len(places)} places for {len(mons)} Pokemon')
    return dict(zip(places, mons)), places


@test('BOX-01', 'Baked data is well formed', 'P1', 'S/q')
def baked_data(t, _):
    mons, places = baked(t)
    dex = mon.Dex(t.rom())
    t.equal(int(re.search(r'#define BAKED_OT_ID (\w+)', t.read(HEADER))[1], 0), BAKED_ID, 'BAKED_OT_ID')
    t.equal(len(places), 225, 'entries')
    t.equal(sorted(places), sorted(LEVELS), 'boxes and slots, each once')
    t.equal(Counter(m.shiny for m in mons.values()), Counter({True: 83, False: 142}), 'shiny and not')
    t.equal({b for (b, _), m in mons.items() if m.shiny}, {10, 11, 12, 13}, 'boxes with shiny Pokemon')
    t.equal(sum(m.ivs != [31] * 6 for m in mons.values()), 11, 'Pokemon with a set Hidden Power type')
    for (b, s), m in mons.items():
        where = f'box {b} slot {s}'
        t.check(m.valid, f'{where}: checksum')
        level = dex.level(m)
        t.equal(level, LEVELS[b, s], f'{where}: level')
        t.equal((m.flags, m.language, m.metgame, m.ball, m.metloc, m.metlevel, m.ppups, m.otid),
                (HAS_SPECIES, ENGLISH, EMERALD, POKE_BALL, MET_FRONTIER, level, 0xFF, BAKED_ID),
                f'{where}: flags, language, game, ball, met location, met level, PP bonuses, OT ID')
        t.check(set(m.ivs) <= {30, 31}, f'{where}: IVs {m.ivs}')


# --- BOX-02: the filler functions, on the PC ---------------------------------

STUB = '''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef int8_t s8; typedef int16_t s16; typedef int32_t s32; typedef u8 bool8;
#define TRUE 1
#define FALSE 0
#define ARRAY_COUNT(a) (sizeof(a) / sizeof((a)[0]))
#define EOS 0xFF
#define PARTY_SIZE 6
#define BOX_NAME_LENGTH 8
#define NUM_NATURES 25
#define OT_ID_PLAYER_ID 0
#define CpuCopy32(from, to, size) memcpy(to, from, size)
enum { MON_DATA_HELD_ITEM, MON_DATA_MOVE1, MON_DATA_MOVE2, MON_DATA_MOVE3, MON_DATA_MOVE4, MON_DATA_PP_BONUSES,
       MON_DATA_HP_IV, MON_DATA_ATK_IV, MON_DATA_DEF_IV, MON_DATA_SPEED_IV, MON_DATA_SPATK_IV, MON_DATA_SPDEF_IV,
       MON_DATA_HP_EV, MON_DATA_ATK_EV, MON_DATA_DEF_EV, MON_DATA_SPEED_EV, MON_DATA_SPATK_EV, MON_DATA_SPDEF_EV,
       MON_DATA_COUNT, MON_DATA_OT_NAME, MON_DATA_OT_GENDER };
struct BoxPokemon { u32 personality; u32 species, level; u32 data[MON_DATA_COUNT]; };
struct Pokemon { struct BoxPokemon box; };
struct SaveBlock2 { u8 playerName[8], playerGender, playerTrainerId[4]; };
extern struct SaveBlock2 *gSaveBlock2Ptr;
extern struct Pokemon gPlayerParty[PARTY_SIZE];
extern u8 gPlayerPartyCount;
extern u16 gSpecialVar_0x8004, gSpecialVar_0x8005;
void CreateMon(struct Pokemon *, u16 species, u8 level, u8 iv, u8 fixed, u32 personality, u8 otType, u32 otId);
void SetMonData(struct Pokemon *, s32 field, const void *value);
void SetBoxMonAt(u8 box, u8 slot, struct BoxPokemon *);
u8 *GetBoxNamePtr(u8 box);
struct BoxPokemon *GetBoxedMonPtr(u8 box, u8 slot);
#define MonRestorePP(mon)
#define CalculateMonStats(mon)
#define ZeroPlayerPartyMons()
#define BoxMonToMon(from, to)
#define SetBoxMonData(mon, field, value)
#define SetBoxMonPersonalityAndOtId(mon, personality, otId)
#define IsShinyOtIdPersonality(otId, personality) 0
'''
DRIVER = '''
#include "%s"
static struct SaveBlock2 sSave;
struct SaveBlock2 *gSaveBlock2Ptr = &sSave;
struct Pokemon gPlayerParty[PARTY_SIZE];
u8 gPlayerPartyCount;
u16 gSpecialVar_0x8004, gSpecialVar_0x8005;
static struct BoxPokemon sAny;
static u8 sName[16];
u8 *GetBoxNamePtr(u8 box) { return sName; }
struct BoxPokemon *GetBoxedMonPtr(u8 box, u8 slot) { return &sAny; }
void CreateMon(struct Pokemon *mon, u16 species, u8 level, u8 iv, u8 fixed, u32 personality, u8 otType, u32 otId)
{
    int i;
    memset(mon, 0, sizeof(*mon));
    mon->box.species = species, mon->box.level = level, mon->box.personality = personality;
    for (i = 0; i < 6; i++)
        mon->box.data[MON_DATA_HP_IV + i] = iv;
}
void SetMonData(struct Pokemon *mon, s32 field, const void *value)
{
    mon->box.data[field] = field <= MON_DATA_MOVE4 ? *(const u16 *)value : *(const u8 *)value;
}
void SetBoxMonAt(u8 box, u8 slot, struct BoxPokemon *mon)
{
    int i;
    printf("%%u %%u %%u %%u %%u", box, slot, mon->species, mon->level, mon->personality);
    for (i = 0; i < MON_DATA_COUNT; i++)
        printf(" %%u", mon->data[i]);
    printf("\\n");
}
int main(void)
{
    int i;
    for (i = 0; i < 4; i++)
        sSave.playerTrainerId[i] = BAKED_OT_ID >> 8 * i;
    for (i = 0; i < NUM_ARCHETYPES_BASE; i++)
        sFillers[i](50, i, 0), sFillers[i](100, i, 6);
    FillLegendaryBox(50, 8);
    FillLegendaryBox(100, 9);
    FillTowerFightersBox(50, BOX_TOWER_FIGHTERS_L50);
    FillTowerFightersOverflowBox(BOX_TOWER_FIGHTERS_OVRF);
    FillTowerSamplesBox(BOX_TOWER_SAMPLES);
    FillTowerFightersBox(100, BOX_TOWER_FIGHTERS_L100);
    return 0;
}
'''
FILLER_HEADERS = [f'include/constants/{name}.h' for name in ('species', 'moves', 'items', 'pokemon', 'characters')]


@test('BOX-02', 'Baked data matches the filler tables', 'P2', 'S/f', files=[FILLERS, *FILLER_HEADERS])
def fillers(t, _):
    dex, (mons, _) = mon.Dex(t.rom()), baked(t)
    for path in (FILLERS, *FILLER_HEADERS):  # the compiler reads them where the guard can't see it
        t.read(path)
    t.write('global.h', STUB.encode())
    for name in re.findall(r'#include "(\w+\.h)"', t.read(FILLERS)):
        if name != 'global.h':
            t.write(name, b'')
    source, program = t.write('fill.c', (DRIVER % env.src(FILLERS)).encode()), t.path('fill')
    built = subprocess.run(['cc', '-w', '-iquote', t.folder, '-iquote', env.src('include'), '-iquote', env.src('src'), '-o', program, source], capture_output=True, text=True)
    if built.returncode:
        raise Stuck(f'the fillers do not compile: {built.stderr[:600]}')
    rows = [[int(v) for v in line.split()] for line in subprocess.run([program], check=True, capture_output=True, text=True).stdout.splitlines()]
    t.equal(len(rows), 225, 'Pokemon the fillers make')
    t.equal({(r[0], r[1]) for r in rows}, set(mons), 'their boxes and slots')
    for box, slot, species, level, personality, item, *data in rows:
        m = mons.get((box, slot))
        if not m:
            continue
        moves, ups, ivs, evs = data[:4], data[4], data[5:11], data[11:17]
        made = Mon(bytes(m))  # to read shininess and the Hidden Power type the same way on both sides
        made.pid, made.otid, made.ivs = personality, BAKED_ID, ivs
        t.equal((m.species, dex.level(m), m.nature, m.item, m.moves, m.evs, m.shiny, m.hidden_power, m.ivs, m.ppups),
                (species, level, made.nature, item, moves, evs, made.shiny, made.hidden_power, ivs, ups),
                f'box {box} slot {slot}: species, level, nature, item, moves, EVs, shiny, Hidden Power, IVs, PP bonuses')


# --- The boxes of a new game -------------------------------------------------

def check_boxes(t, g, same_gender=False):
    """BOX-03: every slot against the baked data and the player."""
    dex, (want, _), data = mon.Dex(g.rom), baked(t), pc.storage(g)
    name, gender, trainer = g.rd('*gSaveBlock2Ptr', 7), g.r8('*gSaveBlock2Ptr+8'), g.r32('*gSaveBlock2Ptr+0xA')
    for (b, s), raw in pc.slots(data).items():
        where = f'box {b} slot {s}'
        if (b, s) not in want:
            t.check(not any(raw), f'{where} is empty')
            continue
        m, bake = Mon(raw), want[b, s]
        t.check(m.valid, f'{where}: checksum')
        t.equal((m.flags, m.otid, m.otgender), (HAS_SPECIES, trainer, gender), f'{where}: flags, OT ID, OT gender')
        t.equal(m.otname, name, f'{where}: OT name')
        t.equal((m.nickname, m.language), (bake.nickname, bake.language), f'{where}: nickname, language')
        t.equal(m.fields(), bake.fields(), f'{where}: decrypted data')
        t.equal((m.nature, m.shiny), (bake.nature, bake.shiny), f'{where}: nature, shiny')
        if same_gender and bake.shiny:
            t.equal(dex.gender(m), dex.gender(bake), f'{where}: gender')
    t.equal(data[0], 0, 'open box')


def after_new_game(t, trainer=None, gender=None, name=None, max=1500):
    """From the style menu, with another player written, to the field."""
    g = t.game('style-menu:vanilla+')
    if trainer is not None:
        g.w32('*gSaveBlock2Ptr+0xA', trainer)
    if gender is not None:
        g.w8('*gSaveBlock2Ptr+8', gender)
    if name:
        g.wr('*gSaveBlock2Ptr', text.encode(name, 8))
    g.choose(STYLE_MENU, 0)
    g.wait_until(g.free_roam, max, what='free roam')
    return g


@test('BOX-03', 'All 225 box Pokemon are right after a new game', 'P0', 'R/q')
def new_game_boxes(t, _):
    check_boxes(t, t.game('overworld:vanilla+'))


@test('BOX-04', 'Box names and wallpapers', 'P1', 'R/q')
def names(t, _):
    data = pc.storage(t.game('overworld:vanilla+'))
    for box, name in enumerate(NAMES):
        t.equal(text.decode(data[0x8344 + 9 * box:][:9]), name, f'name of box {box}')
    t.equal(list(data[0x83C2:0x83C2 + 14]), [b % 4 for b in range(14)], 'wallpapers')


@test('BOX-05', 'Re-keying holds for ordinary trainer IDs', 'P1', 'R/f',
      cases=[(f'0x{i:08X}', i) for i in (BAKED_ID, 0x00000100, 0x12345678, 0xD32A8F23)])
def other_trainers(t, trainer):
    g = after_new_game(t, trainer)
    t.equal(g.r32('*gSaveBlock2Ptr+0xA'), trainer, 'trainer ID')
    check_boxes(t, g, same_gender=True)


@test('BOX-06', "A girl's boxes carry her gender and name", 'P1', 'R/f')
def girl(t, _):
    g = after_new_game(t, gender=1, name='MAY')
    filled = {place: Mon(raw) for place, raw in pc.slots(pc.storage(g)).items() if any(raw)}
    t.equal(len(filled), 225, 'Pokemon')
    for (b, s), m in filled.items():
        t.equal((m.otgender, text.decode(m.otname)), (1, 'MAY'), f'box {b} slot {s}: OT gender and name')


@test('BOX-07', 'PC screen works on the boxes', 'P1', 'R/f')
def pc_screen(t, _):
    g = t.game('overworld:vanilla+')
    before, party = pc.storage(g), pc.party(g)
    free = next(s for s in range(pc.IN_BOX) if (0, s) not in LEVELS)
    pc.open_pc(g, check='the debug menu opens the PC')
    pc.pc_party(g)
    g.move_cursor(lambda: g.s8('sCursorPosition'), 5)
    pc.wait_pc(g)
    pc.pc_take(g, pc.pc_actions(g), pc.PC_STORE)
    g.wait_task('Task_DepositMenu', 300)
    g.wait8('*sStorage', 1, 300)
    g.press_until('A', lambda: not g.task('Task_DepositMenu'), 300, what='box 1')  # the box it proposes
    pc.wait_pc(g)
    t.equal(pc.party(g)[:580], party[:500] + bytes(80), 'the party without its last Pokemon')
    g.press_until('B', lambda: not g.task('Task_PokeStorageMain'), 300, what='closing the party panel')
    pc.wait_pc(g)
    pc.pc_box_slot(g, 0)
    pc.pc_take(g, pc.pc_actions(g), pc.PC_WITHDRAW)
    pc.wait_pc(g)
    after = pc.slots(pc.storage(g))
    want = pc.slots(before)
    withdrawn, want[0, free], want[0, 0] = want[0, 0], party[500:580], bytes(80)
    for place in want:
        t.equal(after[place], want[place], f'box {place[0]} slot {place[1]}')
    now = pc.party(g)
    t.equal(now[:500], party[:500], 'party slots 0 to 4')
    t.equal(now[500:580], withdrawn, 'party slot 5')
    bad = [place for place, raw in after.items() if raw[0x13] & 1]
    t.equal(bad, [], 'bad eggs')


@test('BOX-08', 'Boxes survive save and reload', 'P0', 'R/q')
def reload_boxes(t, _):
    g = t.game('overworld:vanilla+')
    before = pc.storage(g)
    save = g.save_game()
    t.equal(sav.Save(save).block('PC'), before, 'the PC in the save file')
    g.reset(t.write('boxes.sav', save))
    g.continue_game(check='CONTINUE leads back to the field')
    t.equal(pc.storage(g), before, 'the PC after CONTINUE')


@test('BOX-09', 'Boxes fill without a wait (v1.38)', 'P1', 'R/q')
def quick_fill(t, _):
    g = t.game('style-menu:vanilla+')
    start = g.frames()
    g.choose(STYLE_MENU, 0)
    g.wait_until(g.free_roam, 600 - (g.frames() - start), check='free to walk within 600 frames of the choice')
    took = g.frames() - start
    t.check(took < 600, f'{took} frames from the choice to walking')


# --- Suspected bugs (section 9) ----------------------------------------------

REKEY = re.compile(r'^static u32 GetShinyPersonalityForOtId\(u32 oldPersonality, u32 otId\)\n\{.*?^\}', re.S | re.M)
REKEYED = re.compile(r'if \(IsShinyOtIdPersonality\(BAKED_OT_ID, personality\)\)\s+personality = GetShinyPersonalityForOtId\(personality, otId\);\s+'
                     r'SetBoxMonPersonalityAndOtId\(mon, personality, otId\);')
EVERY_ID = """#include <stdio.h>
typedef unsigned int u32; typedef unsigned char u8; typedef unsigned short u16;
#define NUM_NATURES 25
%s
int main(void) {
    static const u32 olds[] = { %s };
    for (u32 id = 0; id < 0x10000; id++) // only the XOR of an ID's halves counts
        for (u32 i = 0; i < sizeof olds / sizeof *olds; i++) {
            u32 new = GetShinyPersonalityForOtId(olds[i], id);
            if ((new >> 16 ^ (new & 0xFFFF) ^ id) >= 8) { printf("0x%%04x\\n", id); break; }
        }
    return 0;
}
"""


def losing_ids(t):
    """Of the 65536 values that the XOR of a trainer ID's halves can have, those that leave a shiny Pokemon not shiny. It runs the
    game's own function, compiled for this machine, so a change to it counts; one that no longer fits in here is an error."""
    source = t.read(FILLERS)
    function = REKEY.search(source)
    if not function or not REKEYED.search(source):
        raise Stuck(f'GetShinyPersonalityForOtId or its use in {FILLERS} was rewritten: this test must follow')
    olds = [m.pid for m in baked(t)[0].values() if m.shiny]
    t.equal(len(olds), 83, 'shiny Pokemon in the baked data')
    program = t.write('every_id.c', (EVERY_ID % (function[0], ', '.join(f'0x{old:08x}u' for old in olds))).encode())
    subprocess.run(['cc', '-O2', '-o', t.path('every_id'), program], check=True)
    return subprocess.run([t.path('every_id')], check=True, capture_output=True, text=True).stdout.split()


@test('XF-01', 'Shiny box Pokemon stay shiny for every trainer ID', 'P2', 'R/f', cases=['all trainer IDs', '0xFFFE0000'], xfail='BUG-01', files=[FILLERS])
def always_shiny(t, case):
    if case == 'all trainer IDs':
        lost = losing_ids(t)
        t.check(len(lost) in (0, 277), f'as many IDs as section 9 says, or none: {len(lost)}')
        t.known_bug(not lost, f'of 65536 IDs, {len(lost)} lose a shiny Pokemon, want 0')
        return
    g = after_new_game(t, int(case, 0), max=20000)  # every search runs to its end, which takes its time
    before, after = shiny_ones(t, g)
    kept = sum(m.shiny for m in after)
    t.check(kept in (0, 83), f'this ID loses all of them or none: {kept} are shiny')
    t.known_bug(kept == 83, f'shiny Pokemon in the PC: got {kept}, want 83')


def shiny_ones(t, g):
    """The 83 Pokemon that are shiny in the baked data: {place: Mon} as baked, and [Mon] as they are in the PC now."""
    before = {place: m for place, m in baked(t)[0].items() if m.shiny}
    mons = pc.slots(pc.storage(g))
    after = [Mon(mons[place]) for place in before]
    trainer = g.r32('*gSaveBlock2Ptr+0xA')
    t.check(all(m.valid and m.otid == trainer and m.species == before[place].species for place, m in zip(before, after)),
            'each is in its place in the PC, with the player\'s ID and a good checksum')
    return before, after


OTHER_GENDER = [(10, 11), (10, 16), (10, 28), (13, 11), (13, 16), (13, 28)]  # box, slot: three of FIGHTERS, and the same three of FIGHT100


@test('XF-02', 'Re-keyed shiny Pokemon keep their gender', 'P2', 'R/f', xfail='BUG-02')
def same_gender(t, _):
    g = after_new_game(t, 0x00003F43)
    dex, (before, after) = mon.Dex(g.rom), shiny_ones(t, g)
    t.check(all(m.shiny for m in after), 'all are still shiny')
    changed = [place for place, m in zip(before, after) if dex.gender(m) != dex.gender(before[place])]
    t.check(changed in ([], OTHER_GENDER), f'the six that section 9 names have the other gender, or none has: {changed}')
    t.known_bug(not changed, f'{len(changed)} shiny Pokemon have the other gender: {changed}')
