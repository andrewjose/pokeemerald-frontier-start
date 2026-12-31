"""Compiles offsets/probe.c with the ROM's compiler flags and writes offsets.json."""
import json
import os
import re
import subprocess
import sys

import env

FLAGS = ('-c -mthumb -mthumb-interwork -O2 -mabi=apcs-gnu -mtune=arm7tdmi -march=armv4t -fno-toplevel-reorder -w '
         '-iquote include -Wno-trigraphs -DMODERN=1').split()  # the Makefile's CFLAGS and CPPFLAGS for `make modern`


def build(output=None):
    output = output or env.OFFSETS
    made = f'{output}.o'
    subprocess.run(['arm-none-eabi-gcc', *FLAGS, '-o', made, os.path.join(env.SUITE, 'offsets/probe.c')], check=True, cwd=env.ROOT)
    values, places = {}, {}
    for line in subprocess.run(['arm-none-eabi-nm', '-S', made], check=True, capture_output=True, text=True).stdout.splitlines():
        parts = line.split()
        if parts[-2] in 'aA':
            values[parts[-1]] = int(parts[0], 16)
        elif parts[-1].startswith('bits_'):
            places[parts[-1]] = int(parts[0], 16), int(parts[1], 16)
    subprocess.run(['arm-none-eabi-objcopy', '-O', 'binary', '-j', '.rodata', made, made + '.bin'], check=True)
    data = open(made + '.bin', 'rb').read()
    for name, (start, size) in places.items():
        kind, field = re.fullmatch(r'bits_(\w+?)__(\w+)', name).groups()
        values[f'bits.{kind}.{field}'] = [[i, b] for i, b in enumerate(data[start:start + size]) if b]  # [byte, mask]
    with open(output + '.tmp', 'w') as f:
        json.dump(values, f, indent=1, sort_keys=True)
    os.replace(output + '.tmp', output)
    os.unlink(made)
    os.unlink(made + '.bin')
    return values


def offsets():
    return json.load(open(env.OFFSETS))


if __name__ == '__main__':
    build(*sys.argv[1:])
