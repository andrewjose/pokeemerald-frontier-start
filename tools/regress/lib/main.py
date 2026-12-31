"""run.sh's program: picks tests, runs what the journal doesn't have, reports."""
import argparse
import json
import multiprocessing
import multiprocessing.connection
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections import Counter

import env
import prepare


def arguments():
    parser = argparse.ArgumentParser(prog='run.sh', description='The offline regression suite. docs/4-regression-spec.md describes it.')
    parser.add_argument('--tier', choices=('quick', 'full'), default='full')
    parser.add_argument('--only', help='IDs, ID[case], prefixes or part names: NG,OPT-07,part7')
    parser.add_argument('--jobs', type=prepare.positive, default=os.cpu_count())
    parser.add_argument('--force', action='store_true', help='run also what already passed')
    parser.add_argument('--strict', action='store_true', help='a SKIP fails the run, unless an optional input is missing')
    parser.add_argument('--no-build', action='store_true')
    parser.add_argument('--mutants', nargs='?', const='all', metavar='LIST', help='break the game on purpose and see that tests notice')
    parser.add_argument('--bless', action='store_true', help='record the pixel hashes of INF-16')
    parser.add_argument('--out')
    parser.add_argument('--work', default=env.BUILD)
    parser.add_argument('--rom-dir', default=env.ROOT)
    parser.add_argument('--src-dir', default=env.ROOT, help=argparse.SUPPRESS)  # the mutation run's scratch tree
    parser.add_argument('--fixture', action='append', default=[], metavar='NAME=FILE')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--make-fixture', metavar='NAME')
    parser.add_argument('--write-resume', action='store_true')
    return parser.parse_args()


def fail(message, code=2):
    print(f'run.sh: {message}', file=sys.stderr)
    sys.exit(code)


def check_paths(options):
    """gbarun's commands are split at spaces, so a path with one would be two arguments."""
    for what, path in (('the repository', env.ROOT), ('--work', options.work), ('--out', options.out), ('--rom-dir', options.rom_dir),
                       *(('--fixture', f) for f in options.fixture)):
        if path and re.search(r'\s', os.path.abspath(path)):
            fail(f'the path of {what} has a space in it, which the emulator\'s commands can\'t carry: {path!r}. Use another folder.')


def check_setup():
    """What setup.sh made must still be there and be the same."""
    if not os.path.exists(env.SETUP):
        fail('not set up: run  bash tools/regress/setup.sh  first')
    setup = json.load(open(env.SETUP))
    for path, digest in setup['pinned'].items():
        full = os.path.join(env.ROOT, path)
        if not os.path.exists(full) or env.sha256(full) != digest:
            fail(f'{path} is not what setup.sh made: run  bash tools/regress/setup.sh  again')
    return setup


def select(tests, options):
    """[(test, case name, parameter)]"""
    wanted = [w for w in re.split(r',(?![^\[]*\])', options.only or '') if w]
    chosen, used = [], set()
    for test in tests.values():
        for name, parameter in test.cases:
            full = f'{test.id}[{name}]' if name else test.id
            hits = [w for w in wanted if w in (test.id, full, test.id.split('-')[0], f'part{test.part}')]
            used.update(hits)
            if hits if wanted else (options.tier == 'full' or test.tier == 'q'):
                chosen.append((test, name, parameter))
    if set(wanted) - used:
        fail(f'no such test: {", ".join(sorted(set(wanted) - used))}')
    return chosen


def child(test, name, parameter, folder, blessing, parent):
    """A case's process. It leads a session of its own, so that whatever it started can be ended with it, and it ends with the runner."""
    import context
    os.setsid()
    env.die_with(parent)
    os.environ['REGRESS_BLESS'] = '1' if blessing else ''
    output = os.open(os.path.join(folder, 'output.txt'), os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    for standard in 1, 2:  # not only sys.stdout: a program the case started and left would keep the reader of `run.sh | ...` waiting
        os.dup2(output, standard)
    sys.stdout = sys.stderr = open(1, 'w', closefd=False)
    context.run_case(test, name, parameter, folder)


def end_session(pid):
    """Ends what a case started and left behind, or the case too. Runs that it started in sessions of their own end with it (env.die_with)."""
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def folder_of(out, test, name):
    return os.path.join(out, test.id, re.sub(r'[^\w.+-]+', '_', name) or 'case')


class Runner:
    def __init__(self, options, out, journal):
        self.options, self.out, self.journal, self.results = options, out, journal, {}

    def record(self, test, name, key, result, cached=False):
        if not cached and not test.nocache and not self.options.bless:  # --bless makes the very thing that is compared
            self.journal.add(key, test.id, name, result)
        self.results[test.id, name] = {
            'id': test.id, 'case': name, 'name': test.name, 'part': test.part, 'priority': test.priority, 'tier': f'{test.build}/{test.tier}',
            'status': result['status'], 'seconds': result['seconds'], 'frames': result.get('frames'), 'message': result.get('message') or '',
            'digest': result.get('digest'), 'bug': test.bug, 'key': key, 'cached': cached, 'states': result.get('states') or {},
            'artifacts': [] if cached else sorted(os.listdir(folder_of(self.out, test, name))) if os.path.isdir(folder_of(self.out, test, name)) else []}
        if result['status'] in ('FAIL', 'ERROR', 'XPASS') or sys.stdout.isatty() or os.environ.get('REGRESS_VERBOSE'):
            text = f'{result["status"]:5} {test.id}{f"[{name}]" if name else ""} {test.name} ({result["seconds"]} s){" cached" if cached else ""}'
            print(text + (f'\n      {result["message"]}' if result['status'] in ('FAIL', 'ERROR', 'XPASS') else ''), flush=True)

    def cached(self, cases):
        """Reports what the journal has; returns [(test, name, parameter, key)] for the rest."""
        from journal import key_of, optional_input
        left = []
        for test, name, parameter in cases:
            missing = [n for n in test.needs if not os.path.exists(optional_input(n))]
            key = key_of(test, name)
            if missing:
                why = 'fixture missing: see section 8.10 of docs/4-regression-spec.md' if missing[0].startswith('fixture') else f'the {missing[0]} ROM is absent: see setup.sh'
                self.record(test, name, key, {'status': 'SKIP', 'message': why, 'seconds': 0, 'frames': 0}, cached=True)
                self.results[test.id, name]['cached'], self.results[test.id, name]['optional'] = False, True
                continue
            entry = None if self.options.force or self.options.bless or test.nocache else self.journal.passed(key)
            if entry:
                self.record(test, name, key, entry, cached=True)
            else:
                left.append((test, name, parameter, key))
        return left

    def pool(self, cases, jobs):
        """One process per case, JOBS at a time, longest-running kinds first come first served."""
        waiting, running, context = list(cases), {}, multiprocessing.get_context('fork')
        try:
            while waiting or running:
                while waiting and len(running) < jobs:
                    test, name, parameter, key = waiting.pop(0)
                    final = folder_of(self.out, test, name)
                    temporary = final + '.tmp'
                    shutil.rmtree(temporary, ignore_errors=True)
                    os.makedirs(temporary)
                    process = context.Process(target=child, args=(test, name, parameter, temporary, self.options.bless, os.getpid()))
                    process.start()
                    running[process.sentinel] = process, test, name, key, temporary, final, time.time()
                now = time.time()
                limit = min([s[6] + s[1].timeout for s in running.values()]) - now
                ended = multiprocessing.connection.wait(list(running), timeout=max(0.05, min(limit, 5)))
                for sentinel, (process, test, name, key, temporary, final, started) in list(running.items()):
                    late = sentinel not in ended and time.time() - started > test.timeout
                    if sentinel not in ended and not late:
                        continue
                    end_session(process.pid)
                    process.join()
                    del running[sentinel]
                    try:
                        result = json.load(open(temporary + '/result.json'))
                    except (OSError, ValueError):
                        result = {'status': 'ERROR', 'message': f'no result after {test.timeout} s' if late else f'the test process died (exit {process.exitcode})',
                                  'seconds': round(time.time() - started, 1), 'frames': 0}
                    shutil.rmtree(final, ignore_errors=True)
                    os.rename(temporary, final)
                    if result['status'] in ('PASS', 'XFAIL') and not self.options.out:  # keep the disk small: the transcript of a pass is only worth a rerun
                        for f in os.listdir(final):
                            if f.endswith(('.ss', '.ppm', '.sav', '.bin')):
                                os.unlink(os.path.join(final, f))
                    self.record(test, name, key, result)
        finally:
            for process, _, _, _, temporary, *_ in running.values():
                end_session(process.pid)
                process.kill()  # if it was too young to have a session
                process.join()
                shutil.rmtree(temporary, ignore_errors=True)

    def batches(self, cases):
        import registry
        groups = {}
        for test, name, parameter, key in cases:
            groups.setdefault(test.batch, []).append((test, name, key))
        for name, members in groups.items():
            results = registry.BATCHES[name]([t.id for t, _, _ in members], os.path.join(self.out, name), self.options.jobs)
            for test, case, key in members:
                self.record(test, case, key, results[test.id])

    def run(self, cases):
        """Static tests, the legacy batch, the pool, and last, alone, the tests that start run.sh themselves."""
        left = self.cached(cases)
        static = [c for c in left if c[0].build == 'S' and not c[0].batch]
        self.pool(static, self.options.jobs)
        self.batches([c for c in left if c[0].batch])
        self.pool([c for c in left if c not in static and not c[0].batch and not c[0].alone], self.options.jobs)
        self.pool([c for c in left if c[0].alone and c not in static], 1)


def against_spec(results, tier):
    """(problems, lines for the summary): a run of a whole tier against the rows of the spec's tables, not against what the suite has."""
    import registry
    rows = {id: row for id, row in registry.spec_rows(os.path.join(env.ROOT, env.SPEC)).items() if tier == 'full' or row[2].endswith('/q')}
    built, have = registry.built_parts(), Counter(r['id'] for r in results)
    open_parts = sorted({registry.part_of(id) for id in rows} - built)
    problems = [f'{id}: {have[id]} cases reported, the spec has {row[3]}' for id, row in rows.items()
                if have[id] != row[3] and (have[id] or registry.part_of(id) in built)]
    problems += [f'{id} is not in the spec, or not in this tier' for id in have if id not in rows]
    lines = [f'Cases: {len(results)} of the {sum(row[3] for row in rows.values())} in the spec' + (' (quick tier)' if tier == 'quick' else '')]
    for part in open_parts:
        lost = [(id, row[3]) for id, row in rows.items() if registry.part_of(id) == part and not have[id]]
        lines.append(f'Part {part} of the spec is not marked as built: ' + (f'{sum(n for _, n in lost)} cases did not run ({", ".join(id for id, _ in lost)})' if lost
                                                                            else 'all its cases ran, but its progress file says it is not finished'))
    return problems, lines


def prune(folder, keep=10):
    """Deletes the reports of all but the newest runs. Only what has the name of a run, and none that is still going."""
    runs = sorted(name for name in os.listdir(folder) if re.fullmatch(r'\d{8}-\d{6}-\d+', name) and os.path.isdir(os.path.join(folder, name)))
    for name in runs[:-keep]:
        if not os.path.exists(f'/proc/{name.rpartition("-")[2]}'):
            shutil.rmtree(os.path.join(folder, name), ignore_errors=True)


def main():
    options = arguments()
    check_paths(options)
    fixtures = dict(f.split('=', 1) for f in options.fixture)
    env.configure(WORK=os.path.abspath(options.work), ROM_DIR=os.path.abspath(options.rom_dir), SRC=os.path.abspath(options.src_dir),
                  FIXTURES={k: os.path.abspath(v) for k, v in fixtures.items()})
    os.environ.update(TZ='UTC', GBARUN_RTC_MS=str(env.RTC_MS))
    if options.write_resume:
        import resume
        return resume.write()
    import registry
    tests = registry.load()
    if options.list:
        for test in sorted(tests.values(), key=lambda t: (t.part, t.id)):
            print(f'{test.id}\t{test.priority}\t{test.build}/{test.tier}\t{len(test.cases)}\tpart{test.part}\t{test.name}')
        return 0
    check_setup()
    if not options.no_build:
        try:
            prepare.refresh(options.jobs, build_roms=env.ROM_DIR == env.ROOT)
        except (prepare.Failed, subprocess.CalledProcessError) as error:
            fail(f'the build failed: {error}', 1)
    if options.make_fixture:
        import make_fixture  # part 9: tests/make_fixture.py
        return make_fixture.make(options.make_fixture)
    if options.mutants:
        import mutate
        return mutate.run(options)
    from journal import Journal
    from sym import rom
    import report
    import states
    started = time.time()
    run_id = time.strftime('%Y%m%d-%H%M%S-') + str(os.getpid())
    out = os.path.abspath(options.out) if options.out else os.path.join(env.WORK, 'out', run_id)
    os.makedirs(out, exist_ok=True)
    os.makedirs(env.WORK, exist_ok=True)
    if not options.out and env.WORK == env.BUILD:
        prune(os.path.join(env.BUILD, 'out'))
    cases = select(tests, options)
    runner = Runner(options, out, Journal(os.path.join(env.WORK, 'journal.jsonl')))
    interrupted = False
    try:
        runner.run(cases)
    except KeyboardInterrupt:
        interrupted = True
    results = [runner.results[t.id, n] for t, n, _ in cases if (t.id, n) in runner.results]
    problems, lines = [], [f'Cases: {len(results)} of {len(cases)} selected']
    if interrupted:
        lines[0] += '. INTERRUPTED: the same command continues'
    else:
        problems = [f'{t.id}{f"[{n}]" if n else ""} did not report' for t, n, _ in cases if (t.id, n) not in runner.results]
        if not options.only:
            more, lines = against_spec(results, options.tier)
            problems += more
    run = {'id': run_id, 'tier': 'selection' if options.only else options.tier, 'rom_md5': rom('R').md5,
           'stats_rom_md5': rom('T').md5 if os.path.exists(f'{env.ROM_DIR}/pokeemerald_modern_stats.gba') else None,
           'harness_hash': states.harness_hash(), 'jobs': options.jobs, 'started': time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(started)),
           'seconds': time.time() - started, 'selected_cases': len(cases), 'built_parts': sorted(registry.built_parts()), 'interrupted': interrupted}
    if options.strict:
        problems += [f'{report.label(r)} was skipped (--strict): {r["message"]}' for r in results if r['status'] == 'SKIP' and not r.get('optional') and not r['message'].startswith('fixture missing')]
    text, bad = report.write(out, run, results, problems, lines)
    print(text, end='')
    for path in prepare.leaked():
        print(f'Note: {path} is not ignored by git. Do not commit it.')
    print(f'Report: {os.path.relpath(out, os.getcwd())}/')
    return 130 if interrupted else 1 if bad else 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:  # in the build or the mutation run: no report yet, and what is finished is kept
        print('run.sh: interrupted. The same command continues.', file=sys.stderr)
        sys.exit(130)
