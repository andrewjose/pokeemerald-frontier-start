#!/usr/bin/env python3
"""Fill the ROM's PKDAISY table (src/pokedaisy_table.c) with this build's addresses, from its ELF and link map.

    fill_table.py ROM ELF MAP            fill the table in ROM (the Makefile runs this after objcopy)
    fill_table.py --gen-c                rewrite src/pokedaisy_table.c from tools/pokedaisy/symbols.txt
    fill_table.py --print ROM            print the table a ROM carries

tools/pokedaisy/symbols.txt, one key a line:   KEY SYMBOL[@OBJECT.o][+0xOFFSET][|thumb]
  @OBJECT.o   the symbol defined in that object file (for statics with the same name in two files)
  +0xOFFSET   a field of a struct (gPartyMenu+0x9 is gPartyMenu.slotId): CHECK IT if that struct changes
  |thumb      a function pointer as the game stores it (address + 1)
  @ewram_end  where this build's EWRAM symbols end (PokeDaisy keeps its own scratch RAM past it)

Any key it can't resolve, or a symbol two files define without @OBJECT, stops the build: PokeDaisy would otherwise
read the wrong memory. NM defaults to arm-none-eabi-nm (the Makefile passes $(PREFIX)nm).
"""
import os, re, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SYMBOLS = os.path.join(HERE, 'symbols.txt')
C_FILE = os.path.join(HERE, '..', '..', 'src', 'pokedaisy_table.c')
MAGIC = b'PKDAISY\0'
GAME = 'BATTLE_FRONTIER_START'
KEY_LEN, ENTRY = 32, 36


def read_symbols_txt():
    rows = []
    for line in open(SYMBOLS):
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        key, spec = line.split()
        if len(key) >= KEY_LEN:
            sys.exit(f'fill_table: key too long: {key}')
        rows.append((key, spec))
    return rows


def nm_symbols(elf):
    nm = os.environ.get('NM', 'arm-none-eabi-nm')
    out = subprocess.run([nm, '-S', '-n', elf], capture_output=True, text=True, check=True).stdout
    syms = {}
    ewram_end = 0
    for line in out.splitlines():
        p = line.split()
        if len(p) == 4:
            addr, size, kind, name = int(p[0], 16), int(p[1], 16), p[2], p[3]
        elif len(p) == 3:
            addr, size, kind, name = int(p[0], 16), 0, p[1], p[2]
        else:
            continue
        if kind in 'aA' or name.startswith(('$', '.')):
            continue
        syms.setdefault(name, set()).add(addr)
        if 0x02000000 <= addr < 0x02040000:
            ewram_end = max(ewram_end, addr + size)
    return syms, ewram_end


def map_objects(map_file):
    """Each object file's address ranges, from the link map's section lines."""
    ranges = {}
    pat = re.compile(r'^\s*\.\S*\s+0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)\s+(\S+\.o)\s*$')
    last = None
    for line in open(map_file):
        m = pat.match(line)
        if m:
            start, size, obj = int(m.group(1), 16), int(m.group(2), 16), os.path.basename(m.group(3))
            ranges.setdefault(obj, []).append((start, start + size))
    return ranges


def resolve(spec, syms, objects, ewram_end):
    if spec == '@ewram_end':
        return ewram_end
    m = re.fullmatch(r'([A-Za-z_]\w*)(?:@([\w.]+\.o))?(?:\+(0x[0-9a-fA-F]+|\d+))?(\|thumb)?', spec)
    if not m:
        raise ValueError(f'bad entry {spec!r}')
    name, obj, off, thumb = m.groups()
    cands = set(syms.get(name, ()))
    if obj:
        cands = {a for a in cands if any(s <= a < e for s, e in objects.get(obj, []))}
    if len(cands) != 1:
        where = f' in {obj}' if obj else ''
        raise ValueError(f'{name}{where}: {len(cands)} definitions' + (' (add @file.o)' if len(cands) > 1 else ''))
    addr = cands.pop() + (int(off, 0) if off else 0)
    if thumb:
        addr |= 1
    return addr


def find_table(rom):
    hits = [i for i in range(0, len(rom) - 8, 4) if rom[i] == 0x50 and rom[i:i + 8] == MAGIC]
    if len(hits) != 1:
        sys.exit(f'fill_table: {len(hits)} PKDAISY tables in the ROM (want 1)')
    return hits[0]


def gen_c():
    rows = read_symbols_txt()
    body = '\n'.join(f'        {{ "{k}", 0 }},' for k, _ in rows)
    src = open(C_FILE).read()
    src = re.sub(r'#define PKDAISY_COUNT \d+', f'#define PKDAISY_COUNT {len(rows)}', src)
    src = re.sub(r'(    \.entries =\n    \{\n).*?(\n    \},\n\};)', lambda m: m.group(1) + body + m.group(2), src, flags=re.S)
    open(C_FILE, 'w').write(src)
    print(f'fill_table: {len(rows)} keys -> src/pokedaisy_table.c')


def print_table(rom_path):
    rom = open(rom_path, 'rb').read()
    at = find_table(rom)
    game = rom[at + 8:at + 32].split(b'\0')[0].decode()
    version, count = struct.unpack_from('<HH', rom, at + 32)
    print(f'PKDAISY at 0x{0x08000000 + at:08X}: {game} v{version}, {count} keys')
    for i in range(count):
        o = at + 36 + i * ENTRY
        key = rom[o:o + KEY_LEN].split(b'\0')[0].decode()
        print(f'{key} 0x{struct.unpack_from("<I", rom, o + KEY_LEN)[0]:08X}')


def fill(rom_path, elf, map_file):
    rows = read_symbols_txt()
    syms, ewram_end = nm_symbols(elf)
    objects = map_objects(map_file)
    rom = bytearray(open(rom_path, 'rb').read())
    at = find_table(rom)
    game = rom[at + 8:at + 32].split(b'\0')[0].decode()
    version, count = struct.unpack_from('<HH', rom, at + 32)
    if game != GAME or version != 1 or count != len(rows):
        sys.exit(f'fill_table: the ROM\'s table ({game} v{version}, {count} keys) isn\'t symbols.txt\'s '
                 f'({len(rows)} keys): run fill_table.py --gen-c and rebuild')
    errors = []
    for i, (key, spec) in enumerate(rows):
        o = at + 36 + i * ENTRY
        rom_key = rom[o:o + KEY_LEN].split(b'\0')[0].decode()
        if rom_key != key:
            errors.append(f'entry {i} is {rom_key!r} in the ROM, {key!r} in symbols.txt (run --gen-c)')
            continue
        try:
            struct.pack_into('<I', rom, o + KEY_LEN, resolve(spec, syms, objects, ewram_end))
        except ValueError as e:
            errors.append(f'{key}: {e}')
    if errors:
        sys.exit('fill_table: ' + '\n  '.join(['cannot fill the PKDAISY table:'] + errors))
    open(rom_path, 'wb').write(rom)
    print(f'fill_table: {len(rows)} PokeDaisy addresses at 0x{0x08000000 + at:08X} (EWRAM ends 0x{ewram_end:08X})')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['--gen-c']:
        gen_c()
    elif len(a) == 2 and a[0] == '--print':
        print_table(a[1])
    elif len(a) == 3:
        fill(*a)
    else:
        sys.exit(__doc__)
