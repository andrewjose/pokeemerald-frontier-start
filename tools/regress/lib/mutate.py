"""The mutation run (section 11): break the game on purpose, one small change at a time, and see that the named tests fail.

mutants/<part>/mutants.toml:

    [[mutant]]
    id = "MUT-87"
    patch = "MUT-87.patch"            # against the repo root, three lines of context (patch -p1)
    must_fail = ["SPD-28", "OPT-01[R BOOST]"]
    # stats = true                    # a named test needs the statistics ROM
    # expect = "build fails"          # the build itself must catch it, and leave no ROM
    # error_counts = true             # for a break that hangs the game: ERROR counts as noticed
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib

import env
import registry

CONTROL = 'HAR-09'  # the ROM boots and the protocol works: the build is not simply broken


def load(which=None):
    """All mutants, or those of a list of IDs and part names."""
    mutants = []
    for path in sorted(glob.glob(env.SUITE + '/mutants/part*/mutants.toml')):
        with open(path, 'rb') as f:
            for mutant in tomllib.load(f).get('mutant', []):
                folder = os.path.dirname(path)
                mutants.append({**mutant, 'part': os.path.basename(folder), 'path': os.path.join(folder, mutant['patch'])})
    mutants.sort(key=lambda m: m['id'])
    wanted = None if which in (None, 'all') else set(which.split(','))
    if wanted:
        unknown = wanted - {m['id'] for m in mutants} - {m['part'] for m in mutants}
        if unknown:
            sys.exit(f'run.sh: no such mutant: {", ".join(sorted(unknown))}')
        mutants = [m for m in mutants if m['id'] in wanted or m['part'] in wanted]
    return mutants


def copy_tree(tree):
    """The built source tree without .git and build/regress, timestamps kept, so make rebuilds only what a patch touches."""
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(tree + '/build')
    entries = [e for e in os.listdir(env.ROOT) if e not in ('.git', 'build')]
    subprocess.run(['cp', '-a', *entries, tree], check=True, cwd=env.ROOT)
    built = [e for e in os.listdir(env.ROOT + '/build') if e != 'regress']
    subprocess.run(['cp', '-a', *built, tree + '/build'], check=True, cwd=env.ROOT + '/build')


def patch(tree, path, reverse=False):
    done = subprocess.run(['patch', '-p1', '--no-backup-if-mismatch', '-F0', *(['-R'] if reverse else []), '-i', path], cwd=tree, capture_output=True, text=True)
    return None if done.returncode == 0 else (done.stdout + done.stderr).strip()


def make(tree, jobs, stats, log):
    for name in glob.glob(tree + '/pokeemerald_modern*.gba'):  # a failed build must not leave the last ROM
        os.unlink(name)
    with open(log, 'w') as f:
        for options in ([], ['BATTLE_SPEED_STATS=1']) if stats else ([],):
            if subprocess.run(['make', 'modern', f'-j{jobs}', *options], cwd=tree, stdout=f, stderr=subprocess.STDOUT).returncode:
                return False
    return True


def tests(only, folder, jobs, extra=()):
    """Runs named tests through main.py in their own work folder; returns {label: (status, message)}."""
    out = folder + '/out'
    shutil.rmtree(out, ignore_errors=True)
    command = [sys.executable, '-B', env.LIB + '/main.py', '--only', ','.join(only), '--no-build', '--jobs', str(jobs), '--out', out, *extra]
    with open(folder + '/run.txt', 'w') as f:
        subprocess.run(command, stdout=f, stderr=subprocess.STDOUT, cwd=env.ROOT)
    if not os.path.exists(out + '/results.json'):
        raise RuntimeError(f'the tests did not run: see {folder}/run.txt')
    return {(r['id'] + (f'[{r["case"]}]' if r['case'] else '')): (r['status'], r['message']) for r in json.load(open(out + '/results.json'))['tests']}


def split_named(mutant):
    """(tests to run, names left out because their part isn't in the suite yet)."""
    have, run, left = registry.load(), [], []
    for name in mutant.get('must_fail', []):
        (run if name.partition('[')[0] in have else left).append(name)
    return run, left


def failed(name, results, error_counts):
    """Every case of a named test, or the named case, must report FAIL. A test counts as failed when at least one of its cases does."""
    mine = {k: v for k, v in results.items() if k == name or k.partition('[')[0] == name}
    return any(status == 'FAIL' or (error_counts and status == 'ERROR') for status, _ in mine.values()), mine


def run(options):
    from sym import rom
    import states
    mutants = load(options.mutants)
    if not mutants:
        sys.exit('run.sh: no mutants yet')
    base = os.path.join(env.WORK, 'mut')
    os.makedirs(base, exist_ok=True)
    tree, results_file = base + '/tree', base + '/results.jsonl'
    before = rom('R').md5 + states.harness_hash()
    known = {}
    if os.path.exists(results_file) and not options.force:
        for line in open(results_file):
            entry = json.loads(line)
            known[entry['key']] = entry

    def key(mutant):
        named, _ = split_named(mutant)
        modules = sorted({registry.TESTS[n.partition('[')[0]].module for n in named})
        content = before + open(mutant['path']).read() + json.dumps({k: v for k, v in mutant.items() if k != 'path'}, sort_keys=True) + ''.join(map(env.sha256, modules))
        return hashlib.sha256(content.encode()).hexdigest()

    todo = [m for m in mutants if key(m) not in known or known[key(m)]['result'] != 'killed']
    named = sorted({n for m in todo for n in split_named(m)[0]} | {CONTROL}) if todo else []
    if named:
        print(f'{len(mutants) - len(todo)} of {len(mutants)} mutants were killed before. Baseline: {len(named)} tests on the unchanged tree', flush=True)
        baseline = tests(named, base, options.jobs, ['--work', env.WORK])
        red = [f'{n} {s}: {m}' for n, (s, m) in baseline.items() if s not in ('PASS', 'SKIP')]
        if red:
            print('The baseline is not green, so a mutant would prove nothing:\n  ' + '\n  '.join(red))
            return 1
        copy_tree(tree)
        if not make(tree, options.jobs, True, base + '/baseline-build.log'):
            print(f'The scratch copy does not build: {base}/baseline-build.log')
            return 1
        if env.md5(tree + '/pokeemerald_modern.gba') != rom('R').md5:
            print('The scratch copy builds to another ROM than the tree')
            return 1
    with open(results_file, 'a') as journal:
        for mutant in todo:
            started, folder = time.time(), f'{base}/{mutant["id"]}'
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder)
            result, detail, (only, left) = 'survived', '', split_named(mutant)
            error = patch(tree, mutant['path'])
            if error:
                result, detail = 'broken', f'the patch does not apply: {error}'
            else:
                built = make(tree, options.jobs, mutant.get('stats'), folder + '/build.log')
                if mutant.get('expect') == 'build fails':
                    rom_left = os.path.exists(tree + '/pokeemerald_modern.gba') and not built
                    result = 'killed' if not built and not rom_left else 'survived'
                    detail = 'the build failed, as it must' if result == 'killed' else 'the build passed' if built else 'the build failed but left a ROM'
                elif not built:
                    result, detail = 'broken', f'does not build: {folder}/build.log'
                elif not only:
                    result, detail = 'waiting', 'none of its tests is built yet'
                else:
                    seen = tests(only + [CONTROL], folder, options.jobs,
                                 ['--rom-dir', tree, '--src-dir', tree, '--work', folder + '/work', '--force'])
                    verdicts = {n: failed(n, seen, mutant.get('error_counts')) for n in only}
                    detail = '; '.join(f'{k} {s}{": " + m[:160] if s != "PASS" else ""}' for n in only for k, (s, m) in verdicts[n][1].items() if s != 'PASS' or not verdicts[n][0])
                    if seen[CONTROL][0] != 'PASS' and not mutant.get('error_counts'):
                        result, detail = 'broken', f'the ROM does not boot: {seen[CONTROL][1][:200]}'
                    elif all(v[0] for v in verdicts.values()):
                        result = 'killed'
                error = patch(tree, mutant['path'], reverse=True)
                if error:
                    print(f'{mutant["id"]} can not be undone: {error}')
                    return 1
            shutil.rmtree(folder + '/work', ignore_errors=True)
            entry = {'key': key(mutant), 'id': mutant['id'], 'part': mutant['part'], 'result': result, 'detail': detail, 'left_out': left, 'seconds': round(time.time() - started)}
            known[entry['key']] = entry
            journal.write(json.dumps(entry) + '\n')
            journal.flush()
            os.fsync(journal.fileno())
            print(f'{result:8} {mutant["id"]} ({entry["seconds"]} s) {detail[:600]}' + (f' [not built yet: {", ".join(left)}]' if left else ''), flush=True)
    final = [known[key(m)] for m in mutants]
    killed = [e for e in final if e['result'] == 'killed']
    lines = [f'MUTANTS: {len(killed)} of {len(final)} killed']
    lines += [f'{e["result"]:8} {e["id"]}: {e["detail"][:600]}' for e in final if e['result'] != 'killed']
    lines += [f'killed   {e["id"]} without {", ".join(e["left_out"])} (not built yet)' for e in killed if e['left_out']]
    text = '\n'.join(lines) + '\n'
    with open(base + '/summary.txt', 'w') as f:
        f.write(text + ''.join(f'killed   {e["id"]}: {e["detail"][:300]}\n' for e in killed))
    print(text, end='')
    return 0 if len(killed) == len(final) else 3

