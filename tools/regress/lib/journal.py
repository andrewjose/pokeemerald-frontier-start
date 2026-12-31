"""The journal: what already passed with exactly these inputs (section 14)."""
import hashlib
import json
import os
import time

import context
import env
import states
from sym import rom

hashes = {}


def file_hash(path):
    if path not in hashes:
        hashes[path] = env.sha256(path) if os.path.exists(path) else 'absent'
    return hashes[path]


def optional_input(need):
    """The file behind a NEEDS entry."""
    return env.fixture(need[8:]) if need.startswith('fixture:') else rom_path(need)


def rom_path(kind):
    return {'v1.48': f'{env.BUILD}/v1.48/pokeemerald_modern.gba', 'v1.46': f'{env.BUILD}/roms/v1.46.gba'}[kind]


def key_of(test, case):
    """Everything that could change the outcome of one case."""
    parts = [test.id, case, test.build, states.harness_hash(), str(env.RTC_MS), json.dumps(sorted(env.FIXTURES.items()))]
    for kind in test.roms:
        parts += [rom(kind).md5, file_hash(rom(kind).elf), file_hash(rom(kind).map)]
    parts += [file_hash(p) for p in env.FIXTURES.values()]
    parts += [f'{need} {file_hash(optional_input(need))}' for need in test.needs]
    for path in context.declared(test):
        base = env.SRC if path.startswith(os.path.abspath(env.SRC) + '/') else env.ROOT
        parts.append(f'{os.path.relpath(path, base)} {file_hash(path)}')
    return hashlib.sha256('\n'.join(parts).encode()).hexdigest()


class Journal:
    def __init__(self, path):
        self.path, self.entries = path, {}
        if os.path.exists(path):
            for line in open(path):
                try:
                    entry = json.loads(line)
                    self.entries[entry['key']] = entry
                except ValueError:
                    pass  # a line cut short by a crash
        self.file = open(path, 'a')

    def passed(self, key):
        """The entry of a case that needn't run again. The states it loaded must still be what they were: they are built by code and from
        files (party files above all) that are not in KEY, because which states a case loads is known only once it has run."""
        entry = self.entries.get(key)
        if not entry or entry['status'] not in ('PASS', 'XFAIL') or 'states' not in entry:
            return None
        return entry if states.current(entry['states']) == entry['states'] else None

    def add(self, key, id, case, result):
        entry = {'key': key, 'id': id, 'case': case, **{k: result.get(k) for k in ('status', 'message', 'seconds', 'frames', 'digest')}, 'states': result.get('states') or {},
                 'finished': time.strftime('%Y-%m-%dT%H:%M:%S')}
        self.entries[key] = entry
        self.file.write(json.dumps(entry) + '\n')
        self.file.flush()
        os.fsync(self.file.fileno())
