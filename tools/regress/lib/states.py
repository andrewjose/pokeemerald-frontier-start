"""Cached savestates (section 5.5): built on first use, valid only for the ROM, runner, library and builder that made them."""
import fcntl
import glob
import hashlib
import inspect
import json
import os

import env
from battle import SEED
from errors import Stuck
from game import Game

BUILDERS = {}  # name before the colon -> (function, base, files)


def state(name, base=None, files=()):
    """Declares a state. The function gets (game, argument after the colon) and leaves the game where the state is saved.

    BASE: a state to start from, or a function of the argument that names one; without it the game is at power-on.
    FILES: what else the builder reads (repo paths), so that a change rebuilds the state.
    """
    def declare(function):
        BUILDERS[name] = function, base, tuple(files)
        return function
    return declare


SHARED = [f'{env.ROOT}/{f}' for f in ('tools/headless/battle_speed.py', 'tools/headless/make_party.py', 'charmap.txt', 'include/constants/species.h',
                                      'include/constants/moves.h', 'include/constants/items.h')]  # what lib/ itself reads


def harness_hash():
    """Runner, stub, offsets and library: whatever could change any result."""
    if not harness_hash.value:
        digest = hashlib.sha256()
        paths = [env.RUNNER, env.STUB, env.OFFSETS]
        for folder in (env.LIB, os.path.join(env.SUITE, 'offsets', 'private')):
            paths += [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.endswith(('.py', '.json'))]
        paths += SHARED
        for path in paths:
            digest.update(f'{os.path.basename(path)} {env.sha256(path) if os.path.exists(path) else "-"}\n'.encode())
        harness_hash.value = digest.hexdigest()
    return harness_hash.value


harness_hash.value = None


def base_of(name):
    function, base, _ = BUILDERS[name.partition(':')[0]]
    return base(name.partition(':')[2]) if callable(base) else base


def key(rom, name):
    function, _, files = BUILDERS[name.partition(':')[0]]
    base = base_of(name)
    parts = [rom.md5, name, harness_hash(), env.sha256(inspect.getsourcefile(function)), key(rom, base) if base else '']
    parts += [env.sha256(os.path.join(env.ROOT, f)) for f in files]
    return hashlib.sha256('\n'.join(parts).encode()).hexdigest()


used = {}  # {'R overworld:vanilla+': its key}: what this process loaded, for the journal


def current(names):
    """{name as in USED: its key now}. A state that was built from something else since then, or that is gone, has another key."""
    from sym import rom
    keys = {}
    for full in names:
        kind, name = full.split(' ', 1)
        keys[full] = key(rom(kind), name) if name.partition(':')[0] in BUILDERS else 'gone'
    return keys


def path_of(rom, name):
    """The state's file; builds it, and the states it starts from, if needed. Safe with other processes."""
    if name.partition(':')[0] not in BUILDERS:
        raise Stuck(f'no such state: {name}')
    used[f'{rom.kind} {name}'] = key(rom, name)
    return file_of(rom, name)


def file_of(rom, name):
    folder = os.path.join(env.WORK, 'states', rom.md5)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f'{name.replace(":", "-").replace("/", "-")}.{key(rom, name)[:12]}.ss')
    if os.path.exists(path):
        return path
    base = base_of(name)
    base_path = file_of(rom, base) if base else None
    with open(path[:-3] + '.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.exists(path):  # another process was faster
            return path
        for left in glob.glob(glob.escape(path[:-3]) + '.*.tmp'):  # by a process that was killed: the lock is ours
            os.unlink(left)
        temporary = f'{path[:-3]}.{os.getpid()}.tmp'
        with open(path[:-3] + '.log', 'w') as log, Game(rom, log=log) as game:
            game.cmd('frameskip 9')
            if base_path:
                game.load_state(base_path)
                game.run(2)
            try:
                BUILDERS[name.partition(':')[0]][0](game, name.partition(':')[2])
            except Exception as error:
                game.shot(path[:-3] + '.ppm')
                raise Stuck(f'state {name} can not be built: {error} (log: {path[:-3]}.log)') from error
            game.save_state(temporary)
        os.replace(temporary, path)
    return path


# --- The states every part can use ------------------------------------------

@state('title')
def title(game, _):
    game.to_title()


@state('preset-menu')
def preset_menu(game, _):
    """NEW GAME, boy, default name, guide; the preset menu is open and the player is TESTER, 0x12345678 (rule D8)."""
    game.new_game(stop='preset', pin=True)


@state('style-menu', base='preset-menu')
def style_menu(game, preset):
    from drive import PRESET_MENU, PRESETS, STYLE_MENU
    game.choose(PRESET_MENU, PRESETS[preset])
    game.wait_multichoice(STYLE_MENU, 900)


@state('overworld', base=lambda preset: f'style-menu:{preset}')
def overworld(game, preset):
    """RECOMMENDED taken, script over, free to walk."""
    from drive import STYLE_MENU
    game.choose(STYLE_MENU, 0)
    game.wait_until(game.free_roam, 1500, what='free roam')
    game.wait_field()
    game.run(30)


PARTIES = [f'tools/headless/parties/{side}_{kind}.txt' for side in ('player', 'enemy') for kind in ('single', 'double')]


@state('action', base='overworld:vanilla+', files=PARTIES)
def action(game, kind):
    """A debug-menu battle by the Frontier's rules (gDebugFrontierRules), at its first action menu; gRngValue was written at its start."""
    game.debug_battle(kind, seed=SEED)
    game.run(30)
