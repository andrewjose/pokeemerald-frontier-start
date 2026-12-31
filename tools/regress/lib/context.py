"""What a test gets as T: emulators, checks, declared files; and the process a test case runs in."""
import glob
import hashlib
import json
import os
import sys
import time
import traceback

import env
import registry
import states
from errors import Fail, Skip, Stuck
from game import Game
from sym import rom


class T:
    def __init__(self, test, case, folder):
        self.test, self.case, self.folder = test, case, folder
        self.games, self.failures, self.digest, self.checks = [], [], hashlib.sha256(), 0
        self.known, self.refused = None, []  # the known bug's check: (condition, message); files the guard refused
        self.log = open(os.path.join(folder, 'transcript.txt'), 'w')

    # --- Emulators ----------------------------------------------------------
    def game(self, state=None, rom_kind=None, save=None, rtc=env.RTC_MS, timezone='UTC'):
        """A running game: from power-on (with SAVE, a file), or at a cached state."""
        which = rom(rom_kind or self.test.roms[0])
        path = states.path_of(which, state) if state else None
        self.log.write(f'# {which.path} {state or "power on"} {save or ""}\n')
        game = Game(which, save=save, log=self.log, rtc=rtc, timezone=timezone)
        self.games.append(game)
        game.cmd('frameskip 9')  # draws one frame in ten; the game's own timing doesn't change
        if path:
            game.load_state(path)
            game.run(1)
        return game

    def rom(self, kind=None):
        return rom(kind or self.test.roms[0])

    # --- Checks: all of them must hold, and all that don't are reported -----
    def check(self, condition, message):
        self.checks += 1
        self.digest.update(b'1' if condition else b'0')
        self.log.write(f'# check {"ok  " if condition else "FAIL"} {message}\n')
        if not condition:
            self.failures.append(message)
        return bool(condition)

    def equal(self, got, want, what):
        """GOT must equal WANT. Long values are shown at their first difference."""
        self.record(got)
        if got == want:
            return self.check(True, what)
        show = lambda v: f'0x{v:x} ({v})' if isinstance(v, int) and not isinstance(v, bool) else repr(v)  # noqa: E731
        a, b = show(got), show(want)
        if isinstance(got, (bytes, list, tuple)) and isinstance(want, (bytes, list, tuple)) and len(a) + len(b) > 300:
            at = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
            a, b = f'...[{at}:] {show(got[at:at + 8])}', f'{show(want[at:at + 8])} (lengths {len(got)}, {len(want)})'
        return self.check(False, f'{what}: got {a}, want {b}')

    def known_bug(self, condition, message):
        """The check that a known bug makes fail, once in a test with xfail=: CONDITION is what a player would expect. False is XFAIL and true XPASS,
        but only if the case then ends well: any other check that fails is a FAIL, and an error an ERROR, as in every test."""
        if not self.test.bug or self.known:
            raise ValueError('known_bug is for one check of a test that has xfail=')
        self.known = bool(condition), message
        self.digest.update(b'1' if condition else b'0')
        self.log.write(f'# {self.test.bug} {"is gone" if condition else "shows"}: {message}\n')

    def require(self, condition, message):
        """A check without which the rest makes no sense: stops here if it fails."""
        if not self.check(condition, message):
            raise Fail('')

    def record(self, value):
        """Adds a value to the case's digest, which must not depend on anything but the ROM (HAR-05)."""
        self.digest.update(value if isinstance(value, bytes) else repr(value).encode())

    def skip(self, reason):
        raise Skip(reason)

    # --- Files --------------------------------------------------------------
    def read(self, path):
        """The text of a declared repo file, from the tree under test."""
        with open(env.src(path), encoding='utf-8') as f:
            return f.read()

    def path(self, name):
        """A file in the case's own folder."""
        return os.path.join(self.folder, name)

    def write(self, name, data):
        with open(self.path(name), 'wb') as f:
            f.write(data)
        return self.path(name)

    # --- The end ------------------------------------------------------------
    def bundle(self):
        """What a person needs to see why it failed."""
        for i, game in enumerate(self.games):
            if game.process.poll() is not None:
                continue
            tag = f'{i}-' if len(self.games) > 1 else ''
            try:
                game.save_state(self.path(f'{tag}failed.ss'))
                game.shot(self.path(f'{tag}failed.ppm'))
                lines = [f'frame {game.frames()}']
                if game.rom.has_symbols:
                    lines += [f'cb2 {game.cb2()}', 'tasks ' + ' '.join(game.tasks()), f'map {game.map()} position {game.position()}',
                              f'gRngValue 0x{game.r32("gRngValue"):08x}', f'script {game.r8("sGlobalScriptContextStatus")}',
                              f'gBattlerControllerFuncs {[game.rom.at(a) for a in game.r32("gBattlerControllerFuncs", 4)]}']
                with open(self.path(f'{tag}failed.txt'), 'w') as f:
                    f.write('\n'.join(lines) + '\n')
            except Exception as error:  # the report must not hide the failure
                self.log.write(f'# no bundle: {error}\n')


def declared(test):
    """Absolute paths of everything a test may read, for its key and for the guard."""
    paths = {os.path.abspath(test.module)} | registry.imported(test.module)
    for pattern in test.files:
        found = glob.glob(env.src(pattern), recursive=True)
        paths.update(os.path.abspath(p) for p in found if os.path.isfile(p))
    for other in registry.TESTS.values():
        if other.id in test.runs or other.id.split('-')[0] in test.runs:
            paths.update(declared(other))
    return sorted(paths)


def guard(t):
    """Refuses to open a repo file the test didn't declare: its result would not be in the journal key. T keeps note of it, since the test may catch the error."""
    test = t.test
    allowed = set(declared(test)) | {os.path.abspath(p) for p in states.SHARED}
    if env.SRC != env.ROOT:  # a mutant's tree: what lib/ reads (party files, constants) it reads from the real one, where it is the same
        allowed |= {os.path.join(env.ROOT, os.path.relpath(p, env.SRC)) for p in allowed if p.startswith(os.path.abspath(env.SRC) + '/')}
    for kind in test.roms + list(test.needs):
        if kind in ('R', 'T'):
            base = rom(kind).path[:-3]
            allowed.update(base + e for e in ('gba', 'elf', 'map'))
    free = tuple(os.path.abspath(p) + '/' for p in (env.LIB, env.SUITE + '/offsets/private', env.WORK, env.BUILD, env.ROOT + '/.git'))  # lib/ and the tables are in every key
    for builder, _, files in states.BUILDERS.values():
        allowed.update(os.path.join(env.ROOT, f) for f in files)
    roots = tuple({os.path.abspath(env.ROOT) + '/', os.path.abspath(env.SRC) + '/'})

    def watch(event, arguments):
        if event != 'open' or not isinstance(arguments[0], (str, bytes)):
            return
        path = os.path.abspath(os.fsdecode(arguments[0]))
        if path.startswith(roots) and not path.startswith(free) and path not in allowed and not path.endswith('.pyc') and os.path.isfile(path):
            t.refused.append(os.path.relpath(path, env.ROOT))
            raise Stuck(f'{path} is not declared: add it to the test\'s files')
    sys.addaudithook(watch)


def outcome(t, status, message):
    """(status, message) of a case from how its function ended (PASS: it returned) and from what its checks found."""
    if t.refused:
        return 'ERROR', f'not declared: {", ".join(sorted(set(t.refused)))} (add it to the test\'s files){f". Then: {message}" if message else ""}'
    if t.failures:
        # A check that failed before the driver got stuck is still a failed check
        more = f' (and {len(t.failures) - 6} more)' if len(t.failures) > 6 else ''
        return 'FAIL', '; '.join(t.failures[:6]) + more + (f' [then {message}]' if status == 'ERROR' else '')
    if status == 'PASS' and t.test.bug:
        if not t.known:
            return 'ERROR', f'the test never came to the check of {t.test.bug} (t.known_bug)'
        return 'XPASS' if t.known[0] else 'XFAIL', t.known[1]
    if status == 'PASS' and not t.checks:
        return 'ERROR', 'the test checked nothing'
    return status, message


def run_case(test, name, parameter, folder):
    """Runs one case in this process and writes result.json. Never raises."""
    started, t = time.time(), T(test, parameter, folder)
    status, message = 'PASS', ''
    states.used.clear()
    try:
        guard(t)
        test.function(t, parameter)
    except Fail as error:
        if str(error):
            t.failures.append(str(error))
    except Skip as error:
        status, message = 'SKIP', str(error)
    except Stuck as error:
        status, message = 'ERROR', str(error)
    except Exception as error:
        status, message = 'ERROR', f'{type(error).__name__}: {error}'
        with open(os.path.join(folder, 'traceback.txt'), 'w') as f:
            traceback.print_exc(file=f)
    status, message = outcome(t, status, message)
    if status in ('FAIL', 'ERROR'):
        t.bundle()
    frames = 0
    for game in t.games:
        try:
            frames += game.frames()
        except Exception:
            pass
        try:
            game.close()
        except Exception:
            pass
    t.log.close()
    with open(os.path.join(folder, 'result.json'), 'w') as f:
        json.dump({'status': status, 'message': message, 'seconds': round(time.time() - started, 2), 'frames': frames,
                   'digest': t.digest.hexdigest(), 'states': states.used}, f)
