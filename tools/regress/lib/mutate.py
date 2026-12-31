"""The mutation run (section 11): break the game on purpose, one small change at a time, and see that the named tests fail.

mutants/<part>/mutants.toml:

    [[mutant]]
    id = "MUT-87"
    patch = "MUT-87.patch"            # against the repo root, three lines of context (patch -p1)
    must_fail = ["SPD-28", "OPT-01[R BOOST]"]   # an ID, or one case of it
    # stats = true                    # a named test needs the statistics ROM
    # expect = "build fails"          # the build itself must catch it, and leave no ROM...
    # build_error = "2 definitions"   # ...for this reason: words of the build's output
    # control_may_fail = true         # the break also stops the control test, which else means that the ROM is simply broken

Every name in must_fail must report FAIL; an ERROR kills nothing. A test named without a case has failed when at least one of its
cases has: the verdict's detail lists which did and which passed. Name the case where only one can notice.
"""
import functools
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib

import env
import journal
import prepare
import registry
import report
import states

CONTROL = 'HAR-09'  # the ROM boots and the protocol works: the build is not simply broken


FIELDS = {'id', 'patch', 'must_fail', 'stats', 'expect', 'build_error', 'control_may_fail', 'part', 'path'}


def invalid(mutant):
    """What is wrong with an entry, or None."""
    unknown = set(mutant) - FIELDS
    if unknown:
        return f'unknown: {", ".join(sorted(unknown))}'
    if mutant.get('expect') not in (None, 'build fails'):
        return f'expect is {mutant["expect"]!r}, only "build fails" is known'
    if bool(mutant.get('expect')) != bool(mutant.get('build_error')):
        return 'expect = "build fails" and build_error go together: another error in the build proves nothing'
    if not mutant.get('expect') and not mutant.get('must_fail'):
        return 'must_fail is empty'
    for name in mutant.get('must_fail', []):
        test = registry.load().get(name.partition('[')[0])
        if test and '[' in name and name[len(test.id) + 1:-1] not in [case for case, _ in test.cases]:
            return f'{name}: {test.id} has no such case'
    return None


def load(which=None):
    """All mutants, or those of a list of IDs and part names."""
    mutants = []
    for path in sorted(glob.glob(env.SUITE + '/mutants/part*/mutants.toml')):
        with open(path, 'rb') as f:
            for mutant in tomllib.load(f).get('mutant', []):
                folder = os.path.dirname(path)
                mutants.append({**mutant, 'part': os.path.basename(folder), 'path': os.path.join(folder, mutant['patch'])})
    for mutant in mutants:
        problem = invalid(mutant)
        if problem:
            sys.exit(f'run.sh: {mutant["part"]}/mutants.toml: {mutant["id"]}: {problem}')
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
    """Applies all of a patch, or nothing of it and returns why: a hunk left behind would be in every mutant after it."""
    for dry in ['--dry-run'], []:
        done = subprocess.run(['patch', '-p1', '--batch', '--no-backup-if-mismatch', '-F0', '-r', '-', *dry, '-R' if reverse else '-N', '-i', path],
                              cwd=tree, capture_output=True, text=True)
        if done.returncode:
            return (done.stdout + done.stderr).strip()
    return None


def make(tree, jobs, stats, log):
    for name in glob.glob(tree + '/pokeemerald_modern*.gba'):  # a failed build must not leave the last ROM
        os.unlink(name)
    with open(log, 'w') as f:
        builds = [prepare.MAKE_GENERATED, ['make', 'modern', f'-j{jobs}']] + ([['make', 'modern', f'-j{jobs}', 'BATTLE_SPEED_STATS=1']] if stats else [])
        for command in builds:
            if subprocess.run(command, cwd=tree, stdout=f, stderr=subprocess.STDOUT).returncode:
                return False
    return True


def tests(only, folder, jobs, extra=()):
    """Runs named tests through main.py in their own work folder; returns {label: (status, message)}, and the states they loaded."""
    out = folder + '/out'
    shutil.rmtree(out, ignore_errors=True)
    command = [sys.executable, '-B', env.LIB + '/main.py', '--only', ','.join(only), '--no-build', '--jobs', str(jobs), '--out', out, *extra]
    with open(folder + '/run.txt', 'w') as f:
        subprocess.run(command, stdout=f, stderr=subprocess.STDOUT, cwd=env.ROOT, preexec_fn=functools.partial(env.die_with, os.getpid()))
    if not os.path.exists(out + '/results.json'):
        raise RuntimeError(f'the tests did not run: see {folder}/run.txt')
    found = json.load(open(out + '/results.json'))['tests']
    return {report.label(r): (r['status'], r['message']) for r in found}, sorted({name for r in found for name in r['states']})


def split_named(mutant):
    """(tests to run, names left out because their part isn't in the suite yet)."""
    have, run, left = registry.load(), [], []
    for name in mutant.get('must_fail', []):
        (run if name.partition('[')[0] in have else left).append(name)
    return run, left


def verdict(name, results):
    """(whether a named test or case reported FAIL, what each of its cases did)."""
    mine = {k: v for k, v in results.items() if k == name or k.partition('[')[0] == name}
    passed = [k for k, (status, _) in mine.items() if status == 'PASS']
    parts = [f'{k} {status}: {message[:160]}' for k, (status, message) in mine.items() if status != 'PASS']
    return any(status == 'FAIL' for status, _ in mine.values()), '; '.join(parts + ([f'passed: {", ".join(passed)}'] if passed else []))


def named_tests(mutant):
    return [registry.TESTS[i] for i in sorted({n.partition('[')[0] for n in split_named(mutant)[0]})]


def key_of(mutant):
    """Everything that could change a verdict: the unchanged ROM and the library, the patch and the files it changes, the entry,
    and all that the named tests' own journal keys have (their ROMs and what they declare: drivers, parties, fixtures)."""
    from sym import rom
    parts = [rom('R').md5, states.harness_hash(), json.dumps({k: v for k, v in mutant.items() if k != 'path'}, sort_keys=True), open(mutant['path']).read()]
    parts += [journal.key_of(test, '') for test in named_tests(mutant)]
    changed = re.findall(r'^\+\+\+ b/(\S+)', parts[3], re.M)
    if mutant.get('expect'):  # no test, so the build's own tools are what decides
        changed += ['Makefile', *(os.path.relpath(p, env.ROOT) for p in sorted(glob.glob(env.ROOT + '/tools/pokedaisy/*')) if os.path.isfile(p))]
    parts += [f'{path} {journal.file_hash(os.path.join(env.ROOT, path))}' for path in changed]
    return hashlib.sha256('\n'.join(parts).encode()).hexdigest()


def try_build_failure(mutant, tree, jobs, folder):
    """(result, detail, no states) of a mutant that the build itself must refuse."""
    if make(tree, jobs, mutant.get('stats'), folder + '/build.log'):
        return 'survived', 'the build passed', []
    if glob.glob(tree + '/pokeemerald_modern*.gba'):
        return 'survived', 'the build failed but left a ROM', []
    lines = [line.strip() for line in open(folder + '/build.log', errors='replace') if mutant['build_error'] in line]
    if not lines:
        return 'broken', f'the build failed for another reason than {mutant["build_error"]!r}: {folder}/build.log', []
    return 'killed', f'the build failed, as it must: {lines[-1]}', []


def try_tests(mutant, tree, jobs, folder):
    """(result, detail, states loaded) of a mutant that its named tests must notice."""
    only, _ = split_named(mutant)
    if not only:
        return 'waiting', 'none of its tests is built yet', []
    if not make(tree, jobs, mutant.get('stats'), folder + '/build.log'):
        return 'broken', f'does not build: {folder}/build.log', []
    try:
        seen, loaded = tests(only + [CONTROL], folder, jobs, ['--rom-dir', tree, '--src-dir', tree, '--work', folder + '/work', '--force'])
    except RuntimeError as error:
        return 'broken', str(error), []
    if seen[CONTROL][0] != 'PASS' and not mutant.get('control_may_fail'):
        return 'broken', f'the ROM does not boot: {seen[CONTROL][1][:200]}', []
    verdicts = [verdict(name, seen) for name in only]
    return 'killed' if all(failed for failed, _ in verdicts) else 'survived', '; '.join(detail for _, detail in verdicts), loaded


def run(options):
    from sym import rom
    mutants = load(options.mutants)
    if not mutants:
        sys.exit('run.sh: no mutants yet')
    base = os.path.join(env.WORK, 'mut')
    os.makedirs(base, exist_ok=True)
    tree, results_file = base + '/tree', base + '/results.jsonl'
    known = {}
    if os.path.exists(results_file) and not options.force:
        for line in open(results_file):
            try:
                entry = json.loads(line)
                known[entry['key']] = entry
            except ValueError:
                pass  # a line cut short by a crash

    keys = {m['id']: key_of(m) for m in mutants}

    def killed_before(mutant):
        """As Journal.passed: with the states its tests loaded still built from the same."""
        entry = known.get(keys[mutant['id']])
        return entry and entry['result'] == 'killed' and entry.get('states') == states.current(entry.get('states', ()))

    todo = [m for m in mutants if not killed_before(m)]
    named = sorted({n for m in todo for n in split_named(m)[0]} | {CONTROL}) if todo else []
    if named:
        print(f'{len(mutants) - len(todo)} of {len(mutants)} mutants were killed before. Baseline: {len(named)} tests on the unchanged tree', flush=True)
        baseline, _ = tests(named, base, options.jobs, ['--work', env.WORK])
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
    with open(results_file, 'a') as verdicts:
        for mutant in todo:
            started, folder = time.time(), f'{base}/{mutant["id"]}'
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder)
            error = patch(tree, mutant['path'])
            if error:
                result, detail, loaded = 'broken', f'the patch does not apply: {error}', []
            else:
                result, detail, loaded = (try_build_failure if mutant.get('expect') else try_tests)(mutant, tree, options.jobs, folder)
                error = patch(tree, mutant['path'], reverse=True)
                if error:
                    print(f'{mutant["id"]} can not be undone: {error}')
                    return 1
            left = split_named(mutant)[1]
            shutil.rmtree(folder + '/work', ignore_errors=True)
            entry = {'key': keys[mutant['id']], 'id': mutant['id'], 'part': mutant['part'], 'result': result, 'detail': detail, 'left_out': left, 'states': states.current(loaded),
                     'seconds': round(time.time() - started)}
            known[entry['key']] = entry
            verdicts.write(json.dumps(entry) + '\n')
            verdicts.flush()
            os.fsync(verdicts.fileno())
            print(f'{result:8} {mutant["id"]} ({entry["seconds"]} s) {detail[:600]}' + (f' [not built yet: {", ".join(left)}]' if left else ''), flush=True)
    final = [known[keys[m['id']]] for m in mutants]
    killed = [e for e in final if e['result'] == 'killed']
    lines = [f'MUTANTS: {len(killed)} of {len(final)} killed']
    lines += [f'{e["result"]:8} {e["id"]}: {e["detail"][:600]}' for e in final if e['result'] != 'killed']
    lines += [f'killed   {e["id"]} without {", ".join(e["left_out"])} (not built yet)' for e in killed if e['left_out']]
    text = '\n'.join(lines) + '\n'
    with open(base + '/summary.txt', 'w') as f:
        f.write(text + ''.join(f'killed   {e["id"]}: {e["detail"][:300]}\n' for e in killed))
    print(text, end='')
    return 0 if len(killed) == len(final) else 3

