# Battle Frontier Start: technical reference

For ROM hackers and decomp contributors who want to study, port or extend the hack. Everything here refers to the `frontier-start` branch at v1.50.

## Base and build

- Base (v1.47+): pret/pokeemerald `731ad5bfd` (2026-10-01, #2364), with real upstream ancestry. TheXaman's `tx_debug_system` is squashed into one commit (`Add TX debug system`), followed by the hack's per-version commits. v1.46 and earlier were based on pret `e178c18bf` via a rewritten copy of pret's history (first parent `bafe1b27e`, identical tree): a whole-history email rewrite stripped `gpgsig` headers from pret's GitHub merge commits starting with `4cb8528d9` (PR #94, 2017), so every later hash diverged and the merge base fell back to 2017.
  - Rebase: 34 first-parent commits replayed onto upstream, authors normalised to the ID-prefixed noreply address. One conflict: `GetCollisionAtCoords` in `src/event_object_movement.c`; upstream changed `u32 dir` to `u8 direction` and dropped the local copy, so the TX `FLAG_SYS_NO_COLLISION` early return was kept with no `direction` local. The rebased tree is identical to `git merge-tree --merge-base=e178c18bf` of old `frontier-start` with `upstream/master` plus that resolution.
  - Upstream symbol changes checked against all hack code: only `maxPp` collides by name, and that is the hack's own struct field in `battle_info_screen.c`, not `ChooseMoveStruct::maxPP`. Also checked: `goto_if_*`/`call_if_*` now use named comparison constants, items are now an enum (there is no `#if ITEM_*` in the hack), and `ld_script.ld` uses `INCLUDE "memory.ld"` and keeps the hack's added `.o` lines.
  - Save usage at v1.47 (`make modern` link report): SaveBlock1 15752/15872 B (99.24%), SaveBlock2 3884/3968 B (97.88%), PokemonStorage 33744/35712 B (94.49%). New option bits continue to go into existing padding.
- Original base (v1.46 and earlier) details: pret/pokeemerald `e178c18bf` (the branch carries its own copy of that history: its first parent `bafe1b27e` has the identical tree), merged with TheXaman's `tx_debug_system` (`Merge xaman/tx_debug_system`), then a fix-up commit for bit-rot between the two (`02-xaman-bitrot-fixes`: e.g. `InBattlePyramid_()` in `battle_setup.c`).
- Compiler (v1.47+): `make modern` with Ubuntu 24.04 `gcc-arm-none-eabi` 13.2.1 / binutils 2.42 / newlib; links with `ld_script_modern.ld` (wildcard object placement, so the explicit `.o` lines added to `ld_script.ld` only matter for agbcc). Output `pokeemerald_modern.gba`. `MODERN=1` implies `UBFIX` (`include/config.h`). Through v1.46 the compiler was `agbcc` (`make`, `pokeemerald.gba`; v1.46 release MD5 `6b0559abe18d52d705dc6445aa337b74`); agbcc still builds but is untested. `make compare` fails by design.
- CI: `.github/workflows/frontier-start.yml` on pushes/PRs to `frontier-start`: `make modern`, save/memory report, MD5, then `tools/headless/smoke_newgame.sh` (libmgba 0.10.2; script `tools/headless/newgame.txt`; asserts `*(u32*)(gMain+4) == CB2_Overworld|1` after the NEW GAME chain; symbols resolved from the ELF with `arm-none-eabi-nm`). Artifacts: ROM, `.md5`, `.map`, `memory-usage.txt`, screenshots, log. After the smoke test it builds the statistics ROM (`BATTLE_SPEED_STATS=1`) and runs `tools/headless/battle_speed.py` on both. Uses `actions/checkout@v7` and `actions/upload-artifact@v7` (Node 24) since v1.48; v1.47 used `@v4` (Node 20, deprecated on GitHub runners). v1.48 ROM == v1.47 ROM (MD5 `ba6b8bbd3d658808216a8ee188e6f50d`).
- Save compatibility agbcc → modern: not yet verified. Load a v1.46 (agbcc) `.sav` in the modern build and check party, PC boxes, OPTION bits and streaks. (A save from v1.46's source built with GCC loads: `tools/headless/fixtures/`.)
- New translation units are placed explicitly in `ld_script.ld` (`.text` and `.rodata` of `battle_info_screen.o`, `battle_info_damage.o`, `battle_damage_preview.o`, `pokemon_editor.o`; `.text` of `battle_speed.o`).
- `include/constants/map_groups.h` shows a large diff against the merge base. It's generated from `data/maps/map_groups.json` by the build, not hand-edited.
- Release assets: a BPS against the US ROM (MD5 `605b89b67018abcea91e693a4dd25be3`) and `source-patches-vX.zip`, the same changes as numbered `git format-patch` files against the base above.

## Files

| File | Role |
|---|---|
| `src/new_game.c` | `NewGameInitData`: options, story flags, badges, items, warp to the Frontier |
| `src/main_menu.c` | Birch speech skipped (straight to gender/name, no send-off) |
| `src/overworld.c` | First field callback runs `ArchetypeSelect_Script` instead of `ExecuteTruckSequence` |
| `data/scripts/ArchetypeSelect.inc` | New-game script: guide, settings preset, fighting style, party/box setup |
| `src/preset_parties.c`, `include/preset_parties.h` | Archetype parties, box fillers (unbaked path), baked-box loader |
| `src/data/preset_boxes.h` | Generated: 225 encrypted `BoxPokemon` + box names (`tools/preset_boxes/bake.py`) |
| `src/battle_info_screen.c` | L+R info screen (battle and list modes) |
| `src/battle_info_damage.c` | Side-effect-free damage calculator |
| `src/battle_damage_preview.c` | HP-bar damage preview |
| `src/battle_controller_player.c` | Hooks: L+R combo, preview update/hide; `PlayerControllerWantsInput` |
| `src/battle_speed.c`, `include/battle_speed.h` | Battle speed: when a frame may take another step; statistics |
| `src/main.c` | `CallCallbacks` loops over battle steps |
| `src/battle_factory_screen.c` | L+R on the rental (select) and swap screens |
| `src/pokemon_editor.c` | Pokémon editor |
| `src/party_menu.c`, `src/pokemon_storage_system.c`, `src/debug.c` | EDIT entry points |
| `src/pokemon.c` | `SetBoxMonPersonalityAndOtId` (re-key in place) |
| `src/option_menu.c` | New OPTION rows, scrolling list, GUIDE panel, `ApplySettingsPreset`, `gText_FrontierGuide` |
| `src/text.c`, `src/menu.c` | INSTANT text speed; deferred window copies (battle speed) |
| `src/battle_tower.c` | Battle Factory IV fix (`FLAG_OPT_FACTORY_IV_VANILLA` restores the bug) |
| `data/maps/BattleFrontier_*Lobby/scripts.inc` | KEEP STREAK branch in each `QuitWithoutSaving` script |
| `data/maps/BattleFrontier_Lounge7/scripts.inc` | Free tutors (BP when `FLAG_OPT_TUTOR_COSTS_BP`), move relearner, move deleter |
| `src/title_screen.c`, `src/graphics.c`, `graphics/title_screen/emerald_version.png` | 128×64 8bpp banner, 32-color palette |

## New game

`NewGameInitData` (`src/new_game.c`), after the vanilla reset:

- Options: frame 1, STEREO, BUTTON MODE NORMAL, FAST text. They're written again at the end of the function because later zero-fills in the init chain clobbered the packed bitfield.
- Flags: `FLAG_SYS_GAME_CLEAR`, `FLAG_SYS_FRONTIER_PASS`, `FLAG_SYS_POKEMON_GET`, `FLAG_SYS_POKEDEX_GET`, `FLAG_SYS_POKENAV_GET`, `FLAG_SYS_B_DASH`, `FLAG_RECEIVED_RUNNING_SHOES`, `FLAG_LANDMARK_BATTLE_FRONTIER`, `FLAG_RESCUED_BIRCH`, `FLAG_RECEIVED_POKEDEX_FROM_BIRCH`, `FLAG_HIDE_BATTLE_FRONTIER_RECEPTION_GATE_SCOTT`, `FLAG_HIDE_BATTLE_FRONTIER_SUDOWOODO`, `FLAG_ENABLE_PROF_BIRCH_MATCH_CALL`, `FLAG_BADGE01_GET`..`FLAG_BADGE08_GET` (v1.46). `EnableNationalPokedex()`; `VAR_HAS_ENTERED_BATTLE_FRONTIER = 1` skips Scott's gate cutscene.
- Items: 900 of each berry (overflow to the PC), 99 × TM01–TM50, 1 × HM01–HM08, 99 each of Master Ball, Max Repel, Rare Candy, HP Up, Protein, Iron, Carbos, Calcium, Zinc.
- Heal location (v1.50): `SetLastHealLocationWarp(HEAL_LOCATION_BATTLE_FRONTIER_OUTSIDE_EAST)` (map 26.14, warp -1, (3, 52)), the location the Frontier's Pokémon Center sets. The skipped truck script's `setrespawn` was the only thing that set one, so it stayed all zero (map 0.0, Petalburg City). Older saves: `CB2_ContinueSavedGame` (`overworld.c`) sets the same location, before `LoadSaveblockMapHeader`, when `mapGroup`, `mapNum`, `warpId`, `x` and `y` are all 0; a real one has `warpId` -1. The file changes only at the next save. The suite checks the stored location, not an actual white-out or Teleport; in the v1.50 review one white-out (`CB2_WhiteOut`, started from the Dome lobby on a repaired v1.49 save) led to 26.14, (3, 52). Teleport is untested.
- Warp: `MAP_BATTLE_FRONTIER_OUTSIDE_WEST`, x 26, y 40.

`main_menu.c`: the intro task's timer drops from `0xD8` to 30 frames; the Birch sprite branch is replaced by setting up the dialogue window and jumping to `Task_NewGameBirchSpeech_WaitForPlayerFadeIn` with Brendan at x 180 (the existing gender/name flow). After the name is confirmed, the send-off speech is skipped and the player shrinks into the game.

`overworld.c`: the new-game field callback becomes `FieldCB_ContinueScriptHandleMusic` with `ScriptContext_SetupScript(ArchetypeSelect_Script)`.

`ArchetypeSelect.inc`:

1. Waits for the location pop-up to finish, then `special HideMapNamePopUpWindow` (the pop-up's slide breaks the multichoice scroll box otherwise).
2. Shows `gText_FrontierGuide`.
3. `MULTI_SETTINGS_PRESET` (116) → `VAR_0x8004` → `special ApplySettingsPreset`.
4. `MULTI_ARCHETYPE_SELECT` (114) → `VAR_0x8004`; `VAR_0x8005 = 50`.
5. `special GivePresetPartyAndFillBoxes`.

`MULTI_ARCHETYPE_LEVEL` (115) and the per-archetype `GivePresetParty_*` specials are older entry points kept for compatibility.

## Preset parties and boxes

Menu index → archetype (`sMenuToArchetype`): 0 RECOMMENDED, 1 OFFENSE, 2 STALL, 3 SPEED, 4 TRICKROOM, 5 RAIN, 6 SUN, 7 SAND. Out-of-range indices fall back to 0. BALANCED (2) has a box but no menu entry since v1.24. RECOMMENDED is built from the L50 half of the Tower sample box (Latios, Metagross, Swampert, Salamence, Snorlax, Suicune with the guide's EV spreads).

Box layout:

| Box | Contents |
|---|---|
| 0–7 | Archetype teams (OFFENSE, STALL, BALANCED, SPEED, TRICKROOM, RAIN, SUN, SAND): L50 in slots 0–5, L100 in 6–11 |
| 8, 9 | Legendaries L50, L100 |
| 10 | Tower individual fighters L50 (30 sets, "Conquer the Tower" pp. 5–8) |
| 11 | Tower fighters overflow L50 |
| 12 | Tower sample teams, both levels (L50 in slots 0–9) |
| 13 | Tower individual fighters L100 |

### Baking (v1.38)

`PRESET_BOXES_BAKED` (`preset_parties.c`) selects the path. With it `FALSE`, `GivePresetPartyAndFillBoxes` builds every box through the fillers (`CreateMon` plus a shiny-personality search, about 20 s). To regenerate the baked data:

1. Build with `PRESET_BOXES_BAKED FALSE`, start a new game, and stop right after `GivePresetPartyAndFillBoxes` returns.
2. Dump `*gPokemonStoragePtr` (at least `4 + 14×30×80 + 14×9` bytes: current box, the 14 used boxes of `BoxPokemon`, box names) and the first 16 bytes of `*gSaveBlock2Ptr` (the OT ID is read from offset `0x0A`).
3. `python3 tools/preset_boxes/bake.py storage.bin saveblock2.bin > src/data/preset_boxes.h`
4. Set `PRESET_BOXES_BAKED TRUE` again.

The header holds `BAKED_OT_ID`, `sBakedBoxNames`, `sBakedBoxSlots` (box, slot per entry) and `sBakedBoxMons` (raw encrypted 80-byte `BoxPokemon`).

`LoadBakedBoxes` for each entry: `CpuCopy32` into the box slot; if the personality is shiny under `BAKED_OT_ID`, `GetShinyPersonalityForOtId` finds a personality that is shiny for the player's OT ID with the same nature, gender and ability; then `SetBoxMonPersonalityAndOtId` and the player's OT name and gender.

The search (v1.50): with `key` = the XOR of the OT ID's halves, a personality is shiny when the XOR of its own halves differs from `key` by less than 8. The low byte (gender, ability bit) is kept; for each next byte (256) all 8 differences `i` are tried as `((key ^ lo ^ i) << 16) | lo` until `% 25` gives the old nature. Every combination of 65,536 keys, 256 low bytes and 25 natures has a solution within 80 tries (checked with a host program when the fix was specified, [5-v150-bugfixes.md](5-v150-bugfixes.md); the suite's BOX-10 covers all keys for the baked Pokémon). Keep the 8 differences in the inner loop: outside, one search can take 1,797 tries. v1.49 tried only difference 0 and then gave up the low byte. The function doesn't preserve Unown's letter, Spinda's spots or Wurmple's branch, which depend on other bytes; no shiny one of those is baked.

Saves made before v1.50 are not rewritten: EDIT > SHINY keeps nature and gender, and EDIT > GENDER keeps nature and shininess.

`SetBoxMonPersonalityAndOtId` (`pokemon.c`): `DecryptBoxMon`, copy the four substructs out in the order set by the old personality, write the new personality and OT ID, write the substructs back in the new order, recompute the checksum, `EncryptBoxMon`. `SetBoxMonData` can't do this because personality and OT ID key both the encryption and the substruct order.

## L+R info screen

Hooks in `battle_controller_player.c`:

- `HandleInputChooseAction` and `HandleInputChooseMove` call `BattleInfoScreen_CheckCombo()` **before** handling A. It returns `NONE`, `OPEN`, or `WAIT` (L=A button mode: L alone is held briefly to see if R follows, so L doesn't select). It's disabled for `BATTLE_TYPE_LINK | BATTLE_TYPE_RECORDED` and when `FLAG_OPT_INFO_SCREEN_OFF` is set.
- `OPEN`: `SE_SELECT`, fade to black, then `OpenBattleInfoFromActionMenu` / `OpenBattleInfoFromMoveMenu` call `ShowBattleInfoScreen(exitCallback)`. The exit path rebuilds with `ReshowBattleScreenAfterMenu` and resumes via `WaitForFadeThenChooseAction` / `WaitForFadeThenChooseMove` and `HandleChoose*AfterDma3`.

`battle_info_screen.c`:

- State in `AllocZeroed` (`sInfo`). On failure it returns straight to `exitCallback`. `DISPCNT`, `BLDCNT` and `BLDALPHA` are saved and restored.
- Opening side: foe by default (v1.37); `optionsInfoStartYours` opens on your side, on the battler being commanded.
- Header: player name vs. trainer class + name as the battle prints them (two opponents: "A & B"; wild: "WILD POKEMON"). Long names fall back to the small font, then to the bare name. Party icons sit right of the header.
- Controls: D-pad = Pokémon, L/R = side, A = stats ↔ damage view, SELECT = next target (damage) or side (stats), B/START = exit.
- List mode: `ShowMonListInfoScreen(sides, numSides, startSide, startSlot, exitCallback)` with `struct InfoScreenSideArgs` (party pointer, count, title, short name, backdrop color, optional pick order, `asHealed`).
- Battle Factory (`battle_factory_screen.c`): `Select_Task_OpenInfoScreen` shows all six rentals with pick markers; `CB2_InitSelectScreen` rebuilds the screen from `sFactorySelectScreen` on return. `Swap_Task_OpenInfoScreen` shows the swap candidates (the Pokémon of the trainer you just beat) "as healed" plus yours, and `Swap_RestoreAfterInfoScreen` restores sub-screen, cursor and button highlight (`fromInfoScreen`, `infoReturnCursor`). Their side is titled with that trainer's class and name, read from `frontier.trainerIds[curChallengeBattleNum - 1]`: by the time the swap screen runs, `gTrainerBattleOpponent_A` already holds the next opponent. In the Battle Tent the title is FOE'S.

## Damage calculator

`DamageCalc_Move(attacker, defender, move, result)` with `struct DamageCalcMon` (a `BattlePokemon`, a battler slot for side/field lookups, an `active` flag, and the party for Beat Up). `DamageCalc_InitMon` fills one from the live battle copy, or from party data with stages reset as on switch-in.

Pipeline:

1. Script-level power and type changes are mirrored: Hidden Power, Return/Frustration, Flail/Reversal (copy of `sFlailHpScaleToPowerTable`), Low Kick (copy of `sWeightToDamageTable`), Weather Ball, Facade, and so on.
2. Every global that `CalculateBaseDamage` and `AbilityBattleEffects` read or write is saved, the calculation runs through `CalculateBaseDamage`, crit and Charge as `Cmd_damagecalc` does, STAB and the type chart as `Cmd_typecalc` does, then the globals are restored.
3. `Cmd_adjustnormaldamage`'s 85–100% roll isn't rolled; min and max are both reported. Crit min/max are reported separately. `Random()` is never called.

Brick Break (v1.50): `Cmd_removelightscreenreflect` clears the screens on the side opposite the *attacker* before the damage is worked out, so `BaseDamage` passes a copy of the side status without `SIDE_STATUS_REFLECT | SIDE_STATUS_LIGHTSCREEN` when the defender is on the other side. `gSideStatuses` is not written. A Brick Break aimed at the partner keeps the screens; that branch is untested.

Don't call `GetAbilityBySpecies` from the calculator or the info screen: it writes `gLastUsedAbility`. Both read `gSpeciesInfo[species].abilities[abilityNum]` since v1.50.

Result kinds: `HIT`, `STATUS`, `IMMUNE`, `FAILS` (no Stockpile, Damp vs. Explosion, Dream Eater on an awake target, …), `VARIES` (Counter, Mirror Coat, Bide), `OHKO`. Also `effectiveness`, `cantKO` (False Swipe) and min/max hits for multi-hit moves (damage is the total). `DamageCalc_GetActiveWeather` returns 0 under Cloud Nine / Air Lock.

## HP-bar preview

`DamagePreview_Update(attacker, move, onlyTarget)` runs each frame from `HandleInputChooseMove` (all targets, `MAX_BATTLERS_COUNT`) and `HandleInputChooseTarget` (the selected target). `DamagePreview_Hide` is called on every exit from those menus, and `DamagePreview_Reset` in `PlayerHandleChooseMove` (new menu, no VRAM writes).

It works on the healthbox's bar sprite (`hMain_HealthBarSpriteId`, `data[5]`). The bar is tiles 2.. of that sprite, 48 px wide (6 tiles), and the fill lives in pixel rows 3 and 4. The original tiles are copied before the first change. The forecast alternates with the current HP: `[remaining | min..max roll (pale) | lost on any roll (empty)]`. Disabled by `optionsDamagePreviewOff`.

## Battle speed

`optionsBattleSpeed` 1 or 2 lets a frame of a Frontier battle run `gMain.callback1` + `gMain.callback2` up to 2 or 3 times before `WaitForVBlank`. `gMain`'s callbacks keep their real values throughout (PokeDaisy reads them), `struct Main` and `struct BattleStruct` are unchanged, and `m4aSoundMain`, `ReadKeys`, `PlayTimeCounter_Update` and `MapMusicMain` still run once per frame.

`CallCallbacks` (`main.c`): `BattleSpeed_BeginFrame` returns the most steps this frame may take, `BattleSpeed_StepDone` says after each step whether another may run, `BattleSpeed_PrepareNextStep` sets one up, `BattleSpeed_EndFrame` cleans up. `BeginFrame` returns 1 unless it is in a speed phase (`IsSpeedPhase`: the battle's two callbacks while `gMain.inBattle`, else `IsBattleTransitionAnimating`), `gBattleTypeFlags & BATTLE_TYPE_FRONTIER` is set and `BATTLE_TYPE_RECORDED`/`BATTLE_TYPE_LINK` are clear. Then nothing below applies and the frame is exactly a vanilla one. The Frontier test isn't cosmetic: elsewhere `VBlankIntr` and `VBlankCB_Battle` call `Random()`, so a battle's length changes its outcome.

`GetStopReason` ends a frame's steps, in this order, when:

| Stop | Test | Without it |
|---|---|---|
| `NOT_IN_BATTLE` | `callback1`/`callback2` changed | bag, party menu, info screen and battle end would run at 2x |
| `MENU` | a battler's controller function is `HandleInputChooseAction`, `ChooseMove`, `ChooseTarget`, `HandleMoveSwitching` or `PlayerHandleYesNoInput`; or (v1.50) the battle script stands at `B_SCR_OP_YESNOBOX` with `gBattleCommunication[0] == 1` (`IsPlayerChoosing`) | L=A's 60-call D-pad hold, the L+R grace window and the HP-bar preview count calls |
| `SCANLINE` | `gScanlineEffect.state != 0`, except state 1 in a transition (the Pyramid's darkness) or while `IsBattleIntroSliding` | half-written buffers; `state = 3` is only acted on at VBlank |
| `DMA3` | in battle only: `sDma3Requests[cursor].size != 0` | a queued copy reads its source at VBlank; `CreateAdditionalMonSpriteForMoveAnim` has freed it by then, and a later step may reuse the memory |
| `SPRITE_COPY` | `sSpriteCopyRequestCount != 0` | a stale frame copied over tiles loaded since |
| `HARDWARE_FADE` | hardware fade with `hardwareFadeFinishing` set, or `bufferTransferDisabled` | that field is one bit and gets incremented: a second update clears it and the fade never ends (the battle hangs at 2x) |
| `SOUND_START` | a `MusicPlayerInfo.status == 0` (`gMPlayTable`, `gPokemonCryMusicPlayers`) | `MPlayStart` leaves 0 until `MPlayMain` runs at VBlank, so `IsSEPlaying` and `IsPokemonCryPlaying` say no; the send-out code then clears `gPokemonCrySongs` and the cry is lost |
| `VBLANK` | `vblankCounter1` moved | the frame is already late |
| `TIME` | lines since VBlank + longest recent step + 16 > 228 | more dropped frames. The longest step decays by a quarter per frame |

Between steps, `newKeys`, `newKeysRaw` and `newAndRepeatedKeys` are cleared (`heldKeys` stay) and `sPlttBufferTransferPending` is released. That flag paces software fades at one level per VBlank; left alone, a fade would take 2 or 3 times as many steps as the script around it expects, and `BeginNormalPaletteFade` does nothing while another fade is active.

Two more edits:

- **Text** (`text.c`): printers copy their window after every letter, which would stop every FAST frame at `DMA3`. While `gDeferTextWindowCopies` is set they mark the window in `sDirtyTextWindows`, and `FlushDeferredTextWindowCopies` queues one copy per window after the last step. The `AddTextPrinter` path that prints everything at once still copies directly.
- **Sound limits** (`Cmd_end`, `Cmd_waitsound`, `IsBattleSEPlaying`): the 90- and 30-call counters that stop a long sound effect advance only on a frame's first step (`gBattleSpeedSubStep == 0`). `loopsewithpan` and `waitplaysewithpan` keep counting steps, so repeats stay with the sprites. Because the animation is over sooner, a long sound can now reach the 90-frame limit where at 1x the animation covered more of it: never at 1x in the battles tested, 0 to 6 times a battle at 2x and up to 12 at 3x, mostly in double battles.

A repeated step draws straight into video memory (HP bars, sprite sheets, palettes at the start of a fade) while the screen is being shown, so one frame can be split between old and new more often than at 1x.

**R boost** (`optionsBoost2x`, byte 0x16 bit 0; 0 = 3x). `BeginFrame` takes `max(optionsBattleSpeed, boost)` while `gMain.heldKeysRaw & R_BUTTON`; `heldKeysRaw`, so L=A remapping doesn't matter. In L=A mode, holding R and then pressing L at the action menu is the L+R combo and opens the info screen.

**Prompt** (`UpdateBoostPrompt`, called from `BattleSpeed_EndFrame`, once per video frame). 7 tiles at BG0 row 19, columns 21-27, from `graphics/battle_interface/boost_prompt.png` (rows: 2x, 2x held, 3x, 3x held) loaded at BG0 tiles 0x60-0x7B by `LoadBattleMenuWindowGfx`, between the Arena referee's box (0x30) and `B_WIN_MSG` (0x90). Palette 0, indices 1, 9, 13, 15. The cell at column 21 is the state: 0x0F (plain border) or one of our tiles may be rewritten; anything else is left alone. Writes go to the tilemap buffer and straight to VRAM, because `CopyBgTilemapBufferToVram` would queue DMA3 and end a boosted frame. It is cleared while `IsPlayerChoosing()`. In a multi battle the AI can make the frame that opens the action menu about 20 video frames long, so the cells are reset that much later; they are off screen, and `gbarun`'s VRAM hash skips them.

**Transition.** Phase = `Task_BattleTransition` exists and `tTransitionDone` is clear, under `CB2_OverworldBasic`, so scripts, tasks, sprites and tileset animations step along. Without the DMA3 exemption `FrontierSquaresScroll` and `FrontierSquaresSpiral` (`CopyBgTilemapBufferToVram` each step) barely sped up. At 3x a debug battle's transition plus loading went from 180 to 94 video frames and the intro slide from 161 to 59 (transition ids 3, 4, 12-16 and 29-41 forced by patching `GetWildBattleTransition`).

`Circles_Init` waits for `gBattleSpeedSubStep == 0` before loading the logo: run in the same frame as the `DISPCNT` write that hides BG0, it showed half a logo in the old palette for one frame. Known cosmetic effects at speed: the grid-squares wipe (Pyramid wild battles) flickers thin lines for one frame at its start (`GridSquares_Init`; the same first-step guard did not cure it), a squares wipe can tear for one frame where tiles are swapped mid-screen, and some field tile animation frames are skipped.

Stays at 1x: recorded playback, every other scanline effect, menus, the battle's loading. Not designed for: link battles.

To add something that counts frames in a battle and must stay in real time, test `gBattleSpeedSubStep == 0`. To add something that finishes at VBlank and that the next step relies on, add a stop. After either, run `tools/headless/battle_speed.py`.

Measured in libmgba 0.10.2, FAST text, 5 seeds each of a debug-menu single, double and multi battle and one with many sounds, averages per battle:

| | 1x | 2x | 3x |
|---|---|---|---|
| Length | 13,338 frames | 0.63 | 0.53 |
| Steps per frame, menus included | 1 | 1.75 to 1.92 | 2.32 to 2.75 |
| Average step, in lines of 228 | 34 to 37 | 34 to 37 | 33 to 36 |
| Dropped frames | 124 | 141 | 153 |

First battles at all seven facilities, played from the lobby counters: 0.59 to 0.67 at 2x and 0.47 to 0.64 at 3x, all with the same results as at 1x. The Tower Doubles, Factory, Dome, Pike and Pyramid ones were run once by hand; `battle_speed.py` has the rest. At 1x, four debug battles were compared with v1.48 itself: the same frames, results and menus. No real GBA has been measured; the statistics ROM shows these figures in the debug menu (Utilities, Battle Speed) for that.

`make modern BATTLE_SPEED_STATS=1` builds `pokeemerald_modern_stats.gba` in `build/modern_stats` with `gBattleSpeedStats`. `gDebugFrontierRules` (debug builds, set only by the tests) makes debug-menu battles count as Frontier battles, for the RNG and for the speed. Release builds use 20 more bytes of EWRAM than v1.48 (251,032 of 262,144).

## Pokémon editor

API: `PokemonEditor_IsAllowed()` (false in the Battle Pyramid and Battle Pike, or with `FLAG_OPT_EDIT_OFF`), `PokemonEditor_OpenParty(slot, cb)`, `PokemonEditor_OpenBox(box, pos, allBoxes, cb)`, `PokemonEditor_OpenNew(cb)`. On exit `gLastViewedMonIndex` holds the slot or box position last shown (L/R can change it).

Entry points: `MENU_EDIT` in the field party menu (`actions[]` grew to 9) and the PC's Pokémon menu (`SCREEN_CHANGE_EDIT`, `Task_EditMon`); the debug menu's Party add, Party edit, PC edit and Give > Pokémon (complex). The old complex-give flow stays in `debug.c` as `DebugAction_Give_PokemonComplex_Old` (unused).

Personality-derived fields (nature, gender, shiny) are changed in place. `FindPersonality` builds a personality with the wanted gender (low byte) and shininess (high half from the OT ID), retrying random values until `personality % 25` gives the nature; `RebuildWithPersonality` then re-keys the Pokémon with `SetBoxMonPersonalityAndOtId` (the same helper the baked boxes use) and recalculates its stats. Every other field is untouched.

## Options and save layout

`SaveBlock2` options word (`include/global.h`), from the old 4-bit padding:

| Bits | Field |
|---|---|
| `optionsTextSpeed:3` | adds `OPTIONS_TEXT_SPEED_INSTANT` (3) |
| `optionsDamagePreviewOff:1` | v1.37 |
| `optionsInfoStartYours:1` | v1.37 |
| `optionsBattleSpeed:2` | `OPTIONS_BATTLE_SPEED_1X/2X/3X`; 3 reads as 1x. The last two bits of the word (0xC0 of the byte at 0x15) |
| `optionsBoost2x:1` (byte 0x16) | R BOOST: 0 = 3x, so older saves get 3x; 1 = 2x. The other 15 bits of 0x16-0x17 are free |

Event flags (`include/constants/flags.h`), clear = Frontier Start behavior, so pre-v1.39 saves need no migration:

| Flag | Alias | Set means |
|---|---|---|
| `FLAG_UNUSED_0x027` | `FLAG_OPT_INFO_SCREEN_OFF` | L+R info screen off |
| `FLAG_UNUSED_0x028` | `FLAG_OPT_EDIT_OFF` | no EDIT |
| `FLAG_UNUSED_0x029` | `FLAG_OPT_TUTOR_COSTS_BP` | Lounge 7 tutors charge BP |
| `FLAG_UNUSED_0x02A` | `FLAG_OPT_FACTORY_IV_VANILLA` | vanilla Factory IV bug |
| `FLAG_UNUSED_0x02B` | `FLAG_OPT_KEEP_STREAK` | keep streaks on quit-without-save |
| `FLAG_UNUSED_0x02C` | `FLAG_OPT_FACTORY_GLITCH` | vanilla Factory IVs in the ninth round (v1.50) |

`option_menu.c`: rows `TEXTSPEED, BATTLESCENE, BATTLESPEED, BOOST, BATTLESTYLE, SOUND, BUTTONMODE, FRAMETYPE, INFOSCREEN, INFOSTART, DMGPREVIEW, EDITMENU, FREETUTORS, FACTORYIVS, FACTORYGLITCH, KEEPSTREAK, GUIDE, CANCEL`. The list is taller than the screen: 7 visible rows with scroll arrows. BG0 is 256x512 (`screenSize` 2, maps 28-29) with character block 1 to itself and is scrolled; BG1's header, frame and guide tiles are in block 0 (`FRAME_TILES` 0x40, `GUIDE_TILES` 0x50). Text is placed with a `u8` y, so GUIDE (row 16, y 257) and CANCEL have their own window, `WIN_BOTTOM`, straight after `WIN_OPTIONS` (16 rows, `TOP_WINDOW_ITEMS`) in the tilemap and tile memory. Two limits, each guarded by a `STATIC_ASSERT`: only rows of `WIN_OPTIONS` can have choices, and `tFlagOptions` (`data[10]` to `data[15]`) holds six flag options (`tBattleSpeed` is `data[9]`, the scroll arrows' task ID is in `sArrowTaskId`). Both are full, so a 19th row with a choice needs a new approach. GUIDE draws `gText_FrontierGuide` in a panel over the bottom of the list.

`ApplySettingsPreset` (`VAR_0x8004`, out of range → VANILLA+) writes from `sSettingsPresets[]`:

| | VANILLA | VANILLA+ | MODERN |
|---|---|---|---|
| Text | MID | FAST | INSTANT |
| Frame / sound | 0 / MONO | 1 / STEREO | 1 / STEREO |
| Battle style | SHIFT | SHIFT | SET |
| Battle scene | on | on | on |
| Battle speed | 1x | 1x | 2x |
| Damage preview, info screen, EDIT | off | on | on |
| Tutors | cost BP | free | free |
| Factory IVs | vanilla bug | fixed | fixed |
| Factory glitch | vanilla | fixed | fixed |
| Keep streak | off | off | on |

INSTANT text (`text.c`): in `RunTextPrinters`, a printer at the player's speed (`textSpeed == 0`) with `OPTIONS_TEXT_SPEED_INSTANT` loops `RenderFont` (and the printer callback) up to `0x400` times while it returns `RENDER_PRINT`, then does a single `CopyWindowToVram(..., COPYWIN_GFX)`. `menu.c` maps INSTANT to delay 1 and accepts the new maximum in `GetPlayerTextSpeedDelay`.

## Battle Factory IV fix

`battle_tower.c`: vanilla (without `BUGFIX`) takes the Factory opponents' IV tier from `towerWinStreaks[battleMode][FRONTIER_LVL_50]`. The hack always takes the `BUGFIX` path (`factoryWinStreaks`) unless `FLAG_OPT_FACTORY_IV_VANILLA` is set.

`battle_factory.c`, `GetFactoryMonFixedIV` (v1.50): the row is `challengeNum`, capped with `>=` at the last of `sFixedIVTable`'s 8 rows, without the `#ifdef BUGFIX`. Up to v1.49 row 8 was read past the table; in that build the two bytes there were 110 (above 31: random IVs) and 0 (every IV 0, used for the seventh opponent at a streak of 56 to 62). Rentals are affected from a streak of 49 (the better ones use `challengeNum + 1`). `FACTORY IVS = VANILLA` restores only the Tower-streak mistake, not this read.

`OPTION > FACTORY GLITCH = VANILLA` (`FLAG_OPT_FACTORY_GLITCH`) gives vanilla's values for row 8 without reading past the table. The two bytes are the start of `sInitialRentalMonRanges`, which follows the 16-byte table: `FRONTIER_MON_GRIMER` (110) as a `u16`, so 110 and 0. The function returns `USE_RANDOM_IVS` (32) for 110 (the same branch in `CreateBoxMon`) and 0 for the last battle, only when `challengeNum == 8`.

| Who | Row | Affected with VANILLA |
|---|---|---|
| Rentals | streak / 7 | a round started at a Factory streak of 56 |
| Better rentals (from 15 rents) | streak / 7 + 1 | a round started at 49 |
| Opponents | streak / 7 (with `FACTORY IVS = VANILLA`, the LV 50 Tower streak) | streaks 56 to 62: battles 1 to 6 random, battle 7 all 0 |
| Noland | streak / 7 + 2 | never: he doesn't come at a streak of 42 to 48 |

## Mew and Deoxys

`IsMonDisobedient` (`battle_util.c`): vanilla skips every reason to obey for a player's Mew or Deoxys without the fateful-encounter bit. The boxed ones and ones made with EDIT don't have it, so v1.50 removed the test; they follow the same rules as any Pokémon. Other readers of the bit (`trade.c`) are unchanged.

## KEEP STREAK

In each of the seven lobbies' `EventScript_QuitWithoutSaving`, after the "didn't save" message: `goto_if_set FLAG_OPT_KEEP_STREAK, …_KeepStreak`, which skips the facility's streak reset (e.g. `tower_set TOWER_DATA_WIN_STREAK, 0` and `…_ACTIVE, FALSE`) and only does `frontier_set FRONTIER_DATA_CHALLENGE_STATUS, 0` plus `VAR_TEMP_CHALLENGE_STATUS = 255`.

## Title banner

`graphics/title_screen/emerald_version.png` is now 128×64 at 8bpp (`-mwidth 8 -mheight 8`, 0x2000 bytes) with 32 colors: 0–15 are the original banner's, 16–21 the outline, the BATTLE FRONTIER gradient and the shadow. The sprites are 64×64 (`VERSION_BANNER_RIGHT_TILEOFFSET` 128); X moved 8 px left and Y 16 px down so EMERALD stays where it was on screen. Drawn by `tools/title_screen/make_banner.py` from `tools/title_screen/vanilla_emerald_version.png` (Poppins Bold).

## Known issues and notes

- `MULTI_ARCHETYPE_LEVEL` and the `GivePresetParty_*` specials are unused leftovers.
- The baked boxes depend on `struct BoxPokemon` and the substruct layout. Any change to the box fillers needs a re-bake (above).
- The hack uses vanilla flags `0x27`–`0x2C`. Other hacks that use the same "unused" flags will collide.

## Regression suite

`tools/regress/` plays `pokeemerald_modern.gba`, and for step counts the `BATTLE_SPEED_STATS` ROM, through `gbarun -i`, linked to a vendored libmgba 0.10.2 with a fixed cartridge clock. Addresses come from the ELF, and from the link map where two objects define the same static. Public struct offsets come from a probe compiled with the ROM's flags; those of structs private to a `.c` file are tables in `offsets/private/` that have to be kept by hand. A THUMB stub in scratch EWRAM (`0x0203F800`) calls game functions from inside the main loop through `gMain.callback1`. Random results are pinned by writing `gRngValue` right before the draw. Savestates are cached per ROM MD5 and harness hash.

Before a release, and after touching anything above: `bash tools/regress/run.sh`. After changing a test, also `--mutants` with its part: each patch in `mutants/` must still make the tests it names fail. New fields in the save blocks or in `sInfo`, `sEd` or `sBars` need their offsets updated, or HAR-08 and the tests that read them fail. How to run it, read the result and add a test is in [tools/regress/README.md](../tools/regress/README.md); every test, the memory map they use and the suspected bugs are in [4-regression-spec.md](4-regression-spec.md).
