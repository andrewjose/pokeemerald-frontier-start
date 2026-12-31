"""CAN: the suite notices what is broken (section 8.12). Existing tests, run on a ROM or a save that was damaged on purpose, must report FAIL.

No rebuild: a function's first instructions in a copy of the ROM become "return". The mutation run (section 11) breaks the source instead.
"""
import os
import re
import shutil

import env
import sav
from registry import test

PART = 11
FILES = ['tools/regress/run.sh', 'tools/regress/tests/test_harness.py']
BAKED_ID = 0x8AAE56E6  # the trainer ID in src/data/preset_boxes.h
RETURN, RETURN_0 = bytes.fromhex('7047'), bytes.fromhex('00207047')  # bx lr; movs r0, #0


def broken_rom(t, change):
    """A folder with a copy of the ROM in which CHANGE(bytearray) broke something, and the ELF and link map."""
    folder = os.path.join(env.WORK, 'canary', t.test.id)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    data = bytearray(t.rom().data)
    change(data)
    differ = sum(a != b for a, b in zip(data, t.rom().data))
    t.require(len(data) == len(t.rom().data) and 0 < differ <= 4, f'{differ} bytes of the ROM differ (want 1 to 4)')
    with open(folder + '/pokeemerald_modern.gba', 'wb') as f:
        f.write(data)
    for path in (t.rom().elf, t.rom().map):
        shutil.copyfile(path, f'{folder}/{os.path.basename(path)}')
    return folder


def disabled(t, function, code):
    """A ROM in which a function returns at once."""
    address, size = t.rom().find(function)
    t.require(size > len(code), f'{function} is longer than what replaces its start')

    def change(data):
        data[address - 0x08000000:address - 0x08000000 + len(code)] = code
    return broken_rom(t, change)


def must_fail(t, seen, name, why):
    """The test NAME reported FAIL, and for the reason expected: a ROM that doesn't start would prove nothing."""
    status, message = seen.get(name, ('no result', ''))
    t.equal(status, 'FAIL', f'{name} on the damaged input ({message[:200]})')
    t.check(re.search(why, message), f'{name} fails because of the damage ({why!r}): {message[:300]!r}')


def speed_tests(t, function, *options):
    """battle_speed.py on a ROM without FUNCTION."""
    from test_legacy import battle_speed
    folder = disabled(t, function, RETURN_0)
    seen, _ = battle_speed(folder + '/pokeemerald_modern.gba', t.path('runs'), 1, *options)
    shutil.rmtree(folder)
    shutil.rmtree(t.path('runs/runs'))  # some 15 MB of traces; what was printed stays in log.txt
    return seen


def suite_tests(t, names, rom_dir=None, options=()):
    """{label: (status, message)} of tests run by run.sh, on a damaged ROM or with damaged input."""
    from test_harness import nested, tidy
    results = nested(t, ['--only', ','.join(names), '--jobs', '1', *options], 'nested', rom_dir=rom_dir)['tests']
    tidy(t, 'nested')
    if rom_dir:
        shutil.rmtree(rom_dir)
    return {r['id'] + (f'[{r["case"]}]' if r['case'] else ''): (r['status'], r['message']) for r in results}


@test('CAN-01', 'Losing the sound-start stop is noticed', 'P0', 'R/q', runs=['SPD'])
def lost_sounds(t, _):
    seen = speed_tests(t, 'IsSoundStartPending', ['battles'], 1)
    for name in ('double 1234abcd', 'multi 1234abcd'):  # they send out two Pokemon at once; the single battles lose no cry
        must_fail(t, seen, name, r'2x lost \d+ cries.*3x lost \d+ cries')


@test('CAN-02', 'A prompt left on at the menu is noticed', 'P0', 'R/q', runs=['SPD'])
def prompt_left_on(t, _):
    must_fail(t, speed_tests(t, 'PlayerControllerWantsInput', ['boost']), 'prompt at 1x, boost 3x', r'expect8 0x0600C4EA & 0xFF = 0x\w+ \(want 0x0f\)')


@test('CAN-03', 'A slow transition is noticed', 'P0', 'R/q', runs=['SPD'])
def slow_transition(t, _):
    must_fail(t, speed_tests(t, 'IsBattleTransitionAnimating', ['opening']), 'transition and intro slide', '2x is not faster.*3x is not faster.*held is not faster')


@test('CAN-04', 'A wrong table address is noticed', 'P0', 'S/q', runs=['PKD-03'])
def wrong_address(t, _):
    def change(data):
        at = data.index(b'PKDAISY\0') + 36 + 32  # the first entry's address
        data[at:at + 4] = (int.from_bytes(data[at:at + 4], 'little') + 4).to_bytes(4, 'little')
    must_fail(t, suite_tests(t, ['PKD-03'], broken_rom(t, change)), 'PKD-03', r'^\S+ \(\w+\): got \w+ \(\d+\), want \w+ \(\d+\)$')  # one address, and nothing else


@test('CAN-05', 'A preset that does nothing is noticed', 'P0', 'R/q', runs=['PRE-01', 'PRE-03'])
def dead_preset(t, _):
    seen = suite_tests(t, ['PRE-01', 'PRE-03'], disabled(t, 'ApplySettingsPreset', RETURN))
    for name, preset in (('PRE-01', 'VANILLA'), ('PRE-03', 'MODERN')):
        must_fail(t, seen, name, f'{preset}: options at 0x14: got')


@test('CAN-06', 'Boxes not re-keyed is noticed', 'P0', 'R/q', runs=['BOX-03'])
def boxes_not_rekeyed(t, _):
    must_fail(t, suite_tests(t, ['BOX-03'], disabled(t, 'SetBoxMonPersonalityAndOtId', RETURN)), 'BOX-03', r'box 0 slot 0: flags, OT ID, OT gender: got \(2, %d' % BAKED_ID)


@test('CAN-07', 'A damaged save is noticed', 'P0', 'R/q', runs=['SAV-01', 'SAV-02'])
def damaged_save(t, _):
    save = sav.load(env.fixture('v1.48'))
    at = save.newest()['where'][sav.BLOCKS['SB1'][0]] * sav.SECTOR + 0x490  # money, in the first of SaveBlock1's sectors
    save.data[at] ^= 0x01
    seen = suite_tests(t, ['SAV-01[v1.48]', 'SAV-02'], options=['--fixture', f'v1.48={save.write(t.path("damaged.sav"))}'])
    must_fail(t, seen, 'SAV-01[v1.48]', 'sectors with a good checksum: got 0xd')
    must_fail(t, seen, 'SAV-02', 'gSaveFileStatus at the main menu: got 0x2')  # SAVE_STATUS_CORRUPT


@test('CAN-08', 'A dead damage preview is noticed', 'P0', 'R/q', runs=['PRV-01'])
def dead_preview(t, _):
    must_fail(t, suite_tests(t, ['PRV-01'], disabled(t, 'DamagePreview_Update', RETURN)), 'PRV-01', 'the forecast is drawn: not within the limit')
