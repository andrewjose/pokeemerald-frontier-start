# Battle Frontier Start: how it works (for software engineers)

This is for engineers who haven't worked on GBA games or decompilations. Game-specific ideas are explained as they come up.

## The starting point: a decompilation

Pokémon Emerald shipped in 2005 as a 16 MB ARM binary for the Game Boy Advance. The [pret](https://github.com/pret/pokeemerald) project rewrote it as C and assembly that compiles back to the **byte-identical** original ROM, using `agbcc`, a rebuild of the GCC 2.95-era compiler Game Freak used. "Matching" is the point: if the output hashes the same as the retail ROM, the source is a faithful model of the game.

That turns ROM hacking into normal software work. Instead of patching bytes at fixed addresses, this hack edits C functions, adds source files and lets the linker lay everything out. The cost is that the output no longer matches retail, which is why `make compare` fails on this branch.

The branch history is: pret's `master`, then TheXaman's `tx_debug_system` (a debug menu and Pokémon creator) as one commit, then one commit per version of the hack.

In v1.47 the branch was rebased: its commits were replayed on top of the current pret `master`, the way you'd rebase a feature branch onto a moved `main`. Earlier, an author-email rewrite had run over the whole history, including pret's own commits. That stripped the GPG signatures from pret's merge commits, which changed their hashes, so git no longer recognised them as the same commits and a normal `git merge` of upstream produced 316 conflicting files. After the rebase the branch descends from pret's real commits again. Upstream's 88 new commits are almost all cleanups that keep the retail ROM byte-identical (renames, compiler-workaround fixes, comments), so the game doesn't change. The useful addition is a link-time report of how full each save block is.

v1.47 also switched compilers. pret builds with `agbcc` because matching retail requires Game Freak's compiler, but this hack stopped matching retail at v1.0, so there is nothing to gain from it. The hack now builds with a current `arm-none-eabi-gcc` (`make modern`), which generates better code, turns on pret's fixes for undefined behaviour in the original code (`UBFIX`), and is what pokeemerald-expansion uses. It is also the only build that has been tested since. A GitHub Actions workflow builds every push the same way and runs a headless smoke test: an emulator library (libmgba) is driven by a script of button presses through a new game, and the test checks that the game's main callback ends up on the overworld, the way you'd assert on a state machine's final state. The one open question with a compiler switch is old saves: a battery save is the save structs copied byte for byte, so it only loads if the new compiler lays the structs out identically. Both compilers follow the same ARM layout rules, but loading a v1.46 save into the new build is the check.

v1.48 only updates the CI workflow's GitHub Actions to their current major versions, which run on Node 24; the ROM is byte-identical to v1.47.

## GBA constraints that shape the code

- **No operating system and tiny RAM.** 256 KB of slow work RAM (EWRAM) and 32 KB of fast RAM (IWRAM). The game has a small heap, so new screens allocate their state when they open and free it when they close, and they check for allocation failure.
- **The ROM is read-only.** Data that never changes (like the preset PC boxes since v1.38) can live in ROM as `const` arrays at no RAM cost.
- **Tile-based graphics.** The screen is built from 8×8-pixel tiles on up to four background layers, plus sprites. Drawing a new screen means loading tiles, palettes and "tilemaps" (grids of tile indices) into video RAM. When you open the L+R info screen, the battle's tiles are thrown away and rebuilt on exit, exactly the way the game already handles opening the bag mid-battle.
- **One frame at a time.** Everything runs from a 60 Hz main loop. Long work is split into tasks that do a little each frame, and the code waits for things like palette fades to finish over several frames.
- **The save is a fixed-size struct.** It's written to 128 KB of flash. New settings can't add fields without breaking old saves, so this hack reuses spare bits and unused event flags (see below).

## How a new game starts

Vanilla Emerald starts with Professor Birch's speech, then a moving-truck cutscene in Littleroot Town. The hack changes three places:

1. **The intro** (`main_menu.c`): the Birch sprite and speech are skipped; the code jumps to the existing "boy or girl?" and naming steps.
2. **New-game setup** (`new_game.c`): after the normal reset, it sets the story flags a finished game would have (game clear, Frontier Pass, badges, Pokédex, running shoes, Scott's intro done), gives the starting items, and warps the player to the Battle Frontier instead of the truck. **Flags** are the game's global booleans, a couple of thousand bits in the save that scripts check to decide what has happened.
3. **A script** (`data/scripts/ArchetypeSelect.inc`) runs on arrival. Emerald's events are written in a small bytecode scripting language, assembled from `.inc` files. This script shows the guide, the settings-preset menu and the fighting-style menu, then calls C functions ("specials") that build the party and fill the PC.

## The preset PC boxes

A Pokémon in the save isn't a plain struct. Its data is split into four blocks whose **order depends on the Pokémon's "personality"** (a random 32-bit value that also decides nature, gender and shininess). The blocks are then **XOR-encrypted with a key made from the personality and the original trainer's ID**, and a checksum guards the result. That's the game's anti-cheat: edit a byte naively and the checksum fails, and the Pokémon turns into a "Bad Egg".

Until v1.38 the hack built all 225 box Pokémon at new game through the game's own `CreateMon`. Making the shiny ones means searching for a personality that is shiny for the player's ID, and that took about 20 seconds.

Since v1.38 the boxes are **precomputed**: the hack was run once with a fixed trainer ID, the PC was dumped from RAM, and `tools/preset_boxes/bake.py` turned the dump into a C array. At new game each baked Pokémon is copied out of ROM and **re-keyed**: decrypted under the old ID, then re-encrypted under the player's ID and name. Shiny ones get a new shiny personality for the player's ID that keeps the same nature, gender and ability. It's the same trick as reusing a precomputed fixture instead of building it at startup, with a migration step for the one field that varies.

Up to v1.49 that search was over too small a space. A personality counts as shiny if a value computed from it and the trainer ID is below 8, so 8 values qualify, but the code only tried 0. With the low byte fixed (it decides the gender) that left 256 candidates, and for some trainer IDs none of them had the right nature: the Pokémon then changed gender or wasn't shiny at all. v1.50 tries all 8 values. The regression suite runs the game's own function for all 65,536 possible inputs and checks shininess, nature and the low byte.

## The L+R info screen

The battle engine has a controller per battler: a state machine that runs each frame while the player picks an action or move. The hack adds a check to the player's controller: if L and R are pressed together, it fades out, swaps in the info screen and records what to return to. On exit the battle screen is rebuilt with the game's own `ReshowBattleScreenAfterMenu`. No battle state is written, so the battle continues exactly as it would have.

The screen is generic: it takes one or two lists of Pokémon, so the Battle Factory rental and swap screens reuse it with their own lists.

## The damage calculator

The game computes damage inside battle-script commands that run when a move is used, and they write to shared globals as they go (current attacker, target, move, flags), with random rolls along the way. To predict damage without changing the battle, `battle_info_damage.c`:

- copies the bits of each move's script that adjust power (Hidden Power, Return, Flail, Weather Ball and so on);
- **saves every global** that the damage functions read or write, calls the game's own `CalculateBaseDamage` and the type-effectiveness logic, then **restores the globals**;
- never calls the random number generator. Instead of rolling the 85–100% damage factor, it reports the whole range.

Reusing the game's own functions means abilities, items, weather and type quirks mostly behave as in a real attack without being written twice. Not everything is shared: the type chart, the damage roll and what a move's script does before the damage step are copies, and a copy can miss something. Until v1.50 Brick Break's was missing (it breaks Reflect and Light Screen first), so its predicted damage was too low. The trade-off is that the game's functions weren't written to be called this way, so the save-and-restore list has to cover everything they touch. Not calling the random number generator matters too: each call advances it, which would change the rolls in the real battle.

The HP-bar preview (`battle_damage_preview.c`) uses the same calculator. It doesn't redraw the HP bar through the battle's code. It copies the bar's tiles, paints the forecast into them, and copies the originals back when the cursor moves.

## Battle speed

OPTION > BATTLE SPEED runs Battle Frontier battles at 2x or 3x. The code is `src/battle_speed.c`, about ten lines in the main loop (`src/main.c`), and small helpers in the engine files it asks questions of.

**The idea.** The game's main loop calls two functions, then blocks until the screen's vertical blank ("VBlank", 60 times a second). In a battle those two calls are one *step*: the rules engine and every animation advance by one tick. Nearly every delay in a battle is a count of steps, never a clock. So the way to go faster is to take two or three steps per VBlank. No animation, delay or rule had to change, and none of them knows about it.

**Why it isn't just a `for` loop.** Some of a step's work is only queued, and an interrupt handler at VBlank finishes it: copies into video memory, effects that change registers on every scanline, the start of a sound. Code written for one step per VBlank assumes that has happened before the next step. Think of a queue consumer that runs once per tick, and a producer that reuses its buffer because it knows the tick has passed. So after each step the loop asks whether anything is still waiting for VBlank. If so, the frame ends there and the next one starts afresh. It also stops at a menu (there are two kinds: a battler controller's menu, and a YES/NO box drawn by the battle script itself, which the loop only learned about in v1.50), outside the battle's own screen, and when the next step might not fit in the frame.

One example of what goes wrong without that: a cry is started, and the next step asks "is a cry playing?". The sound engine hasn't run yet, so the answer is no, and the game cancels the cry it has just started.

**Same results.** In Frontier battles the game draws a random number only when a rule asks for one, never per frame. Steps run in the same order at any speed, so the same seed and the same choices give the same battle. Other battles also draw one or two numbers per VBlank, which is one reason the option leaves them alone.

**Input.** The buttons are read once per frame. A new press counts for the frame's first step only; otherwise one A would choose FIGHT and then a move.

**Three things needed a change of their own.** Color fades and FAST text each did something once per VBlank by design, which would have held everything around them back. And the limits that stop a sound effect after 90 or 30 ticks now count video frames, or sounds would be cut short.

**Cost.** An average step takes about 15% of a frame, so three usually fit. A few heavy ones (unpacking graphics, the AI choosing a move) take longer than a frame at any speed. The loop times each step and holds back for a few frames after a heavy one, but it can't see one coming, so 2x and 3x drop slightly more frames than 1x.

**Tests.** `tools/headless/battle_speed.py` plays the same battles in an emulator library at all three speeds and compares the random number state, both parties, the outcome, the cries, and what video memory holds at every menu. That is the regression test to run after touching battle code.

**Openings.** The wipe into a battle runs before the battle exists, under the overworld's main loop, so it counts as a second speed phase. It has one extra liberty: it may repeat while copies to video memory are queued, because they all come from buffers that outlive the wipe. The intro slide shifts the screen line by line (a scanline effect), which normally ends a frame's steps; the slide rewrites all of its per-line values every step, so repeating it just keeps the newest.

**Hold R.** The speed is chosen afresh every frame, so a held button can raise it: the loop reads R and uses the R BOOST speed if that is higher than the BATTLE SPEED setting. It never lowers it. Menus still run at 1x, because the same checks end the frame there.

The "HOLD R" prompt is not a sprite or a window. It is seven background tiles swapped into the bottom border of the message box. The box's own page scrolls off screen when a menu opens, so the prompt hides and returns with it at no cost, and the tilemap entry itself records what is showing: anything that redraws the box resets the prompt, and the next frame puts it back.

## Options without breaking saves

The OPTION menu settings live in the save. The hack needed nine new ones:

- three went into **4 spare bits** already reserved in the options word (damage preview, info-screen side, and the last two bits for battle speed);
- one (R BOOST) uses a bit of the 2 bytes of padding after that word;
- five use **unused event flags** (flags 0x27–0x2B, which Emerald never touches).

Every new setting is designed so that **0 / clear means the hack's default behavior**, so a save from an older version reads the right values without migration. The settings presets just write all of these at once.

INSTANT text needed a new text-speed value. The text printer normally draws one character per frame; at INSTANT it keeps drawing until it hits a pause or a button wait, then copies the window to video RAM once.

## Keeping streaks

If you turn the GBA off mid-challenge without saving, Emerald notices on the next load and the facility's receptionist resets your streak. Each of the seven lobby scripts got one line: if the KEEP STREAK flag is set, skip the reset and just clear the "challenge in progress" status.

## Trade-offs and limits

- Everything is built for the US version (`pokeemerald`); the patch needs the US ROM.
- The ROM no longer matches retail, so pret's `make compare` can't be used as a regression test.
- Unused flags and spare bits are a finite resource. The hack documents each one it uses in `include/constants/flags.h` and `include/global.h`.

## The regression suite

There are no unit tests, because hardly any of this code runs without the console around it. `tools/regress/` tests the built ROM from the outside instead, for every feature described here. A Python harness drives an emulator library: it presses buttons, waits for the game to reach a state (never for a guessed number of frames), and then reads the game's variables by their symbol names. What a value should be comes from the spec, from the ROM's own data or from a second implementation of the formula in Python, never from an earlier run.

Results are cached the way a build system caches objects, by a hash of everything that could change them, so an interrupted run continues and a second run is cheap. Known bugs stay in the suite as expected failures. The tests are tested too: every run includes a few with a deliberately damaged ROM or save, and `--mutants` breaks the source in one small way at a time and requires the right tests to fail.

Run it after any change to the game. [tools/regress/README.md](../tools/regress/README.md) says how, and [4-regression-spec.md](4-regression-spec.md) describes each test.

The deep technical details (exact functions, files, hooks and data layouts) are in [3-technical.md](3-technical.md).
