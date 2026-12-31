#!/usr/bin/env python3
"""Battle speed tests: the same battles at 1x, 2x and 3x must end the same way.

Usage: tools/headless/battle_speed.py ROM [--out DIR] [--only NAME,NAME...] [--seeds N] [--jobs N]

Needs the ELF and link map next to the ROM, libmgba-dev and arm-none-eabi-nm.
With the ROM of `make modern BATTLE_SPEED_STATS=1` it also checks step costs and
dropped frames. Exits 1 if anything fails. tools/headless/README.md lists the tests.
"""
import argparse
import gzip
import hashlib
import os
import re
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import make_party  # noqa: E402

SPEEDS = (0, 1, 2)  # optionsBattleSpeed: 1x, 2x, 3x
INSTANT = 3         # optionsTextSpeed
MAX_RATIO = {1: 0.70, 2: 0.65}    # battle length against 1x
MAX_DROPPED = {1: 1.5, 2: 1.75}   # dropped frames against 1x
SEEDS = (0x1234ABCD, 0x00C0FFEE, 0x5EED0001, 0x0BADF00D, 0x7E57AB1E)
KINDS = {  # debug-menu entry, parties
    'single': (1, 'player_single', 'enemy_single'),
    'double': (2, 'player_double', 'enemy_double'),
    'multi': (3, 'player_double', 'enemy_double'),
    'sound': (1, 'player_sound', 'enemy_sound'),
}
OPTIONS = '*gSaveBlock2Ptr+0x15'  # high byte of the options word: speed 0xC0, scene off 0x04, style SET 0x02


class Failure(Exception):
    pass


class Bench:
    def __init__(self, rom, out):
        self.rom, self.out = os.path.abspath(rom), os.path.abspath(out)
        self.runner = os.path.join(self.out, 'gbarun')
        os.makedirs(self.out, exist_ok=True)
        subprocess.run(['cc', '-O2', '-o', self.runner, f'{HERE}/gbarun.c', '-lmgba', '-lm'], check=True)
        nm = subprocess.run(['arm-none-eabi-nm', self.rom[:-3] + 'elf'], check=True, capture_output=True, text=True).stdout
        with open(f'{self.out}/symbols.txt', 'w') as f:
            f.write(nm)
        self.names = {line.split()[-1] for line in nm.splitlines()}
        self.stats = 'gBattleSpeedStats' in self.names
        # Two files define HandleInputChooseAction; the PokeDaisy table knows the player's
        table = subprocess.run([sys.executable, f'{HERE}/../pokedaisy/fill_table.py', '--print', self.rom],
                               check=True, capture_output=True, text=True).stdout
        self.choose_action = re.search(r'^config\.handleInputChooseAction (\w+)$', table, re.M)[1]
        for name in os.listdir(f'{HERE}/parties'):
            with open(f'{self.out}/{name[:-4]}.bin', 'wb') as f:
                f.write(make_party.party(f'{HERE}/parties/{name}')[0])

    def run(self, tag, script, check=True):
        """Runs a script; returns its folder and {mark: frame}."""
        folder = f'{self.out}/{tag}'
        os.makedirs(folder, exist_ok=True)
        path = f'{folder}/script.txt'
        lead = f'symbols {self.out}/symbols.txt\ndef PlayerChooseAction {self.choose_action}|1\n'
        with open(path, 'w') as f:
            f.write(lead + script.replace('@OUT@', folder).replace('@TOP@', self.out))
        done = subprocess.run([self.runner, self.rom, path], capture_output=True, text=True)
        with open(f'{folder}/log.txt', 'w') as f:
            f.write(done.stdout + done.stderr)
        if check and done.returncode:
            bad = [line for line in (done.stdout + done.stderr).splitlines() if re.search('FAIL|TIMEOUT|unknown|can\'t', line)]
            raise Failure(f'{tag}: ' + '; '.join(bad or [f'exit code {done.returncode}']))
        return folder, {name: int(frame) for frame, name in re.findall(r'^\[(\d+)\] mark (\S+)$', done.stdout, re.M)}


# --- Script pieces ----------------------------------------------------------

def menu(*keys):
    """Debug and START menu presses, with time for the menu to react."""
    out = []
    for key in keys:
        name, _, count = key.partition('*')
        out += [f'tap {name}', 'wait 8'] * int(count or 1)
    return '\n'.join(out) + '\n'


def new_game(preset=''):
    """newgame.txt, optionally moving the cursor on the preset menu first (UP or DOWN)."""
    script = open(f'{HERE}/newgame.txt').read()
    if preset:
        script = script.replace('shot @OUT@/04_preset.ppm\n', f'shot @OUT@/04_preset.ppm\ntap {preset}\nwait 10\n')
    return script.replace('@CALLBACK2@', 'gMain+4').replace('@WANT@', 'CB2_Overworld|1')


FROM_OVERWORLD = 'state_load @TOP@/overworld/overworld.ss\nwait 30\ntap B\nwait 30\n'  # the first press after a load can be lost


def debug_battle(kind, speed=None, seed=SEEDS[0], frontier_rules=1, start=FROM_OVERWORLD, text=None, before=''):
    """From the overworld to the first frame of a debug-menu battle."""
    entry, player, enemy = KINDS[kind]
    count = make_party.party(f'{HERE}/parties/{player}.txt')[1]
    return (start + 'hold R 2\nhold R+START 4\nwait 40\n'
            + menu('DOWN*3', 'A') + 'wait 10\n'            # Battle Test
            + menu(f'DOWN*{entry}', 'A') + 'wait 10\n'
            + menu('DOWN*10', 'A') + 'wait 10\n'           # AI flags: continue
            + menu('DOWN*8', 'A') + 'wait 10\n'            # terrain: Building
            + menu('DOWN*6')                               # enemy party: Continue
            + f'load @TOP@/{player}.bin gPlayerParty\npoke8 gPlayerPartyCount {count}\n'
            + f'load @TOP@/{enemy}.bin gEnemyParty\n'
            + f'poke8 gDebugFrontierRules {frontier_rules}\n'
            + f'setbits8 {OPTIONS} 0x02 0x02\n'            # SET: no "switch POKeMON?" prompt
            + (f'setbits8 {OPTIONS} 0xC0 {speed << 6}\n' if speed is not None else '')
            + (f'setbits8 *gSaveBlock2Ptr+0x14 0x07 {text}\n' if text is not None else '')
            + before + 'tap A\nwaitfor32 gMain+4 BattleMainCB2|1 1500\n'
            + f'poke32 gRngValue {seed}\nmark start\n')


TRACES = ''.join(f'trace32 gPokemonCryMusicPlayers+{0x40 * i + 4} @OUT@/cry_status{i}.txt\n'
                 f'trace32 gPokemonCryTracks+{2 * 0x50 * i + 0x20} @OUT@/cry_chan{i}.txt\n' for i in (0, 1))
# The counters that stop a long sound effect: a move's after 90 frames, others after 30
TRACES += 'trace32 sSoundAnimFramesToWait @OUT@/limit_move.txt\ndef healthBoxesDataPtr *gBattleSpritesDataPtr+4\n'
TRACES += ''.join(f'trace32 *healthBoxesDataPtr+{12 * i + 8} @OUT@/limit_battler{i}.txt\n' for i in range(4))  # soundTimer
DUMPS = ''.join(f'dump {name} {size} @OUT@/{file}.bin\n' for name, size, file in (
    ('gRngValue', 4, 'rng'),  # first, and on the frame the battle ends: the overworld draws numbers too
    ('gBattleOutcome', 1, 'outcome'), ('gPlayerParty', 600, 'player'), ('gEnemyParty', 600, 'enemy'), ('gBattleMons', 352, 'mons')))


def play(bench, limit=60000):
    """The battle itself, with fixed choices, and what it left behind."""
    return (TRACES + f'autobattle {limit} @OUT@/menus.txt\nmark end\n' + DUMPS + 'trace_off\n'
            + ('dump gBattleSpeedStats 0x72 @OUT@/stats.bin\n' if bench.stats else ''))


# --- Results ----------------------------------------------------------------

class Battle:
    def __init__(self, bench, folder, marks):
        self.frames = marks['end'] - marks['start']
        parts = []
        for name in ('rng', 'outcome', 'player', 'enemy', 'mons'):
            data = bytearray(open(f'{folder}/{name}.bin', 'rb').read())
            if name == 'mons':  # bytes the game never sets: one unused, and the nicknames after their end
                for i in range(0, 352, 88):
                    data[i + 0x23] = 0
                    end = data.find(0xFF, i + 0x30, i + 0x3B)
                    if end >= 0:
                        data[end:i + 0x3B] = b'\xff' * (i + 0x3B - end)
            parts.append(bytes(data))
        self.outcome = parts[1][0]
        self.result = hashlib.md5(b''.join(parts)).hexdigest()[:12]
        self.cries = self.lost_cries = 0
        for i in (0, 1):
            status, chan = ([int(x, 16) for x in open(f'{folder}/cry_{what}{i}.txt')] for what in ('status', 'chan'))
            self.cries += sum(1 for a, b in zip(chan, chan[1:]) if b and not a)
            # A started cry (status 0) must get a channel from the sound engine
            self.lost_cries += sum(1 for f, s in enumerate(status) if s == 0 and not any(chan[f:f + 4]) and f + 4 < len(chan))
        self.cut, self.cut_early = 0, 0  # sounds stopped by a limit, and those that got less time than they should
        for name, last in [('move', 90)] + [(f'battler{i}', 29) for i in range(4)]:
            run = longest = 0
            for line in open(f'{folder}/limit_{name}.txt'):
                value = int(line, 16) & 0xFF
                if value:
                    run, longest = run + 1, max(longest, value)
                    continue
                if longest >= last:
                    self.cut += 1
                    self.cut_early += run < last - 1
                run = longest = 0
        self.menus = open(f'{folder}/menus.txt').read().splitlines()
        self.stats = None
        if bench.stats:
            raw = open(f'{folder}/stats.bin', 'rb').read()
            frames, steps, lines = struct.unpack_from('<3I', raw)
            hist = struct.unpack_from('<4I', raw, 0x0C)
            words = struct.unpack_from('<43H', raw, 0x1C)  # from stopReason on
            self.stats = dict(frames=frames, steps=steps, average=lines / max(steps, 1), hist=hist[1:], stops=words[:10],
                              longest=words[13], dropped=words[42])

    def describe(self, base):
        text = f'{self.frames:6} frames  {self.frames / base.frames:4.2f}  outcome {self.outcome}  cries {self.cries}  sounds cut {self.cut}'
        if self.stats:
            s = self.stats
            text += (f'  steps/frame {s["steps"] / max(s["frames"], 1):4.2f}  step {s["average"]:4.1f} lines (longest {s["longest"]})'
                     f'  dropped {s["dropped"]}  stops {",".join(map(str, s["stops"]))}')
        return text


def compare(runs, thresholds=True):
    """runs: {speed: Battle}. A list of what is wrong."""
    base, wrong = runs[0], []
    for speed, run in runs.items():
        name = f'{speed + 1}x'
        if run.result != base.result:
            wrong.append(f'{name} ends differently from 1x')
        if run.lost_cries:
            wrong.append(f'{name} lost {run.lost_cries} cries')
        if run.cries != base.cries:
            wrong.append(f'{name} played {run.cries} cries, 1x {base.cries}')
        # Faster animations leave more of a long sound for after them, so the count may grow
        if run.cut_early:
            wrong.append(f'{name} stopped {run.cut_early} of {run.cut} long sounds too early')
        if run.menus != base.menus:
            differ = [i for i, (a, b) in enumerate(zip(run.menus, base.menus)) if a != b]
            wrong.append(f'{name} shows something else at {len(differ)} of {len(base.menus)} menus and messages, first at {(differ or ["the end"])[0]}')
        if speed and thresholds:
            if MAX_RATIO[speed] and run.frames > MAX_RATIO[speed] * base.frames:
                wrong.append(f'{name} took {run.frames / base.frames:.2f} of 1x, more than {MAX_RATIO[speed]}')
            if MAX_DROPPED[speed] and run.stats and run.stats['dropped'] > MAX_DROPPED[speed] * base.stats['dropped']:
                wrong.append(f'{name} dropped {run.stats["dropped"]} frames, 1x {base.stats["dropped"]}')
    return wrong


def opening(bench, tag, speed, hold='', patch=''):
    """Video frames of the screen transition (with the battle's loading) and of the intro slide."""
    before = hold + patch + 'trace32 gMain+4 @OUT@/cb2.txt\ntrace32 gScanlineEffect+0x14 @OUT@/scanline.txt\n'
    script = debug_battle('single', speed, before=before) + 'wait 400\ntrace_off\nkeys\n' + UNTIL_ACTION + 'wait 40\nshot @OUT@/action.ppm\n'
    folder, _ = bench.run(tag, script)
    cb2 = [int(x, 16) for x in open(f'{folder}/cb2.txt')]
    start = cb2.index(cb2[-1])  # BattleMainCB2
    slide = [(int(x, 16) >> 8) & 0xFF for x in open(f'{folder}/scanline.txt')][start:]
    return start, sum(1 for state in slide if state == 1), folder


def test_opening(bench, seeds):
    """The screen transition and the intro slide follow the speed, and holding R."""
    def one():
        cases = {'1x': (0, ''), '2x': (1, ''), '3x': (2, ''), 'held': (0, 'keys R\n')}
        seen = {name: opening(bench, f'opening-{name}', speed, hold) for name, (speed, hold) in cases.items()}
        base = seen['1x']
        report = [f'{name}: transition {t} frames, slide {s}' for name, (t, s, _) in seen.items()]
        wrong = []
        for name in ('2x', '3x', 'held'):
            t, s, folder = seen[name]
            if t >= 0.8 * base[0] or s >= 0.75 * base[1]:
                wrong.append(f'{name} is not faster: {report}')
            if open(f'{folder}/action.ppm', 'rb').read() != open(f'{base[2]}/action.ppm', 'rb').read():
                wrong.append(f'the first menu looks different at {name}')
        return report, wrong
    yield 'transition and intro slide', one


# --- Tests: each yields (name, function); a function returns (report lines, problems) ---

def test_battles(bench, seeds, text=None):
    def one(kind, seed):
        runs, tag = {}, f'{kind}-{seed:08x}' + ('' if text is None else f'-text{text}')
        for speed in SPEEDS:
            runs[speed] = Battle(bench, *bench.run(f'{tag}-{speed + 1}x', debug_battle(kind, speed, seed, text=text) + play(bench)))
            if text == INSTANT:  # a message prints inside one step; whether it is ever seen printing is chance
                runs[speed].menus = [line for line in runs[speed].menus if not line.startswith('message')]
        return [f'{tag} {s + 1}x {r.describe(runs[0])}' for s, r in runs.items()], compare(runs)
    for kind in KINDS:
        for seed in SEEDS[:seeds]:
            yield f'{kind} {seed:08x}', lambda k=kind, s=seed: one(k, s)


def test_instant(bench, seeds):
    """INSTANT text, as in the MODERN preset (which is 2x): one seed of each kind of battle."""
    for name, function in test_battles(bench, 1, INSTANT):
        yield f'INSTANT text, {name}', function


def test_repeatable(bench, seeds):
    """The harness itself: the same 1x battle three times, and the fixtures reach the battle."""
    def one():
        script = debug_battle('double', 0) + 'wait 600\ndump gBattleMons 2 @OUT@/species.bin\n' + play(bench)
        runs = [(folder, Battle(bench, folder, marks)) for folder, marks in
                (bench.run(f'repeat-{i}', script) for i in range(3))]
        wrong = []
        if len({(b.result, b.frames, b.cries) for _, b in runs}) != 1:
            wrong.append('three identical runs differ')
        if struct.unpack('<H', open(f'{runs[0][0]}/species.bin', 'rb').read())[0] != make_party.SPECIES['SPECIES_SWAMPERT']:
            wrong.append("the player's first Pokemon is not the fixture's")
        return [f'3 runs of {runs[0][1].frames} frames'], wrong
    yield 'harness repeats', one


OPEN_OPTION = 'tap START\nwait 30\n' + menu('DOWN*6', 'A') + 'wait 90\n'  # from the overworld, cursor on POKeDEX
TO_SPEED_ROW = menu('DOWN*2')
CONTINUE = '''wait 900
tap START
wait 120
tap START
wait 120
tap A
wait 150
tap A
wait 240
taps B 6
wait 30
expect32 gMain+4 CB2_Overworld|1
'''


def saved_game(name):
    return f'save @TOP@/{name}.sav\n'


def test_options(bench, seeds):
    """The OPTION row: choosing, wrapping around, a stray value, and saving the game."""
    def row():
        script = FROM_OVERWORLD + OPEN_OPTION + 'shot @OUT@/1_top.ppm\n' + TO_SPEED_ROW + 'shot @OUT@/2_1x.ppm\n'
        script += menu('RIGHT') + 'shot @OUT@/3_2x.ppm\n' + menu('RIGHT') + 'shot @OUT@/4_3x.ppm\n'
        script += 'tap B\nwait 120\n' + f'expect8 {OPTIONS} 0xC0 0x80\n'
        script += 'tap A\nwait 90\n' + TO_SPEED_ROW + menu('RIGHT') + f'tap B\nwait 120\nexpect8 {OPTIONS} 0xC0 0x00\n'
        script += 'tap A\nwait 90\n' + TO_SPEED_ROW + menu('LEFT') + f'tap B\nwait 120\nexpect8 {OPTIONS} 0xC0 0x80\n'
        # 3 is no speed: the menu shows and saves 1x
        script += f'setbits8 {OPTIONS} 0xC0 0xC0\ntap A\nwait 90\ntap B\nwait 120\nexpect8 {OPTIONS} 0xC0 0x00\n'
        # The end of the list, GUIDE, and another FRAME
        script += 'tap A\nwait 90\n' + menu('UP') + 'shot @OUT@/5_cancel.ppm\n' + menu('UP', 'A') + 'wait 200\nshot @OUT@/6_guide.ppm\n'
        folder, _ = bench.run('option-row', script)
        pixels = open(f'{folder}/5_cancel.ppm', 'rb').read()[-240 * 3 * 160:]
        label = [pixels[(y * 240 + x) * 3:][:3] for y in range(137, 151) for x in range(24, 72)]  # the last row's name
        if len(set(label)) < 2:
            return [], ['the CANCEL row is blank']
        script = FROM_OVERWORLD + OPEN_OPTION + menu('DOWN*7', 'RIGHT*3') + 'wait 10\nshot @OUT@/frame.ppm\n'
        script += 'tap B\nwait 120\ntap A\nwait 90\n' + menu('DOWN*7') + 'wait 10\nshot @OUT@/reopened.ppm\n'
        folder, _ = bench.run('option-frame', script)
        def picture(name):  # without the column of the bouncing scroll arrows (x 112-127)
            pixels = open(f'{folder}/{name}.ppm', 'rb').read()[-240 * 3 * 160:]
            return b''.join(pixels[y:y + 112 * 3] + pixels[y + 128 * 3:y + 240 * 3] for y in range(0, len(pixels), 240 * 3))
        same = picture('frame') == picture('reopened')
        return [], [] if same else ['the FRAME row looks different after reopening OPTION']

    def survives():
        script = FROM_OVERWORLD + OPEN_OPTION + TO_SPEED_ROW + menu('RIGHT*2') + 'tap B\nwait 120\n'
        script += menu('UP', 'A') + 'wait 150\ntap A\nwait 150\ntap A\nwait 600\nsav_out @OUT@/3x.sav\n'  # SAVE, YES
        folder, _ = bench.run('option-save', script)
        os.replace(f'{folder}/3x.sav', f'{bench.out}/3x.sav')
        bench.run('option-reload', saved_game('3x') + CONTINUE + f'expect8 {OPTIONS} 0xC0 0x80\n')
        return [], []
    yield 'option row', row
    yield 'setting survives save and reload', survives


BOOST = '*gSaveBlock2Ptr+0x16'    # bit 0: R BOOST, 0 = 3x, 1 = 2x
PROMPT = '0x0600C4EA'             # BG0 tilemap, row 19 column 21: the "HOLD R" prompt's first tile
PLAIN = 0x0F                      # the message box's own border


def test_boost(bench, seeds):
    """Holding R: its OPTION row, the speed it gives and the prompt that offers it."""
    def row():
        to_row = menu('DOWN*3')
        script = FROM_OVERWORLD + OPEN_OPTION + to_row + 'shot @OUT@/3x.ppm\n' + menu('RIGHT') + 'shot @OUT@/2x.ppm\n'
        script += f'tap B\nwait 120\nexpect8 {BOOST} 0x01 0x01\n'
        script += 'tap A\nwait 90\n' + to_row + menu('RIGHT') + f'tap B\nwait 120\nexpect8 {BOOST} 0x01 0x00\n'
        bench.run('boost-row', script)
        return [], []

    def prompt(speed, boost2x, idle):
        script = debug_battle('single', speed) + f'setbits8 {BOOST} 0x01 {boost2x}\nwait 200\n'
        held = PLAIN if idle == PLAIN else idle + 7
        script += f'shot @OUT@/idle.ppm\nexpect8 {PROMPT} 0xFF {idle}\nhold R 20\nshot @OUT@/held.ppm\n'
        script += f'expect8 {PROMPT} 0xFF {held}\nwait 4\nexpect8 {PROMPT} 0xFF {idle}\n'
        script += UNTIL_ACTION + f'wait 30\nexpect8 {PROMPT} 0xFF {PLAIN}\nhold R 30\nexpect8 {PROMPT} 0xFF {PLAIN}\n'
        bench.run(f'boost-prompt-{speed}-{boost2x}', script)
        return [], []

    def faster():
        # The same battle with R held at 1x ends the same, and sooner
        runs = []
        for tag, hold in ('plain', ''), ('held', 'keys R\n'):
            runs.append(Battle(bench, *bench.run(f'boost-{tag}', debug_battle('single', 0) + hold + play(bench))))
        a, b = runs
        wrong = [] if a.result == b.result else ['holding R changes the result']
        if b.frames >= a.frames * MAX_RATIO[2]:
            wrong.append(f'holding R saves too little: {b.frames} against {a.frames} frames')
        return [f'{a.frames} -> {b.frames} frames'], wrong

    yield 'R BOOST row', row
    for case in (0, 0, 0x6E), (0, 1, 0x60), (1, 0, 0x6E), (1, 1, PLAIN), (2, 0, PLAIN):
        yield f'prompt at {case[0] + 1}x, boost {2 if case[1] else 3}x', lambda c=case: prompt(*c)
    yield 'holding R in a battle', faster


def test_old_saves(bench, seeds):
    """Saves from before the option: they load, and battles run at 1x."""
    def one(name):
        with open(f'{bench.out}/{name}.sav', 'wb') as f:
            f.write(gzip.open(f'{HERE}/fixtures/{name}-save.gz').read())
        # The battle at whatever speed the save has, and at 1x on purpose
        runs = {}
        for tag, speed in ('as-loaded', None), ('1x', 0):
            start = saved_game(name) + CONTINUE + f'expect8 {OPTIONS} 0xC0 0x00\n'
            runs[tag] = Battle(bench, *bench.run(f'{name}-{tag}', debug_battle('single', speed, start=start) + play(bench)))
        a, b = runs.values()
        wrong = [] if (a.result, a.frames) == (b.result, b.frames) else ['a battle does not run at 1x']
        return [f'{a.frames} frames'], wrong
    for name in ('v1.46-gcc', 'v1.48'):
        yield f'save from {name}', lambda n=name: one(n)


def test_presets(bench, seeds):
    """The settings presets of a new game."""
    def one(name, key, want):
        bench.run(f'preset-{name}', new_game(key) + f'wait 60\nexpect8 {OPTIONS} 0xC4 {want}\nexpect8 *gSaveBlock2Ptr+0x14 0x07 {3 if name == "MODERN" else 2 if name == "VANILLA+" else 1}\nexpect8 {BOOST} 0x01 0x00\n')
        return [], []
    for args in ('VANILLA', 'UP', 0x00), ('VANILLA+', '', 0x00), ('MODERN', 'DOWN', 0x40):
        yield f'preset {args[0]}', lambda a=args: one(*a)


UNTIL_ACTION = 'tapuntil32 gBattlerControllerFuncs PlayerChooseAction A 6000\n'
IS_ACTION, IS_MOVE = ('expect32 gBattlerControllerFuncs ' + f + '\n' for f in ('PlayerChooseAction', 'HandleInputChooseMove|1'))


def test_input(bench, seeds):
    """Buttons at each speed: one press acts once, and holding one does nothing new."""
    def presses(speed):
        script = debug_battle('single', speed) + UNTIL_ACTION + 'wait 30\n' + IS_ACTION
        script += 'hold A 1\nwait 60\n' + IS_MOVE              # the shortest press: FIGHT, and no move chosen
        script += 'tap B\nwait 60\n' + IS_ACTION
        script += 'hold A 300\n' + IS_MOVE + 'wait 10\ntap B\nwait 60\n' + IS_ACTION + 'hold B 200\n' + IS_ACTION
        bench.run(f'input-{speed + 1}x', script)
        # A held from the send-out into the first menu chooses nothing ("would like to battle!" needs a press)
        bench.run(f'input-held-{speed + 1}x', debug_battle('single', speed) + 'wait 600\ntap A\nwait 30\nhold A 1500\n' + IS_ACTION)
        return [], []
    for speed in SPEEDS:
        yield f'buttons at {speed + 1}x', lambda s=speed: presses(s)


def test_screens(bench, seeds):
    """The L+R info screen and the damage preview look and act the same at each speed."""
    def one():
        files, wrong = ('action.ppm', 'info.ppm', 'preview.ppm', 'before.bin', 'after.bin'), []
        seen = {}
        for speed in SPEEDS:
            script = debug_battle('single', speed) + UNTIL_ACTION + 'wait 41\nshot @OUT@/action.ppm\ndump gBattleMons 352 @OUT@/before.bin\n'
            script += 'hold L+R 4\nwaitfor32 gMain+4 CB2_BattleInfo|1 200\nwait 60\nshot @OUT@/info.ppm\n'
            script += 'tap B\nwaitfor32 gMain+4 BattleMainCB2|1 200\nwaitfor32 gBattlerControllerFuncs PlayerChooseAction 200\n'
            script += 'dump gBattleMons 352 @OUT@/after.bin\nwait 40\ntap A\nwaitfor32 gBattlerControllerFuncs HandleInputChooseMove|1 100\n'
            script += 'wait 71\nshot @OUT@/preview.ppm\n'
            folder, _ = bench.run(f'screens-{speed + 1}x', script)
            seen[speed] = {f: open(f'{folder}/{f}', 'rb').read() for f in files}
            if seen[speed]['before.bin'] != seen[speed]['after.bin']:
                wrong.append(f'the info screen changed gBattleMons at {speed + 1}x')
            wrong += [f'{f[:-4]} looks different at {speed + 1}x' for f in files[:3] if seen[speed][f] != seen[0][f]]
        return [], wrong
    yield 'info screen and damage preview', one


def walk(*moves):
    return ''.join(f'walk {key} {count}\n' for key, count in moves)


def debug_warp(group, number, warp):
    """R + START, Utilities, Warp to map warp; each number is typed digit by digit, the ones first."""
    script = 'hold R 2\nhold R+START 4\nwait 40\ntap A\nwait 20\ntap DOWN\ntap DOWN\ntap A\nwait 20\n'
    for value in (group, number, warp):
        script += ''.join('tap UP\n' * int(digit) + 'tap RIGHT\n' for digit in reversed(f'{value:03}')) + 'tap A\nwait 20\n'
    return script + 'wait 240\n'


FACILITIES = {  # map (group 26), steps from its door to the attendant, Pokemon to enter
    'Tower single': (5, (('UP', 3), ('LEFT', 6)), 3),
    'Tower multi': (5, (('UP', 3), ('RIGHT', 2)), 2),
    'Arena': (28, (('UP', 4),), 3),
    'Palace': (22, (('UP', 4), ('LEFT', 7)), 3),
}


def facility_battle(name):
    """From the overworld, on foot from a facility's door, to a challenge's first battle, saved as a state."""
    number, path, picks = FACILITIES[name]
    count = make_party.party(f'{HERE}/parties/player_tower.txt')[1]
    script = FROM_OVERWORLD + debug_warp(26, number, 0) + walk(*path) + 'tap UP\nwait 10\n'
    script += f'load @TOP@/player_tower.bin gPlayerParty\npoke8 gPlayerPartyCount {count}\n'
    # The attendant: every default answer, up to the Pokemon to enter
    script += 'tapuntil32 gMain+4 CB2_UpdatePartyMenu|1 A 6000\nwait 60\n'
    script += 'tap DOWN\n'.join(['tap A\nwait 30\ntap A\nwait 30\n'] * picks) + 'tap A\nwait 60\n'
    if name == 'Tower multi':
        # Into the partner room; the trainer standing at (10, 11) always looks up. YES is above the default NO,
        # and the game walks both to the battle room.
        script += 'tapuntil32 *gSaveBlock1Ptr+4 0x00FF0F1A A 4000\nwait 300\n' + 'tap B\nwait 20\n' * 20  # map 26, 15
        script += walk(('DOWN', 7)) + 'tap DOWN\nwait 10\n'
        script += 'tapuntiltask Task_HandleMultichoiceInput A 2000\nwait 10\ntap UP\nwait 10\ntap A\nwait 60\n'
    return script + 'shot @OUT@/before.ppm\ntapuntil32 gMain+4 BattleMainCB2|1 A 6000\nstate_save @OUT@/battle.ss\n'


def set_speed(speed):
    return f'setbits8 {OPTIONS} 0xC0 {speed << 6}\n'


def test_facilities(bench, seeds):
    """Real Frontier battles, from the counter: no debug switch, the game's own opponents and partner."""
    def one(name):
        tag = name.lower().replace(' ', '-')
        bench.run(tag, facility_battle(name))
        runs, records = {}, set()
        for speed in SPEEDS:
            script = f'state_load @TOP@/{tag}/battle.ss\n' + set_speed(speed) + 'mark start\n' + play(bench)
            folder, marks = bench.run(f'{tag}-{speed + 1}x', script + 'dump sBattleRecords 2656 @OUT@/record.bin\n')
            runs[speed] = Battle(bench, folder, marks)
            records.add(open(f'{folder}/record.bin', 'rb').read())
        wrong = compare(runs) + (['the stored recordings differ'] if len(records) != 1 else [])
        return [f'{s + 1}x {r.describe(runs[0])}' for s, r in runs.items()], wrong
    for name in FACILITIES:
        yield f'Battle {name}', lambda n=name: one(n)


def test_playback(bench, seeds):
    """Records a Tower battle at one speed and watches it at another, by calling the game's own functions."""
    def one():
        bench.run('playback', facility_battle('Tower single'))
        seen = {}
        for recorded, watched in (0, 0), (2, 0), (2, 2):
            tag = f'playback-{recorded + 1}x-{watched + 1}x'
            script = 'state_load @TOP@/playback/battle.ss\n' + set_speed(recorded) + 'autobattle 60000\n'
            script += 'waitfor32 gMain+4 CB2_Overworld|1 3000\nwait 5\npoke32 gMain 0\npoke32 gMain+4 MoveRecordedBattleToSaveData|1\nwait 90\n'
            script += set_speed(watched) + 'poke32 gMain+4 PlayRecordedBattle|1\nwaitfor32 gMain+4 BattleMainCB2|1 1500\nmark start\n'
            script += 'expect8 gBattleTypeFlags+3 0x01 0x01\n'  # BATTLE_TYPE_RECORDED
            script += 'wait 1500\nshot @OUT@/later.ppm\nautobattle 60000\nmark end\ndump gRngValue 4 @OUT@/rng.bin\n'  # (it ignores A)
            folder, marks = bench.run(tag, script)
            seen[tag] = (marks['end'] - marks['start'], open(f'{folder}/rng.bin', 'rb').read(), open(f'{folder}/later.ppm', 'rb').read())
        frames = [s[0] for s in seen.values()]
        return [f'{frames[0]} frames'], [] if len(set(seen.values())) == 1 else [f'playback differs: {frames} frames']
    yield 'recorded battles', one


def test_other_battles(bench, seeds):
    """A battle that isn't a Frontier battle runs exactly as at 1x whatever the setting."""
    def one():
        runs = [Battle(bench, *bench.run(f'other-{speed + 1}x', debug_battle('single', speed, frontier_rules=0) + play(bench)))
                for speed in (0, 2)]
        same = (runs[0].frames, runs[0].result) == (runs[1].frames, runs[1].result)
        return [f'{runs[0].frames} frames'], [] if same else ['the setting changes a battle outside the Frontier']
    yield 'battles outside the Frontier', one


TESTS = {'repeatable': test_repeatable, 'battles': test_battles, 'instant': test_instant, 'options': test_options, 'boost': test_boost, 'opening': test_opening, 'saves': test_old_saves, 'presets': test_presets,
         'input': test_input, 'screens': test_screens, 'facilities': test_facilities, 'playback': test_playback, 'others': test_other_battles}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('rom')
    parser.add_argument('--out', default='build/battle_speed')
    parser.add_argument('--only', help='comma-separated: ' + ', '.join(TESTS))
    parser.add_argument('--seeds', type=int, default=len(SEEDS), help='seeds per kind of battle (at most %(default)s)')
    parser.add_argument('--jobs', type=int, default=os.cpu_count())
    args = parser.parse_args()

    bench = Bench(args.rom, args.out)
    bench.run('overworld', new_game() + 'wait 60\nstate_save @OUT@/overworld.ss\n')
    failed = 0
    jobs = []
    with ThreadPoolExecutor(args.jobs) as pool:
        for test in (args.only.split(',') if args.only else TESTS):
            jobs += [(name, pool.submit(function)) for name, function in TESTS[test](bench, args.seeds)]
        for name, job in jobs:
            try:
                report, wrong = job.result()
            except Failure as error:
                report, wrong = [], [str(error)]
            print(f'{"FAIL" if wrong else "ok  "} {name}')
            for line in report:
                print('     ' + line)
            for line in wrong:
                print('  !! ' + line)
            sys.stdout.flush()
            failed += bool(wrong)
    print(f'{len(jobs) - failed} of {len(jobs)} passed' + (' (statistics build)' if bench.stats else ''))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
