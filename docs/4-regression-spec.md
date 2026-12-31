# Battle Frontier Start: offline regression suite (spec)

This is a build spec. It contains no code. It describes a test suite that checks every feature in the README against a built ROM, on WSL, with no network once it is set up. It was written against branch `battle-speed` at `bd0047a87`. File and line references are for that commit.

## 1. Summary

**What it is.** A set of scripted checks that play the game in a headless emulator (libmgba, the same one the 50 battle speed tests use) and read the game's memory to see whether each feature did what it should. It reuses `tools/headless/gbarun.c`, `battle_speed.py`, `make_party.py`, `newgame.txt` and `smoke_newgame.sh`, and adds the parts they don't cover: the new game flow, every OPTION row, the L+R info screen and damage calculator, the editor, the tutors, the PC boxes, all seven facilities played through their real lobbies, old saves and the PokeDaisy table.

**The two commands.**

```
bash tools/regress/setup.sh      # once, with network: packages, vendored libmgba, ROM builds
bash tools/regress/run.sh        # every time, offline: runs the suite and prints a summary
```

**How many tests.** 288 test IDs that expand to 686 cases: 99 are P0 (a release must not ship with one failing), 153 are P1 and 36 are P2. The 50 existing battle speed cases are among them, unchanged. A test of a known bug can be marked as expected to fail (section 9); at v1.50 there is none.

**How long.** Measured on 4 cores, nothing cached: the quick tier (all P0 and the cheap P1 and P2 rows, 245 cases) 6 and a half minutes, everything (686 cases) 15 minutes. A second run with nothing changed takes 15 seconds. The mutation run builds the ROM 118 times and needs about 40 minutes of work. A run that is interrupted picks up where it stopped.

**What a green run tells you.** The features in the README work as the code says, in the emulator, for the inputs tested. Old saves from v1.48 and from v1.46 built with GCC load with every field intact.

**What it can't tell you.** How anything looks or sounds (the banner, colors, flicker at 2x and 3x, cut-off sounds), real hardware timing, link play, and PokeDaisy itself. Section 12 lists these with a 15 minute manual checklist. A save from the released v1.46 ROM is tested only after you make that save once on your PC (section 8.10); until then those tests show as SKIP, not PASS.

**Proof that it can fail.** Section 11 lists 118 deliberate small breaks, at least one for every feature group and every facility. The mutation run applies each one in a scratch copy and requires the named tests to go red. Eight cheaper breaks that need no rebuild run inside every normal run as canaries.

**State.** 2026-12-31, v1.50 with FACTORY GLITCH (arm-none-eabi-gcc 13.2.1): the ROM has MD5 `4b3a67f990d80573959cb825a0d5a3e8`, the statistics ROM `f4e82e17f0978ce097c9e664714f4838`. On this ROM the affected tests ran (`--only HAR-13,HAR-02,OPT,PRE,NG-11,NG-13,SAV,FAC --force`): 92 pass, none fail, 3 are skipped (they need the v1.46 release, section 8.10). The full suite and the 118 mutants have not been run since this change. The last full run was before it, on the ROM with MD5 `dfaa99a1b312fcfce906f3e8ebdc6cb4`: 675 pass, none fail, 5 skipped (the three above and the two pictures of INF-16, which nobody has approved yet), 30 minutes on 2 cores, and all 112 mutants of that time were killed. Two reviewers who had not written any of it looked for tests that could not fail at that time; what they found is fixed. It has not run on WSL yet, only on Ubuntu 24.04. Claims are labeled by how they are known (section 2.1), and section 15 has what the build confirmed.

## 2. Conventions

### 2.1 Evidence labels

| Label | Meaning |
|---|---|
| [src] | read in the source at `bd0047a87` |
| [fix] | decoded from the two fixture saves in `tools/headless/fixtures/` with a scratch decoder |
| [sim] | simulated on a PC from the C source (no ROM) |
| [doc3] | a measurement reported in `docs/3-technical.md` |
| [est] | estimate |
| [confirm] | deduced, not confirmed yet (section 15) |

Unlabeled statements in sections 7 to 9 are [src].

### 2.2 Priorities

| Priority | Meaning | Tier |
|---|---|---|
| P0 | A failure means a feature in the README is broken for every player, or a save is at risk. Blocks a release. | always quick |
| P1 | A variant, edge or second path of a feature. Fix before a release, or note it in the changelog. | full; quick where cheap |
| P2 | Low risk, expensive, or cosmetic. Informational. | full; quick where cheap |

### 2.3 Builds and tiers

The Tier column of each test names the build it needs and the tier it runs in, for example `R/q`.

| Build | Needs |
|---|---|
| S | no emulator: source files, the ROM file, the ELF, the map, a `.sav` |
| R | `pokeemerald_modern.gba` (release build) |
| T | `pokeemerald_modern_stats.gba` (`make modern BATTLE_SPEED_STATS=1`) |
| O | an older ROM or a fixture that may be absent. Absent means SKIP with the reason. |

`q` runs in the quick tier and the full tier, `f` in the full tier only. `R+T` needs both ROMs.

### 2.4 Results

| Status | Meaning | Run fails? |
|---|---|---|
| PASS | every check held | no |
| FAIL | a check did not hold | yes |
| ERROR | the driver could not reach the check (timeout, crash, missing symbol) | yes |
| SKIP | a named input or precondition is absent (old ROM, fixture, blessed hash, `unshare`). Listed in the summary with the reason. | no (yes with `--strict`, unless the reason is a missing optional input: setup steps 7 and 8, or the `v1.46-rel` fixture) |
| XFAIL | the one check that describes a suspected bug (`t.known_bug`) did not hold, as expected, and everything else in the test did. Any other failed check is a FAIL, any error an ERROR. | no |
| XPASS | that check held, and everything else too. The bug may be fixed, or the test is wrong. | yes |

### 2.5 Short names

`SB1` is `*gSaveBlock1Ptr`, `SB2` is `*gSaveBlock2Ptr`, `PC` is `*gPokemonStoragePtr`. `cb2` is the word at `gMain+4`. `flag 0x2B` means byte `SB1+0x1270+0x2B/8`, bit `0x2B%8`. "Stub call" is the harness's `call` command (section 5.2). "Debug battle" is the debug menu battle that `debug_battle()` in `battle_speed.py` starts, with `gDebugFrontierRules` set unless the row says otherwise. "State" is a cached savestate from section 5.5. In test rows `call F a b` leaves out the frame limit, which is 60.

## 3. The two commands

### 3.1 Files

Everything new lives under `tools/regress/`, except additive changes to `tools/headless/gbarun.c` and four lines in `.gitattributes`. All output goes to `build/regress/`, which `.gitignore` already ignores (`build/`).

```
tools/regress/
  setup.sh  run.sh                 the two commands
  README.md                        one page: how to set up, run and read the output
  VENDORED.md                      what is vendored, from where, checksum, license
  vendor/mgba-0.10.2.tar.xz        pinned libmgba source, without cinema/
  vendor/mgba-0.10.2.tar.xz.sha256
  lib/                             shared harness and the mutation runner (part 0)
  cc-wrap/cc                       compiler wrapper for the two legacy scripts (section 4)
  stub/call.s                      the call stub
  offsets/probe.c                  offset probe source
  offsets/private/<struct>.json    hand tables of private structs, one file per struct group
  tests/test_<topic>.py            one or more files per part
  drivers/                         facility drivers
  fixtures/                        saves (named *-save.gz), key lists, pixel hashes
  mutants/<part>/                  that part's .patch files and its mutants.toml
  progress/<part>.md               build progress, one file per part
  RESUME.md                        handoff notes, generated from progress/ (section 13.1)
```

Do not put a `Makefile` directly in `tools/regress/`: `build_tools.sh` builds every `tools/*/Makefile`.

### 3.2 `setup.sh`

Run once, from a clone on the WSL file system (for example `~/pokeemerald-frontier-start`, not `/mnt/e`: the tree has about 11,600 files and `/mnt` paths are slow). Start it with `bash`, never `./`, because mode bits are not kept on `/mnt` drives.

Options: `--no-apt` (packages are already installed), `--clean-rom PATH` (your own Emerald US ROM, needed only for the v1.46 release ROM), `--jobs N`. Setup can be interrupted and run again: each step records the hash of its inputs and outputs in `setup.json` when it finishes, and a step whose record still matches is skipped.

| Step | Does | Lands in | Network |
|---|---|---|---|
| 1 | `apt-get install build-essential git cmake libpng-dev gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-arm-none-eabi python3 patch`, and `curl` with `--clean-rom`. Needs Python 3.11. Warns if `arm-none-eabi-gcc -dumpversion` is not 13.2.1 (other versions give other ROM bytes). | system | yes |
| 2 | Checks the tarball against its `.sha256`, unpacks it, builds `libmgba.a` (section 4). | `build/regress/mgba/` | no |
| 3 | Builds `gbarun` against the vendored headers and library. Runs HAR-03. `run.sh` repeats this step when `gbarun.c` is newer than the runner. | `build/regress/bin/gbarun` | no |
| 4 | Assembles the call stub with `arm-none-eabi-as` and `objcopy`. `run.sh` repeats it when `call.s` is newer. | `build/regress/bin/call_stub.bin` | no |
| 5 | `make modern` and `make modern BATTLE_SPEED_STATS=1`. Before them, with one job, the six generated files `data/maps/{connections,groups,events,headers}.inc` and `data/layouts/{layouts,layouts_table}.inc`: their rules write several files at once and so run once per file, which in a parallel build of a clean tree can empty `map_groups.h` while a script is being assembled. | repo root (ignored files) | no |
| 6 | Compiles the offset probe with the ROM's own compiler flags (section 5.4). `run.sh` repeats it when the probe or any file under `include/` is newer. | `build/regress/offsets.json` | no |
| 7 | v1.48 ROM: `git worktree add build/regress/v1.48 v1.48`, `make modern` there, require MD5 `ba6b8bbd3d658808216a8ee188e6f50d`. A mismatch marks the build absent. | `build/regress/v1.48/` | only if the tag must be fetched (with a depth of 1 only in a clone that is shallow already) |
| 8 | With `--clean-rom`: require MD5 `605b89b67018abcea91e693a4dd25be3`, download `pokeemerald-frontier-start-v1.46.bps` from Releases, pin its SHA-256 in `setup.json`, apply it with the BPS reader in `lib/`, require MD5 `6b0559abe18d52d705dc6445aa337b74`. | `build/regress/roms/v1.46.gba` | yes |
| 9 | Completes `setup.json`: tool versions, the hashes of the tarball, the library and the optional old ROMs, and which optional inputs exist. It does not pin the two current ROMs, the runner, the stub or the offsets: `run.sh` rebuilds those. Prints one line per item. | `build/regress/setup.json` | no |

Exit codes: 0 ready, 1 a required step failed (1 to 6), 2 bad usage, or a clone whose path has a space in it (the emulator's commands can't carry one; `run.sh` refuses it too, and in `--work`, `--out` and `--rom-dir`). Missing optional inputs (7, 8) do not fail setup. They are listed, and the tests that need them SKIP.

Never committed: any `.gba`, the clean ROM, the patched v1.46 ROM, the v1.46 BPS (it contains ROM data), savestates, screenshots. All of them live under `build/` or match `*.gba`. Screenshots contain the game's art, so the suite commits hashes of pixel regions, never images.

### 3.3 `run.sh`

```
bash tools/regress/run.sh [--tier quick|full] [--only LIST] [--jobs N] [--force] [--strict]
                          [--no-build] [--mutants [LIST]] [--bless] [--out DIR]
                          [--work DIR] [--rom-dir DIR] [--fixture NAME=FILE]
bash tools/regress/run.sh --list | --make-fixture NAME | --write-resume
```

| Step | Does |
|---|---|
| 1 | Refuses to start (exit 2) if `setup.json` is missing, or if the tarball, the library or an optional old ROM no longer has the hash recorded there. Then starts itself again under `unshare -rn` when the kernel allows it, so every later step, `make` included, runs with no network (section 3.4). |
| 2 | Unless `--no-build`: `make modern` for both ROMs, then the runner, the stub and the offsets if their inputs are newer (setup steps 3, 4 and 6). This needs no network. An unchanged tree only relinks. |
| 3 | Exports `TZ=UTC` and `GBARUN_RTC_MS=1767225600000`. For the two legacy scripts only, puts `tools/regress/cc-wrap/` first on `PATH` (section 4), so `battle_speed.py` and `smoke_newgame.sh` build their runner unchanged but against the vendored library. |
| 4 | Static tests (build S). |
| 5 | The 50 existing cases: `python3 tools/headless/battle_speed.py pokeemerald_modern.gba --out <work>/legacy --jobs N`, and, in the full tier, the same on the stats ROM with `--out <work>/legacy_stats` (SPX-01). Each `ok` or `FAIL` line is mapped to its SPD ID (section 8.6). Then `smoke_newgame.sh` (HAR-14). |
| 6 | The new tests, one process per case, N at a time. Each case leads a session of its own. At its end or its time limit everything in it is killed; a run that it started ends with it, and so does a case when the runner is gone. |
| 7 | When that pool has ended, alone: the tests that start `run.sh` again (HAR-05, HAR-12), each with its own `--work` folder. |
| 8 | Writes the report and the journal (section 14), prints the summary. |

`--tier` defaults to `full`, `--jobs` to the number of cores. `--out DIR` replaces the report folder `<work>/out/<run id>/`. `--only` takes IDs, prefixes or part names (`--only NG,OPT-07,part7`). `--force` ignores the journal. `--bless` records pixel hashes for the one test that uses them and never changes a PASS or FAIL rule; the journal is neither read nor written. `--mutants` is the mutation run (section 11). `--work DIR` (default `build/regress`) is the root for the journal, cached states, canary ROMs, legacy output and reports, so a run started by a test shares nothing with the run around it. `--rom-dir DIR` takes both ROMs with their ELF and map from DIR instead of the repo root, and `--fixture NAME=FILE` replaces one fixture: canaries and mutants use both, through `run.sh` and through `lib/`. `--list` prints the registry. `--make-fixture` is described in section 8.10 and `--write-resume` in section 13.1.

Exit codes: 0 no FAIL, ERROR or XPASS. 1 at least one, or the build failed. 2 not set up, or bad usage. 3 with `--mutants`: a mutant survived. 130 interrupted with Ctrl+C: the report has the cases that finished, and the same command continues.

The newest ten report folders in `build/regress/out/` are kept. Older ones are deleted at the next start, but only folders with a run's own name (date, time, process), never one given with `--out`.

Output, in `<work>/out/<run id>/`:

| File | Content |
|---|---|
| `summary.txt` | The last lines printed. First line: `REGRESS full: PASS n FAIL n ERROR n SKIP n XFAIL n XPASS n of N cases, T s`. Then one line per FAIL, ERROR, XPASS and SKIP with ID, name and reason, then the XFAIL list with bug IDs, the number of cases against this document's, and the parts that are not marked built. |
| `results.json` | `{"run": {"id", "tier", "rom_md5", "stats_rom_md5", "harness_hash", "jobs", "started", "seconds"}, "tests": [{"id", "case", "name", "part", "priority", "tier", "status", "seconds", "frames", "message", "bug", "key", "states": {}, "artifacts": []}]}` |
| `junit.xml` | The same, for CI viewers. |
| `<ID>/<case>/` | For every test: the driver log and the command transcript. On FAIL or ERROR also a savestate, a screenshot, `cb2`, the active tasks, the map and position, and `gRngValue`. |

Expected totals on a complete setup at this commit: 686 cases, of which 5 need optional inputs (the v1.46 release fixture, the rebuilt v1.48 ROM, the patched v1.46 ROM). A run of a tier compares the cases that reported, row by row, with the tables of sections 8 and 9, and a mismatch in a part that is marked built is an ERROR (a test that silently did not run must not look like a pass). HAR-13 checks the total stated here.

### 3.4 Offline proof

`run.sh` runs the whole run, build and legacy scripts included, inside `unshare -rn`, which gives the process a network namespace with no usable interface. It works on WSL2 [est]. HAR-01 then checks from inside the run that no interface is up. Where `unshare` is refused (WSL1, locked-down kernels), the run goes on without it, HAR-01 reports SKIP with that reason, and the fallback is HAR-02: a static scan of every file the run can reach for network use. It looks for these as whole words (`apt` must not match inside `capture_output`): `socket`, `urllib`, `http`, `requests`, `curl`, `wget`, `apt`, `apt-get`, `pip`, `git fetch`, `git clone`.

## 4. Vendored libmgba 0.10.2

| Item | Value |
|---|---|
| Source | github.com/mgba-emu/mgba, tag `0.10.2`, commit `2fb55450610a4d10479a1eed1408f905d79318e3` (confirmed when it was vendored) |
| Stored as | one `.tar.xz` made with `git archive` of that commit, plus a `.sha256` file. No file is changed; the folder `cinema/` is left out, because it holds other people's `.gb` test ROMs (34 MB) and the library does not need it: the built library is the same byte for byte with and without it. Not unpacked in the repo. |
| Why a tarball | The repo's `.gitignore` ignores `*.a`, `*.o`, `*.js`, `*.diff`, `*.sym`, `*.map`, `*.bat` and any `build/` folder, and `.gitattributes` rewrites line endings of `*.c`, `*.h` and `*.txt`. An unpacked tree would lose files and change bytes. A tarball avoids both and keeps a checksum meaningful. Size 6.8 MB. |
| Configure | `cmake -DLIBMGBA_ONLY=ON -DM_CORE_GB=OFF -DCMAKE_BUILD_TYPE=Release`. The unpacked tree sits inside this repo, so its `version.cmake` would read this repo's `git describe`, and the library's version string and hash would change with every commit here. Export `GIT_CEILING_DIRECTORIES=<repo>/build/regress` for configure and build, so git finds no repository and the version falls back to the release's own, 0.10.2 (HAR-03 reads it). `LIBMGBA_ONLY` turns off front ends, optional dependencies (zlib, png, sqlite), scripting and debuggers, and builds a static library. If `M_CORE_GB=OFF` fails to configure, leave it on [confirm]. With CMake 4 or newer add `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`. |
| Link | `gbarun.c libmgba.a -lm` (add `-lpthread` if the linker asks). `-lpng` is not needed by `gbarun.c`. |
| BIOS, config | None. `gbarun` never loads a config file, so mGBA uses its built-in BIOS replacement and reads nothing from the home folder. |

**The `flags.h` trap.** `<mgba/flags.h>` is generated in the CMake build folder, and `struct mCore` changes layout with the options in it. `gbarun.c` includes it first for that reason. Compile with `-I build/regress/mgba/build/include -I build/regress/mgba/src/include`, in that order, and never mix a system `/usr/include/mgba` with the vendored library or the reverse. The symptom of a mismatch is a crash in `sav_out`. HAR-03 guards it.

**The legacy scripts and the system library.** `battle_speed.py` and `smoke_newgame.sh` compile their own runner with plain `cc ... -lmgba`. Environment variables can't point that at the vendored library: gcc searches `LIBRARY_PATH` after the system folders, while `C_INCLUDE_PATH` does come first, so with `libmgba-dev` installed (the old README asks for it) the result is vendored headers on the system library, which is the trap above. So `run.sh` puts `tools/regress/cc-wrap/` first on `PATH` for those two scripts. Its `cc` adds `-I<build>/include -I<src>/include -L<build>` in front of the arguments and calls the real compiler; `-L` does win. The build folder holds only the static library, so the runner links it statically. HAR-14 and SPD-01 check with `ldd` that the runner they used has no `libmgba.so` dependency. `libmgba-dev` is no longer needed, and setup says so if it is installed.

**License duties.** mGBA is MPL-2.0. Keeping its source in the repo is allowed if the files stay under MPL with their notices, which the tarball does. `VENDORED.md` states the URL, tag, commit, checksum, license, that no file was changed and which folder is left out. The hack's own files are unaffected. Do not distribute a built `gbarun`: the library includes blip_buf (LGPL-2.1), which adds relinking duties for static binaries. Source only.

**Never in the repo.** No ROM, no BPS that contains ROM data, nothing of Nintendo's. `setup.sh` and `run.sh` end with a check that `git status --porcelain --ignored` shows no `.gba`, `.bps`, `.ss` or image file outside ignored paths.

**`.gitattributes` additions** (part 0): `*.py text eol=lf`, `*.toml text eol=lf`, `*.patch text eol=lf`, `*.gz binary`, `*.xz binary`. Without the first, a Windows checkout gives `python3\r` in the first line of scripts.

**Names that `.gitignore` would swallow.** `*.sa*` ignores `.sav` and `.sav.gz`: fixtures are named `<name>-save.gz`. `*.ss[0-9]` ignores numbered savestates: states are named `.ss` and live under `build/`. `*.diff` is ignored: mutants are `.patch`. `make clean` deletes `*.1bpp`, `*.4bpp`, `*.8bpp`, `*.gbapal`, `*.lz`, `*.rl` anywhere in the tree: no fixture uses those suffixes.

## 5. Shared harness (part 0)

### 5.1 Shape

`gbarun` stays the only program that talks to libmgba. Today it runs a linear script: no branches, loops or path finding. The facilities need all three. Rather than grow a language inside `gbarun`, it gets an **interactive mode**: it reads one command per line from stdin and writes exactly one reply line per command to stdout. The drivers are plain Python that talk to it over a pipe. No language bindings, no shared library. Script mode is unchanged, so the 50 existing cases run as they are.

```
gbarun ROM SCRIPT                                   (today's script mode)
gbarun ROM -i [--symbols NM.txt] [--map LINK.map] [--save FILE] [--rtc MS]
```

On start, interactive mode resets the core and prints `READY gbarun 2 mgba=0.10.2 mcore=<sizeof struct mCore> rom=<md5>`. End of input exits 0. A ROM or save that can't be loaded exits 2 before `READY`.

### 5.2 Commands

Every script command in `tools/headless/README.md` is also an interactive command with the same arguments. Addresses and values use the existing forms (`NAME`, `NAME+OFF`, `NAME|1`, `*NAME+OFF`) plus `NAME@object.o` (the definition in that object file, resolved from the link map's section ranges, as `tools/pokedaisy/fill_table.py` does).

Replies: `OK [values]`, `FAIL got=<v> want=<v>` (the `expect` commands), `TIMEOUT frames=<n> <what>` (a wait ran out; the emulator stays where it is), `ERR <reason>` (the command was not carried out and nothing changed). After `TIMEOUT` and `ERR` the process keeps running: the driver decides. In interactive mode an unknown name or key name is `ERR`, never an exit and never silently "no key".

New commands (also valid in script mode, where `FAIL`, `TIMEOUT` and `ERR` set the exit code as today):

| Command | Arguments | Reply | Notes |
|---|---|---|---|
| `rtc` | `MS` | `OK` | Fixed cartridge clock, milliseconds since 1970 UTC. Applied again after every state load. Default from `--rtc` or `GBARUN_RTC_MS`; with neither, the host clock as today. |
| `run` | `N [KEYS]` | `OK frame=<n>` | N frames with KEYS held. |
| `press` | `KEYS [DOWN UP]` | `OK frame=<n>` | Default 4 frames down, 8 up. |
| `rd` | `ADDR LEN` | `OK <hex>` | Up to 4096 bytes. `ADDR` is evaluated at the call, so `*gSaveBlock1Ptr+..` is always current. |
| `wr` | `ADDR HEX` | `OK` | Up to 4096 bytes. Interactive mode reads lines of up to 16 KB (script mode's buffers of 1024 and 256 bytes are too small for both); a longer line is `ERR`. |
| `r8`, `r16`, `r32` | `ADDR [COUNT]` | `OK v1 v2 ...` | Unaligned reads are built from bytes. |
| `waitfor8`, `waitfor16` | `ADDR MASK VAL MAX [KEYS]` | `OK frames=<n>` or `TIMEOUT` | Re-evaluates `ADDR` every frame. `VAL` may be `!v` (not equal). With KEYS: checks first, then taps 4 frames in every 24, so it never presses once too often. |
| `waitfor32` | as today, plus optional `!v` and `[KEYS]` | same | |
| `waittask` | `FUNC MAX [KEYS]` | `OK frames=<n> id=<i>` | An active task with that function. `FUNC@obj` allowed. |
| `waittaskgone` | `FUNC MAX [KEYS]` | `OK frames=<n>` | |
| `waittaskdata` | `FUNC IDX VAL MAX [KEYS]` | `OK frames=<n>` | Active task whose `data[IDX]` (s16) equals VAL. Tells multichoice 114 from 116 from yes/no. |
| `task` | `FUNC` | `OK id=<i> d=<16 values>` or `OK none` | |
| `tasks` | | `OK <addr> ...` | Functions of all active tasks. |
| `sym` | `NAME[@obj]` | `OK 0x<addr> size=<n>` | |
| `symat` | `ADDR` | `OK NAME+0x<off>` | For failure reports. |
| `call` | `FUNC MAX [A0 .. A5]` | `OK r0=0x<v> frames=<n>` | Calls a game function. See below. |
| `battle` | `MAX` | `OK state=<action\|move\|target\|switch\|yesno\|party\|bag\|end\|other> battler=<n> frames=<n>` | Runs with no keys until the player must act (a controller function among the five that `PlayerControllerWantsInput` lists, the party menu, or `gMain.inBattle` clear). Presses A for text that waits. The driver answers with `press`. |
| `autobattle` | `MAX [FILE] [info] [keys=KEYS[/N]]` | as today | `info`: open and close the L+R screen at every action menu before choosing. `keys=R`: held throughout. `keys=R/97`: held and released in alternating windows of 97 frames. |
| `hash` | `ADDR LEN` | `OK <fnv>` | Also `hashvram`, `hashpal` (the functions `autobattle` uses). |
| `snap`, `back` | `SLOT` | `OK` | In-memory savestates, slots 0 to 7. `state_save` and `state_load` keep using files. |
| `reset` | `[SAVEFILE]` | `OK` | Resets the console with that battery save (or an erased one). For save, power off, CONTINUE flows in one process. |
| `frameskip` | `N` | `OK` | Screenshots turn it off for the frame they take. |
| `logs` | | `OK <n> <escaped lines>` | mGBA log lines of the game's own debug output since the last call [confirm]. |

**`call`.** The stub is about 20 THUMB instructions plus an argument block, written to scratch EWRAM at `0x0203F800`. `call` saves `gMain.callback1`, writes the function address and up to six arguments (four in registers, two on the stack), points `callback1` at the stub and runs frames until the stub's done word is set. The stub calls the function, stores `r0`, restores `callback1` and returns. `call` fails with `ERR busy` if a call is pending and `ERR nostub` if the stub file is missing. Rules: the function runs inside the main loop's callback slot, so it must be one that is safe there. `gBattleResources` exists only in battle. A frame with a changed `callback1` takes one step at any battle speed. The scratch area `0x0203F800` to `0x0203FFFF` is free only while the last EWRAM symbol ends below it (at this commit it ends near `0x0203D498` [src]). The harness checks that at the first `call`, not at start, by reading `meta.ewramEnd` from the PKDAISY table. A ROM without the table (v1.48, v1.46) runs normally with `call` turned off (`ERR notable`), so the old-ROM tests and the fixture maker can start. A frame in which the stub runs also makes `IsBattleMainLoopRunning` false, so `BattleMainCB1` skips one tick [src]. If the first build shows the stub unreliable, the fallback is register-level calls through libmgba's `readRegister`, `writeRegister` and `step`. That `callback1` is called once per frame on the map and in battle is [src] (`RunCallbacksOnce`).

Small fixes in the same change, all additive: every `fopen` result is checked (`ERR` or exit 1 with the file name instead of a crash); a `save` command after the game started is an error.

### 5.3 Python library (`tools/regress/lib/`)

| Module | Provides |
|---|---|
| `gba.py` | Starts `gbarun -i`, sends commands, raises on `ERR`, handles `TIMEOUT` in one of two ways, with the failure bundle of section 3.3. A wait that is part of the setup or the steps reports ERROR. A wait that is itself the check (the test's Check column says that something is reached, becomes active or opens) reports FAIL when it runs out. Each wait is declared as one or the other. `press_until(keys, condition, max)` presses, checks the effect, and presses again if the game dropped it (the first press after a state load can be lost). |
| `sym.py` | Symbols from `arm-none-eabi-nm` and the link map. Duplicate statics must be asked for by object (section 7.1). Refuses names from the "may be inlined" list. |
| `sav.py` | Independent `.sav` reader and writer: sectors, checksums, slots, the three blocks, special sectors. Shares no code with the game or with `fill_table.py`. Also the BPS reader for setup. |
| `mon.py` | Decrypt and encrypt `BoxPokemon`, substruct order, checksum, nature, gender (from the ROM's species table), shiny, Hidden Power, Gen 3 stat formula. `make_party.py` is reused for building fixtures. |
| `text.py` | Game text to and from Unicode, from `charmap.txt`. `read_window` (section 8.5). |
| `drive.py` | State-driven steps: wait for a callback, task, script end, text wait, multichoice id, fade end; `walk_to(x, y)`; `debug_warp(group, num, warp)`; START menu and debug menu navigation by reading cursors. |
| `route.py` | Breadth-first path finding on `gBackupMapLayout` with live object positions (section 7.9). |
| `battle.py` | A battle player on top of `battle`: choose move N, target, switch, use item, open the info screen. `speedcmp()` wraps `Battle` and `compare()` imported from `battle_speed.py`. |
| `journal.py`, `report.py` | Section 14. |
| `registry.py` | Test declaration: ID, name, priority, tier, part, cases, `xfail(bug)`, `needs(input)`, `nocache` (HAR-01: about this very run, so never taken from the journal). Each test also declares every file it reads (drivers, fixtures, party files, source files, the ELF, the map, `docs/4-regression-spec.md`); `lib/` refuses to open an undeclared file (an ERROR even if the test catches the refusal), and section 14 hashes the declared ones. A test that runs other tests (HAR-05, HAR-12, CAN) names them in `runs`, and what those declare counts for it too. `run.sh --list` prints the table. A test of this document that is missing from the registry, or the reverse, is an ERROR, but only for parts marked built in `progress/` (section 13), so a half-built suite can be green. |

### 5.4 Offsets

Two sources. (1) Structs declared in headers: `offsets/probe.c` holds one `offsetof` or `sizeof` per name used in section 7, compiled with the ROM's own flags (`-mabi=apcs-gnu` pads every struct to 4 bytes, so a host compiler gives wrong answers: a 32-bit host build puts `flags` of `struct SaveBlock1` at 0x1248, the real one 0x1270). (2) Structs private to a `.c` file (`sInfo`, `sEd`, the Factory screens, `sBars`): hand tables, `offsets/private/<struct>.json`, with the values of section 7.6. Each is confirmed by the first test of its part, which checks the field against behavior (for example `sInfo->side` flips when L is pressed). An optional cross-check: `make modern DINFO=1` in a scratch copy and read the DWARF with `arm-none-eabi-readelf`.

### 5.5 Cached states

Built on first use, stored in `build/regress/states/<rom md5>/`, keyed as in section 14. A state is valid only for the ROM and runner that made it.

| State | How it is reached |
|---|---|
| `title` | Boot, START until task `Task_TitleScreenPhase3`. |
| `preset-menu` | NEW GAME, boy, default name, guide. Then the identity is pinned: name `TESTER`, trainer ID `0x12345678`, gender 0 written to SB2. |
| `style-menu:<preset>` | The preset chosen. |
| `overworld:<preset>` | RECOMMENDED chosen, script finished. `overworld:vanilla+` replaces the role of the legacy `overworld.ss` for new tests. |
| `action:<single\|double\|multi>` | Debug battle with fixture parties, first action menu, `gRngValue` written. |
| `lobby:<facility>` | Warped to the lobby, fixture party loaded, standing below the attendant. |
| `first:<facility>:<mode>` | The first frame with `cb2 == BattleMainCB2` of a challenge started through the lobby. |

## 6. Determinism rules

These are requirements on every new test. D-numbers are cited in reviews.

| Rule | Text |
|---|---|
| D1 | The cartridge clock is fixed (`rtc`), and `TZ=UTC`. Without it mGBA uses the host clock and time zone. The RNG is not seeded from the clock (`BUGFIX` is off, `include/config.h:48`), but tides, Eevee's evolutions and berry timers read it. |
| D2 | A press is tied to state, never to a frame count: wait for the menu, task or text wait, press, then verify the effect. `wait N` is allowed only to let a fade or DMA finish, with N stated. |
| D3 | Outside Frontier battles the game calls `Random()` at every VBlank: once per frame on the field (`src/main.c:379`) and twice in a battle (also `src/battle_main.c:2107`). So any change in timing changes later rolls. A check that depends on a roll writes `gRngValue` right before the step that consumes it. With `prev(x) = (x - 24691) * 0xEEB9EB65 mod 2^32`, the value to write so that the roll returns the 16-bit R is `prev(R << 16)` where no per-frame draw is active (Frontier battles, `gDebugFrontierRules` 1), `prev` applied twice on the field, and three times in a battle outside the Frontier, because the VBlank draws come before the main loop's next `Random()`. Confirmed with `call Random` after `run`, `snap` and `back`: the first, second and third draw, whatever the frame. |
| D4 | Battle speeds are compared only from the first frame of `BattleMainCB2`, by writing `gRngValue` there or loading a state saved there. The transition runs before it with the per-frame `Random()` still active, so a faster transition gives a different seed without any bug. |
| D5 | Save blocks move and the item encryption key changes on every map load and battle start (`src/load_save.c:84`). Read through `*gSaveBlock1Ptr` at the moment of the check. `trace32 *ptr` resolves the pointer once and must not be used on save blocks. |
| D6 | Encrypted fields are decrypted before comparing: money (`SB1+0x490`, u32) and bag quantities with `SB2+0xAC`. An empty bag slot is recognized by item id 0, not quantity 0. |
| D7 | A static symbol defined in more than one file is always resolved by object file. A static function is used only if its address is taken (tasks, callbacks, controller functions, specials). Section 7.1 has both lists. |
| D8 | Never assert a literal trainer ID, encryption key, default player name, shiny personality or raw encrypted bytes. Assert against live values, or pin the identity first (state `preset-menu`). |
| D9 | One emulator process per test case, no shared files except read-only cached states. Results do not depend on `--jobs`. |
| D10 | Expected values come from somewhere other than the code under test: a formula in Python, ROM data read by symbol, the independent `.sav` reader, or a literal in this spec. "The same as last time" is not an expected value. |

HAR-04, HAR-05 and HAR-06 prove D1 and D9.

## 7. Reference: where things are

All values [src] unless marked. Offsets of the three save blocks come from the comments in `include/global.h` and `include/pokemon_storage_system.h`; their totals (0x3D88, 0xF2C, 0x83D0) equal the link report in `docs/3-technical.md`, and every one used below read sane values from the v1.48 fixture [fix].

### 7.1 Symbols

| Thing | Where |
|---|---|
| `gMain` | `callback1` +0, `callback2` +4, `savedCallback` +8, `newKeys` +0x2E, `inBattle` = bit 0x02 of +0x439 |
| `gTasks` | 16 entries of 0x28 bytes: function +0, `isActive` +4, `data[n]` at +8+2n |
| `gSprites` | 0x44 bytes each: callback +0x1C, x +0x20, y +0x22, `data[5]` +0x38, `inUse` = bit 0 of +0x3E |
| `sTextPrinters` | 0x24 bytes per window: current character pointer +0, `active` +0x1B, state +0x1C (0 printing; 1, 2, 3 waiting for a button) |
| Script state | `sGlobalScriptContextStatus`: 2 = finished. `sLockFieldControls`: 0 = the player can walk. `sGlobalScriptContext`+4 (`nativePtr`) equal to `WaitForAorBPress|1` = a message waits for A or B. |
| Fade | `gPaletteFade`+7 bit 0x80 = active. Custom screens ignore keys while it is set. |
| Multichoice | task `Task_HandleMultichoiceInput`, menu id in `data[7]`; cursor = `sMenu@menu.o`+2 (s8), maximum +4 |
| RNG | `gRngValue`, `gRng2Value`, `sRandCount` (+1 per `Random()`) |
| Battle | `gBattlerControllerFuncs[4]`, `gBattleMons` (4 x 0x58; hp +0x28), `gActionSelectionCursor`, `gMoveSelectionCursor`, `gMultiUsePlayerCursor`, `gBattlerInMenuId`, `gBattleTypeFlags`, `gBattleOutcome` (1 = won), `gBattleMoveDamage`, `gBattlescriptCurrInstr` |

Duplicate static names, always written with the object: `HandleInputChooseAction@battle_controller_player.o` (also in the safari controller), `sMenu@menu.o` (also `mon_markings.o`, `use_pokeblock.o`), `sInfo@battle_info_screen.o` (also `use_pokeblock.o`), `MainCB2` (four files), `VBlankCB` (eight files).

Static functions that may be inlined or renamed by the compiler at `-O2`, never used as symbols: `LoadBakedBoxes`, `GetShinyPersonalityForOtId`, `FillPartyRecommended`, `CheckCombo`, `DrawDamagePanel`, `SetUpBar`, `FindPersonality`, `IsBattleKindEligible`, `BaseSpeed`, `BoostSpeed`, the OPTION menu's `*_ProcessInput` and `*_DrawChoices`. External and safe: `DamageCalc_InitMon`, `DamageCalc_Move`, `DamageCalc_GetActiveWeather`, `DamagePreview_*`, `PokemonEditor_*`, `SetBoxMonPersonalityAndOtId`, `ApplySettingsPreset`, `GivePresetPartyAndFillBoxes`, `IsMonDisobedient`, `FlagGet`, `CheckBagHasItem`, `BoxMonToMon`, `GetPlayerTextSpeedDelay`.

### 7.2 SaveBlock2

| Offset | Field |
|---|---|
| 0x00, 0x08, 0x0A | player name (0xFF ends it), gender, trainer ID (u32) |
| 0x0E to 0x12 | play time |
| 0x13 | button mode: 0 NORMAL, 1 LR, 2 L=A |
| 0x14 (u16) | bits 0-2 text speed (0 SLOW, 1 MID, 2 FAST, 3 INSTANT), 3-7 frame, 8 stereo, 9 SET, 10 battle scene off, 11 map zoom, 12 damage preview off, 13 info screen starts on yours, 14-15 battle speed (0, 1, 2; 3 reads as 1x) |
| as bytes | 0x14: text 0x07, frame 0xF8. 0x15: stereo 0x01, SET 0x02, scene off 0x04, zoom 0x08, preview off 0x10, info yours 0x20, speed 0xC0 |
| 0x16 | bit 0: R BOOST 2x (0 = 3x) |
| 0x18, 0x19, 0x1A | Pokedex order, mode, national magic (0, 1, 0xDA on a new game) |
| 0x98, 0xA0 | clock offset, last berry update (clock dependent) |
| 0xAC | encryption key (u32) |
| 0xCA8 and up | Battle Frontier, section 7.7 |

### 7.3 SaveBlock1 and the PC

| Offset | Field |
|---|---|
| 0x00, 0x04, 0x08 | position (s16 x, y); location word: low 16 bits `<map><group>`, byte 2 the warp used (0xFF after a script warp or a new game, the warp number after a door or the debug warp). "The map is ..." compares the low 16 bits only, unless a row gives the full word; warp x, y |
| 0x1C | last heal location (8 bytes) |
| 0x234, 0x238 | party count and party, filled only when saving. Live: `gPlayerPartyCount`, `gPlayerParty` (6 x 100 bytes). |
| 0x490, 0x498 | money (encrypted u32); PC items (50 slots, not encrypted) |
| 0x560, 0x5D8, 0x650, 0x690, 0x790 | bag pockets: items (30 slots), key items (30), balls (16), TMs and HMs (64), berries (46). A slot is u16 id, u16 quantity (encrypted with the low 16 bits of the key). |
| 0xC70 | object event templates, 0x18 bytes each: local id +0, x +4, y +6 |
| 0x1270, 0x139C | flags (flag f = byte f/8, bit f%8); vars (var v at `2*(v-0x4000)`) |

Option flags: 0x27 L+R INFO off = `SB1+0x1274` mask 0x80. In `SB1+0x1275`: 0x28 EDIT off 0x01, 0x29 tutors cost BP 0x02, 0x2A Factory IVs vanilla 0x04, 0x2B KEEP STREAK **on** 0x08, 0x2C FACTORY GLITCH vanilla 0x10. Debug flags in `SB1+0x1274`: no collision 0x01, no encounters 0x02, trainers don't see 0x04.

New game flags (byte, mask): `0x137C` 0x97 (Pokemon, Pokedex, PokeNav, game clear, badge 1), `0x137D` 0x7F (badges 2 to 8), `0x1382` 0x40 (national dex), `0x1385` 0x01 (Frontier landmark), `0x1388` 0x01 (B dash), `0x138A` 0x04 (Frontier Pass, flag 0x8D2), `0x138C` 0x10 (Pokedex from Birch), `0x127A` 0x04 (rescued Birch), `0x1292` 0x04 (running shoes), `0x1293` 0x02 (Birch match call), `0x12D8` 0x10 (Scott hidden), `0x12D9` 0x04 (Sudowoodo hidden). Vars: `VAR_NATIONAL_DEX` at `0x1428` = 0x302, `VAR_HAS_ENTERED_BATTLE_FRONTIER` at `0x153C` = 1, `VAR_TEMP_0` at `0x139C`, `VAR_FRONTIER_BATTLE_MODE` `0x1538`, `VAR_FRONTIER_FACILITY` `0x153A`.

PC: current box at `PC+0`; slot (b, s) at `PC+4+(b*30+s)*80`; box names at `PC+0x8344+9*b`; wallpapers at `PC+0x83C2`.

### 7.4 Pokemon data

`struct Pokemon` is 100 bytes: the 80-byte `BoxPokemon`, then status 0x50, level 0x54, HP 0x56, max HP 0x58, Attack 0x5A, Defense 0x5C, Speed 0x5E, Sp. Atk 0x60, Sp. Def 0x62.

`BoxPokemon`: personality 0x00, OT ID 0x04, nickname 0x08 (10), language 0x12, flags 0x13 (bit 0 bad egg, bit 1 has species, bit 2 egg), OT name 0x14 (7), checksum 0x1C (u16), 48 encrypted bytes at 0x20. Each of the 12 words is XORed with `personality ^ otId`. The four 12-byte substructs are ordered by `personality % 24` (table at `src/pokemon.c:3629`). Checksum = 16-bit sum of the 24 decrypted halfwords. Substruct 0: species, item, experience, PP bonuses, friendship. 1: four moves, four PP. 2: EVs (HP, Atk, Def, Speed, Sp. Atk, Sp. Def), contest. 3: Pokerus, met location, u16 (met level 7 bits, game 4, ball 4, OT gender 1), u32 IVs (5 bits each, same stat order, bit 30 egg, bit 31 ability), ribbons (bit 31 = modern fateful encounter).

Nature = personality % 25. Shiny = `(otHi ^ otLo ^ pHi ^ pLo) < 8`. Gender from the low byte of the personality and the species' gender ratio. Hidden Power type from the low bit of each IV as in `Cmd_hiddenpowercalc`.

### 7.5 New game data

| Item | Expected |
|---|---|
| Location, position | `SB1+4` = `0x00FF041A` (group 26, map 4), `SB1+0` = `0x0028001A` (26, 40) |
| Options before the preset | `SB2+0x13` = 0, u16 at 0x14 = `0x010A`, `SB2+0x16` bit 0 = 0 |
| Items pocket | Max Repel 84, Rare Candy 68, HP Up 63, Protein 64, Iron 65, Carbos 66, Calcium 67, Zinc 70: 99 each, in that order; the other 22 slots have id 0 |
| Balls, key items | Master Ball (1) x 99 only; key items empty |
| TMs and HMs | ids 289 to 338 x 99, then 339 to 346 x 1: 58 slots |
| Berries | ids 133 to 175 x 900: 43 slots |
| PC items | only Potion (13) x 1 |
| Money | 3000 |
| Guide and menus | The guide needs 14 presses and the preset text 5 (count the page breaks in `gText_FrontierGuide` in `src/option_menu.c` and in `data/scripts/ArchetypeSelect.inc`; derive, don't hard-code). Preset menu id 116, 3 items, no wrap, cursor starts on 1. Style menu id 114, 8 items, wraps, starts on 0. B at either menu asks again. |

Presets (`sSettingsPresets`, `src/option_menu.c:1085`), compared with mask `0xF7FF` on the u16 (map zoom is not a preset field):

| Preset (index) | `SB2+0x13` | u16 at 0x14 | 0x16 bit 0 | `SB1+0x1274` & 0x80 | `SB1+0x1275` & 0x1F |
|---|---|---|---|---|---|
| VANILLA (0) | 0 | `0x1001` | 0 | 0x80 | 0x17 |
| VANILLA+ (1) | 0 | `0x010A` | 0 | 0 | 0 |
| MODERN (2) | 0 | `0x430B` | 0 | 0 | 0x08 |

Styles (species are internal ids from `include/constants/species.h`):

| Row | Label | Copied from box: slots | Species in order |
|---|---|---|---|
| 0 | RECOMMENDED | 12: 0, 1, 2, 7, 8, 9 | 408, 400, 285, 397, 143, 245 |
| 1 | OFFENSE | 0: 0 to 5 | 397, 94, 214, 121, 400, 135 |
| 2 | STALL | 1: 0 to 5 | 227, 242, 197, 195, 362, 319 |
| 3 | SPEED | 3: 0 to 5 | 142, 51, 169, 101, 302, 215 |
| 4 | TRICK ROOM | 4: 0 to 5 | 362, 233, 336, 105, 321, 355 |
| 5 | RAIN DANCE | 5: 0 to 5 | 297, 230, 141, 171, 310, 73 |
| 6 | SUN | 6: 0 to 5 | 38, 3, 6, 71, 334, 391 |
| 7 | SAND | 7: 0 to 5 | 248, 334, 319, 208, 345, 391 |

Boxes: 0 to 7 hold a style's team at L50 in slots 0 to 5 and at L100 in 6 to 11 (box 2 is BALANCED, which has no menu row). 8 and 9: 23 legendaries each (L50, L100). 10 and 13: 30 Tower fighters (L50, L100). 11: 3 fighters at L50 only. 12: sample teams, L50 in 0 to 9 and L100 in 10 to 19. Total 96 + 46 + 60 + 3 + 20 = 225, of which 83 are shiny (boxes 10 to 13) under the bake's OT ID `0x8AAE56E6` [sim]. The other 195 slots are zero. Box names in order: OFFENSE, STALL, BALANCED, SPEED, TRICKRM, RAIN, SUN, SAND, LGD LV50, LGD L100, FIGHTERS, FIGHTS 2, SAMPLES, FIGHT100. Per Pokemon: flags byte 0x02, language 2, game 3, ball 4, met location 58, met level = level, PP bonuses 0xFF, IVs 31 except 11 with a set Hidden Power type.

### 7.6 Private structs

The offsets of `sInfo`, `sEd`, `sBars` and the two `DamageCalc` structs were laid out by hand from the source [src]. The first tests confirmed them all, and those of the Factory screens, the START menu names and the OPTION menu slots. The first test of each part checks them against behavior (section 5.4).

| Struct | Fields |
|---|---|
| `sInfo@battle_info_screen.o` (heap pointer, NULL when closed, 0x8B4 bytes) | `exitCallback` +0, `inBattle` 0x804, `numSides` 0x805, `parties[2]` 0x808, `titles[2][32]` 0x812, `shortNames[2][16]` 0x852, `picks[2][6]` 0x876, `asHealed[2]` 0x882, `side` 0x884 (0 foe, 1 yours), `count[2]` 0x885, `slots[2][6]` 0x887, `cursor[2]` 0x893, `targetIconId` 0x89C (64 = none), `damageView` 0x89E. `sDamageViewLastUsed` (u8) survives between battles: tests zero it first. `sLEqualsAGraceFrames` (u8). |
| `sEd` (heap pointer, 0x954 bytes) | `work` 0x804 (a `Pokemon`), `orig` 0x868, `mode` 0x8CC (0 party, 1 box, 2 new), `state` 0x8CD (0 navigate, 1 number, 2 list, 3 prompt), `cursor` 0x8CE, `slot` 0x8CF, `boxId` 0x8D0, `noRoom` 0x8D4, `pickShowAll` 0x8D9, `pickCount` 0x8DC (u16), `pickCursor` 0x8DE (u16), `pickIds` 0x8E4 (pointer to u16 ids). Cells: NICK 0, SPECIES 1 (start), LEVEL 2, GENDER 3, NATURE 4, ABILITY 5, ITEM 6, BALL 7, HPTYPE 8, MOVE1-4 9 to 12, PP1-4 13 to 16, IV1-6 17 to 22, EV1-6 23 to 28, MAXIV 29, SHINY 30, FRIEND 31. Neighbors come from the `sCells` table. |
| `sBars[4]` (`battle_damage_preview.c`, 0xC8 each) | `active` +0, `healthbarSpriteId` +1, `now` +2, `afterMin` +3, `afterMax` +4, `saved[192]` +8. Also `sShown`, `sForecastDrawn`, `sMove`, `sAttacker`, `sOnlyTarget` (4 = all). Bar pixels: `0x06010000 + (oam.tileNum + 2) * 32`, 6 tiles, pixel rows 3 and 4; colors top/bottom: empty 5/6, roll 3/2. `px(h) = h * 48 / maxHP`, at least 1 if h > 0. |
| `sFactorySelectScreen` (pointer) | `cursorPos` +3, `selectingMonsState` +5, `mons[6]` at +0xC, 0x6C each: `monId` +0, `selectedId` +4 (0 = no, 1 to 3 = order), `Pokemon` +8. Tasks (state in `data[0]`): `Select_Task_HandleChooseMons` (1 = input), `Select_Task_HandleMenu` (3 = input: SUMMARY, RENT, OTHERS), `Select_Task_HandleYesNo` (5). One pick = A, DOWN, A; then RIGHT. |
| `sFactorySwapScreen` (pointer) | `cursorPos` +3, `playerMonId` +0x12, `enemyMonId` +0x13, `inEnemyScreen` +0x14, `actionsCount` +0x17, `monSwapped` +0x20, `fromInfoScreen` +0x31, `infoReturnCursor` +0x32. Tasks: `Swap_Task_HandleChooseMons` (1), `Swap_Task_HandleMenu` (3: SUMMARY, SWAP, RECHOOSE), `Swap_Task_HandleYesNo` (5). |
| `DamageCalcMon` (0x60), `DamageCalcResult` (0x18), both in `include/battle_info_damage.h` (probe) | Mon: `BattlePokemon` +0, `battler` +0x58, `active` +0x59, `party` +0x5C. Result: `kind` +0 (HIT 0, STATUS 1, IMMUNE 2, FAILS 3, VARIES 4, OHKO 5), `effectiveness` +1, `hasCrit` +2, `cantKO` +3, `minHits` +4, `maxHits` +5, s32 `min` +8, `max` +0xC, `critMin` +0x10, `critMax` +0x14. |
| OPTION menu | task `Task_OptionMenuProcessInput`: `data[0]` row; value slots: text 1, scene 2, style 3, sound 4, button mode 5, frame 6, preview 7, info start 8, L+R info 10, EDIT 11, tutors 12, Factory IVs 13, keep streak 14, Factory glitch 15, battle speed 9; R BOOST in static `sBoost2x`. `sScrollTop` (u16). Rows 0 to 17 in the order of `docs/3-technical.md`. Values are written to the save only on exit, by B and by A on CANCEL. |
| START menu | `sNumStartMenuActions`, `sCurrentStartMenuActions[]`, `sStartMenuCursorPos` (remembered between openings) |

### 7.7 Battle Frontier save fields (`SB2+`)

`[m][l]` means mode (0 singles, 1 doubles, 2 multi, 3 link) and level (0 = 50, 1 = Open); u16 unless noted.

| Offset | Field |
|---|---|
| 0xCA8 (u8) | challenge status: 0 none, 1 saving, 2 paused, 3 won, 4 lost; the Pike uses 99 while running |
| 0xCA9 (u8) | level mode bits 0-1, paused 0x04, recording disabled 0x08 |
| 0xCAA, 0xCB2, 0xCB4 | selected party slots [4]; `curChallengeBattleNum`; `trainerIds[20]` |
| 0xCDC (u32) | streak active bits (50 / Open): Tower S 0/1, Dome S 2/3, Palace S 4/5, Arena 6/7, Factory S 8/9, Pike 10/11, Pyramid 12/13, Tower D 14/15, Tower M 16/17, Dome D 20/21, Palace D 22/23, Factory D 24/25 |
| 0xCE0, 0xCF0 | Tower streaks and records [4][2] |
| 0xD00, 0xD04 | Brain-battled flags; Tower wins |
| 0xD08 (u8) | Dome: attempted S50 0x01, attempted S Open 0x02, won S50 0x04, won S Open 0x08, then the same four for doubles in 0x10 to 0x80 |
| 0xD0C, 0xD14, 0xD1C | Dome streaks, records, total championships [2][2] |
| 0xDC8, 0xDD0 | Palace streaks, records [2][2] |
| 0xDDA, 0xDDE | Arena streaks, records [2] |
| 0xDE2, 0xDEA, 0xDF2, 0xDFA | Factory streaks, records, rents, record rents [2][2] |
| 0xE04, 0xE08, 0xE0C | Pike streaks, records, totals [2] |
| 0xE10 (u8) | Pike hint: door index bits 0-2, room type bits 3-6, healing disabled 0x80 |
| 0xE1A, 0xE1E | Pyramid streaks, records [2] |
| 0xE22, 0xE2A (u8) | `pyramidRandoms[4]`; Pyramid trainer flags |
| 0xE2C, 0xE54 | Pyramid bag: item ids u16[2][10], quantities u8[2][10] |
| 0xE68 (u8) | Pyramid light radius |
| 0xE70 | `rentalMons[6]`, 12 bytes each: `monId` +0, personality +4, `ivs` +8, `abilityNum` +9 |
| 0xEB8, 0xEBA | Battle Points; card Battle Points |

Symbols: flag `0x8C4 + 2*facility` silver, +1 gold. Facility ids: Tower 0, Dome 1, Palace 2, Arena 3, Factory 4, Pike 5, Pyramid 6.

A won first round from streak 0 gives: Tower +7, BP 1 / 2 / 3 (singles / doubles / multi). Dome +1 and total +1, BP 1 / 1. Palace +7, BP 4 / 5. Arena +7, BP 1. Factory +7, BP 3 / 4. Pike +14 and total +1 (the lobby adds 1 per won round), BP 1. Pyramid +7, BP 5. BP rule (`GiveBattlePoints`, `src/frontier_util.c:1853`): row = streak / 7 (Pike / 14, Dome the streak itself), minus 1 if not 0, capped at the table's last row, from `sBattlePointAwards` (read from the ROM by symbol), plus 10 if `gTrainerBattleOpponent_A` is the Brain at that moment. The same award is added to the card points.

### 7.8 Lobbies

All in map group 26. Reach a lobby with the debug menu warp (`debug_warp(26, num, 0)` in `battle_speed.py`), check `SB1+4`, walk the path, face UP.

| Facility (lobby map) | Other maps | Warp 0 at | Attendant path (from warp 0) | Picks |
|---|---|---|---|---|
| Tower (5) | 8 battle room; multi: 15 partner room, 17 battle room | 12, 9 | singles U3 L6; doubles U3 L2; multi U3 R2 | 3 / 4 / 2 |
| Dome (18) | 20 pre-battle room, 21 battle room | 11, 16 | singles U5 L6; doubles U5 R6 | 3, then 2 per battle |
| Palace (22) | 24 battle room | 12, 11 | singles U4 L7; doubles U2 R7 U2 (the straight path is blocked at (16, 7); ends at (19, 7)) | 3 |
| Pyramid (25) | 26 floor, 27 top | 7, 17 | U4 | 3, no held items |
| Arena (28) | 30 battle room | 7, 12 | U4 | 3 |
| Factory (31) | 32 pre-battle room, 33 battle room | 9, 11 | singles U3 L5; doubles U3 R5 | rentals |
| Pike (34) | 36 three-path room, 37 normal room, 38 final, 39 wild room | 5, 12 | U6 | 3 |

Lobby flow: text, menu 23 (CHALLENGE, INFO, EXIT), menu 24 (LV 50, OPEN, CANCEL), eligibility check, party select (not Factory), "save?" (default YES), init, set the active bit (not in the Dome), full save, warp. Other menu ids: 94 yes/no (after a round the record prompt defaults to NO), 103 GO ON / RECORD / REST / RETIRE, 104 the same without RECORD, 73 and 107 the Dome's pre-battle menu with and without RECORD. On map load the lobby runs a script chosen by `VAR_TEMP_0`: 1 quit without saving, 2 resume, 3 won, 4 lost. **A round is over when all of these hold: status 3 or 4 has been seen since the challenge started, the map is the lobby (`SB1+4`), `VAR_TEMP_0` == 0xFF and the status is 0.** The last two alone are also true before a round and on every Pyramid floor. Pressing A past that point starts a new challenge.

The game writes the save at the lobby start, at REST, at resume and at the end of a round, never between battles. At the end: points, records, heal, save.

Never poke these in a facility test: the challenge status, `VAR_TEMP_0` or `gMain` callbacks (that skips the lobby script, which is the KEEP STREAK change); `gBattleTypeFlags` (speed eligibility reads it), except where a row says so at a menu; `gBattleOutcome`; `gEnemyParty` IVs or `rentalMons[].ivs` in the IV test; the Dome's battle number. Safe to poke: `gRngValue`, the party before talking to the attendant, a streak and its active bit before the challenge starts, option bits, the Pike hint byte (not before a Brain door), `pyramidRandoms` before a floor loads, and in the Factory the battle stats of `gPlayerParty[0..2]` (section 7.9).

Party fixture: `tools/headless/parties/fac_strong.txt` (Starmie, Salamence, Metagross, Snorlax, Milotic, L50, different items), with stats far above what the species can have (900 HP, 700 in the rest) so that a round is always won, and with moves that are 100% accurate and never hit the partner. The Pyramid gets the same party with its items taken off in memory. (`player_tower.txt`, which `battle_speed.py` uses, is weaker.) L50 entry needs level 50 or less, no duplicate species or items, no banned species.

### 7.9 Factory, Pike, Pyramid

**Factory.** After a win, `rentalMons[3..5]` hold the beaten party. GO ON then asks "swap?" with default YES (B keeps the team). A swap of own p for foe e: `rentalMons[p]` takes the old `rentalMons[3+e]`, `gPlayerParty[p]` takes the old `gEnemyParty[e]` with friendship 0. IV tier (`FillFactoryFrontierTrainerParty`, `src/battle_tower.c:1824`): Factory streak [mode][level] / 7; with flag 0x2A set, Tower streak [mode][level 50] / 7. Table `sFixedIVTable` (normal / last battle): 3/6, 6/9, 9/12, 12/15, 15/18, 21/31, 31/31, 31/31; with flag 0x2C set, the row after the last (index 8) is random/0. **Winning with rentals.** The strong fixture is not used here, so every Factory row wins like this: after the rental, after each swap and after a resume (the game rebuilds the parties then), write high values to the stat words at 0x56 to 0x62 of `gPlayerParty[0..2]`. That leaves `rentalMons`, the IVs and the personalities alone.

**Pike.** The corridor sets the battle number to 1 and status 99. Three-path room: enter at (6, 10); doors at (2, 3), (6, 3), (10, 3); wait for `VAR_TEMP_5` == 255 first. Writing the hint byte `door | type << 3` before choosing that door makes the next room that type (`GetNextRoomType`, [src]): 0 single battle, 1 full heal, 2 NPC, 3 status, 4 part heal, 5 wild, 6 hard battle, 7 double battle, 8 Brain. Never write it before a Brain door. Normal room: enter (4, 7), exit (4, 3). In the part-heal room the NPC at (4, 4) blocks the exit: face it and press A. Wild room (9 x 20): enter (4, 19), exit (4, 3); the driver paces in row 17, which is free (much of the room is not), until a battle starts (about 5.6 percent a step, so with a step cap). The strong fixture is hardly ever hurt, so for the checks of HP and status its first Pokemon gets Speed 1 and Defense and Sp. Def 100. The streak rises by 1 on entering a door and by 1 on leaving the room (`data/scripts/battle_pike.inc`), so a round is 7 doors: after k doors the streak is 2k and the battle number 2k + 1. The attendant (REST) is only in the three-path room.

**Pyramid.** Floor layout, start, exit and object positions depend only on `pyramidRandoms[0..3]` and the floor number (`SeedPyramidFloor`, `src/battle_pyramid.c:962`). Trainer ids come from `Random()`.

| Read | Where |
|---|---|
| Map | `gBackupMapLayout`: width +0 (47), height +4 (46), pointer +8. Cell (x, y) = u16 at `map[(y+7)*47 + (x+7)]`. Exit tile: `(v & 0x3FF) == 0x28E`. Blocked: `v & 0x0C00`. |
| Player | `SB1+0`, `SB1+2` |
| Trainers, items | Templates at `SB1+0xC70`, trainers first. A picked-up item has x = y = 0x7FFF. |
| Live objects | `gObjectEvents`, 0x24 each: active = bit 0 of +0, local id +8, position +0x10, +0x12 (these include the +7 border), facing = low nibble of +0x18 |

Route: breadth-first search over free cells with live objects blocked; take one step, read again, plan again; finish with a step onto the exit tile. On floors 1 to 6 that step adds 1 to the streak and the floor number, draws new randoms, clears the trainer flags and sets the light to 32. On floor 7 it adds 1 to both, puts the player on the top map (26, 27) at (17, 17) and sets the light to 200; the attendant is at (17, 11). Light radius: 32 at each floor start, +4 per won battle, at most 120, 200 on the top, 0 after a loss. Read it when `VAR_TEMP_D` is back to 0. Encounters: about 2.2% per step, none in the first steps after a map load or a battle. Bag at an inactive streak: Hyper Potion x 1, Ether x 1. The game heals the party on the way in, PP included. The cells around a floor's 32 x 32 look free in the map's memory, but nobody can walk there. An item counts as on the route when it lies at most 3 cells off the shortest way to the exit.

### 7.10 Damage check, save file, PKDAISY table, tutors

**Predicted against actual damage.** Battle scripts run one command per main-loop step, so at 1x with R up the byte at `*gBattlescriptCurrInstr` between frames is the next command: 0x01 accuracy check, 0x04 crit, 0x05 damage, 0x06 type, 0x07 adjust (the random roll), 0x0C HP update. Method: (1) at the action menu, save a state and get the calculator's result with stub calls to `DamageCalc_InitMon` (twice) and `DamageCalc_Move`; reload. (2) Choose the move; check `gBattlerAttacker` and `gCurrentMove`. (3) Before 0x01 write R = 0 (always hits). Before 0x04 write R = 0 for a critical hit or R = 1 for none. (4) At 0x07, before it runs, `gBattleMoveDamage` must equal `max` (or `critMax`). Save a state; 16 times: load, write R = 0 to 15, run one frame, read `gBattleMoveDamage`: each must equal `max(1, max * (100 - R) / 100)` and the smallest must equal `min`. (5) `gMoveResultFlags` & 0x06 matches `effectiveness`; immunity = flags & 0x29. Compare `gBattleMoveDamage`, not HP lost: the calculator does not clip to HP. Each write of R is made with the emulator stopped at the first instruction of the command that draws it (`runto Cmd_accuracycheck` and so on), so a single `prev` is right in and outside the Frontier: no VBlank falls in between. Globals the calculator saves and restores (`src/battle_info_damage.c:59`): `gCurrentMove`, `gBattlerAttacker`, `gBattlerTarget`, `gBattleMovePower`, `gCritMultiplier`, `gLastUsedAbility`, and the attacker's entry in the resource flags (pointer at `*gBattleResources+4`).

**Save file.** 32 sectors of 0x1000 bytes. A sector: 3968 data bytes, id (u16) at 0xFF4, checksum (u16) at 0xFF6, signature `0x08012025` at 0xFF8, counter (u32) at 0xFFC. Slot 1 is sectors 0 to 13, slot 2 is 14 to 27; 28 and 29 Hall of Fame, 30 Trainer Hill, 31 recorded battle. Ids: 0 SaveBlock2 (3884 bytes used), 1 to 4 SaveBlock1 (15752), 5 to 13 PC storage (33744). Checksum: sum of u32 words over the used size of that chunk, then `(sum >> 16) + sum` as u16 (`src/save.c:675`). The sectors rotate: find them by id, never by position. The slot with the higher counter loads. A save with counter c is written to sectors 14 to 27 when c is odd and to 0 to 13 when it is even (`src/save.c:490`), so the two fixtures (counter 1) sit in 14 to 27. A Frontier save rewrites ids 0 to 4 only.

**PKDAISY table.** In ROM, 4-byte aligned, found by searching for the magic (its address changes with every build): `"PKDAISY\0"`, game `"BATTLE_FRONTIER_START"` (24 bytes), version u16 = 1, count u16 = 129, then 129 entries of 32-byte key and u32 address: 4680 bytes. Functions are stored with the THUMB bit clear except `PC.pcFn` and `FLIGHT.spriteDummy`. `meta.ewramEnd` is the end of the last EWRAM symbol; PokeDaisy needs it at or below `0x0203FD00`, which the build does not enforce.

**Tutors' house** (map 26.49, door at (4, 9)): left tutor, stand at (3, 5) facing LEFT (Softboiled 16 BP; Seismic Toss, Dream Eater, Mega Punch 24; Mega Kick, Body Slam, Rock Slide, Counter, Thunder Wave, Swords Dance 48); right tutor, stand at (5, 5) facing RIGHT (Defense Curl 16; Snore, Mud-Slap, Swift, Icy Wind 24; Endure, Psych Up, Ice Punch, ThunderPunch, Fire Punch 48); move relearner, stand at (3, 4) facing UP; move deleter, stand at (5, 4) facing UP. These prices are the expected values [src: `data/maps/BattleFrontier_Lounge7/scripts.inc`]; tests use this list, not the script.

## 8. Tests

Columns: **Setup** is the starting state (section 5.5) and fixtures. **Steps** is what the driver does. **Check** is the pass rule: every listed item must hold. **Cases** is how many parameter sets the row expands to; each case is reported and journaled separately as `ID[case]`. A row with no number has 1.

Totals (counted from the tables below by script; HAR-13 keeps them honest):

| Part | Prefixes | IDs | Cases | P0 IDs (cases) | P1 IDs (cases) | P2 IDs (cases) |
|---|---|---|---|---|---|---|
| 0 harness | HAR | 14 | 18 | 9 (12) | 5 (6) | 0 (0) |
| 1 new game | TTL, NG, PRE, STY, MNU | 35 | 47 | 10 (10) | 17 (28) | 8 (9) |
| 2 options | OPT, TXT, TUT | 21 | 82 | 5 (23) | 12 (34) | 4 (25) |
| 3 boxes, editor | BOX, EDT | 26 | 154 | 5 (11) | 17 (39) | 4 (104) |
| 4 battle tools | INF, CALC, PRV | 38 | 130 | 9 (13) | 24 (102) | 5 (15) |
| 5 speed | SPD, SPX | 65 | 91 | 23 (25) | 40 (64) | 2 (2) |
| 6 facilities A | TWR, DOM, PAL, ARE | 19 | 20 | 7 (7) | 8 (9) | 4 (4) |
| 7 facilities B | FAC, PIK, PYR | 28 | 42 | 10 (20) | 16 (20) | 2 (2) |
| 8 rules | KS, BRN, XFC | 11 | 66 | 3 (21) | 5 (35) | 3 (10) |
| 9 saves | SAV | 13 | 17 | 6 (8) | 5 (7) | 2 (2) |
| 10 table | PKD | 10 | 11 | 4 (5) | 4 (4) | 2 (2) |
| 11 canaries | CAN | 8 | 8 | 8 (8) | 0 (0) | 0 (0) |
| **All** | | **288** | **686** | **99 (163)** | **153 (348)** | **36 (175)** |

Section 9 adds no expected-failure IDs at v1.50. The Part column groups tests; the SPD mapping itself is built in part 0 (section 13).

### 8.1 Part 0: harness (HAR)

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| HAR-01 | Runs with no network | the run itself, inside `unshare -rn` (section 3.4) | Read the interface names from `/proc/net/dev` and each one's flags with the `SIOCGIFFLAGS` ioctl; read `/proc/net/route`. Not `/sys/class/net`: it still shows the host's interfaces inside `unshare -rn`. | No interface has the UP flag (`lo` included) and the route table is empty. SKIP if `unshare` was refused. | P0 | S/q | |
| HAR-02 | No network use in the run path | source | Scan `run.sh`, `lib/`, `tests/`, `drivers/`, `cc-wrap/`, `tools/headless/*.py`, `tools/headless/*.sh` and `tools/pokedaisy/fill_table.py` for the whole words of section 3.4. The test reads the word list from section 3.4 of `docs/4-regression-spec.md`, so no scanned file holds it. | None found | P0 | S/q | |
| HAR-03 | Runner matches the library | built `gbarun` | Start `-i`; `sav_out` after loading the v1.48 fixture | `READY` line shows `mgba=0.10.2`; `mcore` equals the size printed by a probe compiled with the same include path; the written save equals the fixture byte for byte | P0 | R/q | |
| HAR-04 | Same run twice gives the same result | none | Run each case twice in fresh processes: new game to free roam; debug single battle, seed `0x1234ABCD`, 3x; Tower singles first battle from the lobby, by the script `facility_battle('Tower single')` of `battle_speed.py` | SHA-256 of (`gRngValue`, both parties, SB1, SB2 and PC as read through the pointers, frame count) is equal | P0 | R/q | 3 |
| HAR-05 | Results don't depend on `--jobs` | none | Run a fixed sample of 10 cases (NG-01, NG-09, PRE-02, BOX-03, OPT-01[TEXT SPEED], INF-07, CALC-01[physical no STAB], TWR-01, SAV-02, PKD-06) with `--jobs 1 --force` and with `--jobs N --force`, each in its own `--work` folder | Every case is a PASS both times, with the same `key` and the same digest of what the test recorded | P1 | R/f | |
| HAR-06 | Results don't depend on clock or time zone | none | New game to free roam with `rtc` at 2026-01-01 and at 2031-07-15 12:00; then the first with `TZ=Asia/Tokyo` | SB1, SB2 and PC equal except `SB2+0x98` to `0xA7` (clock offset and berry time); with TZ changed, everything equal | P1 | R/f | 2 |
| HAR-07 | Duplicate statics resolve to the right one | `action:single`; `preset-menu` | Read `gBattlerControllerFuncs[0]` at the action menu; move the preset menu cursor | Equals `HandleInputChooseAction@battle_controller_player.o`\|1; `sMenu@menu.o`+2 follows the cursor (1, then 2 after DOWN) | P0 | R/q | 2 |
| HAR-08 | Probe offsets match the source comments | `offsets.json` | Compare with the literals in sections 7.2, 7.3 and 7.7 | All equal; `sizeof` SaveBlock2 0xF2C, SaveBlock1 0x3D88, PokemonStorage 0x83D0, BoxPokemon 80, Pokemon 100 | P0 | S/q | |
| HAR-09 | Protocol behaves as specified | `title` | One command of each kind, plus an unknown symbol, an unknown key, an argument too many, a file that can't be written, a wait that must time out | Replies have the documented form; `ERR` and `TIMEOUT` leave the process usable; frame counter correct | P0 | R/q | |
| HAR-10 | `call` works and leaves no trace | `overworld:vanilla+` | `call FlagGet 60 0x8D2`; `call CheckBagHasItem 60 1 99`; `call FlagGet 60 0x27` | r0 = 1, 1, 0; `gMain.callback1` restored; `gRngValue` differs only by the per-frame draws of the frames run (compare with a control run of the same frame count) | P0 | R/q | |
| HAR-11 | A press after a state load is not lost | `overworld:vanilla+` | Load the state, `press_until` START opens the menu; 20 times | Menu open every time, with at most one retry | P1 | R/q | |
| HAR-12 | An interrupted run resumes | none | In its own `--work` folder: start `--only NG`, kill the runner during the third test, run again | Finished cases are not rerun (journal hit), the killed one is, and the final `results.json` equals an uninterrupted run's except times; all its cases are a PASS | P1 | R/f | |
| HAR-13 | The registry equals this document | source | `run.sh --list` against the ID column of every table in section 8 and 9, for the parts marked built | Same IDs, priorities, tiers and case counts; their sum is the total of section 3.3 | P0 | S/q | |
| HAR-14 | The existing smoke test still passes | none | `bash tools/headless/smoke_newgame.sh` with the compiler wrapper on `PATH` | Exit 0; `ldd` on the runner it built shows no `libmgba.so` | P1 | R/q | |

### 8.2 Part 1: title, new game, presets, styles, menus (TTL, NG, PRE, STY, MNU)

"Free roam" means: `sGlobalScriptContextStatus` == 2, `sLockFieldControls` == 0, `gPlayerPartyCount` == 6 and `cb2` == `CB2_Overworld`. The existing smoke test checks only the last item, which is already true while the guide is still on screen, so it passes even if the menus never complete. NG-01 replaces it as the real check.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| TTL-01 | Banner sprites in place | `title` | Read `gSprites` | One sprite with callback `SpriteCB_VersionBannerLeft` at x 90, y 82 and one with `SpriteCB_VersionBannerRight` at x 154, y 82; right tile number = left + 128 | P1 | R/q | |
| TTL-02 | Banner art is the ROM's | `title` | Read OBJ VRAM at `0x06010000 + 32 * tileNum` (0x2000 bytes) and `gPlttBufferUnfaded+0x200` (64 bytes) | Equal to the LZ77-decompressed `gTitleScreenEmeraldVersionGfx` and to `gTitleScreenEmeraldVersionPal`, both read from the ROM | P1 | R/q | |
| TTL-03 | Banner image geometry | `graphics/title_screen/emerald_version.png` | Decode the PNG in Python | 128 x 64, 8-bit indexed; indices 16 to 21 are used; their bounding box is at least 118 wide and 13 high (v1.43: it measures 123 x 14 at this commit and was 106 x 11 before); its horizontal center is within 1 pixel of that of the bounding box of indices 1 to 15 (v1.44) | P2 | S/q | |
| NG-01 | New game reaches free roam | boot | State-driven: START, NEW GAME, boy, default name, guide, VANILLA+, RECOMMENDED | Free roam within 6000 frames; no `TIMEOUT` on the way | P0 | R/q | |
| NG-02 | Birch's speech is skipped | boot | As NG-01, reading `tasks` every frame from NEW GAME to free roam | Never active: `Task_NewGameBirchSpeech_WaitForSpriteFadeInWelcome`, `_ThisIsAPokemon`, `_MainSpeech`, `_SlidePlatformAway2`, `_AreYouReady`. `Task_NewGameBirchSpeech_ChooseGender` is active within 300 frames of choosing NEW GAME (29 at this commit) | P0 | R/q | |
| NG-03 | Gender and name | boot | boy or girl; default name (START, A) or a typed name `AB` | `SB2+0x08` = 0 or 1; `SB2+0x00` = the typed name, or one of that gender's default names read from the ROM | P1 | R/f | 4 |
| NG-04 | NO at the name check goes back | boot | At `Task_NewGameBirchSpeech_ProcessNameYesNoMenu` press B | `Task_NewGameBirchSpeech_ChooseGender` becomes active again; the flow then completes | P2 | R/f | |
| NG-05 | Story flags | `overworld:vanilla+` | Read the flag bytes | Every (byte, mask) pair in "New game flags", section 7.3, with `SB1+0x137C` & 0x17 == 0x17 for the first one (its badge bit and the second badge byte are NG-06) | P0 | R/q | |
| NG-06 | All eight badges | `overworld:vanilla+` | Read `SB1+0x137C`, `0x137D` | `& 0x80` == 0x80 and `& 0x7F` == 0x7F | P0 | R/q | |
| NG-07 | Pokedex, vars, money | `overworld:vanilla+` | Read | `SB2+0x18..0x1A` = 0, 1, 0xDA; `VAR_NATIONAL_DEX` 0x302; `VAR_HAS_ENTERED_BATTLE_FRONTIER` 1; money 3000 after decrypting | P1 | R/q | |
| NG-08 | Start position | `overworld:vanilla+` | Read `SB1+0`, `SB1+4` | `0x0028001A`, `0x00FF041A` | P0 | R/q | |
| NG-09 | Starting items | `overworld:vanilla+` | Read the five bag pockets, decrypt quantities | Exactly the contents in section 7.5, in order; every other slot has id 0 | P0 | R/q | |
| NG-10 | PC items untouched | `overworld:vanilla+` | Read `SB1+0x498`, 50 slots | Potion x 1 only (no berry overflow) | P2 | R/q | |
| NG-11 | The guide is shown, then the menus | boot | Count presses per section with the text-wait signal; at the guide's last page read `gStringVar4` | `gStringVar4` equals ROM `gText_FrontierGuide` byte for byte; press counts equal those derived from the source; `Task_MapNamePopUpWindow` is inactive before the first menu; menu 116 comes before 114 | P1 | R/q | |
| NG-12 | Menu defaults and B | `preset-menu`, `style-menu:vanilla+` | Read the cursor; DOWN; press B | Preset cursor starts at 1 with maximum 2; style cursor starts at 0 with maximum 7; after B the same menu id is up again with its cursor back at the start (without DOWN nothing shows that B was taken: the style menu is replaced within a frame), the options and `gPlayerPartyCount` (0) unchanged | P1 | R/q | 2 |
| NG-13 | New game over an existing save resets options | v1.48 fixture | CONTINUE; write u16 `0xB699` at `SB2+0x14`, 2 at 0x13, 1 at 0x16, set flags 0x27 to 0x2C; save; `reset` with that save; NEW GAME (row 1), VANILLA+ | Preset table row VANILLA+ holds exactly | P1 | R/f | |
| NG-14 | Running works at once | `overworld:vanilla+` | Walk 4 tiles RIGHT (x 27 to 35 is free on that row; x 23 is solid), then from the same state 4 tiles with B held. If `gObjectEvents` shows a person on the row, wait until it is clear before saving the start state. | The B run takes fewer frames | P2 | R/f | |
| NG-15 | Pokemon of another trainer obey (v1.46) | debug single battle, `gDebugFrontierRules` 0. The fixture's OT is `0x12345678` (`tools/headless/make_party.py:23`), which is also the pinned identity, so before the battle the test writes trainer ID `0x00C0FFEE` and name `OTHER` to SB2 | At the action menu write `gBattlerAttacker` = 0 and `gRngValue` for R = 255 (D3, three times `prev`); `call IsMonDisobedient` | r0 = 0, and `sRandCount` rose exactly as in a control run of the same frame count (the function returns before drawing). With only badge 1 left, r0 is not 0, so the test can see a Pokemon that does not obey | P1 | R/q | |
| NG-16 | HMs work in the field (v1.46) | `overworld:vanilla+`; Fly (move 19) written into party slot 0 with `mon.py` | Party menu, slot 0, choose the FLY entry (an action value at or above `MENU_FIELD_MOVES`) | `cb2` reaches `CB2_OpenFlyMap`, not the missing-badge message | P1 | R/f | |
| NG-17 | All seven facility doors lead to their lobbies | source | Read the warp events in `data/maps/BattleFrontier_OutsideWest/map.json` and `BattleFrontier_OutsideEast/map.json`, and warp 0 of each lobby's `map.json` | West: Pike at (42, 27), Dome (19, 17), Factory (11, 38). East: Tower (16, 14), Arena (39, 29), Palace (45, 56), Pyramid (58, 14). Each goes to its lobby's warp 0, and that warp leads back to the same door. | P1 | S/q | |
| NG-18 | A facility door opens from the start position | `overworld:vanilla+` | `walk_to(11, 39)` with `route.py` on map (26, 4), then one step UP into the Factory door | `SB1+4` == `0x00001F1A` (map 26, 31, entered by warp 0) and the position is (9, 11); no script or person stopped the walk (`sLockFieldControls` stayed 0 on the way) | P1 | R/f | |
| NG-19 | Mew and Deoxys from the PC obey | Debug single battle, `gDebugFrontierRules` 0; party slot 0 is box 8 slot 5 (Mew), then slot 21 (Deoxys), copied in with a stub call of `BoxMonToMon` before the battle starts | At the action menu write `gBattlerAttacker` = 0; `call IsMonDisobedient` | r0 == 0 (BUG-03: it was 1 up to v1.49) | P1 | R/f | 2 |
| NG-20 | A new game has a heal location at the Frontier | `overworld:vanilla+` | none | `SB1+0x1C` (8 bytes) is map 26.14, warp -1, (3, 52): before the Frontier's Pokemon Center (BUG-05). Old saves: SAV-02, SAV-03, SAV-06 | P1 | R/q | |
| PRE-01 | Preset VANILLA, every field | `preset-menu` | Write the opposite of the expected row to all fields (u16 `0x670A`, 0x13 = 2, 0x16 = 1, flag bytes inverted); UP, A | Preset table row 0 holds exactly | P0 | R/q | |
| PRE-02 | Preset VANILLA+, every field | `preset-menu` | Write u16 `0x7601`, 0x13 = 2, 0x16 = 1, `SB1+0x1274` \|= 0x80, `SB1+0x1275` \|= 0x1F; A | Row 1 holds exactly. (The pokes matter: a new game already has these values, so without them the test passes even if the menu did nothing.) | P0 | R/q | |
| PRE-03 | Preset MODERN, every field | `preset-menu` | Write u16 `0x3401`, 0x13 = 2, 0x16 = 1, flag bytes inverted; DOWN, A | Row 2 holds exactly | P0 | R/q | |
| PRE-04 | An out-of-range preset index means VANILLA+ | `overworld:modern` | Write `gSpecialVar_0x8004` = 7; `call ApplySettingsPreset` | Row 1 holds exactly | P2 | R/f | |
| STY-01 | RECOMMENDED party | `style-menu:vanilla+` | A | `gPlayerPartyCount` 6; species as in section 7.5; level byte 50 and met level 50 for all six; party bytes 0 to 79 of slot i equal box 12 slots 0, 1, 2, 7, 8, 9; stats equal the Python stat formula on the decrypted data and ROM base stats; HP == max HP; status 0 | P0 | R/q | |
| STY-02 | The other seven styles | `style-menu:vanilla+` | DOWN n times, A | As STY-01 with that row's species and source box. These seven are built again by the code that made the box's, not copied, so the nickname's bytes after its terminator differ (the game leaves whatever was in memory); all other bytes are equal. | P1 | R/f | 7 |
| STY-03 | The style menu wraps | `style-menu:vanilla+` | UP, A | SAND's party | P2 | R/f | |
| STY-04 | A new game's party may enter at LV 50 (v1.22) | `overworld:vanilla+`, party untouched | The walk, attendant and pick steps of `facility_battle('Tower single')` in `battle_speed.py`, without loading its fixture party (so no part 6 driver is needed) | The battle room map (26, 8) is reached; no "not eligible" branch | P1 | R/f | |
| STY-05 | Style labels and order | ROM | Decode multichoice 114's strings with `text.py` | RECOMMENDED, OFFENSE, STALL, SPEED, TRICK ROOM, RAIN DANCE, SUN, SAND | P2 | S/q | |
| MNU-01 | START menu is the original (v1.42) | `overworld:vanilla+` | Open START | `sNumStartMenuActions` == 8 and `sCurrentStartMenuActions[0..7]` == 0 to 7 (POKEDEX, POKEMON, BAG, POKENAV, player, SAVE, OPTION, EXIT): no GUIDE, no DEBUG | P1 | R/q | |
| MNU-02 | R + START opens the debug menu | `overworld:vanilla+` | Hold R 2 frames, R + START 4 | Task `DebugTask_HandleMenuInput_Main` active; after B it is gone, `sLockFieldControls` 0, position unchanged, and START alone opens the normal menu | P1 | R/q | |
| MNU-03 | START alone, or R alone, does not open it | `overworld:vanilla+` | START; separately hold R 30 frames | Debug task never active | P2 | R/f | 2 |

### 8.3 Part 2: OPTION, INSTANT text, tutors (OPT, TXT, TUT)

Driver: START, move to OPTION by reading `sStartMenuCursorPos`, A, wait for `Task_OptionMenuProcessInput`. "Stored options" = `SB2+0x13`, u16 at 0x14, `SB2+0x16` bit 0, `SB1+0x1274` & 0x80, `SB1+0x1275` & 0x1F.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| OPT-01 | Each row changes its own bit and nothing else | `overworld:vanilla+` | For row r in TEXT SPEED, BATTLE SCENE, BATTLE STYLE, SOUND, BUTTON MODE, L+R INFO, INFO START, DMG PREVIEW, EDIT MENU, FREE TUTORS, FACTORY IVS, FACTORY GLITCH, KEEP STREAK, BATTLE SPEED, R BOOST: DOWN to r (`data[0]` == r), RIGHT, B, wait for `CB2_Overworld` | The row's stored bit changed to the value in section 7.2 or 7.3 (BATTLE SPEED: 2x, bits 0x40 of `SB2+0x15`; R BOOST: bit 0 of `SB2+0x16` set) and every other stored option is unchanged. Reopen: the five flag rows in slots 10 to 13 and 15 read 1 with their flag set; KEEP STREAK's slot 14 reads 0 with its flag set, because ON is its left choice; the other rows show the stored value. LEFT restores the original. | P0 | R/q | 15 |
| OPT-02 | Multi-value rows cycle and wrap | `overworld:vanilla+` (text speed starts at 2, frame at 1) | TEXT SPEED 4 values, BUTTON MODE 3, FRAME 20: RIGHT through all and once more; then write the row to 0 and press LEFT | Stored value after each exit equals (start + presses) modulo the count; LEFT from 0 gives count - 1 | P1 | R/f | 3 |
| OPT-03 | All options survive save and reload | `overworld:vanilla+` | Set every row to a non-default value through the menu; SAVE; `sav_out`; `reset` with it; CONTINUE | `gSaveFileStatus` == 1 at the main menu; stored options equal before and after; `sav.py`, decoding the file by the offsets of sections 7.2 and 7.3, finds the values chosen in the menu | P0 | R/q | |
| OPT-04 | CANCEL saves too | `overworld:vanilla+` | Change BATTLE STYLE; go to CANCEL; A | Stored as with B (there is no way out that discards) | P1 | R/f | |
| OPT-05 | Scrolling | `overworld:vanilla+` | DOWN through all 18 rows, then UP from row 0 | `sScrollTop` is 0 for rows 0 to 6 and 11 at CANCEL; UP from row 0 lands on row 17 | P2 | R/f | |
| OPT-06 | FRAME redraws at once (fix in the next version) | `overworld:vanilla+` | On the FRAME row press RIGHT 20 times; after each, wait 4 frames | VRAM `0x06000800` (0x120 bytes) equals `sWindowFrames[n].tiles` and palette `0x050000E0` (32 bytes) equals `sWindowFrames[n].pal`, both read from the ROM, without reopening the menu | P1 | R/q | 20 |
| OPT-07 | The CANCEL row is drawn | `overworld:vanilla+` | UP from row 0 | The 0x680 bytes of tile data at `0x0600B540` are not all one value, and the tilemap word at `0x0600E884` is `0x13AA` [src: both addresses follow from the window template] | P1 | R/f | |
| OPT-08 | GUIDE panel | `overworld:vanilla+` | Row 16, A; press D-pad keys; then A until it closes | Task `Task_OptionMenuGuide` active; the current character pointer of `sTextPrinters` entry 2 stays inside ROM `gText_FrontierGuide`; D-pad changes nothing; 14 presses close it; then `data[0]` == 16 | P1 | R/q | |
| OPT-09 | OPTION from the title screen | v1.48 fixture, `title` | Main menu row 2; set BATTLE SPEED 3x and R BOOST 2x; B; open again | `SB2+0x15` & 0xC0 == 0x80, `SB2+0x16` & 1 == 1; the second opening shows both (`data[9]` == 2, `sBoost2x` == 1) | P1 | R/f | |
| OPT-10 | A stray text speed does not break text | `overworld:vanilla+` | Write text speed 5; `call GetPlayerTextSpeedDelay`; open and leave OPTION | The call returns MID's delay (read `sTextSpeedFrameDelays[1]` from the ROM) and stores 1; no hang | P2 | R/f | |
| OPT-11 | Every row shows its own label | `overworld:vanilla+` | Read the label of each row from the pixels of its window: rows 0 to 15 from `WIN_OPTIONS`, GUIDE and CANCEL from `WIN_BOTTOM` | The 18 labels in the order of `docs/3-technical.md` (a row at y 256 or lower would be drawn over the first ones, because text is placed with a u8 y) | P1 | R/q | |
| TXT-01 | INSTANT prints a page at once | `overworld:vanilla+`, text speed 3, standing at a sign whose text is one page (a second page would animate a down arrow into the window's tiles, `src/text.c:831`) | Talk; read `sTextPrinters` entry 0 at each pass of the game's loop (each call of `RunTasks`) | All the text is drawn in one pass, where FAST needs one for each character; the window's tile data then equals the tile data of the same page printed at FAST and left to finish, and is in VRAM. Passes, not frames: the first two only draw the box, and drawing the Factory sign's 58 characters in one go keeps the CPU busy for about two and a half frames, so the page is there 4 frames after the printer starts (59 at FAST) | P0 | R/q | |
| TXT-02 | INSTANT keeps page breaks | `preset-menu` path with text speed 3 | Run the guide | The same 14 presses are needed as at FAST | P1 | R/f | |
| TXT-03 | INSTANT in battle changes no result | debug single battle, seed `0x1234ABCD`, 1x | `autobattle` at FAST and at INSTANT, `gRngValue` written at `BattleMainCB2` | Same result hash (as `battle_speed.py` builds it) and same menu hashes, after dropping the lines that start with `message` from both, as `battle_speed.py:252` does (whether a message is seen mid-print is chance) | P1 | R/f | |
| TXT-04 | INSTANT prints battle messages at once | `action:single`, 1x; text speed 3, and FAST as the control | Choose a move; read `sTextPrinters` entry 0 (`B_WIN_MSG`) every frame through the turn | At INSTANT, each time the printer becomes active it is inactive or waiting at most 2 frames later; at FAST at least one message takes more than 2 frames (`src/battle_message.c:3014`, `src/text.c:360`) | P1 | R/q | |
| TUT-01 | Free tutors teach for nothing | Lounge 7, flag 0x29 clear, BP 0, one-move Swampert fixture | Left tutor: Mega Punch. Right tutor: Mud-Slap. | The move id is in the Pokemon's moves; BP still 0 | P0 | R/q | 2 |
| TUT-02 | All 20 tutor moves | as TUT-01, with a learner chosen per move from the ROM's tutor learnsets | Each list entry | Right move learned, BP unchanged | P2 | R/f | 20 |
| TUT-03 | FREE TUTORS off charges BP | flag 0x29 set | For each tutor: BP = price, learn; BP = price - 1, try | First: learned and BP 0. Second: not learned, BP unchanged. | P0 | R/q | 4 |
| TUT-04 | Cancelling costs nothing | flag 0x29 set, BP 99 | Cancel at YES/NO; at the party menu; at "replace a move?" | BP 99 and moves unchanged | P2 | R/f | 3 |
| TUT-05 | Move relearner is free | Pokemon that has forgotten a level-up move | Talk, pick the Pokemon and the move | `CB2_MoveRelearnerMain` reached with no item in the bag; the move is learned | P1 | R/f | |
| TUT-06 | Move deleter | two-move fixture, then one-move | Delete move 1; try on the one-move Pokemon | Move gone and the gap closed; the only move is refused | P1 | R/f | 2 |

### 8.4 Part 3: PC boxes and the editor (BOX, EDT)

"Baked data" means `sBakedBoxMons` and `sBakedBoxSlots` parsed from `src/data/preset_boxes.h` and decrypted in Python with OT ID `0x8AAE56E6`. It is the expected value for the boxes, read from source, not from a run.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| BOX-01 | Baked data is well formed | source | Parse and decrypt | 225 entries; (box, slot) pairs unique and as the box layout in section 7.5; every checksum valid; 83 shiny and 142 not; per-Pokemon constants of section 7.5 | P1 | S/q | |
| BOX-02 | Baked data matches the filler tables | source | Compile the `Fill*` functions of `src/preset_parties.c` on the PC against stub headers that log each created Pokemon | Species, level, nature, item, moves, EVs, shininess, Hidden Power type equal the baked data for all 225 (a stale bake fails here) | P2 | S/f | |
| BOX-03 | All 225 box Pokemon are right after a new game | `overworld:vanilla+` | Read the 14 used boxes | Each occupied slot: checksum valid, flags byte 0x02, OT ID == u32 at `SB2+0x0A`, OT name == player name, OT gender == `SB2+0x08`; species, item, experience, moves, PP, EVs, IVs, ability bit, met data and nature equal the baked data; shiny exactly where the baked one is. The other 195 slots are zero; `PC+0` == 0. | P0 | R/q | |
| BOX-04 | Box names and wallpapers | `overworld:vanilla+` | Read `PC+0x8344`, `PC+0x83C2` | The 14 names of section 7.5 (compared up to the terminator); wallpaper of box b == b % 4 | P1 | R/q | |
| BOX-05 | Re-keying holds for ordinary trainer IDs | `style-menu:vanilla+` | Write the trainer ID: `0x8AAE56E6`, `0x00000100`, `0x12345678`, `0xD32A8F23` (none of them reaches the fallback or changes a gender [sim]; `0x00000000` would make 60 more Pokemon shiny); A | As BOX-03, and for each shiny one the gender is the baked one | P1 | R/f | 4 |
| BOX-06 | A girl's boxes carry her gender and name | `style-menu:vanilla+`, gender 1 and name `MAY` written | A | OT gender bit 1 and OT name `MAY` in all 225 | P1 | R/f | |
| BOX-07 | PC screen works on the boxes | `overworld:vanilla+` | Debug menu, Access PC: deposit party slot 5, withdraw box 0 slot 0 | `cb2` reaches `CB2_PokeStorage`; the 80 bytes move unchanged; no slot has the bad egg bit | P1 | R/f | |
| BOX-08 | Boxes survive save and reload | `overworld:vanilla+` | SAVE, `sav_out`, `reset`, CONTINUE | The 33744 storage bytes are equal in RAM before and after, and equal to what `sav.py` reads from sectors 5 to 13 | P0 | R/q | |
| BOX-09 | Boxes fill without a wait (v1.38) | `style-menu:vanilla+` | A; count frames to free roam | Under 600 frames (the old path took about 20 seconds; now 33 frames for an ordinary trainer ID) | P1 | R/q | |
| BOX-10 | Shiny box Pokemon stay shiny for every trainer ID | (a) source; (b) `style-menu:vanilla+` | (a) Take `GetShinyPersonalityForOtId` out of `src/preset_parties.c`, compile it for the PC, run it for all 65,536 values of `otHi ^ otLo` over the 83 shiny baked personalities. (b) BOX-05's steps with trainer ID `0xFFFE0000`, free roam within 600 frames | (a) Every result is shiny and has the nature and the low byte (the gender) of the baked one. (b) As BOX-05, all 83 shiny (BUG-01: up to v1.49 this ID lost all 83 and took 9,677 frames) | P1 | R/f | 2 |
| BOX-11 | Re-keyed shiny Pokemon keep their gender | `style-menu:vanilla+` | BOX-05's steps with trainer ID `0x00003F43` | As BOX-05 (BUG-02: this ID changed six genders up to v1.49) | P1 | R/f | |
| EDT-01 | EDIT opens from the party menu and B leaves | `overworld:vanilla+` | START, POKEMON, A on slot 0, find EDIT in the action list, A; then B | The action list holds `MENU_EDIT`; `cb2` == `CB2_Editor`; `sEd` not NULL, `cursor` == 1; after B the party's 600 bytes are unchanged, `sEd` is NULL and the heap's free total is as before | P0 | R/q | |
| EDT-02 | EDIT from the PC | `overworld:vanilla+` | Access PC, A on box 0 slot 0, EDIT; raise the level by 1; START | Task `Task_EditMon` ran; the box slot's experience is the new level's; other slots unchanged | P1 | R/f | |
| EDT-03 | Save prompt | editor on party slot 0, level changed | B then A; B then SELECT; B then B; START | Saved; unchanged; still in the editor (`state` back to 0); saved | P1 | R/f | 4 |
| EDT-04 | Nature, gender and shiny change only the personality | editor on three species: 50% female, 12.5% female, genderless | Change nature; toggle shiny; toggle gender where the species allows | All four decrypted substructs byte-equal to before; checksum valid; OT ID same; `personality % 25` is the chosen nature; shiny formula true or false as chosen; a toggled gender is the other one; the two traits not changed keep their value; stats words equal the Python formula. A fixed gender is refused (bytes unchanged). Cases: each of the three species x [nature and shiny], [gender]. | P0 | R/q | 6 |
| EDT-05 | Every nature with shiny and gender | as EDT-04 | All 25 natures x shiny on/off x 2 genders on the 12.5% species | Same checks. A silent failure to find a personality is a FAIL. | P2 | R/f | 100 |
| EDT-06 | Number fields keep their limits | editor | IV to 0 and 31 and past; all EVs to 0, HP to 255, Attack to 200, then Defense raised past its end; level 1 and 100; friendship 0 and 255. Each limit is reached with L and R, which jump to it (R on an EV stops at 252), then pushed with the D-pad. Friendship reaches 255 with R alone (BUG-07: it stopped at 252 up to v1.49) | IV in 0..31; Defense stops at 55 with the total at 510 (255 + 255 alone never meets the cap); experience equals the growth table's value for the level; stats equal the Python formula | P1 | R/f | 4 |
| EDT-07 | Species change | editor, a Pokemon with a default name and one with a custom name | Pick another species from the list | Level kept, experience from the new growth curve, default nickname follows, custom nickname stays | P1 | R/f | 2 |
| EDT-08 | Moves | editor; the first move's base PP differs from that of the move picked | Pick a move from the learnable list; choose `-`; choose a move already known | New move with PP = base + base * 20 * ups / 100 (integer) for that slot's PP Ups, which stay (`src/pokemon_editor.c:873`); cleared and packed, and `-` is not offered for the last move; slots swap and PP and PP Ups travel with the move | P1 | R/f | 3 |
| EDT-09 | Max IVs and Hidden Power type | editor | MAX IV; then each of 4 Hidden Power types | All IVs 31; then the type computed from the IVs is the chosen one and every IV is 30 or 31 | P1 | R/f | 5 |
| EDT-10 | EDIT MENU off hides EDIT | `overworld:vanilla+`, flag 0x28 set | Party menu action list; PC action list | No EDIT in either | P0 | R/q | 2 |
| EDT-11 | No EDIT in the Pyramid or Pike (unit) | `overworld:vanilla+` | Write the Pyramid floor's, then the Pike's layout id to `gMapHeader+0x12`; open the party menu | No EDIT in the list. (The real maps are checked in PIK-05 and PYR-09.) | P1 | R/f | 2 |
| EDT-12 | An edit survives save and reload | editor, nature and one move changed, saved | SAVE, `sav_out`, `reset`, CONTINUE | `sav.py` and RAM both show the edited Pokemon | P1 | R/f | |
| EDT-13 | Debug menu entries open the editor | `overworld:vanilla+` | Debug menu: party edit; give Pokemon (new), START | `CB2_Editor` reached; the new Pokemon is added to the PC when the party is full | P2 | R/f | 2 |
| EDT-14 | L and R move to the next Pokemon | editor on slot 0 | R; L; exit | `slot` 1, then 0; `gLastViewedMonIndex` is the last slot shown | P2 | R/f | |
| EDT-15 | The other cells: ability, item, ball, nickname, PP Ups | editor on a two-ability Pokemon whose first move has 0 PP Ups | One case per cell (`src/pokemon_editor.c:101` to `:117`): A on ABILITY; another ITEM from the list; another BALL; a new name typed at NICK; A on PP1. Then save. | Only that decrypted field changed: the ability bit; the item; the ball; the nickname bytes; move 1's PP Ups 1 with its PP at the new maximum. Every other decrypted byte, the personality and the OT ID are as before; checksum valid; stats equal the Python formula. | P1 | R/f | 5 |

### 8.5 Part 4: L+R info screen, damage calculator, HP-bar preview (INF, CALC, PRV)

The existing `info screen and damage preview` case compares pictures between speeds only. A screen that is wrong at every speed passes it. The rows below are absolute. INF-16 to INF-19 use the party files `calc_yours.txt` and `calc_foes.txt` with IVs, EVs and PP added by the tests. The CALC and PRV tests build their Pokemon from their own tables with `make_party.py` (`drivers/calculator.py`), next to the case that needs them. "Unchanged set" = `gBattleMons`, `gPlayerParty`, `gEnemyParty`, `gDisableStructs`, `gStatuses3`, `gSideStatuses`, `gSideTimers`, `gWishFutureKnock`, `gProtectStructs`, `gSpecialStatuses`, `gBattleWeather`, `gBattleTypeFlags`, `gHitMarker`, `gMoveResultFlags`, `gBattleMoveDamage`, `gCurrentMove`, `gBattlerAttacker`, `gBattlerTarget`, `gCritMultiplier`, `gBattleMovePower`, `gLastUsedAbility`, `gBattleCommunication`, `gBattleControllerExecFlags`, `gBattlerPartyIndexes`, `gAbsentBattlerFlags`, `gActionSelectionCursor`, `gMoveSelectionCursor`, `sBattleRecords`, `gRngValue`, `gRng2Value`, `sRandCount`. Allowed to change: `gBattlerInMenuId`, `gMultiUsePlayerCursor`, sprites, string buffers, `gMain`.

**Reading the screen's text.** The screen keeps no numbers in RAM: it prints them with `FONT_SMALL` into window pixel buffers (`src/battle_info_screen.c:913`). `text.py` gets `read_window(window, x0, y, x1)`: it reads the row band from `gWindows[window].tileData` and matches the glyph bitmaps of `gFontSmallLatinGlyphs` with the widths of `gFontSmallLatinGlyphWidths`, both read from the ROM, left to right, and returns the string. Positions come from the layout constants in the source (`COL_STAT`, `COL_IV`, `COL_EV`, `DMG_COL_DMG`, `LINE_HEIGHT`). Fallback if matching proves unreliable: render the expected string in Python from the same ROM glyphs and compare the band's pixels. Either way the expected text comes from `mon.py` and from stub calls, never from a stored picture.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| INF-01 | Opens on the foe and closes | `action:single` | Hold L+R 4 frames; wait for `CB2_BattleInfo` and no fade; B | `sInfo` not NULL, `inBattle` 1, `side` 0, the shown slot is `gBattlerPartyIndexes[1]`; after B `cb2` returns to `BattleMainCB2` and the controller is `HandleInputChooseAction` again; `sInfo` NULL | P0 | R/q | |
| INF-02 | Opens from the move menu | `action:single`, A | L+R; B | Returns to `HandleInputChooseMove` with the same `gMoveSelectionCursor` | P1 | R/q | |
| INF-03 | INFO START = YOURS | `action:single` and `action:double` on battler 2's menu, `SB2+0x15` \|= 0x20 | L+R | `side` 1 and the shown slot is `gBattlerPartyIndexes[gBattlerInMenuId]` | P1 | R/f | 2 |
| INF-04 | Controls | `action:double`, screen open | D-pad through one side and past the end; L; R; SELECT; A; SELECT; START | `cursor[side]` cycles with wrap over `count[side]`; L, R and SELECT flip `side`; A sets `damageView`; SELECT in the damage view moves `cursor[side ^ 1]`; in the stats view `targetIconId` is 64, in the damage view it is a sprite whose image pointer (`gSprites` +0x0C) is `gMonIconTable[species]` of the target, and after SELECT that of the next target (v1.34, `src/battle_info_screen.c:1438`); START closes | P1 | R/f | |
| INF-05 | The view is remembered | `action:single` | Open, A, close, open | `damageView` 1 on the second opening | P2 | R/f | |
| INF-06 | Header names (v1.35) | debug single, debug multi (two opponents), Tower singles first battle (script `facility_battle('Tower single')`) | Open; read `titles` and decode. In the debug battles write two trainers of `gTrainers` to `gTrainerBattleOpponent_A` and `_B` first: the debug menu's have no names | `titles[1]` is the player's name; `titles[0]` is the trainer's class and name, or both names joined with `&` for two opponents | P1 | R/f | 3 |
| INF-07 | Opening changes nothing in the battle | `action:double`, wait 60 frames | Dump the unchanged set; open, both sides, both views, three targets, close; wait for the controller; dump again. Control run: the same frames with no keys. | The two dumps are equal, and equal to the control run's, for all 31 pieces, `gLastUsedAbility` among them (BUG-08) | P0 | R/q | |
| INF-08 | A whole battle is the same with the screen opened every turn | debug single, seed `0x1234ABCD` | `autobattle` plain and `autobattle ... info` | Result hash, cries and `sBattleRecords` equal | P0 | R/q | |
| INF-09 | No memory leak | `action:single` | Sum the free blocks of `gHeap`; open and close 20 times; sum again | Equal | P1 | R/f | |
| INF-10 | The battle screen comes back intact | debug single, stopped where its first action menu takes over | Take a screenshot hash 40 frames after the controller is ready. Open and close once; `hashpal` and `hashvram` 40 frames after the controller returns. Open, close and hash again at the same offset. | The two hashes after closing are equal (`ReshowBattleScreen` zero-fills VRAM, `src/reshow_battle_screen.c:66`, so the state before the first opening is not comparable byte for byte); the screenshot after closing equals the one from before (confirmed) | P1 | R/f | |
| INF-11 | L+R INFO off | `action:single`, flag 0x27 set | Hold L+R 30 frames at the action menu, then at the move menu | `cb2` stays `BattleMainCB2`; `sInfo` stays NULL | P0 | R/q | 2 |
| INF-12 | Off in recorded and link battles | `action:single` | Set bit 0x01 of `gBattleTypeFlags+3` (recorded), hold L+R, restore; the same with bit 0x02 of `gBattleTypeFlags` (link) | Nothing opens | P1 | R/f | 2 |
| INF-13 | L=A mode | `action:single`, `SB2+0x13` = 2 | (a) L, R three frames later. (b) L held alone. (c) L for 2 frames then released. (d) R held, then L. (e) as (a) at the move menu. (f) as (b) at battle speed 3x. | (a), (d), (e): the screen opens and no action or move was chosen. (b), (f): nothing is chosen in the 4 frames after the press, the held-back A acts on the fifth, and the move menu follows within 10 frames (`src/battle_info_screen.c:360`). (c): the move menu opens at release. | P1 | R/f | 6 |
| INF-14 | L in the screen under L=A | as INF-13, screen open | L | `side` flips and `damageView` stays (L is not A here) | P1 | R/f | |
| INF-15 | Works while R boosts | `action:single`, 1x, R BOOST 3x, R held (at 3x with boost 3x no boost is on offer, `src/battle_speed.c:139`) | New press of L; B with R still held | Opens and closes; afterwards the menu is the same one and the HOLD R cell `0x0600C4EA` reads 0x0F | P1 | R/f | |
| INF-16 | Screen text (pixel hash) | `action:single`, calc fixture | Open the stats view and the damage view | Hash of the text region equals the blessed hash (`run.sh --bless`, after a person has looked at the picture once). While no hash is blessed the test is SKIP ("no reference yet"). This is the one exception to D10, kept only to notice layout changes; the content is INF-17 to INF-19. | P2 | R/f | 2 |
| INF-17 | Stats view shows the right numbers | `action:single`, calc fixture with mixed IVs and EVs; distinct values written to `gBattleMons[0..1]`+0x18 (8 stage bytes each, 6 = neutral) | Open on the foe; `read_window` the six stat rows with their stage column, the accuracy and evasion stages, and the EV total; L; read again | For both sides each row's stat, IV and EV equal `mon.py`'s values for the shown Pokemon in the screen's stat order (stats from the party struct, for the active one too), each stage equals the written byte minus 6 (`+n`, `-n` or 0), and the total is the EV sum (`src/battle_info_screen.c:1175`) | P0 | R/q | |
| INF-18 | Damage view shows the calculator's numbers for the right pair | `action:double`, calc fixture whose two foes differ in Defense | Open on your side, A; read the four move rows; SELECT; read again | Each row's damage text equals the percent range built in Python (low = min * 100 / maxHP rounded down, high rounded up, capped at 999, one number when equal: `src/battle_info_screen.c:1306`) from a stub call to `DamageCalc_Move` for the shown attacker and the current target; or the word for its `kind`. The two targets give different rows. Cases: [first target], [after SELECT]. | P1 | R/q | 2 |
| INF-19 | Left panel shows the right Pokemon | as INF-17, with paralysis (0x40) written to `gBattleMons[1]`+0x4C | `read_window` the left panel's rows | Species name, level, nature, ability, item, HP numbers, status word (PAR on the foe, none on yours) and the four move names with current and maximum PP equal the ROM's names and `mon.py`'s values for the shown Pokemon (`src/battle_info_screen.c:1024`) | P1 | R/f | |
| CALC-01 | Predicted damage equals real damage: basics | fixtures, each with a maximum of at least 100 so a 1 percent change of the roll shows: physical no STAB; special STAB; a critical hit with the target at +2 Defense; rain with a Water move | Method of section 7.10 | Steps (4) and (5) hold: maximum, all 16 rolls, minimum, effectiveness | P0 | R/q | 4 |
| CALC-02 | The same for modifiers | Choice Band; burn; Guts with burn; Huge Power; Reflect; Light Screen; +2 Attack; -2 Attack with a critical hit; sun with a Fire move; sun with a Water move; Cloud Nine in rain; Thick Fat | as CALC-01 | as CALC-01 | P1 | R/f | 12 |
| CALC-03 | Badge boost only where the game gives it | debug single with `gDebugFrontierRules` 0; Tower singles first battle (script `facility_battle('Tower single')` of `battle_speed.py`) | as CALC-01 | Holds in both. (The debug battle is not a Frontier battle, so the eight badges add 10 percent on the player's side; the Tower battle must not.) | P1 | R/f | 2 |
| CALC-04 | Type chart | 4x; 1/4x; immune by type; Levitate; Foresight on a Ghost; Wonder Guard; Struggle | calculator, then the real move | `effectiveness` and `kind` agree with `gMoveResultFlags`; damage as CALC-01 where it hits | P1 | R/f | 7 |
| CALC-05 | Moves whose power is set by script | Hidden Power (two IV sets); Return at friendship 0 and 255; Frustration; Flail at 3 HP bands; Eruption at half HP; Low Kick at 3 weights; Weather Ball in sun, rain, hail; Facade with a status; SmellingSalt on paralysis; Rollout turn 2 after Defense Curl; Fury Cutter on its third use; Stomp on Minimize; Earthquake on Dig; Surf on Dive | as CALC-01 | as CALC-01 | P1 | R/f | 22 |
| CALC-06 | Fixed damage and one-hit KOs | Seismic Toss; Sonic Boom; Dragon Rage; Super Fang; Endeavor; Psywave; Fissure on a lower level; Fissure on Sturdy | calculator, then the real move | Exact value, or the range for Psywave; `kind` OHKO; `kind` FAILS on Sturdy | P1 | R/f | 8 |
| CALC-07 | Result kinds | STATUS (Toxic); IMMUNE by Volt Absorb, Water Absorb, Flash Fire, Soundproof; FAILS by Damp, Dream Eater on an awake target, Snore awake, Spit Up with no Stockpile; VARIES for Counter, Mirror Coat, Bide | calculator, then the real move | `kind` as listed; where the real move is used, the target's HP does not fall for IMMUNE and FAILS | P1 | R/f | 12 |
| CALC-08 | Multi-hit moves | Fury Swipes; Double Kick; Twineedle; Triple Kick; Beat Up | calculator, then the real move | `minHits`, `maxHits` as the move's; R = 1 is written before every 0x04 (no critical hit). Fury Swipes, Double Kick, Twineedle: every real hit lies within [min / minHits, max / maxHits]. Triple Kick and Beat Up, whose hits differ: the sum of all hits. For all five, the fewest hits at R = 15 add up to `min` and the most hits at R = 0 to `max`. | P2 | R/f | 5 |
| CALC-09 | Bench Pokemon and doubles | attacker on the bench; defender on the bench; a spread move with two foes and with one | calculator for the bench Pokemon, then switch it in for real and use the move | Equal after switching in; spread damage halved with two targets and full with one | P2 | R/f | 4 |
| CALC-10 | The calculator leaves no trace | `action:single` | Write distinct legal values to the seven saved globals of section 7.10; stub-call the calculator for 12 moves, one of them into an absorbing ability (Thunderbolt into Volt Absorb), which sets `gLastUsedAbility` inside the calculator; read back | All seven as written; `gRngValue`, `gRng2Value` unchanged except per-frame draws (use `gDebugFrontierRules` 1 so there are none); `sRandCount` unchanged | P0 | R/q | |
| CALC-11 | Brick Break through Reflect: predicted equals real | Foe side has Reflect | Brick Break; method of section 7.10 | Reflect is up, and the damage before the roll is the predicted maximum (BUG-04: half of it was predicted up to v1.49) | P1 | R/f | |
| PRV-01 | Forecast numbers are the calculator's | `action:single`, A, cursor on a damaging move; the fixture gives px(hp - min) != px(hp - max) and at least 2 pixels of damage (smaller hits are widened, `src/battle_damage_preview.c:191`) | Wait for `sForecastDrawn` == 1; read `sBars[target]`; stub-call the calculator | `active` 1; `sMove` is the highlighted move; `afterMin` == px(hp - min), `afterMax` == px(hp - max), clipped at 0; `afterMax <= afterMin <= now` | P0 | R/q | |
| PRV-02 | Forecast pixels | as PRV-01 | Read the bar's 6 tiles while `sForecastDrawn` is 1 and while it is 0 | Drawn: pixels [afterMax, afterMin) have the roll colors and [afterMin, now) the empty colors. Not drawn: tiles equal `saved`. The cycle is 40 frames drawn, 20 plain. | P1 | R/f | |
| PRV-03 | Not shown when there is nothing to show | status move; immune target; a move that fails; Counter; HP numbers mode in a double | Highlight the move, wait 80 frames. HP numbers case: START (it swaps only your side's bars to numbers, `src/battle_interface.c:1384`), highlight Earthquake. | First four: `active` 0 for every bar and the bar tiles never change. HP numbers: `sBars[partner].active` is 0 and its tiles don't change, while both foes' bars are active. | P1 | R/f | 5 |
| PRV-04 | DMG PREVIEW off | `action:single`, `SB2+0x15` \|= 0x10 | Highlight each move, 120 frames | No bar active; bar tiles never change | P0 | R/q | |
| PRV-05 | Targets in doubles | `action:double` | Highlight a both-foes move; Earthquake; a single-target move and open the target menu | Both foes active; both foes and the partner; only the selected target | P1 | R/f | 3 |
| PRV-06 | Every way out restores the bar | `action:single` and `action:double` | Leave by A, B, L+R, SELECT (move swap), and target-menu A and B | `sShown` 0 and the bar tiles equal those before the menu, watched in each frame: after B in the target menu the move menu starts a new forecast one frame later | P1 | R/f | 6 |
| PRV-07 | Clipping | False Swipe on a 1-hit target; an OHKO move; a move that does under one pixel | as PRV-01 | `afterMin` at least px(1); both ends 0; one pale pixel | P2 | R/f | 3 |
| PRV-08 | Moving the cursor changes nothing in the battle | `action:single`, A | Move through all four moves twice | Unchanged set equal before and after | P1 | R/f | |

Known differences between calculator and game that are **not** tests (they can't be known at the menu, [src]): Revenge doubling after being hit, Pursuit on a switch, Focus Band, Endure, Substitute, Beat Up's critical hits, and a bench attacker's entry effects (its own weather, Intimidate). Brick Break through Reflect can be known: CALC-11.

### 8.6 Part 5: battle speed and hold R (SPD, SPX)

The 50 existing cases keep their code and names. The runner maps each printed name to an ID:

| ID | Name as printed | Pri | ID | Name as printed | Pri |
|---|---|---|---|---|---|
| SPD-01 | `harness repeats` | P0 | SPD-26 | `option row` | P0 |
| SPD-02 | `single 1234abcd` | P0 | SPD-27 | `setting survives save and reload` | P0 |
| SPD-03 | `single 00c0ffee` | P1 | SPD-28 | `R BOOST row` | P0 |
| SPD-04 | `single 5eed0001` | P1 | SPD-29 | `prompt at 1x, boost 3x` | P1 |
| SPD-05 | `single 0badf00d` | P1 | SPD-30 | `prompt at 1x, boost 2x` | P1 |
| SPD-06 | `single 7e57ab1e` | P1 | SPD-31 | `prompt at 2x, boost 3x` | P1 |
| SPD-07 | `double 1234abcd` | P0 | SPD-32 | `prompt at 2x, boost 2x` | P1 |
| SPD-08 | `double 00c0ffee` | P1 | SPD-33 | `prompt at 3x, boost 3x` | P1 |
| SPD-09 | `double 5eed0001` | P1 | SPD-34 | `holding R in a battle` | P0 |
| SPD-10 | `double 0badf00d` | P1 | SPD-35 | `transition and intro slide` | P1 |
| SPD-11 | `double 7e57ab1e` | P1 | SPD-36 | `save from v1.46-gcc` | P0 |
| SPD-12 | `multi 1234abcd` | P0 | SPD-37 | `save from v1.48` | P0 |
| SPD-13 | `multi 00c0ffee` | P1 | SPD-38 | `preset VANILLA` | P0 |
| SPD-14 | `multi 5eed0001` | P1 | SPD-39 | `preset VANILLA+` | P0 |
| SPD-15 | `multi 0badf00d` | P1 | SPD-40 | `preset MODERN` | P0 |
| SPD-16 | `multi 7e57ab1e` | P1 | SPD-41 | `buttons at 1x` | P0 |
| SPD-17 | `sound 1234abcd` | P0 | SPD-42 | `buttons at 2x` | P0 |
| SPD-18 | `sound 00c0ffee` | P1 | SPD-43 | `buttons at 3x` | P0 |
| SPD-19 | `sound 5eed0001` | P1 | SPD-44 | `info screen and damage preview` | P1 |
| SPD-20 | `sound 0badf00d` | P1 | SPD-45 | `Battle Tower single` | P0 |
| SPD-21 | `sound 7e57ab1e` | P1 | SPD-46 | `Battle Tower multi` | P0 |
| SPD-22 | `INSTANT text, single 1234abcd` | P1 | SPD-47 | `Battle Arena` | P0 |
| SPD-23 | `INSTANT text, double 1234abcd` | P1 | SPD-48 | `Battle Palace` | P0 |
| SPD-24 | `INSTANT text, multi 1234abcd` | P1 | SPD-49 | `recorded battles` | P1 |
| SPD-25 | `INSTANT text, sound 1234abcd` | P1 | SPD-50 | `battles outside the Frontier` | P0 |

Setup, steps and checks are those in `tools/headless/battle_speed.py` and its README. All are tier `R/q`, one case each. They run as one `battle_speed.py` process, so the journal's rerun unit for SPD is the whole set; the report is still per case. The runner adds one check of its own to SPD-01: `ldd` on the runner that `battle_speed.py` built shows no `libmgba.so` (section 4). A name that is printed but not in this table, or the reverse, is an ERROR. These cases mostly compare 2x and 3x **against 1x**. The SPX rows add absolute checks and the paths they miss.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| SPX-01 | The 50 cases on the statistics ROM | stats ROM | `battle_speed.py pokeemerald_modern_stats.gba` | 50 of 50, including its dropped-frame limits | P1 | T/f | |
| SPX-02 | Steps per frame are what the setting says | stats ROM, debug single, seed 1 | Play at 1x, 2x, 3x; read `gBattleSpeedStats` | `stepsHist` (+0x0C): 1x has [2] == [3] == 0; 2x has [2] > 0 and [3] == 0; 3x has [3] > 0. `lostStarts` (+0x6E) at 2x and at 3x is not above its value at 1x (two sounds in one frame count even at 1x, `src/m4a.c:632`). | P0 | T/q | 3 |
| SPX-03 | Not eligible means not counted | stats ROM | A debug battle with `gDebugFrontierRules` 0 at 3x; a recorded playback at 3x, with zeros written over the 0x72 bytes of `gBattleSpeedStats` at the playback's first `BattleMainCB2` frame (the battle that made the recording counted) | `frames` (+0x00) == 0 in both | P1 | T/f | 2 |
| SPX-04 | R gives the larger of the two speeds | debug single, seed 1, R held from the first frame; base 1x, 2x, 3x by boost 2x, 3x | `autobattle ... keys=R` | Result hash equals the 1x run's; frames at most 0.80 of 1x when the effective speed is 2x and 0.75 when 3x; on the stats ROM the highest non-zero `stepsHist` index equals max(base, boost) | P1 | R+T/f | 6 |
| SPX-05 | Pressing and releasing R mid-battle | debug double, seed 2, 1x | `autobattle ... keys=R/97` | Result hash, cries and menu hashes equal the plain 1x run's | P1 | R/f | |
| SPX-06 | R in L=A mode | debug single, `SB2+0x13` = 2, 1x | The whole battle by hand with L as the button that confirms and R held outside the menus. At the first action menu and at the first move menu L is pressed while R is still held; to choose, R is let go first (`docs/1-overview.md` tells the player to). The same choices again with A, without L=A and without R | L with R held is L+R: the info screen opens, B closes it, and the menu's cursor, choice and random numbers are as before. With R let go, one L chooses. L answers a message while R is held, and no screen opens then. The result equals the battle with A; the frames outside the menus are at most 0.75 of its | P1 | R/f | |
| SPX-07 | R does nothing where speed is off | debug battle with `gDebugFrontierRules` 0; recorded playback | With and without R held | Frame count and result identical | P1 | R/f | 2 |
| SPX-08 | A stored speed of 3 runs at 1x in battle | debug single, `SB2+0x15` \|= 0xC0 | `autobattle` | Frame count and result identical to 1x | P1 | R/f | |
| SPX-09 | HOLD R prompt: all seven cells and the art | debug single at 1x and 2x with boost 3x and 2x where the prompt shows | Idle and with R held, read 7 tilemap words from `0x0600C4EA` and the tiles at `0x06000C00` (0x380 bytes) | Low bytes are base + 0..6 with base 0x60 (2x), 0x67 (2x held), 0x6E (3x), 0x75 (3x held); the tile data equals ROM `sBoostPromptGfx` | P1 | R/q | 3 |
| SPX-10 | No prompt when R would not help | 3x with boost 2x; 3x with boost 3x; non-Frontier battle; recorded playback | Wait 200 frames in a message | All 7 cells read 0x0F | P1 | R/f | 4 |
| SPX-11 | Every Frontier transition works at speed | Tower lobby reached with the `facility_battle('Tower single')` script of `battle_speed.py`, stopped before the battle room | Stop at the first instruction of `GetSpecialBattleTransition` (`runto`) and write `gRngValue` there, so that each of the 12 entries of `sBattleTransitionTable_BattleFrontier` is chosen in turn (one draw: no VBlank falls between); enter the battle at 1x and at 3x, writing `gRngValue` again at `BattleMainCB2` | The first action menu is reached within budget; the transition takes fewer frames at 3x; palette and VRAM hash at the first menu equal 1x. The known one-frame flickers listed in `docs/3-technical.md` are not asserted. (Dome and Pyramid tables: XFC-03.) | P1 | R/f | 12 |
| SPX-12 | Circles transition shows no half-drawn logo | one FRONTIER_CIRCLES transition at 3x | Screenshot every frame of the transition at 1x and at 3x | Every 3x frame equals some 1x frame, the whole picture (set inclusion, in memory, no stored image) | P2 | R/f | |
| SPX-13 | A lost battle is the same at every speed | debug single with a party that loses | 1x, 2x, 3x | `gBattleOutcome` is "lost" and `compare()` finds nothing | P1 | R/f | |
| SPX-14 | The yes/no and move-switch menus stay at 1x | debug single, SHIFT style, 3x, on both ROMs; the first Tower battle at 3x | Driver answers "switch?" with B; reorders moves with SELECT; in the Tower takes RUN, moves to YES and back and answers "forfeit?" with NO; every press lasts one frame | Same result as the same choices at 1x; one press answers once; on the stats ROM no frame of the action, move, move-switch and YES/NO menus and of the "switch?" box, takes a second step (`stepsHist` [2] and [3] don't rise) | P2 | R+T/f | |
| SPX-15 | The "switch?" question is a menu like the others | Statistics ROM, SPX-14's battle with style SHIFT at 3x; at 1x | Play to "Will you change POKeMON?"; 20 frames, at 1x with R held; B | Every frame takes one step, and the HOLD R tab is hidden; at 1x it is back after the answer (at 3x R gives nothing, so there is no tab) (BUG-09) | P1 | T/f | 2 |

### 8.7 Part 6: Tower, Dome, Palace, Arena (TWR, DOM, PAL, ARE)

Every round goes through the real lobby script from state `lobby:<facility>`: attendant, menus, party select, save, the scripted rooms, each battle played by `battle.py` with the strong fixture, the between-battle menu (GO ON), and back to the lobby until the round is over (section 7.8). No streak, status or callback is poked unless the row says so.

**Round-end set** for a won round from streak 0: the round is over by the rule of section 7.8; streak and record as section 7.7; Battle Points rose by the amount the BP rule gives (computed in Python from the ROM's table); the streak's active bit is set; `curChallengeBattleNum` is 7 (Dome 4, Pike 15; not checked after a Brain win). Then `sav_out`, and `sav.py` reads the same streak, record, BP and status from the file (this proves the end-of-round save).

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| TWR-01 | Tower singles round | `lobby:tower` | LV 50 singles, 3 Pokemon, 7 battles | Round-end set: streak at `SB2+0xCE0` = 7, BP +1, active bit 0 | P0 | R/q | |
| TWR-02 | Tower doubles round | `lobby:tower` | Doubles attendant, 4 Pokemon, 7 battles | Round-end set: `SB2+0xCE4` = 7, BP +2, active bit 14 | P0 | R/q | |
| TWR-03 | Tower multi round with an NPC partner | `lobby:tower` | Multi attendant, 2 Pokemon; in the partner room walk DOWN 7, talk to the trainer at (10, 11), answer YES (UP, A); 7 battles | Round-end set: `SB2+0xCE8` = 7, BP +3, active bit 16; flag 0x152 was set while in the challenge | P0 | R/q | |
| TWR-04 | Open level | `lobby:tower`, a level 100 party from box 0 | OPEN LEVEL singles round | `SB2+0xCE2` = 7, active bit 1, level mode 1 | P2 | R/f | |
| TWR-05 | Losing ends the streak | `lobby:tower` | Win 2. At battle 3's first action menu (the game heals the party before each battle) write HP 1, Attack 1, Sp. Atk 1 and Speed 1 to `gBattleMons[0]` and HP 0 to the other party slots, again at each later action menu (a held item or a foe that doesn't attack must not save it); lose | Status 0, `VAR_TEMP_0` 0xFF, active bit clear, record not lower than before, BP unchanged | P1 | R/f | |
| TWR-06 | REST and continue | `lobby:tower` | Win 2 battles; REST, YES; `sav_out`; `reset` with it; CONTINUE; finish the round | After CONTINUE: battle number, streak, `trainerIds`, selected slots equal to those before REST; status goes 2, then 1 [src]. The 64 game statistics (decrypted), the flags and the vars from 0x4010 on are the same in the save file as before the REST, and so they are after CONTINUE, but for what a lobby decides when it loads: flag 0x396 (the reporter) and vars 0x4010 to 0x401F (who stands there). The round then ends with the round-end set. | P0 | R/q | |
| TWR-07 | RECORD between battles | `lobby:tower` | Win 1; RECORD; the prompt starts on NO, so UP, A | `SB2+0xCA9` & 0x08 set; the next menu is 104; sector 31 of `sav_out` starts with the special-sector sentinel `0xB39D` and is not blank | P1 | R/f | |
| TWR-08 | A second round continues the streak | after TWR-01 | Start again and win | Streak 14, record 14, BP rose by the second row of the award table | P2 | R/f | |
| DOM-01 | Dome singles tournament | `lobby:dome` | 3 Pokemon; in the pre-battle room choose the third entry (the battle) by reading the cursor, pick 2; 4 battles; A through each tree screen | Round-end set: `SB2+0xD0C` = 1, `SB2+0xD1C` = 1, BP +1, `SB2+0xD08` & 0x05 == 0x05 (attempted and won, singles 50) | P0 | R/q | |
| DOM-02 | Dome doubles tournament | `lobby:dome` | Doubles attendant | `SB2+0xD10` = 1, `SB2+0xD08` & 0x50 == 0x50, BP +1 | P1 | R/f | |
| DOM-03 | Dome REST and continue | `lobby:dome` | Win 1; REST (fifth entry of menu 73); reload; CONTINUE; finish | As TWR-06, plus `domeTrainers` (`SB2+0xD24`, 64 bytes) equal before and after | P1 | R/f | |
| DOM-04 | Dome info screens | `lobby:dome` | OPPONENT INFO and TOURNEY TREE from the pre-battle menu, B out of each | The menu (107, later 73) is back each time and the round can go on | P2 | R/f | |
| PAL-01 | Palace singles round | `lobby:palace` | 7 battles (the game picks the moves) | Round-end set: `SB2+0xDC8` = 7, BP +4, active bit 4 | P0 | R/q | |
| PAL-02 | Palace doubles round | `lobby:palace` | Doubles attendant | `SB2+0xDCC` = 7, BP +5, active bit 22 | P1 | R/f | |
| PAL-03 | Palace REST and continue | `lobby:palace` | as TWR-06 | as TWR-06 | P1 | R/f | |
| PAL-04 | Palace has no move menu, so no preview | `first:palace:singles` | Play the battle, reading the controller function every frame | Never `HandleInputChooseMove`; `sShown` stays 0; L+R at the action menu still opens the info screen | P2 | R/f | |
| ARE-01 | Arena round | `lobby:arena` | 7 battles | Round-end set: `SB2+0xDDA` = 7, BP +1, active bit 6 | P0 | R/q | |
| ARE-02 | A judged bout | `lobby:arena`, fixture with weak moves that can't knock out in 3 turns | Play the first battle | A bout goes to the judges after turn 3 and removes one Pokemon while the battle goes on; at the end the streak is 1 or the round is lost, matching `gBattleOutcome` as read on the battle's last frame (the script zeroes it afterwards); no hang at any speed (run at 1x and 3x) | P1 | R/f | 2 |
| ARE-03 | Arena REST and continue | `lobby:arena` | as TWR-06 | as TWR-06 | P1 | R/f | |

### 8.8 Part 7: Factory, Pike, Pyramid (FAC, PIK, PYR)

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| FAC-01 | Renting three Pokemon | `lobby:factory` | LV 50 singles; on the rental screen pick slots 0, 2, 4 by task state; YES | `rentalMons[0..2]` (`monId`, personality, `ivs`, `abilityNum`) equal the picked `mons[]` entries in pick order; `gPlayerPartyCount` 3 | P0 | R/q | |
| FAC-02 | Factory round with one swap | after FAC-01 | 7 battles; after battle 1 swap own slot 1 for foe slot 0; keep (B) after the others | Round-end set: `SB2+0xDE2` = 7, BP +3, active bit 8; rents at `SB2+0xDF2` == 2 (one counted at the first win for the rental, one at the win after the swap) | P0 | R/q | |
| FAC-03 | A swap moves the right Pokemon | at the swap screen after battle 1 | Record `rentalMons[3..5]`, `gEnemyParty`, `gPlayerParty`; swap own p = 1 for foe e = 0 | `rentalMons[1]` == old `rentalMons[3]`; `gPlayerParty[1]` decrypts to old `gEnemyParty[0]` with friendship 0; slots 0 and 2 unchanged | P0 | R/q | |
| FAC-04 | Keeping the team | at "swap?" after battle 1 | B | `rentalMons[0..2]` and the party unchanged; the next battle starts | P1 | R/f | |
| FAC-05 | L+R on the rental screen | rental screen with 0, 1 and 2 Pokemon picked | L+R; D-pad; A; L; B; then finish the pick | `sInfo`: `inBattle` 0, `numSides` 1, `count[0]` 6, `cursor[0]` == `cursorPos`, `picks[0][i]` == `mons[i].selectedId`; A leaves `damageView` 0 and L leaves `side`; after B the six `mons` records (without `ballSpriteId` at +2, which is recreated), `cursorPos` and `selectingMonsState` are as before; the pick then completes as in FAC-01. Cases: [0 picked], [1 picked], [2 picked]. | P0 | R/q | 3 |
| FAC-06 | L+R on the swap screen | swap screen after battle 1: on your side, on the foe's side, with the cursor on an action button | L+R; look at both sides; B; then do the swap of FAC-03 | `parties` are `gEnemyParty` and `gPlayerParty`; `asHealed` 1, 0; `titles[0]` is the class and name of trainer `trainerIds[battleNum - 1]` (the one just beaten, not `gTrainerBattleOpponent_A`); after B `cursorPos`, `inEnemyScreen` and `actionsCount` are as before; the swap then works | P0 | R/q | 3 |
| FAC-07 | L+R INFO off on both screens | flag 0x27 set | L+R for 30 frames on each | `cb2` never `CB2_BattleInfo` | P1 | R/f | 2 |
| FAC-08 | FACTORY IVS, both settings | `lobby:factory`; before the attendant write streaks and active bits: (a) Factory 14, Tower 35; (b) Factory 35, Tower 14; each with flag 0x2A clear and set | Rent, win battle 1, read `rentalMons[3..5].ivs` (`SB2+0xE9C`, `0xEA8`, `0xEB4`) | (a) clear: 9, set: 21. (b) clear: 21, set: 9. | P0 | R/q | 4 |
| FAC-09 | Vanilla setting reads the LV 50 Tower streak at Open level | as FAC-08 (a) at OPEN LEVEL, Tower L50 streak 35, Tower Open streak 0, flag set | as FAC-08 | 21 | P2 | R/f | |
| FAC-10 | Factory doubles round | `lobby:factory` | Doubles attendant, no swaps | `SB2+0xDE6` = 7, BP +4, active bit 24 | P1 | R/f | |
| FAC-11 | Factory REST and continue | after battle 2 | as TWR-06 | as TWR-06, plus all six `rentalMons` equal | P1 | R/f | |
| FAC-12 | Factory IV lookup stays inside its table | `overworld:vanilla+`; flag 0x2C clear [FIXED] and set [VANILLA] | Stub-call `GetFactoryMonFixedIV` for 0 to 11 and 255 challenges won, for the last battle and the others | The rows of `sFixedIVTable`, and its last row (31, 31) from 7 on (BUG-06: 8 read past the table). [VANILLA]: 8 gives 32 (`USE_RANDOM_IVS`) and 0, nothing else changes | P1 | R/q | 2 |
| FAC-13 | FACTORY GLITCH in a challenge | `lobby:factory`; flag 0x2C clear [FIXED] and set [VANILLA]; active bit 8, 15 rents (one better rental) | LV 50 singles at a streak of 49, to the rentals; again at 56, to the rentals and battle 1; then battle number 6 and the next battle | [VANILLA]: at 49 the first rental has random IVs and the others 31; at 56 the first has 31 and the others random, the first opponent's team random, the last battle's 0 in every IV. [FIXED]: 31 everywhere. ([VANILLA] also passes on the v1.48 ROM, which has the real read past the table.) | P1 | R/f | 2 |
| FAC-14 | FACTORY GLITCH leaves Noland alone | `lobby:factory`, flag 0x2C set | `call GetFrontierBrainStatus` at streaks 42 to 48 with 0, 1 and 2 symbols; `call FillFactoryBrainParty` at 20, 41, 62, 83 and 42 | 0 (no Noland) at all of 42 to 48; his IVs are 15, 31, 31, 31, and random at 42, where the game never calls it (shows that the option was read) | P1 | R/f | |
| PIK-01 | Pike run, every room type | `lobby:pike` | 3 Pokemon; before each of the 7 doors write the hint byte and take the hinted door; walk each room (section 7.9). Case A: single, NPC, status, full heal, wild, part heal, double. Case B: hard, then single six times. | Round-end set: `SB2+0xE04` = 14, `SB2+0xE0C` = 1, BP +1, active bit 10; each room's map is the type's map; the wild room has a battle with the Pike flag in `gBattleTypeFlags`; the status room leaves a status on at least one Pokemon and the full-heal room, one door later, clears it and restores HP | P0 | R/q | 2 |
| PIK-02 | Pike run, rooms as the game picks them | `lobby:pike`, `gRngValue` written in the corridor | Always the center door | The run ends (won or lost) with a consistent state: won gives the round-end set; lost gives status 0 and the active bit clear | P1 | R/f | |
| PIK-03 | HP carries between rooms | inside PIK-01 case A | Take damage in room 1 | The party's HP in room 2 equals HP at the end of room 1 | P1 | R/f | |
| PIK-04 | Pike REST and continue | in the three-path room after 3 doors | Attendant: REST; reload; CONTINUE | Resumes in the three-path room (map 26, 36); streak 6, battle number 7 and party HP as before; statistics, flags and vars as in TWR-06 | P1 | R/f | |
| PIK-05 | No EDIT inside the Pike | three-path room | Open the party menu | No `MENU_EDIT` in the action list | P1 | R/f | |
| PYR-01 | Clean route on fixed floors | `lobby:pyramid`, itemless fixture, debug flags no-encounter and trainers-don't-see set, `pyramidRandoms` written before each floor loads; three sets. Before each exit 0x55 is written over the trainer flags and 76 over the light | Route from RAM (section 7.9) through floors 1 to 7 | Exit steps 1 to 6: streak +1, floor number +1, new `pyramidRandoms`, trainer flags 0, light 32. Step 7: streak and floor number +1, map (26, 27) at (17, 17), light 200. Each floor within 2000 frames (340 at most were measured, running). | P0 | R/q | 3 |
| PYR-02 | A real Pyramid run | `lobby:pyramid`, itemless fixture, both debug flags clear, `gRngValue` written at floor 1 | Floors 1 to 7 by route; fight what comes; pick up every item on the route; use one bag item in a battle and one from the field menu; at the top talk to the attendant | Round-end set: `SB2+0xE1A` = 7, BP +5, active bit 12. During the run: at least one wild battle, one trainer battle and one item pickup happened. If the seed gives none of a kind, the test walks toward a trainer or item, or back and forth for a wild battle, within a step cap; missing a kind is an ERROR, not a pass. | P0 | R/q | |
| PYR-03 | Light radius | inside PYR-02 | Read `SB2+0xE68` at floor start (76 is written there before each exit, or the 32 of the last floor would do), after each won battle (wait for `VAR_TEMP_D` to become 1 and then 0), and at the top | 32 at each floor start; +4 per won battle up to 120; 200 at the top | P0 | R/q | |
| PYR-04 | A beaten trainer stays beaten | inside PYR-02 | After a trainer battle, walk past the same trainer | Its bit in `SB2+0xE2A` is set; no second battle | P1 | R/f | |
| PYR-05 | Pyramid bag | inside PYR-02 | Read the bag at entry, after a pickup, after each use | Entry: Hyper Potion x 1 and Ether x 1; a pickup adds one item and the template's position becomes 0x7FFF; each use lowers a quantity by 1 | P1 | R/f | |
| PYR-06 | Held items are refused | `lobby:pyramid` with the new game's RECOMMENDED party; then with the itemless fixture | Talk to the attendant | First: the not-eligible branch, no challenge starts. Second: accepted. | P1 | R/f | 2 |
| PYR-07 | Pyramid REST and continue | on floor 3, after one won battle there (light 36) | START, REST; reload; CONTINUE | Same floor, position, `pyramidRandoms`, bag and light radius (kept, `src/overworld.c:1707` [src]); statistics, flags and vars as in TWR-06, but statistic 0 (saves made) is one higher: this REST is the START menu's | P1 | R/f | |
| PYR-08 | Losing in the Pyramid | on floor 2; at a trainer battle's first action menu write HP 1, Attack 1, Sp. Atk 1 and Speed 1 to `gBattleMons[0]` and HP 0 to the other party slots | Lose | Status 0 after the lobby script, active bit clear, light 0 | P2 | R/f | |
| PYR-09 | No EDIT on a floor, and the debug menu still opens | on floor 1 | Open the party menu; R + START | No `MENU_EDIT`; the debug task is active | P1 | R/f | |

### 8.9 Part 8: rules that span all seven (KS, BRN, XFC)

Uses the drivers of parts 6 and 7. KEEP STREAK setup, per facility: in the lobby write streak 7, record 20 (higher, so that nothing on the way may raise it) and the active bit (the Dome never sets the bit itself), start a challenge (the lobby save now holds streak 7), make some progress (one battle, room or floor), `sav_out`, `reset` with that file, CONTINUE. The lobby then runs its quit-without-saving script.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| KS-01 | KEEP STREAK on keeps the streak | as above, flag 0x2B set; one case per facility | CONTINUE and let the lobby script finish | Streak still 7; active bit still set; status 0; `VAR_TEMP_0` 0xFF; record unchanged | P0 | R/q | 7 |
| KS-02 | KEEP STREAK off resets it | the same with flag 0x2B clear | the same | Streak 0; active bit clear; status 0; `VAR_TEMP_0` 0xFF; record unchanged | P0 | R/q | 7 |
| KS-03 | The next challenge starts from the right streak | after KS-01 and after KS-02 | Start a new challenge and win the first battle (Dome: the tournament; Pike: a room; Pyramid: a floor) | On: streak 8 (Dome: after the tournament). Off: 1. Pike, after leaving the first room: on 9, off 2. | P1 | R/f | 14 |
| KS-04 | What else the quit script resets | Factory (rents written to 5), Dome, Pyramid (bag written to 3 and 2); flag on and off | as KS-01 | Factory rents: 5 when on, 0 when off. Dome attempted bit: set either way. Pyramid bag at the next entry: 3 and 2 when on, the default 1 and 1 when off. | P1 | R/f | 6 |
| KS-05 | Pike and Pyramid after a REST | Pike after 3 doors and a REST; Pyramid after 2 floors and a REST; then resume, progress, power off | CONTINUE, flag on | Streak 7 + 6 and 7 + 2 (what the REST saved) | P2 | R/f | 2 |
| BRN-01 | Frontier Brain as the last battle | no symbols; in the lobby write the streak and active bit: Tower 28, Dome 4, Palace 14, Arena 21, Factory 14, Pike 14, Pyramid 14 | Play the whole round (each streak brings the Brain, confirmed). Pyramid: at the top talk to the attendant, then walk to (17, 9). | At the last battle's start `gTrainerBattleOpponent_A` == 1022; after the round the facility's silver symbol flag is set, `SB2+0xD00` is not 0, the streak is 35, 5, 21, 28, 21, 28, 21, and BP rose by 15, 13, 15, 12, 14, 11, 16 (the table award + 10) | P2 | R/f | 7 |
| BRN-02 | Entering the Brain battle at speed | Tower at streak 28 after six wins, stopped before the game draws the last battle's transition | As SPX-11, with the table's first entry | As SPX-11, with `gTrainerBattleOpponent_A` == 1022: the battle starts at both speeds, sooner at 3x. (There is no Brain-only transition: the Brain gets one of the same 12, `src/battle_setup.c:919`. Appendix A, 19.) | P2 | R/f | |
| XFC-01 | Same battle at every speed, from the first battle frame | `first:` states: Tower doubles, Dome, Factory, Pike single room, Pike wild room, Pyramid trainer, Pyramid wild. (Tower singles and multi, Arena and Palace are SPD-45 to SPD-48.) | Load the state; set 1x, 2x, 3x, and 1x with R held; `autobattle` with traces | `compare()` of `battle_speed.py` finds nothing (result, cries, long sounds, menu hashes), with its length limits replaced by 0.85 for 2x and 0.80 for 3x and R [doc3: 0.59 to 0.67 and 0.47 to 0.64; these seven battles take 0.58 to 0.62 and 0.44 to 0.52]; `sBattleRecords` equal (all seven record) | P0 | R/q | 7 |
| XFC-02 | L+R in each facility's first battle | `first:` states of Tower, Dome, Palace, Arena, Pike, Pyramid | INF-07's steps at the first action menu | INF-07's check | P1 | R/f | 6 |
| XFC-03 | Dome and Pyramid transitions at speed | The first trainer battle of a Dome and of a Pyramid challenge, stopped before the game draws its transition (wild Pyramid battles have transitions of their own) | As SPX-11 for the 4 Dome and 3 Pyramid table entries | As SPX-11 | P1 | R/f | 7 |
| XFC-04 | Pyramid battles are eligible for speed | stats ROM, Pyramid trainer and wild `first:` states made on that ROM | 3x | `stepsHist[3]` > 0 and `frames` > 0 | P1 | T/f | 2 |

### 8.10 Part 9: saves (SAV)

**Field set** compared between `sav.py`'s reading of a file and RAM after CONTINUE: name, trainer ID, gender; location and position; party count and the 600 party bytes; current box, 14 boxes, names, wallpapers; stored options (the whole options word at `SB2+0x14`, the battle speed bits 14 and 15 included, and the byte `SB2+0x16` after it); all flag bytes (but the TV flag below); vars except the temporary ones (0x4000 to 0x400F); `SB2+0xCA8` to `0xF2B`; money and all bag pockets after decrypting. CONTINUE itself changes the following, measured with both fixtures, and nothing else in the three blocks may differ: the encryption key, and with it the raw bytes of money, coins, bags, berry powder and the game statistics (their decrypted values are compared); the play time (not lower); the stored view of the map (`SB1+0x34` to `0x233`, used once and cleared); object events and their templates (`SB1+0xA30` to `0x126F`, loaded again with the map); the flag `FLAG_SYS_TV_WATCH` (0x891), which every map load sets; the TV shows (`SB1+0x27CC` to `0x2B4F`: today's rival trainer goes on air). Expected values come from the file through `sav.py`, never from an earlier run of the ROM, so a moved field can't hide in a same-ROM round trip.

**Fixtures.**

| Fixture | Exists? | Made how |
|---|---|---|
| `tools/headless/fixtures/v1.48-save.gz` (MD5 unpacked `bf6e7f7bac1d58998954df4609e11dc1`) | yes | NEW GAME and one save in the v1.48 ROM [fix: one slot, counter 1, 14 of 14 checksums, VANILLA+, party of six at L50, 225 box Pokemon, streaks all 0] |
| `tools/headless/fixtures/v1.46-gcc-save.gz` (MD5 `1e5cbcb1bf6c19b0ef940d4e2cfe6b1b`) | yes | the same from v1.46's source built with `make modern` [fix: same shape] |
| `tools/regress/fixtures/v1.46-rel-save.gz` | **no** | Once, on Andrew's PC: `bash tools/regress/setup.sh --clean-rom <the clean ROM>`, then `bash tools/regress/run.sh --make-fixture v1.46-rel`. That plays NEW GAME in the patched v1.46 ROM with the v1.48 tag's `newgame.txt` (`git show v1.48:tools/headless/newgame.txt`; fixed timing, because this ROM has no ELF) [confirm the press count on its screenshots], saves from the START menu, checks the file with `sav.py` (14 of 14 checksums, six L50 Pokemon, 225 in the boxes, badge bytes) and writes the `.gz`. Andrew reviews and commits that one file. A save holds no ROM data. |
| "Played" variants of all three | generated at run time | `sav.py` rewrites a plain fixture: every option row non-default, flags 0x27 to 0x2C mixed (0x27, 0x29, 0x2B, 0x2C set), a distinct streak and record in every facility array, Petalburg City as the heal location (a real one, which CONTINUE must not replace), BP 1234, box 3 renamed, one box Pokemon moved, a second slot with counter 2 that differs in BP only, in sectors 0 to 13 where the game would put it (section 7.10); checksums recomputed. Nothing to commit. |

Until `v1.46-rel-save.gz` exists, SAV-04 and the v1.46-rel case of SAV-05 report SKIP ("fixture missing: see section 8.10"), are counted in the summary, and never show as PASS.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| SAV-01 | Fixtures are intact | the two existing fixtures | Parse with `sav.py` | MD5 as above; one slot used, 14 of 14 checksums; block sizes | P0 | S/q | 2 |
| SAV-02 | v1.48 save loads | v1.48 fixture | At the main menu read `gSaveFileStatus` and stop with FAIL if it is not 1; CONTINUE to the overworld | `gSaveFileStatus` == 1; the field set equals the file; `SB2+0x15` & 0xC0 == 0 and `SB2+0x16` & 1 == 0 | P0 | R/q | |
| SAV-03 | v1.46 (GCC build) save loads | v1.46-gcc fixture | the same | the same | P0 | R/q | |
| SAV-04 | v1.46 release (agbcc) save loads | v1.46-rel fixture | the same | the same | P0 | O/q | |
| SAV-05 | Played saves load with every field | the three played variants (only the v1.46 release one needs the optional fixture; the other two always run) | CONTINUE | The field set equals the file, including the newest slot's BP; speed bits read 0 | P1 | O/f | 3 |
| SAV-06 | An old save can be saved again | v1.48 and v1.46-gcc fixtures | As SAV-02 (status check first), then SAVE, `sav_out` | `sav.py`: 14 of 14 checksums in the written slot, its counter is the old one + 1, the other slot's bytes are untouched, the field set equals the old file's, all 64 game statistics among it: statistic 0, the saves made, is one higher | P0 | R/q | 2 |
| SAV-07 | A new save has every field where the layout says | `overworld:modern`. Every value is written by the game, never by a raw poke (a poke lands at the same offset wherever a field moved): the MODERN preset itself (its 2x speed is left alone); then, in this order, one Tower singles round won through the lobby (streak 7, BP +1); BP raised to 1234 with `gSpecialVar_0x8004` = 1233 and `call GiveFrontierBattlePoints` (`src/field_specials.c:2944`); every OPTION row except BATTLE SPEED and the six flag rows set through the menu to a value that differs from MODERN's; flags 0x27 to 0x2C through `call FlagSet` | SAVE, `sav_out` | `sav.py` finds each value at its offset of section 7, among them `0x15` & 0xC0 == 0x40 and `0x18` to `0x1A` == 00 01 DA; sizes used are 3884, 15752 and 33744 | P0 | R/q | |
| SAV-08 | The older slot loads when the newer is damaged | played v1.48 variant, one byte within the first 3884 of the newer slot's SaveBlock2 sector flipped | Boot | `gSaveFileStatus` is 0xFF and CONTINUE shows the older slot's BP. Streaks are not compared: the game resets them in this case (`src/overworld.c:1714`). | P1 | R/f | |
| SAV-09 | A challenge save leaves the PC alone | Tower challenge after a won battle, at the menu. Before the REST a marker byte is written at `SB1+0x27CA` (`padding4`, in the sector with id 3) and at `SB1+0x3598` (`unused_3598`, id 4): no code of the game uses either, and a battle changes nothing certain in these two sectors | `sav_out` before and after | Every sector but those with ids 0 to 4 is byte-equal; slot, counter and sector places are the same; ids 0 to 4 are rewritten with 14 of 14 checksums: ids 0 to 2 have new contents (play time, position, game statistics under a new key), ids 3 and 4 hold the markers | P1 | R/f | |
| SAV-10 | A paused challenge and a recording from v1.48 continue | v1.48 ROM rebuilt at setup: Tower, win 1, RECORD, REST; `sav_out` | Load in the new build; CONTINUE; finish the round; play the recording the way the `recorded battles` case does (it calls the game's playback functions directly) | Resumes at battle 2; round-end set with streak 7; the recording plays to the end at 1x: as many frames with BATTLE SPEED 3x as with 1x, and the same `gBattleResults` as in v1.48 (the game clears `gBattleOutcome` when a playback ends) | P1 | O/f | |
| SAV-11 | A new save still loads in v1.48 | new build with 3x and R BOOST 2x, saved | Load in the v1.48 ROM; CONTINUE; SAVE there; load that in the new build | v1.48 reaches the overworld with the field set intact; the file it writes has the same field set, statistic 0 one higher; back in the new build the speed bits still read 3x and 2x | P1 | O/f | |
| SAV-12 | A new save still loads in the v1.46 release ROM | as SAV-11, patched v1.46 ROM | Fixed-timing CONTINUE and SAVE there | The file it writes passes `sav.py` and the field set equals the input, the battle speed bits and `SB2+0x16` included, which v1.46 doesn't know; statistic 0 is one higher | P2 | O/f | |
| SAV-13 | No save at all | erased flash | Boot to the main menu | Two items (NEW GAME, OPTION): task `Task_HandleMainMenuInput` with `data[12]` == 2 | P2 | R/f | |

### 8.11 Part 10: PokeDaisy table (PKD)

The check must not import `tools/pokedaisy/fill_table.py`: it reads the ROM bytes and the ELF's symbol table (`arm-none-eabi-objdump -t`) on its own. PokeDaisy's real behavior can't be tested here (M-12).

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| PKD-01 | Table format | both ROMs | Search for the magic and parse | Exactly one magic; game string; version 1; count 129; 4-byte aligned; no key empty or longer than 31 | P0 | S/q | 2 |
| PKD-02 | Keys are the agreed list, in order | ROM | Compare with `tools/regress/fixtures/pkdaisy_keys.txt`: a pinned copy of `tools/pokedaisy/symbols.txt` at this commit (key, symbol, object, offset, THUMB mark). A deliberate change to `symbols.txt` updates this file in the same commit. | Equal | P0 | S/q | |
| PKD-03 | Every address is the symbol's | ROM, ELF, map | For each key take the symbol, object and offset from the pinned list (not from `symbols.txt`) and resolve it independently | Equal; among the entries whose symbol is a function, bit 0 is set only on `PC.pcFn` and `FLIGHT.spriteDummy` (data entries such as `FLY.partyMenuSlotId` may be odd); no address 0 | P0 | S/q | |
| PKD-04 | EWRAM end | ROM, ELF | Largest address + size of any EWRAM symbol | Equals `meta.ewramEnd`, and at most `0x0203F800` (which also keeps the harness scratch area and PokeDaisy's `0x0203FD00` free) | P0 | S/q | |
| PKD-05 | The ELF is this ROM's | ROM, ELF | `objcopy -O binary` the ELF | Over the length of `objcopy`'s output, equal to the ROM outside the table's address words and the header bytes `gbafix` writes; every ROM byte after that length is 0xFF (`gbafix -p` pads to a power of two) | P1 | S/q | |
| PKD-06 | Live: party, save block, callbacks | v1.48 fixture, CONTINUE; addresses taken from the table | Read through `config.playerParty`, `config.playerPartyCount`, `config.saveBlock2Ptr`, `config.gMain`, `FLIGHT.cb2Overworld`, `TM.mainCallback2` | Party bytes and count equal the file's; the name is the file's; the word at `TM.mainCallback2` == `FLIGHT.cb2Overworld` \| 1 | P1 | R/q | |
| PKD-07 | Live: battle entries | `action:single` | Read `config.battlerControllerFuncs`, `config.handleInputChooseAction`, `config.handleInputChooseMove`, `config.battleMons`, `config.moveCursor` | Controller 0 == choose-action \| 1, and choose-move \| 1 after A; species in `battleMons[0]` is the party's; the cursor follows DOWN | P1 | R/q | |
| PKD-08 | Live: PC special and party slot | `overworld:vanilla+` | Read word 63 of `PC.specials`; open the party menu and move the cursor | Equals `PC.pcFn`; the byte at `FLY.partyMenuSlotId` follows the cursor | P1 | R/f | |
| PKD-09 | Function entries are callable | `overworld:vanilla+` | `call` the table's addresses of `FLY.flagGet` (0x8D2) and `FIELD_ITEMS.checkBagHasItem` (1, 99), with bit 0 set first (the table stores them without it) | 1 and 1 | P2 | R/f | |
| PKD-10 | The documented print command agrees | ROM | `python3 tools/pokedaisy/fill_table.py --print pokeemerald_modern.gba` | Same keys and addresses as PKD-01's parse | P2 | S/q | |

### 8.12 Part 11: canaries (CAN)

Each canary runs one existing test against an input that was broken on purpose and passes only if that test reports FAIL with the message that this damage gives (a ROM that doesn't start would prove nothing). ROM canaries patch a copy of the ROM in `<work>/canary/` (the ELF and map are copied next to it) and run the test with `--rom-dir`; the save canary uses `--fixture`. The first bytes of an external function are replaced by "return 0" (`00 20 70 47`) or "return" (`70 47`). No rebuild. Section 11 has the full mutation run.

| ID | Name | Setup | Steps | Check | Pri | Tier | Cases |
|---|---|---|---|---|---|---|---|
| CAN-01 | Losing the sound-start stop is noticed | `IsSoundStartPending` returns 0 | `battle_speed.py --only battles --seeds 1` | `double 1234abcd` and `multi 1234abcd` FAIL: at 2x and 3x each loses one cry. (`single` and `sound 1234abcd`, where one Pokemon at a time is sent out, lose none and pass.) | P0 | R/q | |
| CAN-02 | A prompt left on at the menu is noticed | `PlayerControllerWantsInput` returns 0 | `--only boost` | `prompt at 1x, boost 3x` FAILs: it expects the plain border at the action menu (`src/battle_speed.c:275`) [src] | P0 | R/q | |
| CAN-03 | A slow transition is noticed | `IsBattleTransitionAnimating` returns 0 | `--only opening` | `transition and intro slide` FAILs | P0 | R/q | |
| CAN-04 | A wrong table address is noticed | one address word in the PKDAISY table + 4 | PKD-03 | FAIL | P0 | S/q | |
| CAN-05 | A preset that does nothing is noticed | `ApplySettingsPreset` returns at once | PRE-01, PRE-03 | Both FAIL | P0 | R/q | |
| CAN-06 | Boxes not re-keyed is noticed | `SetBoxMonPersonalityAndOtId` returns at once | BOX-03 | FAIL | P0 | R/q | |
| CAN-07 | A damaged save is noticed | one byte flipped in the v1.48 fixture's SaveBlock1 data | SAV-01, SAV-02 | Both FAIL | P0 | R/q | |
| CAN-08 | A dead damage preview is noticed | `DamagePreview_Update` returns at once | PRV-01 | FAIL (its wait for the forecast is a check, section 5.3) | P0 | R/q | |

## 9. Known bugs (expected failures)

A bug that is known and not fixed gets a row here, `XF-nn`, in a table with the columns of section 8 and one for its bug ID, and its part in `XF_PARTS` (`lib/registry.py`). Its test states what a player would expect in one check (`t.known_bug`), which is expected to fail; its other checks, that the setup is right and that the wrong result is the one described, must hold. It then reports XFAIL with its bug ID, in a separate list. A pass (XPASS) fails the run, so a fix or a wrong test gets looked at. After a fix the test moves into the tables of section 8.

There is none at v1.50. Up to v1.49 there were nine. v1.50 fixed them (`docs/5-v150-bugfixes.md`), and these tests hold them:

| Bug | What it was | Was | Now tested by |
|---|---|---|---|
| BUG-01 | Shiny box Pokemon were not shiny for 277 of 65,536 trainer IDs, and the game stood still for up to 2 min 40 s | XF-01 | BOX-10 |
| BUG-02 | Some shiny box Pokemon changed gender, for 8,107 of 65,536 trainer IDs | XF-02 | BOX-11, BOX-10 |
| BUG-03 | Mew and Deoxys from the PC did not obey outside the Frontier | XF-03 | NG-19 |
| BUG-04 | The damage calculator counted the screens that Brick Break breaks | XF-04 | CALC-11 |
| BUG-05 | A new game had no heal location: a white-out led to Petalburg City | XF-05 | NG-20; old saves: SAV-02, SAV-03, SAV-05, SAV-06, SAV-08 |
| BUG-06 | From a Factory streak of 49 (rentals) or 56 (opponents) IVs were read past their table | XF-06 | FAC-12 |
| BUG-07 | R on Friend stopped at 252 | XF-07 | EDT-06[friendship] |
| BUG-08 | The L+R screen changed `gLastUsedAbility` | XF-08 | INF-07, XFC-02 |
| BUG-09 | The "switch?" question ran at battle speed and kept the HOLD R tab | XF-09 | SPX-15, SPX-14 |

## 10. Coverage matrix

Every line of the README's "What's in it" and every changelog entry, mapped to tests. M-xx are the manual checks of section 12.

| README "What's in it" | Tests |
|---|---|
| New game start | NG-01, NG-02, NG-05, NG-08, NG-11, NG-12, PRE-01 to PRE-03, STY-01 |
| Pre-filled PC boxes | BOX-01, BOX-03, BOX-04, BOX-08 |
| Fighting styles (and BALANCED in the PC) | STY-01, STY-02, STY-05, BOX-03 |
| Settings presets | PRE-01 to PRE-04, SPD-38 to SPD-40 |
| INSTANT text speed (in battle too) | TXT-01 to TXT-04, SPD-22 to SPD-25, OPT-02 |
| Battle speed (wipe and intro included, same results, menus and sound at normal speed) | SPD-02 to SPD-21, SPD-26, SPD-27, SPD-35, SPD-41 to SPD-48, SPX-02, SPX-11, XFC-01, XFC-03; sound by ear: M-07 |
| Hold R to speed up, HOLD R tab | SPD-28 to SPD-34, SPX-04 to SPX-10, INF-15, OPT-01; the tab's look: M-06 |
| In-battle info (L+R), damage estimates, Factory screens | INF-01 to INF-19 (what the screen shows: INF-17 to INF-19), CALC-01 to CALC-11, FAC-05, FAC-06, XFC-02 |
| Damage preview | PRV-01 to PRV-08; the flicker's look: M-04 |
| Pokemon editor (species, nature, ability, item, ball, moves, PP, IVs, EVs and the rest) | EDT-01 to EDT-15 |
| Free move services | TUT-01, TUT-02, TUT-05, TUT-06 |
| Starting items | NG-09, NG-10 |
| All eight badges (HMs in the field, other OT obeys) | NG-06, NG-15, NG-16; Mew and Deoxys: NG-19 |
| Fixes: Factory IVs | FAC-08, FAC-09, FAC-12 to FAC-14 |
| OPTION toggles, GUIDE | OPT-01, OPT-08, INF-11, INF-03, EDT-10, TUT-03, FAC-08, FAC-13, KS-01, KS-02, PRV-04 |
| Title screen | TTL-01 to TTL-03; the look: M-01 |
| Debug menu | MNU-02, MNU-03, EDT-13 |

| Changelog entry | Tests |
|---|---|
| Next: BATTLE SPEED (default 1x, old saves 1x, MODERN 2x with animations on) | OPT-01, SPD-01 to SPD-27, SPD-36 to SPD-40, PRE-03, SAV-02, SAV-03, SPX-02, SPX-08 |
| Next: faster openings (Brain face-offs too) | SPD-35, SPX-11, SPX-12, XFC-03, BRN-02 (no Brain-only opening exists: Appendix A, 19) |
| Next: R BOOST and the HOLD R prompt | OPT-01, SPD-28 to SPD-34, SPX-04 to SPX-10 |
| Next: PKDAISY table in every build | PKD-01 to PKD-10; PokeDaisy itself: M-12 |
| Next: FRAME fix | OPT-06, SPD-26 |
| v1.48: CI actions updated, ROM identical to v1.47 | No game change. Setup step 7 rebuilds the v1.48 tag and compares with the released MD5. A different MD5 fails nothing: it only marks that build absent, and SAV-10 and SAV-11 then SKIP. |
| v1.47: rebase, `make modern`, smoke test | HAR-14, NG-01; the compiler switch and old saves: SAV-03, SAV-04, SAV-06 |
| v1.46: all eight badges | NG-06, NG-15, NG-16 |
| v1.45: presets, INSTANT text | PRE-01 to PRE-03, TXT-01 to TXT-04 |
| v1.44: BATTLE FRONTIER centered, drop shadow | TTL-03 (centering); the shadow: not testable headlessly, M-01 |
| v1.43: larger lettering | TTL-03 (the lettering's size), TTL-02 (the art in VRAM is the ROM's); the look: M-01 |
| v1.42: GUIDE moved to OPTION, START menu restored | MNU-01, OPT-08 |
| v1.41: original EMERALD lettering with BATTLE FRONTIER; guide on a new game | TTL-01, TTL-02, NG-11; the look: M-01 |
| v1.40: new banner; Birch intro and send-off skipped | NG-02, TTL-02; the look: M-01 |
| v1.39: OPTION toggles for the five changes | OPT-01, INF-11, EDT-10, TUT-03, FAC-08, KS-01, KS-02 |
| v1.38: boxes baked into the ROM, no wait | BOX-09, BOX-01, BOX-02, BOX-03 |
| v1.37: info screen opens on the foe; toggles for preview and side | INF-01, INF-03, PRV-04, OPT-01 |
| v1.36: damage range on the HP bar | PRV-01, PRV-02 |
| v1.35: names in the info screen header | INF-06 |
| v1.34: damage-calc target shown; normal button mode on new saves | INF-04 (the target's icon), INF-18; PRE-01 to PRE-03 (`SB2+0x13` == 0), NG-13 |
| v1.33: Pokemon editor | EDT-01 to EDT-15 |
| v1.32: damage calculator | CALC-01 to CALC-10, INF-18 |
| v1.31: info screen on Factory rental and swap screens | FAC-05, FAC-06, FAC-07 |
| v1.30: L+R info screen | INF-01 to INF-15, INF-17, INF-19 |
| v1.29: keeping the streak became optional | KS-01, KS-02, OPT-01 |
| v1.28: Factory IV scaling fixed | FAC-08, FAC-12 |
| v1.27: quitting no longer resets the streak, all 7 facilities | KS-01 (7 cases), KS-03 |
| v1.26: one of each HM | NG-09, NG-16 |
| v1.25: curated starting items, recommended sample teams | NG-09, NG-10, STY-01, BOX-03 |
| v1.24: RECOMMENDED is the first choice | STY-01, STY-05, NG-12 |
| v1.23: banner glitch fixed; clearer confirm text | Not testable headlessly: M-01 (banner), M-13 (wording) |
| v1.22: party always level 50 | STY-01, STY-02, STY-04 |
| v1.2: Tower boxes (30 sets at L50 and L100, sample teams, shiny, Hidden Power types); style menu | BOX-01, BOX-03, BOX-05, STY-02, STY-03; shiny for every trainer ID: BOX-10, BOX-11 |
| v1.1: lots of items; free tutors and move services | NG-09, TUT-01, TUT-05, TUT-06 |
| v1.0: start at the Frontier, pick a team, pre-filled boxes, debug menu | NG-01, NG-08, STY-01, BOX-03, MNU-02 |

All seven facilities (requested, and implied by "every facility open"): the doors NG-17 and NG-18; TWR-01 to TWR-08, DOM-01 to DOM-04, PAL-01 to PAL-04, ARE-01 to ARE-03, FAC-01 to FAC-14, PIK-01 to PIK-05, PYR-01 to PYR-09, KS-01 to KS-05, BRN-01, XFC-01. Save and reload: OPT-03, BOX-08, EDT-12, SAV-06, SAV-07, TWR-06.

## 11. Mutation proof

### 11.1 How

`bash tools/regress/run.sh --mutants [LIST]`. It first requires a green baseline of the named tests on the unchanged tree. Then, in **one scratch copy** of the built tree at `build/regress/mut/tree` (copied with timestamps kept, so `make` rebuilds only what a patch touches, and without `build/regress` and `.git`: a plain `cp -a` of the root would copy the folder into itself), for each mutant: apply its `.patch` (tried first without changing anything, so that a patch that no longer fits leaves nothing behind), `make modern` (and the stats ROM only if a named test needs it), run only the named tests with `--rom-dir` on the mutant's ROM, record, reverse the patch. Tests that read source files read them from the scratch copy. The offsets stay those of the unchanged tree: a mutant that moves a field must be caught by the tests, not hidden by a matching probe. One copy, one build at a time: two `make` runs in one tree are not safe. The working tree and the shipped source are never touched, and no mutant switch exists in the source.

Cost, measured on 4 cores: with build and tests half of the mutants take 11 seconds or less; the slowest, MUT-52, takes 3 and a half minutes because its battles hang until the limit.

**Acceptance.** (1) Baseline green. (2) Each mutant builds, except those whose expected result is a failed build; such an entry names words that must be in the build's output (`build_error`), so that another error doesn't count. (3) Each mutant is **killed**: at least the tests in its "Must fail" column report FAIL. A row that names a test has it failed when at least one of its cases fails (the result lists which did and which passed); a row that names a case, as `SPX-03[recorded playback]`, needs that one. ERROR never counts (a check that waits reports FAIL when it runs out, section 5.3). A named test whose part is not marked built yet is left out and listed; part 11 runs the full list. (4) For each mutant the control test HAR-09 still passes (the ROM boots to the title screen and the protocol works), which shows the build is not simply broken. Only MUT-74 is allowed to stop it. A verdict is kept until something that could change it changes: the ROM, the library, the patch, or anything in the journal keys of the named tests (section 14). A mutant that survives makes the mutation run exit 3 and is listed by name. A survivor means a test is too weak or the mutant is equivalent: fix the test or replace the mutant, and say which in the commit.

### 11.2 Mutants

Line numbers are for `bd0047a87`; MUT-101 and up are for v1.50 and name the function instead. Each patch carries three lines of context so it fails loudly when the source moves.

| ID | Where | Change | Must fail |
|---|---|---|---|
| MUT-01 | `src/main_menu.c:1328` | Next task becomes `Task_NewGameBirchSpeech_WaitForSpriteFadeInWelcome` | NG-02 |
| MUT-02 | `src/new_game.c:205` | Delete the Frontier Pass flag | NG-05 |
| MUT-03 | `src/new_game.c:222` | The badge loop stops after `FLAG_BADGE01_GET` | NG-06, NG-15 |
| MUT-04 | `src/new_game.c:287` | y 40 becomes 41 | NG-08 |
| MUT-05 | `src/new_game.c:246` | 900 becomes 90 | NG-09 |
| MUT-06 | `src/new_game.c:257` | `<= ITEM_HM08` becomes `<` | NG-09 |
| MUT-07 | `data/scripts/ArchetypeSelect.inc:31` | Delete `special ApplySettingsPreset` | PRE-01, PRE-02, PRE-03 |
| MUT-08 | `data/scripts/ArchetypeSelect.inc:28` | Default 1 becomes 0 | NG-12 |
| MUT-09 | `data/scripts/ArchetypeSelect.inc:43` | 50 becomes 100 | STY-02 (RECOMMENDED always copies the L50 slots, so STY-01 stays green) |
| MUT-10 | `src/overworld.c:1544` | Delete the script setup | NG-01 |
| MUT-11 | `src/option_menu.c:1100` | VANILLA's `.tutorsCostBP` becomes FALSE | PRE-01 |
| MUT-12 | `src/option_menu.c:1128` | MODERN's speed becomes 1X | PRE-03, SPD-40 |
| MUT-13 | `src/option_menu.c:1169` | Delete the KEEP STREAK line of the preset | PRE-03 |
| MUT-14 | `src/option_menu.c:602` | `==` becomes `!=` | OPT-01 |
| MUT-15 | `src/option_menu.c:194` | KEEP STREAK's `TRUE` becomes `FALSE` | OPT-01[KEEP STREAK] |
| MUT-16 | `src/option_menu.c:594` | Writes `optionsDamagePreviewOff` instead of `optionsInfoStartYours` | OPT-01[INFO START] |
| MUT-17 | `src/option_menu.c:587` | Delete the line | OPT-01[BATTLE SPEED], SPD-26, SPD-27 |
| MUT-18 | `src/option_menu.c:827` | `FRAME_TILES` becomes `0x1A2` (the old bug) | OPT-06 |
| MUT-19 | `src/option_menu.c:984` | Delete `PutWindowTilemap(WIN_BOTTOM)` | OPT-07 |
| MUT-20 | `src/preset_parties.c:761` | `ARCHETYPE_STALL` becomes `ARCHETYPE_BALANCED` | STY-02[STALL] |
| MUT-21 | `src/preset_parties.c:787` | Slot 2 becomes 3 | STY-01 |
| MUT-22 | `src/preset_parties.c:852` | `otId` becomes `BAKED_OT_ID` | BOX-03 |
| MUT-23 | `src/preset_parties.c:850` | Delete the shiny re-key (lines 850 and 851) | BOX-03 |
| MUT-24 | `src/preset_parties.c:854` | Delete the OT gender line | BOX-06 |
| MUT-25 | `src/pokemon.c:3573` | Delete `EncryptBoxMon` | BOX-03 |
| MUT-26 | `src/data/preset_boxes.h:256` | Change one hex digit of the first Pokemon's data | BOX-01 (its checksum; BOX-03 reads the same changed source and stays green) |
| MUT-27 | `src/title_screen.c:32` | 128 becomes 64 | TTL-01 |
| MUT-28 | `include/debug.h:8` | `FALSE` becomes `TRUE` | MNU-01, MNU-02 |
| MUT-29 | `src/text.c:361` | The INSTANT test never holds | TXT-01 |
| MUT-30 | `src/battle_info_damage.c:609` | 85 becomes 86 | CALC-01 |
| MUT-31 | `src/battle_info_damage.c:77` | Delete the `gLastUsedAbility` restore | CALC-10 |
| MUT-32 | `src/battle_info_damage.c:181` | `* 15 / 10` becomes `* 2` | CALC-01[special STAB] |
| MUT-33 | `src/battle_info_screen.c:804` | Swap the two sides | INF-01, INF-03 |
| MUT-34 | `src/battle_info_screen.c:385` | Drop the `FlagGet` term | INF-11 |
| MUT-35 | `src/battle_info_screen.c:334` | Grace 5 becomes 1 | INF-13[a], INF-13[b] |
| MUT-36 | `src/battle_damage_preview.c:190` | `hp - hi` becomes `hp - lo` | PRV-01 |
| MUT-37 | `src/battle_damage_preview.c:220` | Drop the option test | PRV-04 |
| MUT-38 | `src/battle_controller_player.c:553` | Drop `DamagePreview_Hide()` | PRV-06 |
| MUT-39 | `src/pokemon_editor.c:438` | Drop the flag test | EDT-10 |
| MUT-40 | `src/pokemon_editor.c:436` | Drop `|| InBattlePike()` | EDT-11[Pike], PIK-05 |
| MUT-41 | `src/pokemon_editor.c:1469` | Drop the total-EV cap | EDT-06[EV] |
| MUT-42 | `data/maps/BattleFrontier_Lounge7/scripts.inc:249` | `goto_if_set` becomes `goto_if_unset` | TUT-01, TUT-03 |
| MUT-43 | `data/maps/BattleFrontier_Lounge7/scripts.inc:277` | Delete `special TakeFrontierBattlePoints` | TUT-03 |
| MUT-44 | `src/battle_speed.c:128` | Always return 1X | SPD-35, SPD-02, SPX-02 |
| MUT-45 | `src/battle_speed.c:101` | `return TRUE` | SPD-50, SPX-03[outside the Frontier] |
| MUT-46 | `src/battle_speed.c:34` | Drop `BATTLE_TYPE_RECORDED` | SPD-49, SPX-03[recorded playback] |
| MUT-47 | `src/battle_speed.c:178` | Delete the `STOP_MENU` test (lines 178 and 179) | INF-13[f]: the grace counter then counts steps, not frames; SPX-14 |
| MUT-48 | `src/battle_speed.c:133` | Swap 2X and 3X | SPD-29, SPD-30, SPX-09 |
| MUT-49 | `src/battle_speed.c:139` | `<=` becomes `<` | SPD-32, SPD-33, SPX-10 |
| MUT-50 | `src/battle_speed.c:275` | Drop `&& !IsPlayerChoosing()` | SPD-29, INF-15 |
| MUT-51 | `src/battle_anim.c:494` | Condition always true | SPD-07, SPD-12, SPD-17: at 2x and 3x long sounds are stopped too early (SPD-02 has none) |
| MUT-52 | `src/palette.c:121` | Remove the hardware-fade test (two lines) | SPD-02, SPD-07, SPD-12, SPD-17: at 2x and 3x the first fade to a move's background never ends, and `battle_speed.py` reports the battle that runs out of frames as FAIL |
| MUT-53 | `src/battle_transition_frontier.c:381` | Remove the first-step guard | SPX-12 |
| MUT-54 | `src/battle_speed.c:101` | `BATTLE_TYPE_FRONTIER` becomes `BATTLE_TYPE_FRONTIER_NO_PYRAMID` | XFC-01[Pyramid trainer], XFC-04 |
| MUT-55 to MUT-61 | `data/maps/BattleFrontier_Battle<X>Lobby/scripts.inc`: Tower :53, Dome :36, Palace :31, Arena :31, Factory :32, Pike :32, Pyramid :35 | Delete that lobby's `goto_if_set FLAG_OPT_KEEP_STREAK` (one mutant per lobby) | KS-01[that facility] |
| MUT-62 | `src/battle_tower.c:1841` | Condition always true | FAC-08[flag clear cases] |
| MUT-63 | `src/battle_tower.c:1841` | Condition always false | FAC-08[flag set cases] |
| MUT-64 | `src/battle_factory_screen.c:2542` | `[battleNum - 1]` becomes `[battleNum]` | FAC-06 |
| MUT-65 | `src/battle_factory_screen.c:2599` | Delete the cursor restore | FAC-06[action button] |
| MUT-66 | `src/battle_factory_screen.c:1552` | Picks always 0 | FAC-05[1 picked], FAC-05[2 picked] |
| MUT-67 | `data/maps/BattleFrontier_BattlePyramidFloor/scripts.inc:17` | Light step 4 becomes 0 | PYR-03 |
| MUT-68 | `data/maps/BattleFrontier_BattlePyramidFloor/scripts.inc:89` | Delete the streak increment in `BattlePyramid_WarpToNextFloor` | PYR-01, PYR-02 |
| MUT-69 | `include/global.h:528` | Add a `u32` field after `optionsBoost2x` (shifts everything from 0x18) | SAV-02, SAV-03, SAV-07 |
| MUT-70 | `src/save.c:686` | Drop `+ checksum` | SAV-02, SAV-06 |
| MUT-71 | `include/global.h:525` | Move `optionsBattleSpeed` above `optionsDamagePreviewOff` | SAV-07, OPT-03, SPD-26 |
| MUT-72 | `tools/pokedaisy/symbols.txt:79` | `+0x9` becomes `+0x8` | PKD-03, PKD-08 |
| MUT-73 | `tools/pokedaisy/symbols.txt:53` | Drop `|thumb` | PKD-03, PKD-08 |
| MUT-74 | `Makefile:404` | Delete the fill step | PKD-03. The control HAR-09 may fail here (`control_may_fail`): its `call` reads the end of EWRAM from this table. |
| MUT-75 | `tools/pokedaisy/symbols.txt:24` | Drop `@battle_controller_player.o` | The build must fail with "HandleInputChooseAction: 2 definitions" and leave no ROM |
| MUT-76 | `data/maps/BattleFrontier_BattleTowerLobby/scripts.inc:83` | Delete `frontier_givepoints` | TWR-01, TWR-02 |
| MUT-77 | `data/maps/BattleFrontier_BattleDomeLobby/scripts.inc:58` | Delete `frontier_givepoints` | DOM-01 |
| MUT-78 | `data/maps/BattleFrontier_BattlePalaceLobby/scripts.inc:51` | Delete `frontier_givepoints` | PAL-01 |
| MUT-79 | `data/maps/BattleFrontier_BattleArenaLobby/scripts.inc:51` | Delete `frontier_givepoints` | ARE-01 |
| MUT-80 | `data/maps/BattleFrontier_BattleFactoryBattleRoom/scripts.inc:98` | Delete `call BattleFrontier_EventScript_IncrementWinStreak` (a normal win no longer raises the streak) | FAC-02 |
| MUT-81 | `data/scripts/battle_pike.inc:89` | Delete `addvar VAR_RESULT, 1` in the door script (the streak rises once per room, not twice) | PIK-01, PIK-04 |
| MUT-82 | `src/battle_factory_screen.c:1903` | `i + 1` becomes `FRONTIER_PARTY_SIZE - i` (picks stored in reverse order) | FAC-01 |
| MUT-83 | `src/battle_factory_screen.c:2442` | Drop `+ FRONTIER_PARTY_SIZE` (the swap copies an own rental's id) | FAC-03 |
| MUT-84 | `data/maps/BattleFrontier_Lounge7/scripts.inc:508` | Delete `special TeachMoveRelearnerMove` | TUT-05 |
| MUT-85 | `data/maps/BattleFrontier_Lounge7/scripts.inc:584` | Delete `special MoveDeleterForgetMove` | TUT-06[two moves] |
| MUT-86 | `src/battle_info_screen.c:445` | The two-opponents test never holds | INF-06[multi] |
| MUT-87 | `src/option_menu.c:588` | Delete the line (R BOOST is never stored) | SPD-28, OPT-01[R BOOST] |
| MUT-88 | `src/battle_speed.c:156` | The R test never holds | SPD-34, SPX-04 |
| MUT-89 | `src/pokemon_editor.c:1380` | `MON_DATA_POKEBALL` becomes `MON_DATA_HELD_ITEM` | EDT-15[BALL] |
| MUT-90 | `src/pokemon_editor.c:2718` | The gender argument becomes `GetMonGender(mon)` (no change) | EDT-04 |
| MUT-91 | `src/pokemon_editor.c:2760` | `MAX_PER_STAT_IVS` becomes 30 | EDT-09[MAX IV] |
| MUT-92 | `src/frontier_util.c:1893` | `points += 10` becomes `points += 0` | BRN-01 |
| MUT-93 | `data/maps/BattleFrontier_BattleTowerLobby/scripts.inc:54` | Delete `tower_set TOWER_DATA_WIN_STREAK, 0` | KS-02[Tower] |
| MUT-94 | `src/save.c:507` | `size` becomes `size - 4` (the last 4 bytes of each chunk are not loaded) | BOX-08: storage byte 7932 is a nickname byte of box 3 slot 9 (CONTINUE still works) |
| MUT-95 | `src/battle_message.c:3014` | `GetPlayerTextSpeedDelay()` becomes 4 | TXT-04 |
| MUT-96 | `src/battle_info_screen.c:1177` | `data->evs[stat]` becomes `data->ivs[stat]` | INF-17 |
| MUT-97 | `src/battle_info_screen.c:1479` | The target index becomes slot 0 | INF-18[after SELECT] |
| MUT-98 | `src/battle_info_screen.c:1445` | The icon's Pokemon becomes slot 0 | INF-04 |
| MUT-99 | `src/pokemon_editor.c:874` | Delete the line (a new move keeps the old move's PP) | EDT-08[new move] |
| MUT-100 | `src/save.c:747` | Both loops of `SAVE_LINK` stop at `SECTOR_ID_SAVEBLOCK1_START` (a challenge save writes the sectors with ids 0 and 1 and leaves out 2 to 4) | SAV-09, TWR-06, DOM-03, PAL-03, ARE-03, FAC-11, PIK-04. (Not PYR-07: the REST of a Pyramid floor is the START menu's full save.) |
| MUT-101 | `src/preset_parties.c`, `GetShinyPersonalityForOtId` | Drop `^ i`: one high half per low half | BOX-10 |
| MUT-102 | the same | The low byte becomes its bit 0 | BOX-10[all trainer IDs], BOX-11 |
| MUT-103 | `src/battle_util.c`, `IsMonDisobedient` | Mew and Deoxys return early, disobedient | NG-19 |
| MUT-104 | `src/battle_info_damage.c`, `BaseDamage` | Brick Break leaves Reflect | CALC-11 |
| MUT-105 | `src/new_game.c`, `NewGameInitData` | Delete `SetLastHealLocationWarp` | NG-20 |
| MUT-106 | `src/overworld.c`, `CB2_ContinueSavedGame` | The test for a missing heal location never holds | SAV-02, SAV-03, SAV-06 |
| MUT-107 | `src/battle_factory.c`, `GetFactoryMonFixedIV` | `>=` becomes `>` (the old bug) | FAC-12 |
| MUT-108 | `src/pokemon_editor.c`, `GetNumberSpec` | Drop `cell <= CELL_EV6` (the old bug) | EDT-06[friendship] |
| MUT-109 | `src/battle_info_screen.c`, `GatherPageData` | `GetAbilityBySpecies` again | INF-07 |
| MUT-110 | `src/battle_info_damage.c`, `DamageCalc_InitMon` | `GetAbilityBySpecies` again | INF-07 |
| MUT-111 | `src/battle_speed.c`, `IsPlayerChoosing` | The YES/NO box is never seen | SPX-14, SPX-15 |
| MUT-112 | `src/overworld.c`, `CB2_ContinueSavedGame` | The heal location is set without looking whether one is there | SAV-05[v1.48], SAV-05[v1.46-gcc], SAV-08 |
| MUT-113 | `src/option_menu.c`, `DrawOptionMenuTexts` | GUIDE and CANCEL are printed in `WIN_OPTIONS`, at y 257 and 273 | OPT-11, OPT-07 |
| MUT-114 | `src/option_menu.c`, `tBattleSpeed` | Slot 15 again, which FACTORY GLITCH now uses | OPT-01[FACTORY GLITCH] |
| MUT-115 | `src/option_menu.c`, `ApplySettingsPreset` | Delete the FACTORY GLITCH line | PRE-01, PRE-02, PRE-03 |
| MUT-116 | `src/battle_factory.c`, `GetFactoryMonFixedIV` | The option is never read as set | FAC-12[VANILLA], FAC-13[VANILLA], FAC-14 |
| MUT-117 | the same | The option is always read as set | FAC-12[FIXED], FAC-13[FIXED] |
| MUT-118 | the same | `==` becomes `>=`: the glitch stays after the ninth round | FAC-12[VANILLA], FAC-14 |

### 11.3 Mutants not to use

These change nothing a test could see, so a survivor would be noise: deleting the checksum line in `SetBoxMonPersonalityAndOtId` (`src/pokemon.c:3572`: the checksum is a sum over the plain data, which re-keying does not change); deleting `CalculateMonStats` at `src/preset_parties.c:799` (`BoxMonToMon` already computes stats); changing the speed default at `src/new_game.c:280` (the preset writes it again); dropping `DamagePreview_Hide()` at `src/battle_controller_player.c:539` (the screen is redrawn on return anyway); deleting `gMain.newKeys = 0` and its two neighbours at `src/battle_speed.c:234` (no answer changes: every press that answers something plays a sound, which ends the frame's steps, and the menus take one step anyway. Measured with random one-frame presses at 3x, the same in both builds: where they part, it is by when a letter of a message appears). MUT-69 passes the game's own checksum, because the extra bytes read are zero: only tests that compare fields with `sav.py` catch it, which is why those exist.

### 11.4 Canaries in every run

CAN-01 to CAN-08 (section 8.12) are the cheap subset: no rebuild, a few minutes [est]. They are P0 and run in the quick tier. `--only CAN` runs them alone.

## 12. What can't be tested headlessly

| What | Why | Instead |
|---|---|---|
| How anything looks: banner, shadow, OPTION colors and arrows, info screen layout, long-name font fallback, editor, preview flicker, Pyramid darkness, transitions, the Dome's tree | RAM shows state, not the picture. Pixel hashes (INF-16) only detect change; a person must judge the first picture. | M-01 to M-06, M-09 |
| Sound: music and cries at normal speed, sounds cut short at 2x and 3x, stereo or mono | The emulator's audio is not examined; the tests see only sound-engine state. | M-07 |
| Real hardware: timing, dropped frames, flash saving | libmgba is not a GBA. `docs/3-technical.md` says no real GBA has been measured. | M-08 |
| Link play: Tower link multi, record mixing, the link exclusions of L+R and battle speed | Needs two consoles. INF-12 only sets the flag. | M-10 |
| The release patch: the BPS applies to a clean ROM and gives the README's MD5 | Needs the clean ROM, which the repo must not hold. | M-11 |
| PokeDaisy itself | A separate app. PKD tests check the table it reads. | M-12 |
| Wording: guide, preset text, confirm text | Tests check that the ROM's text is shown, not that it reads well. | M-13 |
| Other emulators and flash carts | Only libmgba 0.10.2 is used. | M-08, M-14 |
| Out-of-memory paths of the info screen and editor | Reachable only by filling the heap by hand. Low value. | none |
| High streaks (Factory 56 and up, ribbons) | Reachable only by poking. The IV lookup at those streaks: FAC-12 to FAC-14. | none |

Manual checklist (about 15 minutes in mGBA with a release candidate):

| ID | Do | Look for |
|---|---|---|
| M-01 | Boot to the title screen | EMERALD in its original lettering, BATTLE FRONTIER centered under it in blue with a soft shadow, no stray pixels |
| M-02 | OPTION: scroll to CANCEL and back, change FRAME, open GUIDE | Arrows, colors and the frame redraw; the panel is readable |
| M-03 | In a battle press L+R; A; SELECT; open it against a trainer with a long name | Layout, icons, numbers readable, header fits |
| M-04 | Highlight a move | The bar flickers between now and after; the pale part is the roll |
| M-05 | EDIT a Pokemon in the party and in the PC | Readable, nothing overlaps |
| M-06 | One battle at 2x, one at 3x, one holding R | Every animation shown, stutter acceptable, HOLD R tab right and red while held |
| M-07 | Same battles with sound on | Music and cries at normal pitch and speed; long sounds may end early |
| M-08 | On a flash cart: new game, save, power off, continue; debug menu, Utilities, Battle Speed (statistics build) | Loads; dropped-frame figures |
| M-09 | Enter the Pyramid; watch a Dome tournament tree and one transition of each kind at 3x | Darkness circle grows after wins; no lasting glitch |
| M-10 | Two consoles or emulators linked: a link battle | No L+R screen, normal speed |
| M-11 | Apply the release BPS to the clean ROM | MD5 equals the README's |
| M-12 | Start AJDaisy with the built ROM | Party, bag, boxes show; fly and PC work |
| M-13 | Read the guide and the preset and confirm texts once | Correct and clear |
| M-14 | Boot once in another emulator | Reaches the title screen and loads a save |

## 13. Build plan

Part 0 is built first, up to its gate 0a. Parts 1 to 7 and 10 can then be built in parallel by different people or sessions. Part 8 needs the drivers of 6 and 7, part 9 needs part 6 for three rows, and part 11 closes. **No two parts edit the same file**, with the three stated exceptions below (`offsets/private/` corrections, changes to `lib/` or `gbarun.c` that a part turns out to need, and the closing docs step). Tests register themselves from their own file (`lib/registry.py` scans `tests/`), so there is no shared list to fight over. Fixture party files are new files in `tools/headless/parties/` with the part's prefix. Each part writes its own mutants in `mutants/<part>/`; a mutant belongs to the part of its first "Must fail" test, where an SPD row counts as part 5, except the trial mutant MUT-87, which is part 0's. A part is marked built in its `progress/<part>.md`, and the registry check (HAR-13) and the expected totals cover only built parts.

| Part | Builds | Owns (only this part edits these) | Needs | Done when | Size [est] |
|---|---|---|---|---|---|
| 0 harness | `setup.sh`, `run.sh`, vendored libmgba, compiler wrapper, interactive `gbarun`, call stub, `lib/` with the mutation runner `lib/mutate.py`, offset probe, all of `offsets/private/` seeded from section 7.6, cached states, the SPD mapping of section 8.6, journal, report | `tools/headless/gbarun.c`, `tools/headless/README.md` (the new commands), `.gitattributes`, `tools/regress/{setup.sh,run.sh,VENDORED.md,README.md}`, `tools/regress/{vendor,lib,stub,cc-wrap,offsets}/`, `tests/test_harness.py`, `tests/test_legacy.py`, `mutants/part0/` | nothing | **Gate 0a** (opens the other parts): HAR-01 to HAR-04, HAR-06 to HAR-11, HAR-13 and HAR-14 pass; the 50 SPD cases pass through `run.sh` with `libmgba-dev` installed and without it; states `title`, `preset-menu`, `overworld:*`, `action:*` build; `--mutants MUT-87` kills SPD-28. **Gate 0b** (after all parts): HAR-05, HAR-12, and HAR-13 over every part. | large: about 250 lines of C, 2,000 of Python |
| 1 new game | TTL, NG, PRE, STY, MNU | `tests/test_newgame.py`, `parties/ng_*.txt`, `mutants/part1/` | 0a | its rows pass; MUT-01 to MUT-13, MUT-20, MUT-21, MUT-27, MUT-28 killed | medium |
| 2 options | OPT, TXT, TUT | `tests/test_options.py`, `tests/test_tutors.py`, `parties/tutor_*.txt`, `mutants/part2/` | 0a | rows pass; MUT-14 to MUT-19, MUT-29, MUT-42, MUT-43, MUT-84, MUT-85, MUT-95 killed | medium |
| 3 boxes, editor | BOX, EDT | `drivers/pc.py` (the PC and the party menu's action list), `tests/test_boxes.py`, `tests/test_editor.py`, `parties/edit_*.txt`, `mutants/part3/` | 0a | rows pass; MUT-22 to MUT-26, MUT-39 to MUT-41, MUT-89 to MUT-91, MUT-94, MUT-99 killed (MUT-40's PIK-05 once part 7 is built) | large |
| 4 battle tools | INF, CALC, PRV | `tests/test_info.py`, `tests/test_calc.py`, `tests/test_preview.py`, `parties/calc_*.txt`, `fixtures/pixel_hashes.json`, `mutants/part4/` | 0a | rows pass; MUT-30 to MUT-38, MUT-47, MUT-86, MUT-96 to MUT-98 killed | large |
| 5 speed | SPX | `tests/test_speed.py`, `parties/spx_*.txt`, `mutants/part5/` | 0a | rows pass on both ROMs; MUT-44 to MUT-46, MUT-48 to MUT-53, MUT-88 killed | medium |
| 6 facilities A | TWR, DOM, PAL, ARE and their `lobby:` and `first:` states | `drivers/{lobby,tower,dome,palace,arena}.py`, `tests/test_fac_a.py`, `parties/fac_*.txt`, `mutants/part6/` | 0a | rows pass; each driver exposes `enter(mode, level)`, `next_battle()`, `finish_round()`, `rest()`; MUT-76 to MUT-79 killed | large |
| 7 facilities B | FAC, PIK, PYR and their states | `drivers/{factory,pike,pyramid}.py`, `tests/test_fac_b.py`, `mutants/part7/` (no party files: `lobby.py` takes the items off part 6's party for the Pyramid) | 0a (uses `drivers/lobby.py` read-only once part 6 has it; until then its own copy of the lobby steps inside its drivers) | rows pass; same driver interface; MUT-62 to MUT-68, MUT-80 to MUT-83 killed | large (the Pyramid run is the riskiest driver, the swap screen second) |
| 8 rules | KS, BRN, XFC | `tests/test_rules.py`, `mutants/part8/` | 6, 7 | rows pass; MUT-54 to MUT-61, MUT-92, MUT-93 killed | medium |
| 9 saves | SAV, the fixture maker | `tests/test_saves.py`, `tests/make_fixture.py`, `fixtures/*-save.gz`, `mutants/part9/` | 0a; part 6's Tower driver for SAV-07, SAV-09 and SAV-10 | rows pass or SKIP as specified; MUT-69 to MUT-71, MUT-100 killed | medium |
| 10 table | PKD | `tests/test_pkdaisy.py`, `fixtures/pkdaisy_keys.txt`, `mutants/part10/` | 0a | rows pass; MUT-72 to MUT-75 killed | small |
| 11 closing | CAN, the full mutation run, the docs step | `tests/test_canary.py`; the closing paragraph in `tools/headless/README.md` and in the three docs | all | canaries pass; section 11.1's acceptance holds for all 100 mutants; gate 0b; `RESUME.md` written | small |

Shared files, and who may touch them: each file in `offsets/private/` holds one struct group and is corrected, after part 0 seeded it, only by the part whose first test checks that struct (`sInfo` and `sBars`: 4; `sEd`: 3; the Factory screens: 7; the OPTION menu: 2; the START menu: 1). Parts 7 and 8 read `sInfo`'s table without editing it. The unchanged-set dump of section 8.5 lives in `lib/battle.py`, so XFC-02 does not need part 4. STY-04, HAR-04, INF-06, CALC-03 and SPX-11 use the lobby steps of `battle_speed.py`, not part 6. A part that needs a change in `lib/` or `gbarun.c` makes it as its own commit, recorded in `progress/part0.md`. Part 0 is marked built at gate 0b; at 0a, HAR-13 checks the HAR and SPD rows present.

Suggested steps inside part 0, one commit each: (0.1) tarball, checksum, `VENDORED.md`; (0.2) `setup.sh` steps 1 to 5; (0.3) interactive mode and new commands, HAR-03, HAR-09; (0.4) call stub, HAR-10; (0.5) `sym.py`, `sav.py`, `mon.py`, `text.py` with `read_window`, probe, private offset tables, HAR-07, HAR-08; (0.6) `drive.py`, `route.py`, `battle.py`, cached states, HAR-11; (0.7) registry, journal, report, `run.sh` with `--work` and `--rom-dir`, HAR-04, HAR-13; (0.8) compiler wrapper, SPD mapping, HAR-14; (0.9) offline run, HAR-01, HAR-02, HAR-06; (0.10) `mutate.py` and the trial mutant: gate 0a. After the other parts: HAR-05, HAR-12: gate 0b.

### 13.1 A build that can be resumed

- `tools/regress/progress/<part>.md` is that part's record, and only that part edits it. One row per step: `| step | status | commit | verify command | verified result | note |`, with status `todo`, `doing`, `done` or `blocked`, and a first line that says whether the part is built. The steps are the "Done when" items above, split until each fits one commit.
- One commit per step, message `regress <part>.<step>: <what>`. The same commit updates the step's row, with the next step, the exact commands to continue and open problems in the note.
- `RESUME.md` is not edited by hand. `bash tools/regress/run.sh --write-resume` builds it from the progress files (per part: state, next step, commands, open problems), and part 11 commits the final one. A session that stops early may run the command and commit the result with its step.
- A new session reads, in this order: `RESUME.md` (or the progress files if it is stale), the section of this spec for its part, then `git log --oneline -20`.
- A row marked `done` is a claim. Before building on it, run its verify command (for example `bash tools/regress/run.sh --only HAR --force`). If it fails, set the row back to `todo` with a note. Never mark a step `done` without having run its command in that session.
- A step that turns out impossible as specified is recorded as `blocked` with the reason and a proposed change to this spec. The spec is then edited in its own commit.
- Part 11 finishes by adding one paragraph to `tools/headless/README.md` and to each of the three docs, pointing here.

## 14. A run that can be resumed

- **Journal.** `build/regress/journal.jsonl`, append-only, one line per finished case: `{"key", "id", "case", "status", "seconds", "frames", "digest", "states", "finished"}`. Not for HAR-01, nor in a run with `--bless`.
- **Key** = SHA-256 over: the MD5 of each ROM the case uses; the hashes of `gbarun`, the call stub, `offsets.json`, the private offset tables and every file in `lib/`; the hash of the test's own file and of every file it declares (section 5.3): drivers, fixtures, party files, and for static tests the source files, ELF, map and this spec that they read; the case parameters; the clock value. Anything that could change the outcome changes the key, and a test can't read a file that is not in its key. One thing is known only when the case has run: which cached states it loads, and so what those are built from (party files above all). The line lists them with their keys (`states`).
- **Skip rule.** At start, a case whose key is in the journal with PASS or XFAIL, and whose states would still have the same keys, is not run again and is reported as that status with "(cached)". FAIL, ERROR and XPASS are always run again. SKIP is always evaluated again (the missing input may have arrived).
- **Killed mid-test is safe.** The journal line is written and synced only after the case ends. A case writes into `<ID>.tmp/` and the folder is renamed at the end. Cached states are written under a temporary name and renamed. After Ctrl+C the unfinished folders are deleted. After a kill they stay in that run's report folder, which nothing reads, until it is no longer among the newest ten; a half-written state is deleted when that state is next built. The emulator's save is a memory buffer, so no fixture is ever written to.
- **Cached states** carry the same kind of key (ROM, runner, `lib/`, the driver that made them). A state with a stale key is rebuilt, never loaded.
- **Force.** `--force` ignores the journal for the selected cases. `--force` with no `--only` reruns everything. Deleting `build/regress/` resets everything; run setup again after it.
- **SPD.** The 50 legacy cases have one key per ROM for the whole set, since they run in one process. It also covers `battle_speed.py`, `tools/pokedaisy/fill_table.py` and `symbols.txt`, the ELF and link map, `libmgba.a`, `make_party.py`, `newgame.txt`, `gbarun.c`, the compiler wrapper, and everything in `tools/headless/parties/` and `tools/headless/fixtures/`.
- The summary always lists every case, cached or not, so two runs can be compared line by line.

## 15. What the first real build had to confirm

The outcome is in each row; the details are in the part's progress file. Where a row is still open, a test that depends on it reports ERROR, not FAIL, if the assumption turns out wrong.

| # | What | Affects |
|---|---|---|
| 1 | The Factory screen, OPTION menu and START menu offsets of section 7.6 (all confirmed: Factory by FAC-05 to FAC-07, START menu by MNU-01 and NG-16, OPTION menu by OPT-01 and OPT-05) | parts 1, 2, 7 |
| 2 | Rule D3's frame phase: how many VBlank draws fall between a write and the roll on the field and in a battle outside the Frontier (confirmed: 1 and 2, so `prev` twice and three times) | NG-15, CALC-03, SPX-11 |
| 3 | `M_CORE_GB=OFF` configures; link flags; `GIT_CEILING_DIRECTORIES` gives version 0.10.2 and a stable library hash; `unshare -rn` works on Andrew's WSL. All **confirmed** but the last, which only a run there can tell; it worked on Ubuntu 24.04 | setup, HAR-01, HAR-03 |
| 4 | Commit hash of mGBA tag 0.10.2; SHA-256 of the v1.46 BPS; the v1.48 tag rebuilds to its released MD5 with the installed compiler. The first and the last are **confirmed**; the BPS was not looked at, since it needs a clean ROM | setup |
| 5 | Party bytes equal box bytes for styles 1 to 7 (yes, but for the nickname's bytes after its terminator); wallpaper = box % 4 (the second confirmed by BOX-04) | STY-02, BOX-04 |
| 6 | `read_window` reads the info screen's text reliably; otherwise its render-and-compare fallback (it does) | INF-17 to INF-19 |
| 7 | Frame budgets: 300 (NG-02: 29 used), 600 (BOX-09: 33 used), 2000 per floor (PYR-01: 338 used at most) | those rows |
| 8 | A screenshot after closing the info screen equals one from before it opened (yes, 40 frames after the menu takes over each time) | INF-10 |
| 9 | Brain triggers with the preset streaks. **Confirmed** in all seven facilities. | BRN-01 |
| 10 | `lostStarts` at 2x and 3x is not above its 1x value. **Confirmed**: 0 at every speed in SPX-02's battle. | SPX-02 |
| 11 | Where to write `gRngValue` so a chosen transition is drawn. **Confirmed**: at the first instruction of `GetSpecialBattleTransition`, for one draw. | SPX-11, XFC-03 |
| 12 | Which tests the uncertain mutants and canaries kill: MUT-47 (INF-13[f], confirmed), MUT-51 to MUT-53 (section 11.2, confirmed), MUT-94 (BOX-08, confirmed: CONTINUE still works), CAN-01 (confirmed, but it is the double and multi battles that lose a cry, not the sound battle). Replace any that survive. | section 11 |
| 13 | SPX-12's set-inclusion check of the circles transition holds at 3x. **Confirmed** for all 8 circles transitions, over the whole picture. | SPX-12 |
| 14 | The v1.46 ROM's new game needs the same presses as v1.48's `newgame.txt`. **Still open**: needs that ROM | SAV-04 fixture |
| 15 | mGBA passes the game's debug output to `logs`. **Still open**: no test needs it | `logs` (optional) |
| 16 | Confirmed: the list of fields allowed to differ after CONTINUE is in section 8.10 | SAV field set |
| 17 | Choosing FLY with eight badges opens the fly map from the Frontier (confirmed) | NG-16 |
| 18 | The MD5 of the ROM built from `bd0047a87` and real run times: in section 1 | summary |

## 16. CI, later

No CI change is part of this work. When wanted, the suite fits `.github/workflows/frontier-start.yml` like this: replace the `libmgba-dev` package with `cmake`; add a step `bash tools/regress/setup.sh --no-apt` after the toolchain install (cache `build/regress/mgba` keyed on the tarball's checksum); replace the three test steps with `bash tools/regress/run.sh --tier quick --strict` on pushes and `--tier full` on `workflow_dispatch`; upload `build/regress/out/*/summary.txt`, `results.json` and `junit.xml`. Tests of build O stay SKIP in CI (no clean ROM there), which `--strict` allows (section 2.4). The mutation run is too long for every push: run it by hand before a release.

## Appendix A. Where the docs and the code disagree

Found while reading for this spec. The tests follow the code. Each line is a recommendation to change a doc or a comment, not a decision.

| # | Doc says | Code says | Suggest |
|---|---|---|---|
| 1 | `README.md:20`, `:95`, `:109`, `:111`: the streak is kept on "save-and-quit" | Only quitting **without** saving is changed (`data/maps/BattleFrontier_BattleTowerLobby/scripts.inc:48`). REST never reset a streak. `docs/1-overview.md` and `docs/3-technical.md` say it correctly. | Reword the README lines |
| 2 | `docs/3-technical.md:207`: for all five option flags "clear = Frontier Start behavior" | For KEEP STREAK clear is the vanilla reset (`src/option_menu.c:194`) | Note the exception |
| 3 | `docs/3-technical.md:241`: the kept path only resets the status and the temp var | The Dome also sets its attempted bit (`data/maps/BattleFrontier_BattleDomeLobby/scripts.inc:40`); the Factory's reset path also zeroes rents (`data/maps/BattleFrontier_BattleFactoryLobby/scripts.inc:33`) | Add both |
| 4 | `docs/1-overview.md:30`: every PC Pokemon obeys you | Not Mew and Deoxys outside the Frontier (`src/battle_util.c:3899`, BUG-03) | Fixed in v1.50: they obey |
| 5 | `docs/1-overview.md:28`: Tower fighters "at both levels" | Box 11's three fighters exist at L50 only (`src/preset_parties.c:1332`) | Reword |
| 6 | `docs/3-technical.md:52` and the comment at `src/new_game.c:236`: berries overflow to the PC | 43 berries fit the 46 slots; the PC holds only the Potion [fix] | Drop the remark |
| 7 | `docs/3-technical.md:13`, `tools/headless/README.md:10`: the smoke test checks that NEW GAME ends on the overworld | `cb2` is set to `CB2_Overworld` before the new-game script runs (`src/overworld.c:1549`), so the check passes with the guide still up | Point to NG-01, or strengthen the smoke check |
| 8 | `docs/3-technical.md:108`: three display registers are saved | Ten are (`src/battle_info_screen.c:406`) | List them or say "the display registers" |
| 9 | `docs/2-engineering.md:57`: "no second implementation to drift out of sync" | The type chart, STAB, the roll, and several power tables are copies in `src/battle_info_damage.c`; Brick Break had drifted (BUG-04, fixed in v1.50) | Softened in v1.50 |
| 10 | `docs/2-engineering.md:45`: "No battle state is written" | `gBattlerInMenuId` and `gMultiUsePlayerCursor` are written (harmless); outside the Frontier, time on the screen moves the RNG, as any pause does | Say "nothing that changes the battle" |
| 11 | `README.md:24` can be read as damage estimates on the Factory screens too | List mode has no damage view (`src/battle_info_screen.c:619`) | Reword |
| 12 | `docs/3-technical.md:189`: `PokemonEditor_IsAllowed()` is the gate | The debug menu's entries don't call it (`src/debug.c:3727`), so R + START edits even with EDIT off or in the Pyramid | Note it |
| 13 | "Free tutors" | With FREE TUTORS on, the tutor still says "my lessons don't come free" and the list still shows prices (`data/maps/BattleFrontier_Lounge7/scripts.inc:309`) | Change the text or note it |
| 14 | `docs/pokedaisy.md:41`: the table is at `0x087833DC` | That was one earlier build; the address moves with every build | Say "for example" |
| 15 | `docs/3-technical.md:237`: the Factory "always takes the BUGFIX path" | Only for the streak lookup. The table-bound check stays vanilla (`src/battle_factory.c:750`, BUG-06) | Fixed in v1.50: both take it |
| 16 | `README.md:19`: styles "Speed Control", "Rain" | The menu prints SPEED and RAIN DANCE | Harmless; align if wanted |
| 17 | README and `docs/1-overview.md`: the same results at every speed | True from the first frame of the battle. The opening runs before it with the per-frame random draw still on, so a faster opening gives the battle a different seed (rule D4). | One clarifying clause |
| 18 | Comments: `include/preset_parties.h` ("fills all 8 PC boxes"); the comment above `GetFactoryMonFixedIV` in `src/battle_factory.c` (describes the Tower-streak mistake as current) | 14 boxes; the hack fixed that mistake in `src/battle_tower.c:1841` | Update the comments |
| 19 | `README.md:76`, `docs/1-overview.md:36`: openings are faster, "Brain face-offs too" | There is no Brain-only opening. `GetSpecialBattleTransition` (`src/battle_setup.c:919`) has no Brain case, so the Brain gets one of the same 12 Frontier transitions, which are sped up (BRN-02) | Drop the clause or say "Brain battles too" |
| 20 | `README.md` v1.2 entry: "Two-page fighting-style menu" | The menu is now one list of 8 (`src/data/script_menu.h:779`) | None needed: it describes that version |
| 21 | `docs/3-technical.md:170` and the comment at `src/battle_speed.c:23`: menus stay at one step per frame; `docs/1-overview.md:37`: the HOLD R tab is hidden at menus | Not at "Will you change POKeMON?" (style SHIFT). It is a box of the battle script (`Cmd_yesnobox`), and `PlayerControllerWantsInput` (`src/battle_controller_player.c:247`) looks only at the controllers: at 3x each of its frames takes three steps, and the tab stays on the screen [seen live]. Nothing in it counts frames, so one press still answers once (BUG-09) | Fixed in v1.50: they know the box |

## Appendix B. Questions for Andrew

The build can start without answers. Each has a default.

| # | Question | Default if no answer |
|---|---|---|
| 1 | Will you make the v1.46 release save once on your PC (section 8.10: two commands, needs your clean ROM)? | Yes, whenever convenient. Until then SAV-04 is SKIP and the README's "not tested yet" note stays. |
| 2 | The nine suspected bugs (section 9): fix, document, or leave? | Answered: fixed in v1.50. |
| 3 | Is a 7 MB tarball of mGBA source in the repo's history acceptable? | Yes. The alternative is a download in `setup.sh` with a pinned checksum, which is smaller but makes setup depend on GitHub staying reachable. |
| 4 | Which mismatches of Appendix A should become doc fixes in the next release? | Numbers 1, 4, 7 and 13, because players can run into them. |
| 5 | Should the suite replace the three test steps in CI after it has been green for a while, or run next to them? | Next to them for one release, then replace. |
| 6 | Should PKD-02 compare with ajdaisy's own key list (copied into this repo) or with the pinned copy of `symbols.txt`? | The pinned copy now; switch when ajdaisy publishes the list in a stable place. |
