"""setup.sh's steps 2 to 9, and what run.sh rebuilds when its inputs are newer. Needs no network."""
import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time

import env
import probe

MGBA = env.BUILD + '/mgba'
TARBALL = 'tools/regress/vendor/mgba-0.10.2.tar.xz'
LIBRARY = 'build/regress/mgba/build/libmgba.a'
MD5_148, MD5_146, MD5_CLEAN = 'ba6b8bbd3d658808216a8ee188e6f50d', '6b0559abe18d52d705dc6445aa337b74', '605b89b67018abcea91e693a4dd25be3'
CMAKE = ['-DLIBMGBA_ONLY=ON', '-DM_CORE_GB=OFF', '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_POLICY_VERSION_MINIMUM=3.5']


class Failed(Exception):
    pass


def run(command, log, **options):
    """Runs a build command with its output in build/regress/logs/."""
    os.makedirs(env.BUILD + '/logs', exist_ok=True)
    path = f'{env.BUILD}/logs/{log}.log'
    with open(path, 'w') as f:
        if subprocess.run(command, stdout=f, stderr=subprocess.STDOUT, **options).returncode:
            tail = ''.join(open(path, errors='replace').readlines()[-15:])
            raise Failed(f'{" ".join(command[:4])} failed (whole log: {path})\n{tail}')


def library(jobs):
    tarball = os.path.join(env.ROOT, TARBALL)
    want = open(tarball + '.sha256').read().split()[0]
    if env.sha256(tarball) != want:
        raise Failed(f'{TARBALL} does not have the checksum in its .sha256 file')
    shutil.rmtree(MGBA, ignore_errors=True)
    os.makedirs(MGBA + '/src')
    subprocess.run(['tar', 'xJf', tarball, '-C', MGBA + '/src', '--strip-components=1'], check=True)
    # Without the ceiling, mGBA's version would come from this repo's history
    environment = {**os.environ, 'GIT_CEILING_DIRECTORIES': env.BUILD}
    run(['cmake', '-S', MGBA + '/src', '-B', MGBA + '/build', *CMAKE], 'mgba-configure', env=environment)
    run(['make', '-C', MGBA + '/build', f'-j{jobs}'], 'mgba-build', env=environment)


def runner():
    os.makedirs(env.BUILD + '/bin', exist_ok=True)
    include = [f'-I{MGBA}/build/include', f'-I{MGBA}/src/include']  # the generated flags.h must win
    run(['cc', '-O2', '-Wall', *include, '-o', env.RUNNER + '.tmp', env.ROOT + '/tools/headless/gbarun.c', env.ROOT + '/' + LIBRARY, '-lm'], 'gbarun')
    os.replace(env.RUNNER + '.tmp', env.RUNNER)


def stub():
    made = env.STUB[:-3] + 'o'
    run(['arm-none-eabi-as', '-o', made, env.SUITE + '/stub/call.s'], 'stub')
    subprocess.run(['arm-none-eabi-objcopy', '-O', 'binary', made, env.STUB + '.tmp'], check=True)
    os.unlink(made)
    os.replace(env.STUB + '.tmp', env.STUB)


# `mapjson` writes several files at a time, and make runs that rule once for each of them: with more than one job, one copy can
# empty a file that the assembler is just reading. So these come first, one job at a time. In a tree that has them it takes no time.
GENERATED = ['data/maps/connections.inc', 'data/maps/groups.inc', 'data/maps/events.inc', 'data/maps/headers.inc', 'data/layouts/layouts.inc',
             'data/layouts/layouts_table.inc']
MAKE_GENERATED = ['make', '-j1', 'MODERN=1', 'NODEP=1', *GENERATED]  # MODERN as `make modern` sets it


def positive(text):
    """A number of jobs, for argparse."""
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(f'{text!r} is not a number from 1 up')
    return int(text)


def roms(jobs):
    run(MAKE_GENERATED, 'generated', cwd=env.ROOT)
    for name, options in ('rom', []), ('stats-rom', ['BATTLE_SPEED_STATS=1']):
        run(['make', 'modern', f'-j{jobs}', *options], name, cwd=env.ROOT)


def newer(target, *sources):
    """A source changed after TARGET was made."""
    if not os.path.exists(target):
        return True
    made = os.path.getmtime(target)
    for source in sources:
        for folder, _, files in os.walk(source) if os.path.isdir(source) else [('', '', [source])]:
            if any(os.path.getmtime(os.path.join(folder, f)) > made for f in files):
                return True
    return False


def refresh(jobs, build_roms=True):
    """run.sh's step 2: both ROMs, and the runner, stub and offsets if their inputs are newer."""
    os.makedirs(env.BUILD, exist_ok=True)
    with open(env.BUILD + '/refresh.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if build_roms:
            roms(jobs)
        if newer(env.RUNNER, env.ROOT + '/tools/headless/gbarun.c', env.ROOT + '/' + LIBRARY):
            runner()
        if newer(env.STUB, env.SUITE + '/stub/call.s'):
            stub()
        if newer(env.OFFSETS, env.SUITE + '/offsets/probe.c', env.LIB + '/probe.py', env.ROOT + '/include'):
            before = open(env.OFFSETS).read() if os.path.exists(env.OFFSETS) else ''
            probe.build()
            if open(env.OFFSETS).read() != before:
                print('Struct offsets changed.')


def old_release(jobs):
    """The v1.48 ROM, rebuilt from its tag. Returns why it is absent, or None."""
    folder = env.BUILD + '/v1.48'
    made = folder + '/pokeemerald_modern.gba'
    if os.path.exists(made) and env.md5(made) == MD5_148:
        return None
    if subprocess.run(['git', '-C', env.ROOT, 'rev-parse', '-q', '--verify', 'refs/tags/v1.48'], stdout=subprocess.DEVNULL).returncode:
        return 'the tag v1.48 is not in this clone'
    if not os.path.exists(folder + '/Makefile'):
        subprocess.run(['git', '-C', env.ROOT, 'worktree', 'prune'], check=True)
        run(['git', '-C', env.ROOT, 'worktree', 'add', '-f', '--detach', folder, 'v1.48'], 'v1.48-checkout')
    try:
        run(MAKE_GENERATED, 'v1.48-generated', cwd=folder)
        run(['make', 'modern', f'-j{jobs}'], 'v1.48-build', cwd=folder)
    except Failed as error:
        return f'it does not build: {error}'
    got = env.md5(made)
    if got != MD5_148:
        os.rename(made, made + '.wrong')
        return f'it builds to MD5 {got}, the release is {MD5_148} (another compiler version?)'
    return None


def patched_release(clean):
    """The v1.46 release ROM from the clean ROM and the release's patch."""
    import sav
    made, patch = env.BUILD + '/roms/v1.46.gba', env.BUILD + '/roms/v1.46.bps'
    if os.path.exists(made) and env.md5(made) == MD5_146:
        return None
    if not clean:
        return 'needs --clean-rom'
    if env.md5(clean) != MD5_CLEAN:
        return f'{clean} is not a clean Emerald (US) ROM (MD5 {MD5_CLEAN})'
    if not os.path.exists(patch):
        return 'the release patch was not downloaded'
    data = sav.apply_bps(open(clean, 'rb').read(), open(patch, 'rb').read())
    with open(made + '.tmp', 'wb') as f:
        f.write(data)
    if env.md5(made + '.tmp') != MD5_146:
        return 'the patched ROM has the wrong MD5'
    os.replace(made + '.tmp', made)
    return None


def leaked():
    """ROMs, patches, states or pictures of ours outside ignored places."""
    out = subprocess.run(['git', '-C', env.ROOT, 'status', '--porcelain', '--untracked-files=all'], capture_output=True, text=True).stdout
    return [line[3:] for line in out.splitlines() if line.startswith('??') and line.endswith(('.gba', '.bps', '.ss', '.ppm', '.sav'))]


def main():
    parser = argparse.ArgumentParser(prog='setup.sh')
    parser.add_argument('--jobs', type=positive, default=os.cpu_count())
    parser.add_argument('--clean-rom')
    options = parser.parse_args()
    old = json.load(open(env.SETUP)) if os.path.exists(env.SETUP) else {}
    steps = old.get('steps', {})

    def step(name, inputs, output, function):
        """Skips a step whose inputs and output are what they were when it last finished."""
        record = {'inputs': [env.sha256(os.path.join(env.ROOT, i)) for i in inputs]}
        path = os.path.join(env.ROOT, output)
        if os.path.exists(path) and steps.get(name) == {**record, 'output': env.sha256(path)}:
            print(f'ok    {name} (unchanged)')
            return
        started = time.time()
        function()
        steps[name] = {**record, 'output': env.sha256(path)}
        with open(env.SETUP + '.steps', 'w') as f:
            json.dump(steps, f)
        print(f'ok    {name} ({time.time() - started:.0f} s)', flush=True)

    if os.path.exists(env.SETUP + '.steps'):  # an interrupted setup
        steps.update(json.load(open(env.SETUP + '.steps')))
    try:
        step('libmgba 0.10.2', [TARBALL], LIBRARY, lambda: library(options.jobs))
        step('gbarun', [LIBRARY, 'tools/headless/gbarun.c'], 'build/regress/bin/gbarun', runner)
        step('call stub', ['tools/regress/stub/call.s'], 'build/regress/bin/call_stub.bin', stub)
        started = time.time()
        roms(options.jobs)
        print(f'ok    both ROMs ({time.time() - started:.0f} s): MD5 {env.md5(env.ROOT + "/pokeemerald_modern.gba")}', flush=True)
        probe.build()
        print('ok    struct offsets')
    except (Failed, subprocess.CalledProcessError) as error:
        print(f'FAIL  {error}')
        return 1
    absent = {'v1.48 ROM': old_release(options.jobs), 'v1.46 ROM': patched_release(options.clean_rom),
              'v1.46 release save': None if os.path.exists(env.fixture('v1.46-rel')) else 'made once, see section 8.10 of the spec'}
    for name, why in absent.items():
        print(f'{"--" if why else "ok"}    {name}{": absent, its tests will SKIP: " + why if why else ""}')
    pinned = [TARBALL, LIBRARY] + [p for p in ('build/regress/v1.48/pokeemerald_modern.gba', 'build/regress/roms/v1.46.gba')
                                   if os.path.exists(os.path.join(env.ROOT, p))]
    tools = {t: subprocess.run([t, '--version'], capture_output=True, text=True).stdout.splitlines()[0]
             for t in ('arm-none-eabi-gcc', 'arm-none-eabi-ld', 'cc', 'cmake', 'python3')}
    with open(env.SETUP + '.tmp', 'w') as f:
        json.dump({'pinned': {p: env.sha256(os.path.join(env.ROOT, p)) for p in pinned}, 'tools': tools, 'absent': {k: v for k, v in absent.items() if v},
                   'steps': steps}, f, indent=1)
    os.replace(env.SETUP + '.tmp', env.SETUP)
    if os.path.exists(env.SETUP + '.steps'):
        os.unlink(env.SETUP + '.steps')
    for path in leaked():
        print(f'Note: {path} is not ignored by git. Do not commit it.')
    print('Ready. Now:  bash tools/regress/run.sh')
    return 0


if __name__ == '__main__':
    sys.exit(main())
