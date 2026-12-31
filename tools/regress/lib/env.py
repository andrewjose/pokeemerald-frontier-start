"""Where everything is. One process works on one configuration; main.py sets it up."""
import ctypes
import hashlib
import json
import os
import signal

LIB = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.dirname(LIB)
ROOT = os.path.dirname(os.path.dirname(SUITE))
BUILD = os.path.join(ROOT, 'build', 'regress')      # what setup.sh makes: always the real tree's
WORK = os.environ.get('REGRESS_WORK') or BUILD      # journal, states, reports: --work
SRC = os.environ.get('REGRESS_SRC') or ROOT         # the source files tests read: the scratch copy for a mutant
ROM_DIR = os.environ.get('REGRESS_ROM_DIR') or ROOT  # --rom-dir
FIXTURES = json.loads(os.environ.get('REGRESS_FIXTURES') or '{}')  # --fixture NAME=FILE
RTC_MS = 1767225600000                              # 2026-01-01 00:00 UTC, rule D1

RUNNER = os.path.join(BUILD, 'bin', 'gbarun')
STUB = os.path.join(BUILD, 'bin', 'call_stub.bin')
OFFSETS = os.path.join(BUILD, 'offsets.json')
SETUP = os.path.join(BUILD, 'setup.json')
SPEC = 'docs/4-regression-spec.md'


def configure(**values):
    for name, value in values.items():
        globals()[name] = value


LIBC = ctypes.CDLL(None)


def die_with(parent):
    """Has the kernel kill this process as soon as PARENT, which has just started it, is gone: nothing may outlive a run that was killed."""
    LIBC.prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    if os.getppid() != parent:  # gone before that
        os._exit(1)


def src(path):
    """A path in the source tree, relative to the repo root."""
    return os.path.join(SRC, path)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def fixture(name):
    """The path of a save fixture by short name ('v1.48'), or the file --fixture gave for it."""
    if name in FIXTURES:
        return FIXTURES[name]
    for folder in ('tools/headless/fixtures', 'tools/regress/fixtures'):
        path = os.path.join(ROOT, folder, f'{name}-save.gz')
        if os.path.exists(path):
            return path
    return os.path.join(ROOT, 'tools/regress/fixtures', f'{name}-save.gz')
