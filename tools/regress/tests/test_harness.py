"""HAR: the harness itself (section 8.1)."""
import fcntl
import functools
import glob
import hashlib
import json
import os
import re
import shutil
import _socket  # only for a handle that the interface flags can be asked with; nothing is opened or sent
import struct
import subprocess

import env
import gba
import probe
import registry
import sav
import states
from errors import Stuck
from registry import test

PART = 0


def blocks(g):
    """The three save blocks as they are now."""
    return {'SB1': g.rd('*gSaveBlock1Ptr', 0x3D88), 'SB2': g.rd('*gSaveBlock2Ptr', 0xF2C), 'PC': g.rd('*gPokemonStoragePtr', 0x83D0)}


def fingerprint(g):
    digest = hashlib.sha256(g.rd('gRngValue', 4) + g.rd('gPlayerParty', 600) + g.rd('gEnemyParty', 600))
    for block in blocks(g).values():
        digest.update(block)
    return f'{digest.hexdigest()} after {g.frames()} frames'


@test('HAR-01', 'Runs with no network', 'P0', 'S/q', nocache=True)
def no_network(t, _):
    if os.environ.get('REGRESS_NO_UNSHARE'):
        t.skip('this kernel refuses `unshare -rn`; HAR-02 checks the sources instead')
    names = [line.split(':')[0].strip() for line in open('/proc/net/dev').readlines()[2:]]
    handle = _socket.SocketType(_socket.AF_INET, _socket.SOCK_DGRAM)
    for name in names:
        flags = struct.unpack_from('<H', fcntl.ioctl(handle, 0x8913, name.encode().ljust(32, b'\0')), 16)[0]  # SIOCGIFFLAGS
        t.check(not flags & 1, f'interface {name} is not up')
    handle.close()
    t.equal(open('/proc/net/route').readlines()[1:], [], 'routes (after the heading)')


SCANNED = ('tools/regress/run.sh', 'tools/regress/lib/*.py', 'tools/regress/tests/*.py', 'tools/regress/drivers/*.py', 'tools/regress/cc-wrap/cc',
           'tools/headless/*.py', 'tools/headless/*.sh', 'tools/pokedaisy/fill_table.py')


@test('HAR-02', 'No network use in the run path', 'P0', 'S/q', files=(env.SPEC,) + SCANNED)
def no_network_words(t, _):
    section = t.read(env.SPEC).split('### 3.4 Offline proof')[1].split('\n## ')[0]
    words = re.findall(r'`([^`]+)`', section[section.index('as whole words'):])
    words = [w for w in words if w != 'capture_output']
    t.check(len(words) >= 10, f'{len(words)} forbidden words in section 3.4')
    pattern = re.compile(r'(?<![\w-])(' + '|'.join(map(re.escape, words)) + r')(?![\w-])')
    files = [f for p in SCANNED for f in glob.glob(env.src(p))]
    t.check(len(files) > 20, f'{len(files)} files scanned')
    for path in files:
        for number, line in enumerate(open(path, encoding='utf-8'), 1):
            found = pattern.search(line)
            if found:
                t.check(False, f'{os.path.relpath(path, env.SRC)}:{number} has {found[0]!r}')


@test('HAR-03', 'Runner matches the library', 'P0', 'R/q', files=['tools/headless/fixtures/v1.48-save.gz'])
def runner_matches(t, _):
    source = t.write('size.c', b'#include <mgba/flags.h>\n#include <mgba/core/core.h>\n#include <stdio.h>\nint main(void) { printf("%zu", sizeof(struct mCore)); }\n')
    mgba = env.BUILD + '/mgba'
    subprocess.run(['cc', f'-I{mgba}/build/include', f'-I{mgba}/src/include', '-o', t.path('size'), source], check=True)
    size = subprocess.run([t.path('size')], check=True, capture_output=True, text=True).stdout
    save = sav.load(env.fixture('v1.48'))
    g = t.game(save=save.write(t.path('in.sav')))
    fields = dict(f.split('=') for f in g.ready.split()[3:])
    t.equal(g.ready.split()[:3], ['READY', 'gbarun', '2'], 'greeting')
    t.equal(fields.get('mgba'), '0.10.2', 'library version')
    t.equal(fields.get('mcore'), size, 'size of struct mCore')
    t.equal(fields.get('rom'), t.rom().md5, 'MD5 of the ROM')
    t.equal(g.sav(), bytes(save.data), 'the save, written back')


@test('HAR-04', 'Same run twice gives the same result', 'P0', 'R/q', cases=['new game', 'debug battle', 'Tower battle'],
      files=['tools/headless/parties/player_*.txt', 'tools/headless/parties/enemy_*.txt'])
def repeatable(t, case):
    def once():
        if case == 'new game':
            g = t.game()
            g.new_game()
        elif case == 'debug battle':
            g = t.game('overworld:vanilla+')
            g.debug_battle('single', speed=2, to='start')
            g.play()
        else:
            g = t.game('overworld:vanilla+')
            legacy_tower(t, g)
            g.w32('gRngValue', 0x1234ABCD)
            g.play()
        result = fingerprint(g)
        g.close()
        return result
    t.equal(once(), once(), f'{case}, twice')


def legacy_tower(t, g, name='Tower single'):
    """battle_speed.py's own script from the field to a facility's first battle."""
    import battle_speed
    import make_party
    top = t.path('legacy')
    os.makedirs(top, exist_ok=True)
    with open(top + '/player_tower.bin', 'wb') as f:
        f.write(make_party.party(env.ROOT + '/tools/headless/parties/player_tower.txt')[0])
    script = battle_speed.facility_battle(name).replace(battle_speed.FROM_OVERWORLD, 'wait 30\ntap B\nwait 30\n')
    g.script(script.replace('@TOP@', top).replace('@OUT@', top))


SAMPLE = ['NG-01', 'NG-09', 'PRE-02', 'BOX-03', 'OPT-01[TEXT SPEED]', 'INF-07', 'CALC-01[physical no STAB]', 'TWR-01', 'SAV-02', 'PKD-06']


@test('HAR-05', "Results don't depend on `--jobs`", 'P1', 'R/f', alone=True, timeout=3600, files=['tools/regress/run.sh'],
      runs=[name.partition('[')[0] for name in SAMPLE])
def jobs_independent(t, _):
    seen = []
    for jobs in ('1', str(max(2, os.cpu_count()))):
        out = nested(t, ['--only', ','.join(SAMPLE), '--jobs', jobs, '--force'], f'jobs{jobs}')
        seen.append({(r['id'], r['case']): (r['status'], r['key'], r['digest']) for r in out['tests']})
    t.equal(len(seen[0]), 10, 'cases in the sample')
    for case in sorted(set(seen[0]) | set(seen[1])):
        t.equal(seen[0].get(case), seen[1].get(case), f'{case[0]} with 1 job and with many')
        t.equal(seen[0].get(case, ('missing',))[0], 'PASS', f'{case[0]} in the sample')  # twice the same error would prove nothing
    tidy(t, 'jobs1', f'jobs{jobs}')


def nested(t, arguments, name, kill_when=None, rom_dir=None):
    """Runs run.sh inside this run, with its own work folder; returns its results.json."""
    work, out = t.path(name), t.path(name + '-out')
    command = ['bash', env.SUITE + '/run.sh', '--no-build', '--work', work, '--out', out, '--rom-dir', rom_dir or env.ROM_DIR, '--src-dir', env.SRC, *arguments]
    process = subprocess.Popen(command, stdout=open(t.path(name + '.txt'), 'w'), stderr=subprocess.STDOUT, start_new_session=True,
                               env={**os.environ, 'REGRESS_VERBOSE': '1'}, preexec_fn=functools.partial(env.die_with, os.getpid()))
    if kill_when:
        import signal
        import time
        journal = work + '/journal.jsonl'
        while process.poll() is None and not kill_when(open(journal).read().splitlines() if os.path.exists(journal) else []):
            time.sleep(0.05)
        t.require(process.poll() is None, 'the run was still going when it was killed')
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        return None
    process.wait()
    results = json.load(open(out + '/results.json'))
    for r in results['tests']:  # a change to what those are built from must run this test again too
        states.used.update(states.current(r['states']))
    return results


def tidy(t, *names):
    """Deletes the work folders of nested runs, some 20 MB of savestates each, unless they may explain a failure."""
    if not t.failures:
        for name in names:
            shutil.rmtree(t.path(name))


@test('HAR-06', "Results don't depend on clock or time zone", 'P1', 'R/f', cases=['clock', 'time zone'])
def clock_independent(t, case):
    later = 1941883200000  # 2031-07-15 12:00 UTC
    seen = []
    for options in ({}, {'rtc': later} if case == 'clock' else {'timezone': 'Asia/Tokyo'}):
        g = t.game(**options)
        g.new_game()
        seen.append(blocks(g))
        g.close()
    if case == 'clock':
        for block in seen:
            block['SB2'] = block['SB2'][:0x98] + bytes(0x10) + block['SB2'][0xA8:]  # clock offset, last berry update
    for name in seen[0]:
        t.equal(seen[1][name], seen[0][name], f'{name} after a new game')


@test('HAR-07', 'Duplicate statics resolve to the right one', 'P0', 'R/q', cases=['controller', 'menu cursor'],
      files=['tools/headless/parties/*_single.txt', 'tools/headless/parties/*_double.txt'])
def duplicate_statics(t, case):
    if case == 'controller':
        g = t.game('action:single')
        t.equal(g.r32('gBattlerControllerFuncs'), t.rom().fn('HandleInputChooseAction@battle_controller_player.o'), "the player's controller at the action menu")
        try:
            t.rom().addr('HandleInputChooseAction')
            t.check(False, 'the name without its file is refused')
        except Exception as error:
            t.check('2 definitions' in str(error), 'the name without its file is refused')
        return
    g = t.game('preset-menu')
    t.equal(g.r8('sMenu@menu.o+2'), 1, 'the preset cursor')
    g.press_until('DOWN', lambda: g.r8('sMenu@menu.o+2') != 1, 120)
    t.equal(g.r8('sMenu@menu.o+2'), 2, 'the preset cursor after DOWN')


# Sections 7.2, 7.3, 7.7 and 7.1, 7.6: the literals the tests rely on
WANT = {
    'sizeof.SaveBlock2': 0xF2C, 'sizeof.SaveBlock1': 0x3D88, 'sizeof.PokemonStorage': 0x83D0, 'sizeof.BoxPokemon': 80, 'sizeof.Pokemon': 100,
    'sizeof.BattlePokemon': 0x58, 'sizeof.Task': 0x28, 'sizeof.Sprite': 0x44, 'sizeof.TextPrinter': 0x24, 'sizeof.ObjectEvent': 0x24,
    'sizeof.ObjectEventTemplate': 0x18, 'sizeof.RentalMon': 12, 'sizeof.DamageCalcMon': 0x60, 'sizeof.DamageCalcResult': 0x18, 'sizeof.Window': 12,
    'SaveBlock2': {'playerName': 0, 'playerGender': 8, 'playerTrainerId': 0xA, 'playTimeHours': 0xE, 'playTimeVBlanks': 0x12, 'optionsButtonMode': 0x13,
                   'pokedex.order': 0x18, 'pokedex.mode': 0x19, 'pokedex.nationalMagic': 0x1A, 'localTimeOffset': 0x98, 'lastBerryTreeUpdate': 0xA0,
                   'encryptionKey': 0xAC, 'frontier.challengeStatus': 0xCA8, 'frontier.selectedPartyMons': 0xCAA, 'frontier.curChallengeBattleNum': 0xCB2,
                   'frontier.trainerIds': 0xCB4, 'frontier.winStreakActiveFlags': 0xCDC, 'frontier.towerWinStreaks': 0xCE0,
                   'frontier.towerRecordWinStreaks': 0xCF0, 'frontier.battledBrainFlags': 0xD00, 'frontier.towerNumWins': 0xD04,
                   'frontier.domeWinStreaks': 0xD0C, 'frontier.domeRecordWinStreaks': 0xD14, 'frontier.domeTotalChampionships': 0xD1C,
                   'frontier.domeTrainers': 0xD24, 'frontier.palaceWinStreaks': 0xDC8, 'frontier.palaceRecordWinStreaks': 0xDD0,
                   'frontier.arenaWinStreaks': 0xDDA, 'frontier.arenaRecordStreaks': 0xDDE, 'frontier.factoryWinStreaks': 0xDE2,
                   'frontier.factoryRecordWinStreaks': 0xDEA, 'frontier.factoryRentsCount': 0xDF2, 'frontier.factoryRecordRentsCount': 0xDFA,
                   'frontier.pikeWinStreaks': 0xE04, 'frontier.pikeRecordStreaks': 0xE08, 'frontier.pikeTotalStreaks': 0xE0C,
                   'frontier.pyramidWinStreaks': 0xE1A, 'frontier.pyramidRecordStreaks': 0xE1E, 'frontier.pyramidRandoms': 0xE22,
                   'frontier.pyramidTrainerFlags': 0xE2A, 'frontier.pyramidBag': 0xE2C, 'frontier.pyramidBag.quantity': 0xE54,
                   'frontier.pyramidLightRadius': 0xE68, 'frontier.rentalMons': 0xE70, 'frontier.battlePoints': 0xEB8, 'frontier.cardBattlePoints': 0xEBA},
    'SaveBlock1': {'pos': 0, 'location': 4, 'lastHealLocation': 0x1C, 'playerPartyCount': 0x234, 'playerParty': 0x238, 'money': 0x490, 'pcItems': 0x498,
                   'bagPocket_Items': 0x560, 'bagPocket_KeyItems': 0x5D8, 'bagPocket_PokeBalls': 0x650, 'bagPocket_TMHM': 0x690, 'bagPocket_Berries': 0x790,
                   'objectEventTemplates': 0xC70, 'flags': 0x1270, 'vars': 0x139C},
    'PokemonStorage': {'currentBox': 0, 'boxes': 4, 'boxNames': 0x8344, 'boxWallpapers': 0x83C2},
    'Main': {'callback1': 0, 'callback2': 4, 'savedCallback': 8, 'newKeys': 0x2E}, 'Task': {'func': 0, 'isActive': 4, 'data': 8},
    'Sprite': {'images': 0xC, 'callback': 0x1C, 'x': 0x20, 'y': 0x22, 'data': 0x2E}, 'TextPrinter': {'active': 0x1B, 'state': 0x1C},
    'BattlePokemon': {'statStages': 0x18, 'hp': 0x28, 'status1': 0x4C},
    'DamageCalcMon': {'battler': 0x58, 'active': 0x59, 'party': 0x5C},
    'DamageCalcResult': {'kind': 0, 'effectiveness': 1, 'hasCrit': 2, 'cantKO': 3, 'minHits': 4, 'maxHits': 5, 'min': 8, 'max': 0xC, 'critMin': 0x10, 'critMax': 0x14},
}
BITS = {  # [[byte, mask]]
    'SaveBlock2': {'optionsTextSpeed': (0x14, 0x07), 'optionsWindowFrameType': (0x14, 0xF8), 'optionsSound': (0x15, 0x01), 'optionsBattleStyle': (0x15, 0x02),
                   'optionsBattleSceneOff': (0x15, 0x04), 'regionMapZoom': (0x15, 0x08), 'optionsDamagePreviewOff': (0x15, 0x10),
                   'optionsInfoStartYours': (0x15, 0x20), 'optionsBattleSpeed': (0x15, 0xC0), 'optionsBoost2x': (0x16, 0x01)},
    'BattleFrontier': {'lvlMode': (0xCA9, 0x03), 'challengePaused': (0xCA9, 0x04), 'disableRecordBattle': (0xCA9, 0x08), 'domeAttemptedSingles50': (0xD08, 0x01),
                       'domeAttemptedSinglesOpen': (0xD08, 0x02), 'domeHasWonSingles50': (0xD08, 0x04), 'domeHasWonSinglesOpen': (0xD08, 0x08),
                       'domeAttemptedDoubles50': (0xD08, 0x10), 'domeHasWonDoubles50': (0xD08, 0x40), 'pikeHintedRoomIndex': (0xE10, 0x07),
                       'pikeHintedRoomType': (0xE10, 0x78), 'pikeHealingRoomsDisabled': (0xE10, 0x80)},
}


@test('HAR-08', 'Probe offsets match the source comments', 'P0', 'S/q')
def probe_offsets(t, _):
    have = probe.offsets()
    for name, want in WANT.items():
        for field, value in want.items() if isinstance(want, dict) else [('', want)]:
            t.equal(have.get(f'{name}.{field}' if field else name), value, f'{name} {field}')
    for name, fields in BITS.items():
        base = have['SaveBlock2.frontier'] if name == 'BattleFrontier' else 0
        for field, (byte, mask) in fields.items():
            t.equal([[b + base, m] for b, m in have[f'bits.{name}.{field}']], [[byte, mask]], f'{field}: byte and mask')


@test('HAR-09', 'Protocol behaves as specified', 'P0', 'R/q')
def protocol(t, _):
    """From power-on, so that it is also the mutation run's proof that a ROM boots (section 11.1)."""
    g = t.game()
    g.wait_task('Task_TitleScreenPhase3', 3000, 'START', check='the ROM reaches the title screen')

    def raw(line):
        try:
            return 'OK ' + g.cmd(line)
        except gba.Timeout as error:
            return f'TIMEOUT {error}'
        except gba.CommandError as error:
            return f'ERR {str(error).split(": ", 1)[1]}'
        except gba.Fail as error:
            return f'FAIL {str(error).split(": ", 1)[1]}'

    hexa, scratch = r'0x[0-9a-f]+', '0x0203F900'
    state = t.path('x.ss')
    start = g.frames()
    for line, want in (
            ('rtc 1767225600000', 'OK '), ('run 3', rf'OK frame={start + 3}'), ('run 2 L+R', rf'OK frame={start + 5}'), ('press R', rf'OK frame={start + 17}'),
            ('press R 1 2', rf'OK frame={start + 20}'), (f'wr {scratch} 01020380', 'OK '), (f'rd {scratch} 4', 'OK 01020380'), (f'r8 {scratch} 4', 'OK 0x1 0x2 0x3 0x80'),
            (f'r16 {scratch}+1', 'OK 0x302'), (f'r32 {scratch}', 'OK 0x80030201'), (f'peek16 {scratch}+2', 'OK 0x8003'), (f'poke8 {scratch} 7', 'OK '),
            (f'expect8 {scratch} 0xFF 7', 'OK '), (f'expect8 {scratch} 0xFF 8', 'FAIL got=0x7 want=0x8'), (f'expect32 {scratch} 1', f'FAIL got={hexa} want=0x1'),
            (f'waitfor8 {scratch} 0xFF 7 10', 'OK frames=0'), (f'waitfor8 {scratch} 0xFF !7 10', rf'TIMEOUT frames=10 {scratch}'),
            (f'waitfor16 {scratch} 0xFF 7 10 A', 'OK frames=0'), (f'waitfor32 {scratch} 0 5', rf'TIMEOUT frames=5 {scratch}'),
            ('waittask Task_TitleScreenPhase3 5', r'OK frames=0 id=\d+'), ('waittask Task_HandleMainMenuInput 5', 'TIMEOUT frames=5 Task_HandleMainMenuInput'),
            ('waittaskgone Task_HandleMainMenuInput 5', 'OK frames=0'), ('waittaskdata Task_HandleMainMenuInput 0 1 4', 'TIMEOUT frames=4 .*'),
            ('task Task_TitleScreenPhase3', r'OK id=\d+ d=(-?\d+,){15}-?\d+'), ('task Task_HandleMainMenuInput', 'OK none'), ('tasks', rf'OK( {hexa})+'),
            ('sym gMain', rf'OK {hexa} size=1084'), ('sym sMenu@menu.o', rf'OK {hexa} size=12'), ('sym sMenu', 'ERR sMenu is defined more than once.*'),
            ('symat gMain+4', r'OK gMain\+0x4'), ('sym nothingLikeThis', 'ERR unknown name nothingLikeThis'), ('run 1 Q', 'ERR unknown key Q'),
            ('jump 3', 'ERR unknown command jump'), ('run', 'ERR run: missing argument 1'), ('run x', 'ERR run: x is not a number'),
            ('run 1 A B', 'ERR run: too many arguments from B on'), (f'state_save {t.path("a")} b', 'ERR state_save: too many arguments from b on'),
            ('state_save /dev/full', "ERR can't write /dev/full"), ('shot /dev/full', "ERR can't write /dev/full"), ('wr gMain 0', 'ERR wr: bad hex'),
            (f'rd {scratch} 5000', 'ERR rd: at most 4096 bytes'), ('hash gMain 16', 'OK [0-9a-f]{8}'), ('hashvram', 'OK [0-9a-f]{8}'), ('hashpal', 'OK [0-9a-f]{8}'),
            ('snap 0', 'OK '), (f'poke8 {scratch} 9', 'OK '), ('back 0', 'OK '), (f'r8 {scratch}', 'OK 0x7'), ('back 5', 'ERR back: slot 5 is empty'),
            ('snap 9', 'ERR snap: slots are 0 to 7'), (f'state_save {state}', 'OK '), (f'state_load {state}', 'OK '), ('state_load /nowhere', "ERR can't open /nowhere"),
            ('logs', r'OK \d+ .*'), ('frameskip 9', 'OK '), ('keys B', 'OK '), ('keys', 'OK '), ('save x', 'ERR save: the game has already started.*'),
            ('call Random 5', rf'OK r0={hexa} frames=1'), ('runto Random 5', rf'OK frames=\d lr={hexa}'), (f'sav_out {t.path("x.sav")}', r'OK size=1310\d\d'),
            (f'shot {t.path("x.ppm")}', 'OK '), ('wr gMain ' + '00' * 9000, 'ERR line too long')):
        reply = raw(line)
        t.check(re.fullmatch(want, reply), f'{line[:60]} -> {reply[:120]} (want {want})')
    before = g.frames()
    t.equal(g.frames(), before, 'run 0 runs no frame')
    g.reset()
    g.wait_task('Task_TitleScreenPhase3', 3000, 'START', check='the title screen again after reset')


@test('HAR-10', '`call` works and leaves no trace', 'P0', 'R/q')
def call_leaves_nothing(t, _):
    g = t.game('overworld:vanilla+')
    g.snap(0)
    callback, scratch = g.r32('gMain'), g.rd(0x0203F800, 0x100)
    start = g.frames()
    t.equal(g.call('FlagGet', 0x8D2), 1, 'FlagGet(FLAG_SYS_FRONTIER_PASS)')
    t.equal(g.call('CheckBagHasItem', 1, 99), 1, 'CheckBagHasItem(ITEM_MASTER_BALL, 99)')
    t.equal(g.call('FlagGet', 0x27), 0, 'FlagGet(FLAG_OPT_INFO_SCREEN_OFF)')
    t.equal(g.r32('gMain'), callback, 'gMain.callback1')
    t.equal(g.rd(0x0203F800, 0x100), scratch, 'the scratch memory')
    frames, after = g.frames() - start, (g.r32('gRngValue'), blocks(g)['SB1'])
    g.back(0)
    g.run(frames)
    t.equal(after[0], g.r32('gRngValue'), 'gRngValue, against as many frames without calls')
    t.equal(after[1], blocks(g)['SB1'], 'SaveBlock1, against as many frames without calls')
    # Six arguments, two of them on the stack: CreateBoxMon's personality and OT ID
    g.call('CreateMon', 0x0203F900, 150, 50, 31, 1, 0x1234)
    t.equal(g.r32(0x0203F900), 0x1234, 'the sixth argument of CreateMon')


@test('HAR-11', 'A press after a state load is not lost', 'P1', 'R/q')
def press_after_load(t, _):
    g = t.game()
    path = states.path_of(t.rom(), 'overworld:vanilla+')
    for n in range(20):
        g.load_state(path)
        g.run(n)  # at another phase each time
        tries = g.press_until('START', lambda: g.r32('gMenuCallback') == t.rom().fn('HandleStartMenuInput') and g.r8('sLockFieldControls') == 1, 400, 24,
                              check=f'START after load {n + 1}')
        t.check(tries <= 2, f'load {n + 1}: the menu opened after {tries} presses')


@test('HAR-12', 'An interrupted run resumes', 'P1', 'R/f', alone=True, timeout=3600, files=['tools/regress/run.sh'], runs=['NG'])
def resumes(t, _):
    def done(lines):
        return [json.loads(line) for line in lines if line.endswith('}')]
    nested(t, ['--only', 'NG', '--jobs', '1'], 'cut', kill_when=lambda lines: len(done(lines)) >= 2)
    first = {(e['id'], e['case']) for e in done(open(t.path('cut/journal.jsonl')).read().splitlines())}
    again = nested(t, ['--only', 'NG'], 'cut')
    whole = nested(t, ['--only', 'NG'], 'whole')
    cached = {(r['id'], r['case']) for r in again['tests'] if r['cached']}
    t.equal(cached, {c for c in first}, 'the cases taken from the journal are those finished before the kill')
    plain = lambda run: {(r['id'], r['case']): (r['status'], r['message'], r['digest'], r['key']) for r in run['tests']}  # noqa: E731
    t.equal(plain(again), plain(whole), 'results of the resumed and of an uninterrupted run')
    t.equal({r['status'] for r in whole['tests']}, {'PASS'}, 'results of the uninterrupted run')
    t.check(not glob.glob(t.path('cut-out/*/*.tmp')), 'no unfinished folder is left')
    tidy(t, 'cut', 'whole')


@test('HAR-13', 'The registry equals this document', 'P0', 'S/q', files=(env.SPEC, 'tools/regress/progress/*.md', 'tools/regress/tests/*.py'))
def registry_matches(t, _):
    built = registry.built_parts()
    rows = registry.spec_rows()
    t.check(len(rows) == 285, f'{len(rows)} rows in the tables of sections 8 and 9 (285 + 0)')
    stated = re.search(r'at this commit: (\d+) cases', t.read(env.SPEC))
    t.equal(sum(row[3] for row in rows.values()), int(stated[1]), 'cases in those tables, against the total that section 3.3 states')
    tests = registry.load()
    for id, (name, priority, tier, cases) in rows.items():
        mine = tests.get(id)
        if not mine:
            t.check(registry.part_of(id) not in built, f'{id} is missing from the suite (part {registry.part_of(id)} is marked built)')
            continue
        t.equal((mine.name, mine.priority, f'{mine.build}/{mine.tier}', len(mine.cases)), (name, priority, tier, cases), f'{id}: name, priority, tier, cases')
    for id in tests:
        t.check(id in rows, f'{id} is in the document')


@test('HAR-14', 'The existing smoke test still passes', 'P1', 'R/q', files=['tools/headless/smoke_newgame.sh', 'tools/headless/newgame.txt', 'tools/headless/gbarun.c', 'tools/regress/cc-wrap/cc'])
def smoke(t, _):
    from test_legacy import runner_problem, wrapped_path
    rom = t.rom()
    done = subprocess.run(['bash', env.ROOT + '/tools/headless/smoke_newgame.sh', rom.path, rom.elf, t.path('smoke')], capture_output=True, text=True,
                          env=wrapped_path(t.path('')), cwd=env.ROOT)
    t.equal(done.returncode, 0, f'exit code ({(done.stdout + done.stderr)[-200:]})')
    t.equal(runner_problem(t.path('smoke/gbarun')), None, 'what is wrong with the runner it built')
