# Headless testing

`gbarun` drives a ROM through libmgba (0.10.x) with a script of button presses, screenshots and memory checks. No window, no emulator UI, so it runs in CI.

```
sudo apt-get install libmgba-dev libpng-dev
tools/headless/smoke_newgame.sh pokeemerald_modern.gba pokeemerald_modern.elf build/smoke
```

`smoke_newgame.sh` builds `gbarun`, looks up `gMain` and `CB2_Overworld` in the ELF, plays `newgame.txt` (intro, NEW GAME, default name, guide pages, VANILLA+, RECOMMENDED) and checks that `gMain.callback2` ends up on the overworld. It exits non-zero if not. Screenshots of each stage go to the output folder.

## Script commands

One per line; `#` starts a comment. Addresses and values can be numbers or, after `symbols FILE`, names: `NAME`, `NAME+OFF`, `NAME|1` (a THUMB function pointer) and `*NAME+OFF` (the pointer stored at NAME, plus OFF; the save blocks move, so reach them through `gSaveBlock2Ptr`).

| Command | Effect |
|---|---|
| `symbols FILE` | read names from the output of `arm-none-eabi-nm` |
| `def NAME VALUE` | define a name; it wins over one from `symbols` |
| `save FILE` | start with this 128 KB battery save; must come before the first command that runs the game |
| `wait N` | run N frames with no keys |
| `hold KEYS N` | hold keys (`A`, `R+START`, `DOWN`...) for N frames |
| `keys [KEYS]` | hold these from now on, on top of what other commands press; alone, let go |
| `tap KEYS` / `taps KEYS N` | 4 frames down, 8 up (N times) |
| `shot FILE.ppm` | save the current frame |
| `mark NAME` | print the frame number with a name |
| `state_save FILE` / `state_load FILE` | savestates |
| `peek8/16/32 ADDR`, `poke8/16/32 ADDR VAL` | read/write memory |
| `setbits8 ADDR MASK VAL` | clear MASK in the byte at ADDR, then OR in VAL |
| `orbyte_ptr PTRADDR OFF VAL` | OR VAL into the byte at `*PTRADDR + OFF` |
| `load FILE ADDR` | write a file's bytes into memory |
| `expect32 ADDR VAL` | fail the run if the word at ADDR isn't VAL |
| `expect8 ADDR MASK VAL` | fail the run if the byte at ADDR, masked, isn't VAL |
| `waitfor32 ADDR VAL MAX` | run until the word equals VAL; fail the run after MAX frames |
| `tapuntil32 ADDR VAL KEYS MAX` | tap KEYS every 24 frames until the word equals VAL; fail the run after MAX frames |
| `walk KEY N` | on the map, walk N tiles, waiting for people in the way; fail the run after 3000 frames (needs `symbols`) |
| `tapuntiltask FUNC KEYS MAX` | tap KEYS every 24 frames until a task with that function is active; fail the run after MAX frames (needs `symbols`) |
| `autobattle MAX [FILE]` | play a battle with fixed choices until it ends, writing hashes to FILE: the palette and video memory at every menu, and the message window after every message that doesn't wait for a button; fail the run after MAX frames (needs `symbols`) |
| `trace32 ADDR FILE`, `trace_off` | write the word at ADDR to FILE after every frame (up to 16 at once); stop all traces |
| `dump ADDR LEN FILE`, `sav_out FILE` | raw memory / battery save to a file |

## Interactive mode

```
gbarun ROM -i [--symbols NM.txt] [--map LINK.map] [--save FILE] [--rtc MS] [--stub FILE]
```

Reads one command per line from stdin and answers each with exactly one line: `OK [values]`, `FAIL got=.. want=..`, `TIMEOUT frames=N what` (a wait ran out; the emulator stays where it is) or `ERR reason` (nothing was changed; also for an argument too many, as a path with a space gives, and for a file that can't be written). It starts with `READY gbarun 2 mgba=<version> mcore=<size> rom=<md5>`. The regression suite (`tools/regress/`) drives the game this way. `NM.txt` is the output of `arm-none-eabi-nm`, with or without `-S`. With `--map`, `NAME@file.o` is the definition in that object file; a name that two files define is an error without it.

All script commands above work here too. These are new, and also work in scripts (where `FAIL`, `TIMEOUT` and `ERR` fail the run):

| Command | Effect |
|---|---|
| `rtc MS` | a fixed cartridge clock, milliseconds since 1970 UTC (also `--rtc`, `GBARUN_RTC_MS`) |
| `run N [KEYS]`, `press KEYS [DOWN UP]` | N frames with KEYS held; a press of 4 frames, 8 up |
| `rd ADDR LEN`, `wr ADDR HEX` | up to 4096 bytes as hex |
| `r8/r16/r32 ADDR [COUNT]` | values |
| `waitfor8/16 ADDR MASK VAL MAX [KEYS]`, `waitfor32 ADDR VAL MAX [KEYS]` | until memory has the value (`!VAL`: another one). KEYS are tapped 4 frames in 24, never once too often. |
| `waittask`, `waittaskgone FUNC MAX [KEYS]` | until a task with that function runs, or none does |
| `waittaskdata FUNC IDX VAL MAX [KEYS]` | until such a task's `data[IDX]` is VAL |
| `task FUNC`, `tasks` | a task's id and data; the functions of all tasks |
| `sym NAME`, `symat ADDR` | address and size; the name at an address |
| `call FUNC MAX [A0 .. A5]` | calls a game function from inside the main loop and returns r0. Needs `--stub` (`tools/regress/stub/call.s`) and a ROM with the PKDAISY table. |
| `runto FUNC MAX [KEYS]` | stops at FUNC's first instruction, in the middle of a frame |
| `battle MAX` | no keys, but A for text that waits, until the player must act: `state=action/move/target/switch/yesno/party/bag/end/other` |
| `autobattle MAX [FILE] [info] [keys=KEYS[/N]]` | as above; `info` opens and closes the L+R screen at every action menu; `keys` holds keys throughout, or for N frames in every 2N |
| `hash ADDR LEN`, `hashvram`, `hashpal` | the hashes `autobattle` writes |
| `snap SLOT`, `back SLOT` | savestates in memory, slots 0 to 7 |
| `reset [SAVE]` | power off and on, with that battery save or an erased one |
| `frameskip N` | draw one frame in N + 1; `shot` still gives a whole picture |
| `logs` | the game's own debug output since the last call |

## Notes

- Addresses change with every build. Get them from the ELF (`arm-none-eabi-nm pokeemerald_modern.elf`) and add 1 for THUMB functions.
- Presses during text printing are dropped. When text or menus change, `newgame.txt` may need its A-press count adjusted: screenshot each step and recount.
- The first press after `state_load` can be dropped; replaying from boot is more reliable for debug-menu flows.

## Battle speed tests

```
make modern -j$(nproc)
tools/headless/battle_speed.py pokeemerald_modern.gba

make modern -j$(nproc) BATTLE_SPEED_STATS=1       # pokeemerald_modern_stats.gba, in its own object folder
tools/headless/battle_speed.py pokeemerald_modern_stats.gba --out build/battle_speed_stats
```

`battle_speed.py` plays the same battles, from the same random seed with the same parties and choices, at each battle speed, and compares how they end. `--only NAME,NAME` picks tests, `--seeds N` shortens the battle list. Every run leaves its script, log and memory dumps in the output folder.

| Test | What it checks |
|---|---|
| `repeatable` | the harness: three runs of one battle are identical, and the fixture parties reach the battle |
| `battles` | debug-menu Single, Double and Multi battles, and one with many cries and long sounds: the random number state, both parties, `gBattleMons` and the outcome are the same at every speed, no cry is lost, no long sound effect is stopped sooner, and the palette and video memory are the same at every battle menu and the message window after every message that doesn't wait for a button |
| `instant` | the same with INSTANT text, as in the MODERN preset |
| `options` | the BATTLE SPEED row: choosing, wrapping around, a stray value of 3 (shown and saved as 1x), and that the setting survives saving and reloading; FRAME draws the same as after reopening OPTION |
| `opening` | the screen transition and the intro slide are shorter at 2x, 3x and with R held, and the first menu looks the same |
| `boost` | the R BOOST row; holding R in a 1x battle ends it the same and sooner; the HOLD R prompt shows the boost speed, turns red while held, and is absent at menus and when R wouldn't help |
| `saves` | saves from v1.46 and v1.48 load with the setting at 1x, and a battle then runs at 1x |
| `presets` | battle speed, animations and text speed after a new game with each preset |
| `input` | one press moves one menu, however short; holding A or B does nothing new |
| `screens` | the action menu, L+R info screen and damage preview are pixel-identical at every speed |
| `facilities` | real first battles from the lobby counters: Battle Tower Singles and Multi (with an NPC partner), Arena and Palace: as `battles`, and what the game stored for "record this battle" |
| `playback` | a battle recorded at 3x plays back like one recorded at 1x, at 1x whatever the setting |
| `others` | a battle outside the Frontier is frame-for-frame the same at the 1x and 3x settings |

- **Parties** are text files in `parties/`, turned into party memory by `make_party.py` (its docstring has the format). Every Pokémon has one damaging move or a few in turn, so there is never more than one acceptable answer at a menu.
- **`gDebugFrontierRules`** (debug menu builds only, nothing in the game sets it) makes a debug-menu battle behave like a Frontier battle: no random number drawn per video frame. Without it, two runs of different length can never end the same.
- **`autobattle`** presses according to which menu is up and for how long, never by frame count, so its choices don't depend on speed.
- **Two kinds of bytes in `gBattleMons`** are ignored because the game never sets them: the one at 0x23 and a nickname's bytes after its end.
- **The statistics build** counts step costs in scanlines (228 to a frame), dropped frames and sound starts in `gBattleSpeedStats` (`include/battle_speed.h`). On real hardware, read them with R + START on the map, Utilities, Battle Speed (last entry); showing them starts the count again. Dropped frames may not exceed 1.5 times those of the same battle at 1x for 2x, and 1.75 times for 3x.
- **`fixtures/`** has battery saves from older versions, made with NEW GAME and one save: `v1.48-save.gz` from the v1.48 ROM and `v1.46-gcc-save.gz` from v1.46's source built with `make modern`. The released v1.46 ROM was built with agbcc; a save from that one is still missing.

## Regression suite

[`tools/regress/`](../regress/README.md) is built on `gbarun`'s interactive mode. It runs the smoke test and the battle speed tests above, and adds tests for the rest of the hack: the new game, OPTION, the boxes and the editor, the L+R screen and damage calculator, the seven facilities, old saves and the PokeDaisy table. It works offline and continues after an interruption. For a full check run `bash tools/regress/run.sh`; its README says how to set it up. A change to `gbarun.c` changes what all of its tests run on, so run it then too.
