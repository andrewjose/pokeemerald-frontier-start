# Regression suite

Plays the hack in a headless emulator and checks every feature against the game's memory and its save file. It runs on WSL or Linux and needs no network after setup; `run.sh` even cuts itself off from it where the kernel allows. What each test does is in [docs/4-regression-spec.md](../../docs/4-regression-spec.md).

```
bash tools/regress/setup.sh      # once, with network: packages, the emulator, both ROMs
bash tools/regress/run.sh        # everything
bash tools/regress/run.sh --tier quick
```

`run.sh` first runs `make modern` for the release ROM and the statistics ROM, so it always tests the source as it is. `setup.sh --clean-rom <your Emerald (US) ROM>` adds what the test of the released v1.46's save needs (section 8.10 of the spec); without it that test is a SKIP.

Clone the repo inside the WSL file system (`~/`), not under `/mnt/`: it is many times faster there. The path must not have a space in it. Start both scripts with `bash`.

**What it needs.** Ubuntu 24.04 has all of it, and `setup.sh` installs it with `apt-get`; with `--no-apt`, install these yourself: `build-essential git cmake libpng-dev gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-arm-none-eabi python3 patch`, and `curl` for `--clean-rom`. Two versions matter:

- Python 3.11 or newer; setup stops without it.
- `arm-none-eabi-gcc` 13.2.1, Ubuntu 24.04's. Releases are built with it. Another version also works, but gives a ROM with other bytes, and the v1.48 ROM can't be rebuilt to its released MD5, so the tests that need it are a SKIP. Setup says so.

## Running

| Option | Effect |
|---|---|
| `--tier quick` | all P0 tests (a release must not ship with one failing) and the cheap rest |
| `--only NG,OPT-07,part7` | tests by ID, `ID[case]`, prefix or part, of both tiers |
| `--force` | run also what already passed |
| `--jobs N` | how many emulators at once (default: all cores) |
| `--no-build` | test the ROMs that are there, without `make` |
| `--mutants [LIST]` | break the game on purpose, one small change at a time, and check that the tests notice. LIST: `MUT-40,part3`; without it, all. Each one builds a ROM in a copy of the tree. Continues where it stopped; the result is in `build/regress/mut/summary.txt`. |
| `--bless` | with `--only INF-16`: record the look of the L+R screen as right, after a person looked at the pictures. Its results are not kept: the next run compares. |
| `--write-resume` | write `RESUME.md` from the progress files |
| `--list` | every test |
| `--strict` | a skipped test fails the run, unless it needs an optional input |

**Interrupted?** Start the same command again. Each finished test is written to `build/regress/journal.jsonl` with a hash of everything that could change its result (ROM, tests, tools, fixtures), and what passed or failed as expected is not run again until one of those changes. Ctrl+C ends a run with the report so far. The 50 SPD tests are one program and count as finished together.

**Exit code:** 0 good, 1 something failed or the game does not compile (with `--mutants`: before the first mutant, on the unchanged game), 2 not set up or a wrong option, 3 a mutant survived, 130 interrupted.

## Reading the result

The summary at the end is also in `build/regress/out/<run>/summary.txt`; `results.json` and `junit.xml` have every case. The newest ten runs are kept. Its last lines compare the number of cases with the spec's, and name the parts of the spec that are not built. While it runs, only what goes wrong is printed, unless it writes to a terminal or `REGRESS_VERBOSE=1` is set.

| Word | Meaning |
|---|---|
| PASS | every check held |
| FAIL | a check did not hold: the message says which, with what it got and wanted |
| ERROR | the test could not get to its check (a menu never opened, a crash) |
| SKIP | something optional is absent, and the message says what. An old ROM or save: see `setup.sh`. INF-16: nobody has looked at that picture yet and recorded it with `--bless`. HAR-01: this kernel refuses `unshare -rn` (WSL1, some containers), so the run is not cut off from the network, and HAR-02's search of the sources is the only proof that it uses none. |
| XFAIL | a known bug, showing as expected (section 9 of the spec). Listed apart; does not fail the run. Anything else that goes wrong in such a test is a FAIL or an ERROR. |
| XPASS | a known bug's test passed: the bug is fixed or the test is wrong. Fails the run, so that someone looks. |

For a FAIL or ERROR, `build/regress/out/<run>/<ID>/<case>/` has the picture (`failed.ppm`), a savestate, where the game was (`failed.txt`) and every command and reply (`transcript.txt`). A test with two emulators numbers them (`0-failed.ppm`); one that crashed has a `traceback.txt`; the SPD tests share the folder `SPD/`.

**Do the tests notice anything?** Eight canaries (`--only CAN`) are part of every run: tests played on a ROM or a save that was damaged on purpose, which pass only if the test fails for that reason. `--mutants` is the thorough version. Run it for a part after changing its tests.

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
- States are in `lib/states.py`; a test file or a driver can declare more with `@state`.
- A test of a known bug takes `xfail='BUG-01'` and a row in section 9 of the spec. It makes one `t.known_bug(condition, what)`, with what a player would expect; only that can give XFAIL (false) or XPASS (true). Its other checks (`t.check`, `t.equal`) must hold: that the setup is right, and that the wrong result is the one the spec describes.
- A test that runs other tests names them in `runs=[...]`: what they read then counts for its hash too.
- The spec's tables and the declarations must agree: HAR-13 compares ID, name, priority, tier and number of cases.
- The whole list of `gbarun -i` commands is in [tools/headless/README.md](../headless/README.md).

A mutant is a patch in `mutants/part<N>/` and an entry in its `mutants.toml` (format: `lib/mutate.py`). To make one: change the source, `git diff -U3 <file> > tools/regress/mutants/part1/MUT-02.patch`, `git checkout <file>`.

## What is where

`lib/` harness, `tests/` tests, `drivers/` facility drivers, `mutants/` deliberate breaks, `offsets/` struct offsets, `vendor/` the emulator's source ([VENDORED.md](VENDORED.md)), `fixtures/` saves, key lists and pixel hashes, `cc-wrap/` and `stub/` small pieces of the harness, `progress/` and `RESUME.md` the state of the build. Everything generated goes to `build/regress/`; deleting it resets the suite (run setup again).
