"""`run.sh --make-fixture v1.46-rel`: makes the one save fixture that needs a ROM only its owner has (section 8.10).

The released v1.46 ROM has no ELF, so nothing here can ask the game where it is: every press is at a fixed time, the save itself
is what gets checked, and pictures of each step are kept for a person to look at.
"""
import gzip
import os
import struct
import subprocess

import env
import mon
import sav

ROMS = {'v1.46-rel': 'v1.46'}  # fixture: the ROM that makes it
NEW_GAME = 'v1.48:tools/headless/newgame.txt'  # the guide had one page less than today's


def lines(*steps, wait):
    return ''.join(f'tap {key}\nwait {wait}\n' for key in steps)


# From power-on to walking about, with a save that has an intact slot
CONTINUE = 'wait 900\n' + lines('START', 'START', wait=120) + lines('A', wait=150) + lines('A', wait=300) + lines(*'BBBBBB', wait=12) + 'wait 60\n'


def save(overwrite):
    """From walking about, START menu not opened yet: SAVE, YES, and YES again if there is a save to write over."""
    return ('tap START\nwait 60\n' + lines(*['DOWN'] * 5, wait=12) + 'shot @OUT@/07_start_menu.ppm\n' + lines('A', wait=240) + 'shot @OUT@/08_save.ppm\n'
            + lines(*'AA' if overwrite else 'A', wait=240) + 'wait 600\nshot @OUT@/09_saved.ppm\n')


def new_game():
    """The new game script of the v1.48 tag, without its last check, which needs the ELF."""
    text = subprocess.run(['git', 'show', NEW_GAME], cwd=env.ROOT, check=True, capture_output=True, text=True).stdout
    return ''.join(line + '\n' for line in text.splitlines() if not line.startswith('expect'))


def problems(save):
    """What is wrong with a save that should be a VANILLA+ new game (section 7.5), saved once."""
    out, slots = [], save.slots()
    if [s['good'] for s in slots] != [sav.SLOT_SECTORS] or slots[0]['counters'] != {1} or len(slots[0]['where']) != sav.SLOT_SECTORS:
        return [f'not one slot with counter 1 and {sav.SLOT_SECTORS} good checksums: {slots}']
    sb2, sb1, pc = (save.block(name) for name in ('SB2', 'SB1', 'PC'))
    party = mon.decode(sb1[0x238:0x490])
    boxed = [m for m in mon.decode(pc[4:0x8344], 80) if not m.empty]
    for what, got, want in (
            ('party count', sb1[0x234], 6), ('levels of the party', [m.level for m in party], [50] * 6), ('species in every slot', all(m.species for m in party), True),
            ('Pokemon in the boxes', len(boxed), 225), ('Pokemon with a bad checksum', sum(not m.valid for m in party + boxed), 0),
            ('badge 1 and story flags', sb1[0x137C] & 0x97, 0x97), ('badges 2 to 8', sb1[0x137D] & 0x7F, 0x7F),
            ('location', sb1[4:8].hex(), '1a04ff00'), ('position', struct.unpack_from('<hh', sb1), (26, 40)),
            ('options (VANILLA+)', sb2[0x13:0x17].hex(), '000a0100')):
        if got != want:
            out.append(f'{what}: got {got}, want {want}')
    return out


def record(game, folder):
    """Plays NEW GAME and saves; returns the save."""
    game.script((new_game() + save(overwrite=False)).replace('@OUT@', folder))
    return sav.Save(game.sav())


def make(name, which=None, target=None):
    """Makes the fixture and returns run.sh's exit code. WHICH and TARGET: another ROM and file, to try this out."""
    from game import Game
    from sym import rom
    if name not in ROMS:
        print(f'No fixture is made under that name. There is: {", ".join(ROMS)}')
        return 2
    try:
        which = which or rom(ROMS[name])
    except OSError:
        print(f'The {ROMS[name]} ROM is absent: run  bash tools/regress/setup.sh --clean-rom <your own Emerald US ROM>  first')
        return 2
    target = target or os.path.join(env.SUITE, 'fixtures', f'{name}-save.gz')
    folder = os.path.join(env.WORK, 'make-fixture', name)
    os.makedirs(folder, exist_ok=True)
    with open(folder + '/transcript.txt', 'w') as log, Game(which, log=log) as game:
        made = record(game, folder)
    made.write(folder + '/made.sav')
    print(f'Pictures of every step: {folder}/')
    wrong = problems(made)
    if wrong:
        print('The save is not a new game with VANILLA+ and RECOMMENDED, so nothing was written:\n  ' + '\n  '.join(wrong))
        print('Look at the pictures. If the game was still at a menu, the presses in newgame.txt do not fit this ROM (section 15, 14).')
        return 1
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, 'wb') as f:
        f.write(gzip.compress(bytes(made.data), 9, mtime=0))
    print(f'Wrote {target} (MD5 unpacked: {made.md5}). Check the pictures, then commit that file.')
    return 0
