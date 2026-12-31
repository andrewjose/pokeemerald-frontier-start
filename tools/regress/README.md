# Regression suite

Plays the hack in a headless emulator and checks every feature against the game's memory and its save file. It runs on WSL or Linux and needs no network after setup. What each test does is in [docs/4-regression-spec.md](../../docs/4-regression-spec.md).

```
bash tools/regress/setup.sh      # once, with network: packages, the emulator, both ROMs
bash tools/regress/run.sh        # everything
bash tools/regress/run.sh --tier quick
```

Clone the repo inside the WSL file system (`~/`), not under `/mnt/`: it is many times faster there. Start both scripts with `bash`.

## Running

| Option | Effect |
|---|---|
| `--tier quick` | all P0 tests (a release must not ship with one failing) and the cheap rest |
| `--only NG,OPT-07,part7` | tests by ID, `ID[case]`, prefix or part |
| `--force` | run also what already passed |
| `--jobs N` | how many emulators at once (default: all cores) |
| `--mutants [LIST]` | break the game on purpose, one small change at a time, and check that the tests notice. Hours for the whole list; continues where it stopped. |
| `--list` | every test |
| `--strict` | a skipped test fails the run, unless it needs an optional input |

**Interrupted?** Start the same command again. Each finished test is written to `build/regress/journal.jsonl` with a hash of everything that could change its result (ROM, tests, tools, fixtures), and what passed is not run again until one of those changes.

**Exit code:** 0 good, 1 something failed, 2 not set up, 3 a mutant survived.

## Reading the result

The last lines printed are also in `build/regress/out/<run>/summary.txt`; `results.json` and `junit.xml` hold the same.

| Word | Meaning |
|---|---|
| PASS | every check held |
| FAIL | a check did not hold: the message says which, with what it got and wanted |
| ERROR | the test could not get to its check (a menu never opened, a crash) |
| SKIP | an optional input is absent (the released v1.46 ROM or its save) |
| XFAIL | a known bug, failing as expected (section 9 of the spec). Listed apart; does not fail the run. |
| XPASS | a known bug's test passed: the bug is fixed or the test is wrong. Fails the run, so that someone looks. |

For a FAIL or ERROR, `build/regress/out/<run>/<ID>/<case>/` has the picture (`failed.ppm`), a savestate, where the game was (`failed.txt`) and every command and reply (`transcript.txt`).

## Writing a test

A test is a function in `tests/test_<topic>.py`. The file is found by its name; there is no list to edit.

```python
PART = 1
FILES = ['tools/headless/parties/ng_example.txt']   # what the tests here read; anything else is refused

@test('NG-08', 'Start position', 'P0', 'R/q')        # ID, name, priority, build/tier: as in the spec's table
def start_position(t, case):
    g = t.game('overworld:vanilla+')                 # a cached state, or t.game() for power-on
    t.equal(g.r32('*gSaveBlock1Ptr'), 0x0028001A, 'position')
```

- **`t`** (`lib/context.py`): `t.game(state, rom_kind, save)`, `t.equal(got, want, what)`, `t.check(condition, what)`, `t.require(...)` (stop here), `t.read(path)`, `t.rom()`, `t.path(name)`.
- **`g`** (`lib/gba.py`, `drive.py`, `route.py`, `battle.py`): memory (`rd wr r8 r16 r32 w8 w16 w32`), buttons (`press`, `run`, `press_until`), waits (`wait_cb2`, `wait_task`, `wait32`, `wait_until`), `call(function, ...)`, `snap`/`back`, menus (`choose`, `yes_no`, `read_text`, `start_choose`), `save_game`, `reset`, `continue_game`, `debug_warp`, `walk_to`, `debug_battle`, `play`, `open_info`.
- A wait that **is** the check takes `check='what should happen'`: running out is then a FAIL. Without it, running out is an ERROR.
- Addresses are symbols: `gMain+4`, `*gSaveBlock2Ptr+0x14`, `sMenu@menu.o+2`. A name that two files define needs its file.
- Expected values come from the spec, the source, or ROM data read by symbol, never from an earlier run (rule D10).
- States are in `lib/states.py`; a driver can declare more with `@state`.
- The whole list of `gbarun -i` commands is in [tools/headless/README.md](../headless/README.md).

A mutant is a patch in `mutants/part<N>/` and an entry in its `mutants.toml` (format: `lib/mutate.py`). To make one: change the source, `git diff -U3 <file> > tools/regress/mutants/part1/MUT-02.patch`, `git checkout <file>`.

## What is where

`lib/` harness, `tests/` tests, `drivers/` facility drivers, `mutants/` deliberate breaks, `offsets/` struct offsets, `vendor/` the emulator's source ([VENDORED.md](VENDORED.md)), `progress/` and `RESUME.md` the state of the build. Everything generated goes to `build/regress/`; deleting it resets the suite (run setup again).
