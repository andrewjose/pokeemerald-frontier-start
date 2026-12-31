# v1.50: fixes for BUG-01 to BUG-09 (build spec)

For the agent that builds it and the one that reviews it. Base: branch `v1.50-bugfixes` (v1.49 plus the regression suite). The nine bugs are the rows XF-01 to XF-09 in section 9 of [4-regression-spec.md](4-regression-spec.md).

Everything below was tried in a scratch copy before this was written: it builds without new warnings, all eleven XF cases turned into XPASS, and the full suite with the test changes of section 4 gives 674 PASS, 5 SKIP, 1 ERROR. The ERROR (PYR-04) is a flaw in that test and passes after the change in section 4.3. "Checked" means seen in that copy; "read" means from the source only.

## 1. Summary

> Note (2026-12-31): the MD5s below, and any statement that no flag or option changes, were true before [6-v150-factory-glitch.md](6-v150-factory-glitch.md) added FACTORY GLITCH.

| Bug | Fix | File | v1.49 save |
|---|---|---|---|
| BUG-01, 02 | Search the 8 shiny values as well as the 256 middle bytes; never change the low byte | `src/preset_parties.c` | Pokemon already made stay as they are; EDIT repairs them |
| BUG-03 | Drop the fateful-encounter test for Mew and Deoxys | `src/battle_util.c` | works at once |
| BUG-04 | The calculator ignores the screens for Brick Break | `src/battle_info_damage.c` | works at once |
| BUG-05 | New game sets the heal location; CONTINUE fills in a missing one | `src/new_game.c`, `src/overworld.c` | repaired at CONTINUE |
| BUG-06 | `>=` always | `src/battle_factory.c` | works at once; rentals of a round in progress keep their IVs |
| BUG-07 | The EV rule stops at the last EV cell | `src/pokemon_editor.c` | works at once |
| BUG-08 | Read the ability from the species table, without `GetAbilityBySpecies` | `src/battle_info_screen.c`, `src/battle_info_damage.c` | works at once |
| BUG-09 | Battle speed also knows the script's YES/NO box | `src/battle_speed.c` | works at once |

No struct, save field, flag or option changes. EWRAM, SaveBlock1, SaveBlock2 and storage use are the same as in v1.49 (checked). A v1.50 save still loads in v1.48 (SAV-11, checked).

**The full source change is the diff in section 7.** It is also in `/tmp/spec150/v150-src.patch`, and the test, mutant and `docs/4` table changes are in `/tmp/spec150/v150-tests.patch`. If those files are there, start with `git apply /tmp/spec150/v150-src.patch /tmp/spec150/v150-tests.patch` (both apply to this branch, checked), then read each change against this spec. If they are gone, sections 3, 4 and 7 are enough.

With this diff and arm-none-eabi-gcc 13.2.1 the ROM's MD5 is `dfaa99a1b312fcfce906f3e8ebdc6cb4` and the statistics ROM's `277b443d6c31e7ed6eedf7b06ba4233b`. Comments don't change it; any other difference in code does.

## 2. Claims in section 9 that are wrong or incomplete

- **BUG-09, the HOLD R tab.** XF-09 tests at 3x with the default R BOOST of 3x. There R gives nothing, so `BattleSpeed_BoostAvailable` returns 0 and no tab is ever drawn: that half of the test could not fail. The tab does stay up at 1x and 2x (checked at 1x: with the fix taken out, tiles 117 to 123 are on the screen). The new test covers 1x with R held.
- **BUG-06, which streaks.** Not only 56 to 62. The better rentals use the next round's row (`challengeNum + 1`, `src/battle_factory_screen.c`), so rentals are hit from 49. In the v1.49 ROM the two bytes behind the table are 110 and 0 (checked). 110 is above 31 and means random IVs. The 0 is the row's "last battle" value, so at a streak of 56 to 62 the seventh opponent has **0 in every IV**, where 31 is meant.
- **BUG-02, how often.** 9,935 of 65,536 values reach the fallback, and 8,107 (12 percent of new games) change at least one gender (checked with the program of section 3.1).
- **BUG-01, line 826 and the freeze.** Right as described.
- **BUG-03, 04, 05, 07, 08.** Right as described.

## 3. The fixes

### 3.1 BUG-01 and BUG-02: shiny re-keying

**Cause (read, checked).** A personality is shiny when the XOR of its halves differs from the XOR of the trainer ID's halves (`key`) by less than 8. `GetShinyPersonalityForOtId` tries only a difference of 0. With the low byte fixed that leaves 256 candidates, and for some keys they reach only a few of the 25 natures. (`0xFFFE`: the high half is almost the complement of the low one, so the personality moves in steps of 65,535 x 256, which is 10 modulo 25, and only 5 natures come up.) Then the fallback changes the low byte, which decides the gender (BUG-02), and if that fails too the old personality comes back, not shiny for this player (BUG-01), after 33,000 divisions per Pokemon.

**Change.** For each low half `lo` (low byte kept, next byte 0 to 255) try all 8 differences: `((key ^ lo ^ i) << 16) | lo`. Remove the fallback loop. The caller, `LoadBakedBoxes`, stays as it is; so must the function's name, signature and first line, because the test cuts it out of the source.

**The order of the loops matters.** With the 8 differences as the outer loop the results are just as right, but one search can take 1,797 tries and one new game 108,019 (about 6 seconds). With them as the inner loop it is 80 and 5,296.

**Proof.** A host C program with the old and the new function, over all 65,536 values of `otHi ^ otLo` (nothing else of the trainer ID is used):

| | v1.49 | v1.50 |
|---|---|---|
| Keys for which one of the 83 is not shiny | 277 (all 83 for `0xFFFE`) | **0** |
| Keys for which one of the 83 changes gender | 8,107 | **0** |
| Results with another nature | 0 (read) | **0** |
| Keys that reach the fallback, which gives up the low byte | 9,935 | **0** (it is gone) |
| Tries for one Pokemon, most | 33,024 | **80** |
| Tries for all 83, most (median) | 2,740,992 | **5,296** (1,539) |

And for any Pokemon, not only these 83: all 65,536 keys x 256 low bytes x 25 natures have a solution, within 80 tries. So the last `return oldPersonality` can't be reached; it is there for the compiler.

2,740,992 tries took 9,677 frames in v1.49, so the worst v1.50 game needs about 19 frames (0.3 s) [estimate from that rate].

**What else hangs on the personality.** Ability: stored as its own bit in Generation 3, not read from the personality; and bit 0 is kept anyway. Unown's letter, Spinda's spots and Wurmple's evolution do depend on the other bytes, but none of the three is among the 21 shiny species in the boxes (checked). If a re-bake ever adds a shiny Unown or Spinda, this function must learn about it. The order of the data blocks changes with the personality; `SetBoxMonPersonalityAndOtId` already handles that. The RECOMMENDED party is copied from the boxes after re-keying, so it is fixed too.

**Side effect.** Ordinary trainer IDs also get other shiny personalities than in v1.49. Nothing depends on the value.

**Existing saves: only new games benefit.** No migration, on purpose:
- A wrong gender can't be told from one that the player chose in EDIT.
- A lost shiny could be recognised, but rewriting Pokemon in boxes and party at load is a risk to every save for the sake of 0.4 percent of them.
- The player can repair it: EDIT > SHINY keeps nature and gender, and EDIT > GENDER keeps nature and shininess (`SetPersonalityTraits`, read; EDT-04 tests it). Say so in the changelog.

Verified by: BOX-10 (all 65,536 keys through the game's own function; `0xFFFE0000` live, within 600 frames), BOX-11 (`0x00003F43` live), BOX-05, BOX-09.

### 3.2 BUG-03: Mew and Deoxys

**Cause (read, checked).** `IsMonDisobedient` asks `IsBattlerModernFatefulEncounter` first. For a Mew or Deoxys without the fateful-encounter bit the whole block of "obeys because..." tests is skipped, `obedienceLevel` stays 0, and the Pokemon almost never obeys. All four in the PC have the bit clear.

**Change.** Remove `IsBattlerModernFatefulEncounter` and the `if` around the block; the block's contents move one level out. Mew and Deoxys then follow the rules for any Pokemon.

**Why not set the bit in the data.** That would need a re-bake or a write at new game, would not reach existing saves, and would miss a Mew made with EDIT, which has no bit either. The code change covers all three.

**Risks.** The other code that reads the bit (link trades in `src/trade.c`, and places that copy it to a new Pokemon) stays. Enemy Pokemon returned "obedient" before this block and still do. A Mew that obeys draws no random numbers here where it drew some before, but only outside the Frontier: Mew and Deoxys are banned in the facilities, and only facility and link battles can be recorded, so no recording changes.

Verified by: NG-19 (both species), NG-15 (another trainer's Pokemon still disobeys without badges).

### 3.3 BUG-04: Brick Break in the calculator

**Cause (read, checked).** `BattleScript_EffectBrickBreak` runs `removelightscreenreflect` before `critcalc` and `damagecalc`. The calculator hands the live side status to `CalculateBaseDamage`.

**Change.** In `BaseDamage` (`src/battle_info_damage.c`) copy the side status into a local, clear `SIDE_STATUS_REFLECT | SIDE_STATUS_LIGHTSCREEN` in the copy for `EFFECT_BRICK_BREAK`, and pass the copy. `gSideStatuses` itself is never written, so the battle is untouched. The HP-bar preview uses the same function and is fixed with it.

**The condition on sides.** The game clears the side opposite the *attacker*, not the target's. In a double battle Brick Break can be aimed at the partner, and then the player's own Reflect still counts. Hence `GetBattlerSide(attacker) != GetBattlerSide(defender)`. This branch is read, not tested: no test aims at the partner.

Nothing else changes: critical hits ignore screens already, and a Ghost stays immune, because `typecalc2` after the animation sets that again.

Verified by: CALC-11 (predicted 140, real 140; before: 71), CALC-10 and INF-07 (no trace), CALC-01 to CALC-09, PRV.

### 3.4 BUG-05: heal location

**Cause (read, checked).** `setrespawn` in the truck's script is the only thing in vanilla's opening that sets `gSaveBlock1Ptr->lastHealLocation`, and this hack skips the truck. The field stays zero: map 0.0, which is Petalburg City, at (0, 0).

**Change, new games.** In `NewGameInitData`, `SetLastHealLocationWarp(HEAL_LOCATION_BATTLE_FRONTIER_OUTSIDE_EAST)`: the same place the Frontier's Pokemon Center sets. Put it **before** the comment "Warp to the Battle Frontier OutsideWest plaza"; right after `WarpIntoMap()` it would break MUT-04's patch. It needs `#include "constants/heal_locations.h"` (generated by the build).

**Change, existing saves.** In `CB2_ContinueSavedGame`, before `LoadSaveblockMapHeader()`: if `mapGroup`, `mapNum`, `warpId`, `x` and `y` are all 0, set the same location. This is safe because no real heal location looks like that: `SetLastHealLocationWarp` always writes `warpId` as -1, Petalburg's included. A save that has been to any Pokemon Center is left alone. The save file changes only when the player next saves.

**Risk.** The suite compares every byte of SaveBlock1 after CONTINUE with the file, so SAV-02, 03, 05, 06 and 08 fail until they know about this (section 4.2).

Verified by: NG-20, SAV-02, SAV-03, SAV-05, SAV-06, SAV-08; SAV-11 (a new save in v1.48).

### 3.5 BUG-06: Factory IV table

> Note (2026-12-31): the statement below that vanilla's effect cannot be reproduced is superseded by [6-v150-factory-glitch.md](6-v150-factory-glitch.md). The two bytes come from the next table in the source, so their effect can be reproduced; it is now OPTION > FACTORY GLITCH. The opponent with 0 IVs is a doubles matter (in singles only with FACTORY IVS = VANILLA).

**Cause (read, checked).** `sFixedIVTable` has 8 rows; without `BUGFIX`, `challengeNum > 8` lets row 8 through. `BUGFIX` is not defined by `make modern` (only `UBFIX`).

**Change.** Keep only the `>=` line in `GetFactoryMonFixedIV`, without the `#ifdef`. Don't define `BUGFIX` for the whole build: 86 other places would change with it. Correct the comment above the function, which describes the Tower-streak mistake as if it were still there.

**What the player notices** at a Factory streak of 49 and up: rentals have 31 in every IV instead of random ones, and at 56 to 62 so do the opponents (before: random, and 0 for the last one). That is the table's intent and what every later round already had.

**FACTORY IVS set to VANILLA** brings back only what OPTION says it does, the Tower's streak. It does not bring back the read past the table: what is behind the table depends on the build, so vanilla's effect isn't reproduced by it anyway.

Verified by: FAC-12, which calls the function in the game for 0 to 11 and 255 rounds; FAC-08, FAC-05.

### 3.6 BUG-07: R on Friend

**Cause (read, checked).** `CELL_FRIEND` comes after `CELL_EV6` in the enum, so `cell >= CELL_EV1` takes it for an EV.

**Change.** `if (cell >= CELL_EV1 && cell <= CELL_EV6 && spec->rValue >= 252)`. The other `>= CELL_EV1` tests in this file (`CellStat`, `GetCellNumber`, `SetCellNumber`, and earlier in `GetNumberSpec`) either follow a test for `CELL_FRIEND` or are never called with it (read).

Verified by: EDT-06[friendship]; EDT-06[EV] (R on an EV still gives 252).

### 3.7 BUG-08: `gLastUsedAbility`

**Cause (read, checked).** `GetAbilityBySpecies` stores its answer in `gLastUsedAbility`. `GatherPageData` and `DamageCalc_InitMon` call it for Pokemon that are not in battle.

**Change.** At both places read `gSpeciesInfo[species].abilities[abilityNum]`. `abilityNum` is one bit and the array has two entries. Don't change `GetAbilityBySpecies`: the engine calls it when Pokemon are sent out.

No other write to battle memory is left: INF-07 now compares all 31 pieces of its set (checked). The party menu and the summary screen still write `gLastUsedAbility` when opened in battle, as in vanilla.

Verified by: INF-07, XFC-02 (in six facilities), INF-08 (a whole battle with the screen opened every turn).

### 3.8 BUG-09: the "switch?" question

**Cause (read, checked).** `Cmd_yesnobox` is a command of the battle script; no battler's controller function changes, so `PlayerControllerWantsInput` says no.

**Change.** In `src/battle_speed.c` add `IsPlayerChoosing()`: `PlayerControllerWantsInput()`, or the script stands at `B_SCR_OP_YESNOBOX` with `gBattleCommunication[0] == 1` (the box is drawn and waits). Use it in `GetStopReason` and `UpdateBoostPrompt`. No new include is needed. Leave `PlayerControllerWantsInput` alone: CAN-02 disables it by name.

**Why it can't disturb a battle.** It only reads. It can only end a frame's steps earlier, which is what every other stop does; steps still run in the same order, and in Frontier battles nothing is drawn per frame, so results stay the same at every speed. Recordings always run at 1x and never get here. The script pointer is NULL before the first battle, and otherwise points at a command in ROM; it stands on the YES/NO command only while that runs. The step that draws the box still counts at battle speed, and the frame ends right after it.

**Same box, one more place.** "Use next POKeMON?" after a loss in a wild battle (Battle Pyramid, Pike) is the same command and is fixed too. The two boxes for learning a move are other commands; they need experience, which Frontier battles don't give, so they are left out.

Verified by: SPX-15, SPX-14, all of SPD and SPX, XFC-01, SAV-10 (a v1.48 recording).

## 4. Tests

### 4.1 Where the nine rows go

All become normal tests and leave section 9. Write each as a plain check of the right result, without `known_bug` and without "or as in v1.49".

| Was | Becomes | Pri, tier, cases | Changes beside ID, priority and `xfail` |
|---|---|---|---|
| XF-01 | **BOX-10**, same name | P1, R/f, 2 | The C program also requires the nature and the low byte to be kept. The live case waits at most 600 frames and runs `check_boxes(..., same_gender=True)` |
| XF-02 | **BOX-11**, same name | P1, R/f, 1 | `check_boxes(t, after_new_game(t, 0x00003F43), same_gender=True)` |
| XF-03 | **NG-19**, same name | P1, R/f, 2 | r0 == 0 |
| XF-04 | **CALC-11**, same name | P1, R/f, 1 | predicted == real |
| XF-05 | **NG-20**, same name | P1, R/q, 1 | The 8 bytes equal `struct.pack('<bbbxhh', 26, 14, -1, 3, 52)`; needs `import struct` |
| XF-06 | **FAC-12**, same name | P1, R/q, 1 | Now at run time: `g.call('GetFactoryMonFixedIV', n, last)` for n in 0 to 11 and 255 against the table written out in the test. Remove `SOURCE` and `import subprocess` |
| XF-07 | folded into EDT-06[friendship] | | `['R']` gives 255 instead of `['R', 'UP', 'UP', 'UP']` |
| XF-08 | folded into INF-07 | | Remove `KNOWN_CHANGED`; compare all 31 pieces |
| XF-09 | **SPX-15**, same name | P1, T/f, 2 | Cases `3x` and `1x, R held`: 20 frames, all one step, no tab; at 1x the tab is back after B |

`registry.py`: `XF_PARTS = {}`, with a comment on how to add one. `test_harness.py`, HAR-13: 285 rows. Remove mentions of XF from the files' first lines.

### 4.2 Tests that must follow the fixes

- **SPX-14**: at the "switch?" box, `hand.one_step('the "switch?" box')` in place of `g.run(20)`.
- **`test_saves.py`** (BUG-05): add `(0x1C, 0x24)` to `CHANGES['SB1']`, a named field `'heal location': sb1[0x1C:0x24]` in `fields`, and in `same_fields`: if WANT has 8 zero bytes there, want the Frontier's location instead. GOT is never adjusted, so a save that is not repaired fails.

### 4.3 PYR-04

This test picks a spot 4 tiles away with the path finder, which takes the border around the map (7 cells on each side) as ground. v1.50's new game takes another number of frames, so the Pyramid draws another floor, the player stands at (0, 24), and the test wants to walk to (-1, 24). It is the test, not the game: add `0 <= a < 32 and 0 <= b < 32` to the condition for `spots` (a floor is 32 x 32). Checked: passes on the v1.49 and the v1.50 ROM.

### 4.4 Mutants

Two patches no longer apply and must be made again with the same meaning: **MUT-47** (`GetStopReason`, now `IsPlayerChoosing()`) and **MUT-50** (`UpdateBoostPrompt`, the same). The other 98 still apply (checked with `patch --dry-run -F0`).

Eleven new ones. All thirteen were killed in the scratch copy. The review added a twelfth, MUT-112: no save in the suite had a real heal location, so a repair that overwrote every one would have passed. The played saves of SAV-05 and SAV-08 now have Petalburg City's.

| ID | Part | Change | Must fail |
|---|---|---|---|
| MUT-101 | 3 | `key ^ lo ^ i` becomes `key ^ lo` | BOX-10[all trainer IDs], BOX-10[0xFFFE0000] |
| MUT-102 | 3 | `oldPersonality & 0xFF` becomes `& 1` | BOX-10[all trainer IDs], BOX-11 |
| MUT-103 | 1 | `IsMonDisobedient` returns `DISOBEDIENCE_IGNORED` for Mew and Deoxys before the v1.50 comment | NG-19[Mew], NG-19[Deoxys] |
| MUT-104 | 4 | Brick Break clears only the Light Screen bit | CALC-11 |
| MUT-105 | 1 | Delete the `SetLastHealLocationWarp` line of `new_game.c` | NG-20 |
| MUT-106 | 9 | `overworld.c`: `y == 0` becomes `y == 1` | SAV-02, SAV-03, SAV-06 |
| MUT-107 | 7 | `>=` becomes `>` | FAC-12 |
| MUT-108 | 3 | Drop `cell <= CELL_EV6` | EDT-06[friendship] |
| MUT-109 | 4 | `GatherPageData` calls `GetAbilityBySpecies` again | INF-07 |
| MUT-110 | 4 | `DamageCalc_InitMon` calls `GetAbilityBySpecies` again | INF-07 |
| MUT-111 | 5 | `gBattleCommunication[0] == 1` becomes `== 2`; `stats = true` | SPX-14, SPX-15 |
| MUT-112 | 9 | `overworld.c`: set the location without the test | SAV-05[v1.48], SAV-05[v1.46-gcc], SAV-08 |

## 5. Documents

The version number is only in documents: the ROM shows none, and no source file or Makefile holds one (checked with grep). The PKDAISY table's "version 1" is the table's format; leave it.

| File | Change |
|---|---|
| `README.md` | Current version v1.50; the `.bps` name and the result's MD5 in the install steps; a changelog entry above v1.49 (below). |
| `docs/1-overview.md` | A line under "Other things to know": v1.50 fixes nine small bugs, saves carry over, and the way to repair an old save's Pokemon with EDIT. "It's hidden at menus" and "obeys you" are now true as written. |
| `docs/2-engineering.md` | *Preset PC boxes*: a short paragraph on the bug as a search space that was too small: shiny allows 8 values, the code tried one, and for some trainer IDs no candidate had the right nature; proven over all 65,536 inputs. *Damage calculator*: soften "with no second implementation to drift out of sync": the type chart, the roll and what a move's script does before the damage are copies, and Brick Break's was missing. *Battle speed*, at "It also stops at a menu": menus are of two kinds, a battler's controller and a box of the battle script. |
| `docs/3-technical.md` | "at v1.49" becomes v1.50. *New game*: the heal location and the repair in `CB2_ContinueSavedGame`. *Baking*: how `GetShinyPersonalityForOtId` searches, the loop order and its bounds; not good for a shiny Unown or Spinda. *L+R info screen* / *Damage calculator*: `GetAbilityBySpecies` writes `gLastUsedAbility`; Brick Break and the attacker's side. *Battle speed*: the `MENU` row gets the YES/NO box, and the prompt is cleared while `IsPlayerChoosing()`. *Battle Factory IV fix*: the table bound, what was behind it in v1.49 (110 and 0), and that VANILLA doesn't restore it. A new line on Mew and Deoxys. |
| `docs/4-regression-spec.md` | Tables, totals, sections 1, 3.3, 9, 10, 11.2, 12, 13, Appendix A (4, 9, 15, 21) and B (2). In the patch, except the State paragraph of section 1: write that from the final runs. |
| `docs/pokedaisy.md` | The table's address in the v1.50 ROM (`0x08784330` for the MD5 in section 1; the build prints it). |
| `tools/headless/newgame.txt` | First comment: v1.47 to v1.50. |
| `tools/regress/progress/part*.md` | A row for v1.50 in parts 1, 3, 4, 5, 7 and 9 with commands and results; then `run.sh --write-resume`. Leave old rows as they are. |

Totals for `docs/4`: 285 IDs and 680 cases (P0 99 IDs, 162 cases; P1 150, 343; P2 36, 175), no expected failures. Section 9's list of fixed bugs must not have a column named `ID`, or HAR-13 reads it as tests.

Changelog entry:

> ### Bug fixes (v1.50)
> - Shiny Pokémon in the starting PC boxes stay shiny and keep their gender for every trainer ID. Before, about 1 new game in 8 had at least one with the wrong gender, and about 1 in 240 had some that weren't shiny. In the worst case the game also stood still for over two minutes. This helps new games; in an older save, change SHINY or GENDER with EDIT.
> - Mew and Deoxys obey you outside the Frontier too.
> - The damage shown for Brick Break no longer counts the Reflect that it breaks.
> - Blacking out or using Teleport before your first visit to the Frontier's Pokémon Center takes you there, not to Petalburg City. Older saves are fixed when you continue.
> - Battle Factory: from a streak of 49, rental Pokémon, and from 56 opponents too, have the IVs they should. The last opponent of the ninth round had 0 in every IV.
> - Pokémon editor: R on Friend gives 255, not 252.
> - "Will you change POKéMON?" runs at normal speed and hides the HOLD R tab, like other menus.
> - The L+R screen no longer changes the game's note of the last ability used. No effect on play was known.
> - Saves from v1.49 carry over.

## 6. Order of work, commands, acceptance

`setup.sh` has been run on this machine. It has 2 cores; run one build or suite at a time.

1. Source changes, then `make modern -j2` and `make modern -j2 BATTLE_SPEED_STATS=1`: no warnings. Compare the MD5s with section 1.
2. Tests, registry, mutants, `docs/4`. Then
   `bash tools/regress/run.sh --only HAR-13,HAR-02,BOX,EDT-06,INF-07,NG-15,NG-19,NG-20,SAV,CALC-10,CALC-11,FAC-12,PYR-04,SPX-14,SPX-15,XFC-02 --force` (about 2 minutes): only SAV-04, SAV-05[v1.46-rel] and SAV-12 may SKIP.
3. `bash tools/regress/run.sh --mutants MUT-47,MUT-50,MUT-101,MUT-102,MUT-103,MUT-104,MUT-105,MUT-106,MUT-107,MUT-108,MUT-109,MUT-110,MUT-111` (about 4 minutes): 13 of 13 killed.
4. The other documents.
5. `bash tools/regress/run.sh --tier quick`, then `bash tools/regress/run.sh` (about 30 minutes). A command in the foreground is cut off after 10 minutes: run it in the background and start it again if it stops; it continues where it was. Accept: 675 PASS, 5 SKIP (the three above and the two pictures of INF-16), 0 of everything else, 680 of 680 cases.
6. Before the release, once: `--mutants` without a list, 112 of 112 (well over an hour here). A new ROM makes every old verdict stale. It can be left to the reviewer.

**For the reviewer.** Look hardest at: the condition in `CB2_ContinueSavedGame` (it writes to old saves); that nothing in `IsMonDisobedient` but the removed test changed; that `same_fields` adjusts only WANT; that no test accepts the old result any more. Run the program of section 3.1 again yourself, as BOX-10[all trainer IDs] does.

**Playtest checklist for Andrew** (what the suite can't judge): continue your save and look at the party, boxes and streaks; a Tower battle at 3x with style SHIFT, to see the "switch?" box; Brick Break into Reflect with the HP-bar preview; EDIT, Friend, R.

**Decisions with a default**

| Question | Default |
|---|---|
| Repair a missing heal location in old saves at CONTINUE? | Yes. |
| Rewrite shiny Pokemon in old saves? | No: EDIT does it. |
| Should FACTORY IVS = VANILLA bring back the read past the table? | No. |
| The README names a patch that isn't released yet. When does it go to `frontier-start`? | Together with the release. Until then it stays on this branch. |

> Note (2026-12-31): the "Should FACTORY IVS = VANILLA bring back the read past the table?" decision is superseded by [6-v150-factory-glitch.md](6-v150-factory-glitch.md): the effect is back as its own row, FACTORY GLITCH.

## 7. The source change

```diff
diff --git a/src/battle_factory.c b/src/battle_factory.c
index 0496143..2d1d391 100644
--- a/src/battle_factory.c
+++ b/src/battle_factory.c
@@ -733,9 +733,9 @@ static void RestorePlayerPartyHeldItems(void)
 // the last trainer in each challenge. Noland is an exception
 // to this, as he uses the IVs that would be used by the regular
 // trainers 2 challenges ahead of the current one.
-// Due to a mistake in FillFactoryFrontierTrainerParty, the
-// challenge number used to determine the IVs for regular trainers
-// is Battle Tower's instead of Battle Factory's.
+// In vanilla, a mistake in FillFactoryFrontierTrainerParty takes the
+// challenge number of the regular trainers from the Battle Tower's
+// streak. Here it is the Factory's, unless OPTION > FACTORY IVS says VANILLA.
 u8 GetFactoryMonFixedIV(u8 challengeNum, bool8 isLastBattle)
 {
     u8 ivSet;
@@ -744,11 +744,8 @@ u8 GetFactoryMonFixedIV(u8 challengeNum, bool8 isLastBattle)
 // The Factory has an out-of-bounds access when generating the rental draft for round 9 (challengeNum==8),
 // or the "elevated" rentals from round 8 (challengeNum+1==8)
 // This happens to land on a number higher than 31, which is interpreted as "random IVs"
-#ifdef BUGFIX
+// v1.50: always the fix. Those rounds use the table's last row (31 for every IV).
     if (challengeNum >= ARRAY_COUNT(sFixedIVTable))
-#else
-    if (challengeNum > ARRAY_COUNT(sFixedIVTable))
-#endif
         ivSet = ARRAY_COUNT(sFixedIVTable) - 1;
     else
         ivSet = challengeNum;
diff --git a/src/battle_info_damage.c b/src/battle_info_damage.c
index 957c9b4..b385206 100644
--- a/src/battle_info_damage.c
+++ b/src/battle_info_damage.c
@@ -112,7 +112,7 @@ void DamageCalc_InitMon(struct DamageCalcMon *calcMon, struct Pokemon *party, u8
     bmon->spAttackIV = GetMonData(mon, MON_DATA_SPATK_IV);
     bmon->spDefenseIV = GetMonData(mon, MON_DATA_SPDEF_IV);
     bmon->abilityNum = GetMonData(mon, MON_DATA_ABILITY_NUM);
-    bmon->ability = GetAbilityBySpecies(bmon->species, bmon->abilityNum);
+    bmon->ability = gSpeciesInfo[bmon->species].abilities[bmon->abilityNum]; // GetAbilityBySpecies writes gLastUsedAbility
     bmon->types[0] = gSpeciesInfo[bmon->species].types[0];
     bmon->types[1] = gSpeciesInfo[bmon->species].types[1];
     bmon->personality = GetMonData(mon, MON_DATA_PERSONALITY);
@@ -219,10 +219,15 @@ static s32 BaseDamage(const struct DamageCalcMon *attacker, const struct DamageC
 {
     struct BattlePokemon atk = attacker->mon;
     struct BattlePokemon def = defender->mon;
+    u16 sideStatus = gSideStatuses[GetBattlerSide(defender->battler)];
     s32 damage;
 
+    // Cmd_removelightscreenreflect: Brick Break breaks the screens on the side facing the user before the damage is worked out
+    if (gBattleMoves[move].effect == EFFECT_BRICK_BREAK && GetBattlerSide(attacker->battler) != GetBattlerSide(defender->battler))
+        sideStatus &= ~(SIDE_STATUS_REFLECT | SIDE_STATUS_LIGHTSCREEN);
+
     gCritMultiplier = critMultiplier;
-    damage = CalculateBaseDamage(&atk, &def, move, gSideStatuses[GetBattlerSide(defender->battler)],
+    damage = CalculateBaseDamage(&atk, &def, move, sideStatus,
                                  power, typeOverride, attacker->battler, defender->battler);
     damage = damage * critMultiplier * dmgMultiplier;
 
diff --git a/src/battle_info_screen.c b/src/battle_info_screen.c
index a052766..57e80e8 100644
--- a/src/battle_info_screen.c
+++ b/src/battle_info_screen.c
@@ -1679,7 +1679,7 @@ static void GatherPageData(struct InfoPageData *data, u8 side, u8 partyIndex)
     else
     {
         data->active = FALSE;
-        data->ability = GetAbilityBySpecies(data->species, GetMonData(mon, MON_DATA_ABILITY_NUM));
+        data->ability = gSpeciesInfo[data->species].abilities[GetMonData(mon, MON_DATA_ABILITY_NUM)]; // GetAbilityBySpecies writes gLastUsedAbility
         data->item = GetMonData(mon, MON_DATA_HELD_ITEM);
         data->hp = GetMonData(mon, MON_DATA_HP);
         data->maxHp = GetMonData(mon, MON_DATA_MAX_HP);
diff --git a/src/battle_speed.c b/src/battle_speed.c
index 342c960..bfe975b 100644
--- a/src/battle_speed.c
+++ b/src/battle_speed.c
@@ -121,6 +121,15 @@ static bool32 IsScanlineEffectWaiting(void)
     return gMain.inBattle && !IsBattleIntroSliding();
 }
 
+// The player is choosing something: at a menu of a battler's controller, or at a YES/NO box of the
+// battle script ("Will you change POKeMON?"), which no controller knows about
+static bool32 IsPlayerChoosing(void)
+{
+    if (PlayerControllerWantsInput())
+        return TRUE;
+    return gBattlescriptCurrInstr != NULL && *gBattlescriptCurrInstr == B_SCR_OP_YESNOBOX && gBattleCommunication[0] == 1;
+}
+
 static u32 BaseSpeed(void)
 {
     u32 speed = gSaveBlock2Ptr->optionsBattleSpeed;
@@ -175,7 +184,7 @@ static u32 GetStopReason(u32 now, u32 vblanks)
 {
     if (!IsSpeedPhase())
         return STOP_NOT_IN_BATTLE;
-    if (gMain.inBattle && PlayerControllerWantsInput())
+    if (gMain.inBattle && IsPlayerChoosing())
         return STOP_MENU;
     if (IsScanlineEffectWaiting())
         return STOP_SCANLINE;
@@ -272,7 +281,7 @@ static void UpdateBoostPrompt(void)
         return;
 
     boost = BattleSpeed_BoostAvailable();
-    if (boost != 0 && !PlayerControllerWantsInput())
+    if (boost != 0 && !IsPlayerChoosing())
     {
         tile = PROMPT_TILE + (boost - 2) * 2 * PROMPT_WIDTH;
         if (gMain.heldKeysRaw & R_BUTTON)
diff --git a/src/battle_util.c b/src/battle_util.c
index 8949cdb..89f2597 100644
--- a/src/battle_util.c
+++ b/src/battle_util.c
@@ -3896,16 +3896,6 @@ u8 GetMoveTarget(u16 move, u8 setTarget)
     return targetBattler;
 }
 
-static bool32 IsBattlerModernFatefulEncounter(u8 battler)
-{
-    if (GetBattlerSide(battler) == B_SIDE_OPPONENT)
-        return TRUE;
-    if (GetMonData(&gPlayerParty[gBattlerPartyIndexes[battler]], MON_DATA_SPECIES, NULL) != SPECIES_DEOXYS
-        && GetMonData(&gPlayerParty[gBattlerPartyIndexes[battler]], MON_DATA_SPECIES, NULL) != SPECIES_MEW)
-            return TRUE;
-    return GetMonData(&gPlayerParty[gBattlerPartyIndexes[battler]], MON_DATA_MODERN_FATEFUL_ENCOUNTER, NULL);
-}
-
 u8 IsMonDisobedient(void)
 {
     s32 rnd;
@@ -3917,28 +3907,27 @@ u8 IsMonDisobedient(void)
     if (GetBattlerSide(gBattlerAttacker) == B_SIDE_OPPONENT)
         return DISOBEDIENCE_OBEDIENT;
 
-    if (IsBattlerModernFatefulEncounter(gBattlerAttacker)) // only false if illegal Mew or Deoxys
-    {
-        if (gBattleTypeFlags & BATTLE_TYPE_INGAME_PARTNER && GetBattlerPosition(gBattlerAttacker) == 2)
-            return DISOBEDIENCE_OBEDIENT;
-        if (gBattleTypeFlags & BATTLE_TYPE_FRONTIER)
-            return DISOBEDIENCE_OBEDIENT;
-        if (gBattleTypeFlags & BATTLE_TYPE_RECORDED)
-            return DISOBEDIENCE_OBEDIENT;
-        if (!IsOtherTrainer(gBattleMons[gBattlerAttacker].otId, gBattleMons[gBattlerAttacker].otName))
-            return DISOBEDIENCE_OBEDIENT;
-        if (FlagGet(FLAG_BADGE08_GET))
-            return DISOBEDIENCE_OBEDIENT;
+    // v1.50: vanilla also wants the fateful-encounter bit of a Mew or Deoxys here, or it never
+    // obeys. This hack hands both out (PC boxes, EDIT), so they follow the rules for any Pokemon.
+    if (gBattleTypeFlags & BATTLE_TYPE_INGAME_PARTNER && GetBattlerPosition(gBattlerAttacker) == 2)
+        return DISOBEDIENCE_OBEDIENT;
+    if (gBattleTypeFlags & BATTLE_TYPE_FRONTIER)
+        return DISOBEDIENCE_OBEDIENT;
+    if (gBattleTypeFlags & BATTLE_TYPE_RECORDED)
+        return DISOBEDIENCE_OBEDIENT;
+    if (!IsOtherTrainer(gBattleMons[gBattlerAttacker].otId, gBattleMons[gBattlerAttacker].otName))
+        return DISOBEDIENCE_OBEDIENT;
+    if (FlagGet(FLAG_BADGE08_GET))
+        return DISOBEDIENCE_OBEDIENT;
 
-        obedienceLevel = 10;
+    obedienceLevel = 10;
 
-        if (FlagGet(FLAG_BADGE02_GET))
-            obedienceLevel = 30;
-        if (FlagGet(FLAG_BADGE04_GET))
-            obedienceLevel = 50;
-        if (FlagGet(FLAG_BADGE06_GET))
-            obedienceLevel = 70;
-    }
+    if (FlagGet(FLAG_BADGE02_GET))
+        obedienceLevel = 30;
+    if (FlagGet(FLAG_BADGE04_GET))
+        obedienceLevel = 50;
+    if (FlagGet(FLAG_BADGE06_GET))
+        obedienceLevel = 70;
 
     if (gBattleMons[gBattlerAttacker].level <= obedienceLevel)
         return DISOBEDIENCE_OBEDIENT;
diff --git a/src/new_game.c b/src/new_game.c
index 57c83c3..17d67e5 100644
--- a/src/new_game.c
+++ b/src/new_game.c
@@ -44,6 +44,7 @@
 #include "berry_powder.h"
 #include "mystery_gift.h"
 #include "union_room_chat.h"
+#include "constants/heal_locations.h"
 #include "constants/items.h"
 #include "constants/item.h"
 #include "constants/vars.h"
@@ -280,6 +281,8 @@ void NewGameInitData(void)
     gSaveBlock2Ptr->optionsBattleSpeed      = OPTIONS_BATTLE_SPEED_1X;
     gSaveBlock2Ptr->optionsBoost2x          = FALSE;
     gSaveBlock2Ptr->optionsButtonMode       = OPTIONS_BUTTON_MODE_NORMAL; // v1.34: was L=A
+    // v1.50: the skipped truck script set this. White-out and Teleport go there.
+    SetLastHealLocationWarp(HEAL_LOCATION_BATTLE_FRONTIER_OUTSIDE_EAST);
     // Warp to the Battle Frontier OutsideWest plaza.
     // x=26, y=40 places the player in the central open area between facilities.
     SetWarpDestination(MAP_GROUP(MAP_BATTLE_FRONTIER_OUTSIDE_WEST),
diff --git a/src/overworld.c b/src/overworld.c
index 8072ff8..7585f3b 100644
--- a/src/overworld.c
+++ b/src/overworld.c
@@ -60,6 +60,7 @@
 #include "wild_encounter.h"
 #include "frontier_util.h"
 #include "constants/abilities.h"
+#include "constants/heal_locations.h"
 #include "constants/layouts.h"
 #include "constants/map_types.h"
 #include "constants/region_map_sections.h"
@@ -1714,6 +1715,13 @@ void CB2_ContinueSavedGame(void)
     if (gSaveFileStatus == SAVE_STATUS_ERROR)
         ResetWinStreaks();
 
+    // v1.50: new games made before it have no heal location at all, which reads as Petalburg City's corner.
+    // A real one never looks like that: SetWarpData gives it warpId WARP_ID_NONE (-1).
+    if (gSaveBlock1Ptr->lastHealLocation.mapGroup == 0 && gSaveBlock1Ptr->lastHealLocation.mapNum == 0
+     && gSaveBlock1Ptr->lastHealLocation.warpId == 0
+     && gSaveBlock1Ptr->lastHealLocation.x == 0 && gSaveBlock1Ptr->lastHealLocation.y == 0)
+        SetLastHealLocationWarp(HEAL_LOCATION_BATTLE_FRONTIER_OUTSIDE_EAST);
+
     LoadSaveblockMapHeader();
     ClearDiveAndHoleWarps();
     trainerHillMapId = GetCurrentTrainerHillMapId();
diff --git a/src/pokemon_editor.c b/src/pokemon_editor.c
index a5334c2..9677da4 100644
--- a/src/pokemon_editor.c
+++ b/src/pokemon_editor.c
@@ -1479,7 +1479,7 @@ static void GetNumberSpec(u8 cell, struct NumberSpec *spec)
         spec->large = 10;
     }
     spec->rValue = spec->max;
-    if (cell >= CELL_EV1 && spec->rValue >= 252)
+    if (cell >= CELL_EV1 && cell <= CELL_EV6 && spec->rValue >= 252)
         spec->rValue = 252; // 255 wastes 3 EVs
 }
 
diff --git a/src/preset_parties.c b/src/preset_parties.c
index 97cfb03..c67966f 100644
--- a/src/preset_parties.c
+++ b/src/preset_parties.c
@@ -802,28 +802,28 @@ static void FillPartyRecommended(void)
 }
 
 /* A shiny personality for otId with the same nature, gender and ability as
-   oldPersonality: keep the low byte (gender, ability bit), pick the next byte
-   so the XOR of the halves matches the OT's, and check the nature. */
+   oldPersonality. The low byte (gender, ability bit) stays. The XOR of the
+   halves may differ from the OT's by 0 to 7, and with those 8 values times
+   the 256 next bytes every trainer ID has one with the right nature: checked
+   for all 65536 values of key, 256 low bytes and 25 natures; it takes 80
+   tries at most (docs/5-v150-bugfixes.md). Trying all 8 values before the
+   next byte is what keeps it that short. */
 static u32 GetShinyPersonalityForOtId(u32 oldPersonality, u32 otId)
 {
     u32 key = (otId >> 16) ^ (otId & 0xFFFF);
-    u8 nature = oldPersonality % NUM_NATURES;
-    u32 lo, personality;
+    u32 nature = oldPersonality % NUM_NATURES;
+    u32 lo, i, personality;
 
     for (lo = oldPersonality & 0xFF; lo < 0x10000; lo += 0x100)
     {
-        personality = ((key ^ lo) << 16) | lo;
-        if (personality % NUM_NATURES == nature)
-            return personality;
+        for (i = 0; i < 8; i++)
+        {
+            personality = ((key ^ lo ^ i) << 16) | lo;
+            if (personality % NUM_NATURES == nature)
+                return personality;
+        }
     }
-    // Practically never reached: let the gender byte change, keep the ability bit
-    for (lo = oldPersonality & 1; lo < 0x10000; lo += 2)
-    {
-        personality = ((key ^ lo) << 16) | lo;
-        if (personality % NUM_NATURES == nature)
-            return personality;
-    }
-    return oldPersonality;
+    return oldPersonality; // never reached
 }
 
 /* Copies the baked boxes into the PC and makes them the player's own:
```
