"""Hand tables of structs that only one .c file knows (section 5.4): offsets/private/*.json."""
import functools
import json
import os

import env


@functools.lru_cache(None)
def table(name):
    """A table with its hex strings as numbers."""
    def numbers(value):
        if isinstance(value, dict):
            return {k: numbers(v) for k, v in value.items()}
        return int(value, 16) if isinstance(value, str) and value.startswith('0x') else value
    with open(os.path.join(env.SUITE, 'offsets/private', f'{name}.json')) as f:
        return numbers(json.load(f))


class Struct:
    """One private struct in a running game: s.cursor reads a byte, s.at('titles') gives the address."""

    def __init__(self, gba, name, part=None):
        object.__setattr__(self, 'gba', gba)
        data = table(name)
        object.__setattr__(self, 'info', data[part] if part else data)

    def base(self):
        """0 while the struct is not allocated."""
        address = self.gba.rom.addr(self.info['symbol'])
        return self.gba.r32(address) if self.info['pointer'] else address

    def at(self, field, offset=0):
        return self.base() + self.info['fields'][field] + offset

    def __getattr__(self, field):
        return self.gba.r8(self.at(field))
