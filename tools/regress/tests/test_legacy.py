"""The 50 battle speed cases of tools/headless/battle_speed.py, under their SPD IDs (section 8.6)."""
import functools
import glob
import os
import re
import shutil
import subprocess
import time

import env
import registry

PART = 0
BATTLES = [(kind, seed) for kind in ('single', 'double', 'multi', 'sound') for seed in ('1234abcd', '00c0ffee', '5eed0001', '0badf00d', '7e57ab1e')]
# (name as printed, priority, battle_speed.py's --only name)
NAMES = [('harness repeats', 'P0', 'repeatable')]
NAMES += [(f'{kind} {seed}', 'P0' if seed == '1234abcd' else 'P1', 'battles') for kind, seed in BATTLES]
NAMES += [(f'INSTANT text, {kind} 1234abcd', 'P1', 'instant') for kind in ('single', 'double', 'multi', 'sound')]
NAMES += [('option row', 'P0', 'options'), ('setting survives save and reload', 'P0', 'options'), ('R BOOST row', 'P0', 'boost')]
NAMES += [(f'prompt at {a}x, boost {b}x', 'P1', 'boost') for a, b in ((1, 3), (1, 2), (2, 3), (2, 2), (3, 3))]
NAMES += [('holding R in a battle', 'P0', 'boost'), ('transition and intro slide', 'P1', 'opening'), ('save from v1.46-gcc', 'P0', 'saves'),
          ('save from v1.48', 'P0', 'saves'), ('preset VANILLA', 'P0', 'presets'), ('preset VANILLA+', 'P0', 'presets'), ('preset MODERN', 'P0', 'presets'),
          ('buttons at 1x', 'P0', 'input'), ('buttons at 2x', 'P0', 'input'), ('buttons at 3x', 'P0', 'input'),
          ('info screen and damage preview', 'P1', 'screens'), ('Battle Tower single', 'P0', 'facilities'), ('Battle Tower multi', 'P0', 'facilities'),
          ('Battle Arena', 'P0', 'facilities'), ('Battle Palace', 'P0', 'facilities'), ('recorded battles', 'P1', 'playback'),
          ('battles outside the Frontier', 'P0', 'others')]
IDS = {f'SPD-{i + 1:02}': row for i, row in enumerate(NAMES)}
FILES = ('tools/headless/battle_speed.py', 'tools/headless/make_party.py', 'tools/headless/newgame.txt', 'tools/headless/gbarun.c',
         'tools/pokedaisy/fill_table.py', 'tools/pokedaisy/symbols.txt', 'tools/regress/cc-wrap/cc', 'tools/headless/parties/*.txt',
         'tools/headless/fixtures/*.gz', 'build/regress/mgba/build/libmgba.a')


def wrapped_path(folder):
    """PATH with the compiler wrapper first (a copy: mode bits don't survive on Windows drives)."""
    folder = os.path.normpath(folder)
    os.makedirs(folder + '/bin', exist_ok=True)
    shutil.copyfile(env.SUITE + '/cc-wrap/cc', folder + '/bin/cc')
    os.chmod(folder + '/bin/cc', 0o755)
    return {**os.environ, 'PATH': f'{folder}/bin:{os.environ["PATH"]}', 'REGRESS_MGBA': env.BUILD + '/mgba',
            'REGRESS_CC': shutil.which('cc')}


def runner_problem(runner):
    """What is wrong with the gbarun that a legacy script built, or None."""
    if not os.path.exists(runner):
        return 'it was not built'
    linked = subprocess.run(['ldd', runner], capture_output=True, text=True)
    if linked.returncode:
        return f'ldd can not tell what it is linked to: {linked.stderr.strip()}'
    return 'it uses the system\'s libmgba, not the vendored one' if 'libmgba' in linked.stdout else None


def battle_speed(rom, folder, jobs, only=None, seeds=None):
    """Runs battle_speed.py; returns ({printed name: (status, message)}, its output)."""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    command = ['python3', '-B', env.ROOT + '/tools/headless/battle_speed.py', rom, '--out', folder + '/runs', '--jobs', str(jobs)]
    command += ['--only', ','.join(only)] if only else []
    command += ['--seeds', str(seeds)] if seeds else []
    done = subprocess.run(command, capture_output=True, text=True, env=wrapped_path(folder), cwd=env.ROOT,
                          preexec_fn=functools.partial(env.die_with, os.getpid()))
    output = done.stdout + done.stderr
    with open(folder + '/log.txt', 'w') as f:
        f.write(output)
    seen, name = {}, None
    for line in done.stdout.splitlines():
        m = re.match(r'(ok  |FAIL) (.+)$', line)
        if m:
            name = m[2]
            seen[name] = ['PASS' if m[1] == 'ok  ' else 'FAIL', '']
        elif line.startswith('  !! ') and name:
            seen[name][1] += ('; ' if seen[name][1] else '') + line[5:]
    for path in glob.glob(folder + '/runs/*/*.ss') + glob.glob(folder + '/runs/*/*.bin'):
        os.unlink(path)
    return seen, output


def run(ids, folder, jobs):
    started = time.time()
    groups = sorted({IDS[i][2] for i in ids}, key=[row[2] for row in NAMES].index)
    whole = len(ids) == len(IDS)
    few = all(IDS[i][0].endswith('1234abcd') for i in ids if IDS[i][2] == 'battles')
    seen, output = battle_speed(f'{env.ROM_DIR}/pokeemerald_modern.gba', folder, jobs, None if whole else groups, 1 if few and not whole else None)
    seconds = round((time.time() - started) / len(ids), 1)
    results = {}
    for id in ids:
        status, message = seen.get(IDS[id][0], ('ERROR', 'not printed: ' + output.strip()[-300:]))
        results[id] = {'status': status, 'message': message, 'seconds': seconds, 'frames': 0}
    stray = set(seen) - {row[0] for row in NAMES}
    first = results[ids[0]]
    if stray:
        first.update(status='ERROR', message=f'battle_speed.py printed tests the spec does not know: {", ".join(sorted(stray))}')
    problem = runner_problem(folder + '/runs/gbarun')
    if problem:
        first.update(status='ERROR', message=f'the gbarun that battle_speed.py should have built: {problem}')
    return results


registry.batch('SPD', {id: (row[0], row[1]) for id, row in IDS.items()}, run, PART, __file__, FILES)
