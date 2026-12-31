# v1.50: FACTORY GLITCH, an OPTION row for the old Factory IVs

Build spec. Branch `v1.50-bugfixes`, start at `3fd317b7c`. The version stays v1.50: it is not released yet, so this joins its changelog. Do not commit to `frontier-start`, do not release.

**What it is.** v1.50 fixed BUG-06 (`docs/5-v150-bugfixes.md`, 3.5). The owner wants the old behavior back as a choice, on its own row:

| | FIXED (default) | VANILLA |
|---|---|---|
| Table index 8, battles 1 to 6 and rentals | 31 in every IV | random IVs |
| Table index 8, battle 7 | 31 in every IV | 0 in every IV |
| Any other index | the table | the table |

FACTORY IVS keeps its meaning (which streak is read) and is not touched. The two are independent.

How things are known: **checked** = run in a scratch copy of this branch with the change of section 9; **read** = from the source.

**Patches.** `/tmp/spec150-glitch/src.patch` (the source, same as section 9) and `/tmp/spec150-glitch/tests.patch` (tests, offsets, mutants, `docs/4` tables). If they are there: `git apply /tmp/spec150-glitch/*.patch`, then read each change against this spec. If not, the sections below are enough. With them and arm-none-eabi-gcc 13.2.1 the ROM's MD5 is `4b3a67f990d80573959cb825a0d5a3e8` and the statistics ROM's `f4e82e17f0978ce097c9e664714f4838` (checked). Comments don't change it.

## 1. The flag

`FLAG_OPT_FACTORY_GLITCH` = `FLAG_UNUSED_0x02C` (0x2C), set = VANILLA. In the save it is `SB1+0x1275`, mask 0x10, next to the other option flags.

- **Unused:** `FLAG_UNUSED_0x02C` appears only on its own definition line, here and in v1.46, v1.48 and v1.49 (`git grep` in `src`, `include`, `data`; checked). No map or script uses a flag by number (checked for `setflag` and for object flags in `map.json`). Code that sets a flag from a variable gets trainer, badge, object, hidden item, match call or decoration flags, none of them 0x2C (read).
- **Clear in old saves:** a new game clears all flags (`InitEventData`), temporary flags end at 0x1F, daily ones start at 0x920. Both save fixtures (v1.46 built with GCC, v1.48) have 0 there (checked). v1.49 has no fixture; its source is covered by the point above. The only way to have it set is TheXaman's debug menu, by hand.
- **Space:** none. The bit is already in `flags[]`; no struct changes, so SaveBlock1, SaveBlock2 and storage keep their sizes. A v1.50 save still loads in older versions, which ignore the bit.

## 2. The code change in the Factory

In `GetFactoryMonFixedIV` (`src/battle_factory.c`), before the bounds test:

```c
    if (challengeNum == ARRAY_COUNT(sFixedIVTable) && FlagGet(FLAG_OPT_FACTORY_GLITCH))
        return useHigherIV ? 0 : USE_RANDOM_IVS;
```

Nothing is read past the table. The bounds test below stays as it is.

- **Why these values:** `sInitialRentalMonRanges` follows the 16-byte table directly, and starts with `FRONTIER_MON_GRIMER` = 110 as a u16: bytes 110 and 0. That holds in the v1.48 ROM and in this one (checked), and for retail Emerald it follows from the order in the source (read). So VANILLA is the original game's behavior and not a chance of one build. `docs/5` 3.5 says the opposite; correct it (section 7).
- **32 instead of 110:** the value only goes into `CreateMonWithEVSpreadNatureOTID`, and `CreateBoxMon` asks `fixedIV < USE_RANDOM_IVS` (32). Same branch, same number of random draws. The number itself is never stored: `rentalMons[].ivs` gets the finished Pokemon's Attack IV (read).
- **Exactly 8:** v1.49 capped from 9 up (`>`), so 9 and more give 31 in both settings.
- **Proof:** the new test FAC-13[VANILLA] plays the lobby, the rentals, the first and the last battle. It passes on this change with the option set, **and on the unchanged v1.48 ROM**, with its real read past the table (checked).

## 3. Who is affected, and when

`challengeNum` is streak / 7. Index 8 is reached like this (read; the first three rows also checked):

| Caller | Index | Hit at |
|---|---|---|
| Ordinary rentals (`CreateFrontierFactorySelectableMons`) | streak / 7 | a round started at a Factory streak of 56 (the ninth) |
| Better rentals, the first 1 to 5 of the six, from 15 rents on (`GetNumPastRentalsRank`) | streak / 7 + 1 | a round started at 49 (the eighth). At 56 these have 31 |
| Opponents (`FillFactoryFrontierTrainerParty`) | streak / 7 | streaks 56 to 62: battles 1 to 6 random, battle 7 all 0 |
| The same, with FACTORY IVS = VANILLA | **Tower** LV 50 streak / 7, same battle mode | Tower streak 56 to 62, at any Factory streak |
| Noland (`FillFactoryBrainParty`) | streak / 7 + 2 | would need a streak of 42 to 48; **he never comes there** |

It holds for LV 50 and Open Level, singles and doubles, each with its own streak. The Battle Tent has its own code.

**Noland is not affected, in either setting.** He comes in singles only, when streak + 1 is 21 (silver), 42 (gold), or 63, 84 and so on. His index is then 4 (IVs 15), 7 (31), 10 and up (31). FAC-14 checks this, and that `GetFrontierBrainStatus` gives 0 for all of 42 to 48. (Beyond any real play: `challengeNum` is a u8 and wraps, so a streak of 3,632 would meet index 8. v1.49 did the same.)

**The seventh opponent with 0 IVs is a doubles matter.** In singles, whoever gets to 56 has beaten Noland at 21 and 42, has both symbols, and meets him again as battle 7 at streak 62. So with FACTORY IVS = FIXED the 0 is only seen in doubles; with FACTORY IVS = VANILLA also in singles, in rounds where battle 7 is not Noland's. The changelog of v1.50 should say so.

**Changing the option in the middle of a round** is safe: rentals already taken keep their IVs, the next opponent follows the new setting.

## 4. The menu

New row between FACTORY IVS and KEEP STREAK: `MENUITEM_FACTORYGLITCH`, row 14. KEEP STREAK is now 15, GUIDE 16, CANCEL 17. Label **FACTORY GLITCH**, choices FIXED (left) and VANILLA (right), the same strings as FACTORY IVS.

**It fits:** the label is 81 pixels wide and starts at x 8, so it ends at 89; the left choice starts at 104. It is the widest label (the next has 69). Looked at in screenshots (checked).

An 18th row does **not** work by adding it to the tables. Two things break:

1. **Task data is full.** `tFlagOptions(i)` is `data[10 + i]`; a sixth option lands on `data[15]`, which is `tBattleSpeed`. The two rows would change each other. Fix: `tBattleSpeed` moves to `data[9]`, and the scroll arrows' task ID, which was there, to a new `EWRAM_DATA static u8 sArrowTaskId` straight after `sBoost2x`. That byte was padding: no other RAM symbol moves (checked with `nm`). The new entry goes **last** in `sFlagOptions`, so that the old options keep slots 10 to 14; the order of that array is not the order of the rows.
2. **GUIDE is now at y 256.** Text is placed with a u8 y, so GUIDE and its "A READ" would be drawn over TEXT SPEED (this is mutant MUT-113). Fix: `WIN_CANCEL` becomes `WIN_BOTTOM` with two rows, GUIDE and CANCEL. `WIN_OPTIONS` stays 16 rows (`TOP_WINDOW_ITEMS`), exactly as large as before. The READ text moves from `CB2_InitOptionMenu` to `DrawOptionMenuTexts`. Only rows of `WIN_OPTIONS` can have choices, because `DrawOptionMenuChoice` and the redraw after a change use that window; two `STATIC_ASSERT`s guard both limits.

What was checked and needs no change:

| | Now | Limit |
|---|---|---|
| Tiles on BG0 | 0x36 + 26 x 36 = 990 | 1,024 (10-bit tile number). They end at VRAM 0xBBC0, the tilemap starts at 0xE000 |
| Tilemap rows on BG0 | 36 | 64 |
| Window memory | 26 x 2 tiles (1,664 bytes) more | freed on exit |
| `sScrollTop` at CANCEL | 11, scroll y 136, shows 176 to 287 | 288 rows of pixels are drawn |
| Arrows, highlight, wrap at both ends, `UpdateScroll` | derived from `MENUITEM_COUNT` or `MENUITEM_CANCEL` | |
| GUIDE panel | on BG1 with fixed rows | |

No 19th row with a choice fits without a new idea: `WIN_OPTIONS` and the task data are both full. Say so in `docs/3`.

## 5. Presets and texts

`struct SettingsPreset` gets `bool8 factoryGlitch` after `factoryIVVanilla`; `ApplySettingsPreset` gets one more `SetFlagTo`. VANILLA: TRUE. VANILLA+ and MODERN: FALSE. An index out of range means VANILLA+, so FIXED.

In-game texts: **no change.** `gText_FrontierGuide` says only that features can be switched in OPTION, and `ArchetypeSelect_Text_PresetInfo` says "EMERALD's own settings, with the new features off". Neither lists options (read). So the 14 and 5 presses that the tests count stay.

A save started with the VANILLA preset in v1.49 has the flag clear and gets FIXED, like every existing save.

## 6. Tests

All in `tests.patch`, run in the scratch copy.

### 6.1 Changed

| Where | Change |
|---|---|
| `offsets/private/option_menu.json` | `FACTORY GLITCH` 15, `BATTLE SPEED` 9 |
| `test_options.py` | The row in `ROWS`, `STORED` (`SB1+0x1275`, 0x10), `SINGLE` and OPT-03's values. OPT-01 gets the case `[FACTORY GLITCH]` (15). OPT-05: last row 17, `sScrollTop` 11. OPT-07: tiles at `0x0600B540`, tilemap `0x0600E884`, first tile `0x13AA`. OPT-08: row 16, scroll 10 |
| `test_newgame.py` | Mask 0x1F for the flag byte, in reading and poking. VANILLA is 0x17; the values poked before PRE-02 and PRE-03, and in NG-13, are 0x1F, 0x17, 0x1F (every bit wrong first) |
| `test_saves.py` | SAV-07 sets flags 0x27 to 0x2C and wants 0x1F; the "played" saves have 0x2C set |
| `test_fac_b.py` | FAC-12 has two cases, `[FIXED]` and `[VANILLA]`: at 8, VANILLA wants (32, 0) |
| `test_harness.py` | HAR-13: 288 rows |

`fixtures/pixel_hashes.json` holds only the L+R screen (both still null): nothing to do. Public offsets (`probe.c`): no change.

### 6.2 New

| ID | What | Pri, tier, cases |
|---|---|---|
| OPT-11 | Every row shows its own label, read from the pixels of both windows. Notices a row drawn over another | P1, R/q, 1 |
| FAC-13 | FACTORY GLITCH in a challenge: rentals at 49 and 56 with one better rental, the first and the last opponent | P1, R/f, 2 |
| FAC-14 | FACTORY GLITCH leaves Noland alone (section 3) | P1, R/f, 1 |

### 6.3 `docs/4-regression-spec.md`

HAR-13 compares it with the suite. Totals: **288 IDs, 686 cases**: P0 99 (163), P1 153 (348), P2 36 (175). Part 2: 21 IDs, 82 cases, 5 (23), 12 (34), 4 (25). Part 7: 28 IDs, 42 cases, 10 (20), 16 (20), 2 (2). Quick tier 245 cases, 118 mutants. Also: the flag list and preset table of section 7, the OPTION slots, the IV table's note, the rows of the tests above, NG-13, SAV-07, the "played" saves, the coverage lists of section 10, 11.2. By hand, from your final runs: the **State** paragraph of section 1.

### 6.4 Mutants

Six patches no longer apply (checked with `patch --dry-run -F0`) and are made again with the same meaning: **MUT-11, MUT-13, MUT-15, MUT-16, MUT-19, MUT-107**. The other 106 still apply. MUT-19 now deletes `PutWindowTilemap(WIN_BOTTOM)`.

| ID | Part | Change | Must fail |
|---|---|---|---|
| MUT-113 | 2 | GUIDE and CANCEL printed in `WIN_OPTIONS` | OPT-11, OPT-07 |
| MUT-114 | 2 | `tBattleSpeed` is `data[15]` again | OPT-01[FACTORY GLITCH] |
| MUT-115 | 1 | The preset's `SetFlagTo` line deleted | PRE-01, PRE-02, PRE-03 |
| MUT-116 | 7 | The option never read as set | FAC-12[VANILLA], FAC-13[VANILLA], FAC-14 |
| MUT-117 | 7 | The option always read as set | FAC-12[FIXED], FAC-13[FIXED] |
| MUT-118 | 7 | `==` becomes `>=` | FAC-12[VANILLA], FAC-14 |

All twelve were killed (checked).

## 7. Documents

| File | Change |
|---|---|
| `README.md` | Result MD5. *OPTION toggles*: add FACTORY GLITCH. v1.50 changelog: replace the Factory line and add the option (below) |
| `docs/1-overview.md` | A row in the OPTION table after FACTORY IVS (below) |
| `docs/2-engineering.md` | *Options without breaking saves*: ten new settings, six flags, 0x27 to 0x2C |
| `docs/3-technical.md` | Flag table row; the row list; `WIN_BOTTOM` in place of `WIN_CANCEL`, GUIDE at y 257, both limits of section 4; "Factory glitch: vanilla / fixed / fixed" in the preset table; *Battle Factory IV fix*: replace the last sentence with the option, what the two bytes are, and the table of section 3 in short; *Known issues*: flags 0x27 to 0x2C |
| `docs/4-regression-spec.md` | 6.3 |
| `docs/5-v150-bugfixes.md` | It is a record, so leave the text and add a dated note at 3.5 and at the decision "Should FACTORY IVS = VANILLA bring back the read past the table?": superseded by this file; the bytes come from the next table, so vanilla's effect can be reproduced; the 0-IV opponent is a doubles matter. A note at section 1 that the MD5s and "no flag or option changes" were true before this change |
| `docs/pokedaisy.md` | The table's address: `0x087843B4` (the build prints it; checked) |
| `tools/regress/progress/part1.md`, `part2.md`, `part7.md`, `part9.md`, `part11.md` | A v1.50 row with command and result; then `run.sh --write-resume` |

Changelog, in place of the Battle Factory line:

> - Battle Factory: rental Pokémon from a streak of 49, and opponents from 56 to 62, have the IVs they should. The original game reads past the end of a table there and gives them random IVs, or 0 in every IV for the last opponent of a doubles round.
> - New in OPTION: **FACTORY GLITCH**. VANILLA brings that glitch back. The VANILLA preset turns it on for new games; existing saves get FIXED.

`docs/1`:

> | FACTORY GLITCH | VANILLA brings back another original Battle Factory bug: around the ninth round in a row, rentals and opponents get random IVs instead of perfect ones, and the last opponent can have 0 in every IV |

## 8. Order of work, acceptance

One build or suite at a time (2 cores).

1. Source, then `make modern -j2` and `make modern -j2 BATTLE_SPEED_STATS=1`. The only warning is the old one at `src/pokemon.c:4271`. Compare the MD5s.
2. Tests, offsets, mutants, `docs/4`. `bash tools/regress/run.sh --only HAR-13,HAR-02,OPT,PRE,NG-11,NG-13,SAV,FAC --force`.
3. `bash tools/regress/run.sh --mutants MUT-11,MUT-13,MUT-15,MUT-16,MUT-19,MUT-107,MUT-113,MUT-114,MUT-115,MUT-116,MUT-117,MUT-118`: 12 of 12 (about 2 minutes).
4. The other documents.
5. `bash tools/regress/run.sh`, in the background. Accept: 681 PASS, 5 SKIP (SAV-04, SAV-05[v1.46-rel], SAV-12, and the two pictures of INF-16), 0 of everything else, 686 of 686 cases. The scratch copy gave exactly that (checked; 30 minutes).
6. Before the release: `--mutants` without a list, 118 of 118.

**For the reviewer.** Look hardest at: `tBattleSpeed` (every use goes through the macro); nothing with a choice in `WIN_BOTTOM`; that FAC-13[VANILLA] still passes on the v1.48 ROM (`--rom-dir` with that build's `.gba`, `.elf` and `.map` under both ROM names; the other new tests can't run there, because `call` needs the PKDAISY table, which came with v1.49); and that the old saves show FIXED.

**Playtest for Andrew:** OPTION, scroll through all 18 rows both ways; change FACTORY GLITCH and BATTLE SPEED, leave, look again; GUIDE and CANCEL; a new game with the VANILLA preset shows FACTORY GLITCH on VANILLA.

## 9. The source change

```diff
diff --git a/include/constants/flags.h b/include/constants/flags.h
index 65d33f956..36ab96008 100644
--- a/include/constants/flags.h
+++ b/include/constants/flags.h
@@ -55,6 +55,7 @@
 #define FLAG_UNUSED_0x029    0x29 // Unused Flag
 #define FLAG_UNUSED_0x02A    0x2A // Unused Flag
 #define FLAG_UNUSED_0x02B    0x2B // Unused Flag
+#define FLAG_UNUSED_0x02C    0x2C // Unused Flag
 
 // v1.39: OPTION menu settings for Frontier Start's changes to the game.
 // Each flag is clear for Frontier Start's own behavior (a new save, or a save
@@ -64,7 +65,7 @@
 #define FLAG_OPT_TUTOR_COSTS_BP     FLAG_UNUSED_0x029 // Frontier move tutors charge BP (vanilla)
 #define FLAG_OPT_FACTORY_IV_VANILLA FLAG_UNUSED_0x02A // vanilla Battle Factory IV bug
 #define FLAG_OPT_KEEP_STREAK        FLAG_UNUSED_0x02B // keep streaks on quitting without saving
-#define FLAG_UNUSED_0x02C    0x2C // Unused Flag
+#define FLAG_OPT_FACTORY_GLITCH     FLAG_UNUSED_0x02C // v1.50: vanilla Battle Factory IVs in the ninth round
 #define FLAG_UNUSED_0x02D    0x2D // Unused Flag
 #define FLAG_UNUSED_0x02E    0x2E // Unused Flag
 #define FLAG_UNUSED_0x02F    0x2F // Unused Flag
diff --git a/src/battle_factory.c b/src/battle_factory.c
index 2d1d391d3..31730b92e 100644
--- a/src/battle_factory.c
+++ b/src/battle_factory.c
@@ -743,8 +743,13 @@ u8 GetFactoryMonFixedIV(u8 challengeNum, bool8 isLastBattle)
 
 // The Factory has an out-of-bounds access when generating the rental draft for round 9 (challengeNum==8),
 // or the "elevated" rentals from round 8 (challengeNum+1==8)
-// This happens to land on a number higher than 31, which is interpreted as "random IVs"
-// v1.50: always the fix. Those rounds use the table's last row (31 for every IV).
+// This happens to land on a number higher than 31, which is interpreted as "random IVs",
+// and on a 0 for the last battle. (They are the first range of sInitialRentalMonRanges: 110.)
+// v1.50: fixed. Those rounds use the table's last row (31 for every IV), unless
+// OPTION > FACTORY GLITCH says VANILLA: then the same values, without reading past the table.
+    if (challengeNum == ARRAY_COUNT(sFixedIVTable) && FlagGet(FLAG_OPT_FACTORY_GLITCH))
+        return useHigherIV ? 0 : USE_RANDOM_IVS;
+
     if (challengeNum >= ARRAY_COUNT(sFixedIVTable))
         ivSet = ARRAY_COUNT(sFixedIVTable) - 1;
     else
diff --git a/src/option_menu.c b/src/option_menu.c
index 1c142990b..70863d5bf 100644
--- a/src/option_menu.c
+++ b/src/option_menu.c
@@ -29,10 +29,9 @@
 #define tWindowFrameType data[6]
 #define tDamagePreviewOff data[7]
 #define tInfoStartYours data[8]
-#define tArrowTaskId data[9]
-#define tBattleSpeed data[15]
-// data[] is full, so R BOOST lives in sBoost2x
-#define tFlagOptions(i) data[10 + (i)] // v1.39: the flag options, as left (0) / right (1)
+#define tBattleSpeed data[9]
+// data[] is full, so R BOOST and the arrows' task live in sBoost2x and sArrowTaskId
+#define tFlagOptions(i) data[10 + (i)] // v1.39: the flag options, as left (0) / right (1); 10 to 15
 
 enum
 {
@@ -50,6 +49,7 @@ enum
     MENUITEM_EDITMENU,
     MENUITEM_FREETUTORS,
     MENUITEM_FACTORYIVS,
+    MENUITEM_FACTORYGLITCH,
     MENUITEM_KEEPSTREAK,
     MENUITEM_GUIDE,
     MENUITEM_CANCEL,
@@ -61,7 +61,7 @@ enum
     WIN_HEADER,
     WIN_OPTIONS,
     WIN_GUIDE, // v1.41: the Frontier Start overview, over the bottom of the list
-    WIN_CANCEL, // its own window: text is placed with a u8 y, and row 16 would be at 257
+    WIN_BOTTOM, // GUIDE and CANCEL: text is placed with a u8 y, and row 16 would be at 257
 };
 
 #define YPOS_TEXTSPEED    (MENUITEM_TEXTSPEED * 16)
@@ -77,6 +77,7 @@ enum
 
 // v1.37: more options than fit, so the list scrolls 7 rows at a time
 #define VISIBLE_ITEMS     7
+#define TOP_WINDOW_ITEMS  16 // rows in WIN_OPTIONS; the rest are in WIN_BOTTOM and can't have choices
 #define LIST_TOP_Y        40
 #define SCROLL_ARROW_TAG  0x1100
 
@@ -122,6 +123,7 @@ static void DrawBgWindowFrames(void);
 EWRAM_DATA static bool8 sArrowPressed = FALSE;
 EWRAM_DATA static u16 sScrollTop = 0;
 EWRAM_DATA static u8 sBoost2x = 0;
+EWRAM_DATA static u8 sArrowTaskId = 0;
 
 static const u8 sText_DamagePreview[] = _("DMG PREVIEW");
 static const u8 sText_BattleSpeed[] = _("BATTLE SPEED");
@@ -140,6 +142,7 @@ static const u8 sText_InfoScreen[] = _("L+R INFO");
 static const u8 sText_EditMenu[] = _("EDIT MENU");
 static const u8 sText_FreeTutors[] = _("FREE TUTORS");
 static const u8 sText_FactoryIVs[] = _("FACTORY IVS");
+static const u8 sText_FactoryGlitch[] = _("FACTORY GLITCH");
 static const u8 sText_KeepStreak[] = _("KEEP STREAK");
 static const u8 sText_Fixed[] = _("{COLOR GREEN}{SHADOW LIGHT_GREEN}FIXED");
 static const u8 sText_Vanilla[] = _("{COLOR GREEN}{SHADOW LIGHT_GREEN}VANILLA");
@@ -192,8 +195,13 @@ static const struct FlagOption sFlagOptions[] =
     {MENUITEM_FREETUTORS, FLAG_OPT_TUTOR_COSTS_BP,     gText_BattleSceneOn, gText_BattleSceneOff, FALSE},
     {MENUITEM_FACTORYIVS, FLAG_OPT_FACTORY_IV_VANILLA, sText_Fixed,         sText_Vanilla,        FALSE},
     {MENUITEM_KEEPSTREAK, FLAG_OPT_KEEP_STREAK,        gText_BattleSceneOn, gText_BattleSceneOff, TRUE},
+    {MENUITEM_FACTORYGLITCH, FLAG_OPT_FACTORY_GLITCH,  sText_Fixed,         sText_Vanilla,        FALSE},
 };
 
+// tFlagOptions has room for 6, and only WIN_OPTIONS' rows can have choices
+STATIC_ASSERT(ARRAY_COUNT(sFlagOptions) <= NUM_TASK_DATA - 10, TooManyFlagOptions);
+STATIC_ASSERT(MENUITEM_GUIDE == TOP_WINDOW_ITEMS, OptionRowsOutsideTheirWindow);
+
 static const u16 sOptionMenuText_Pal[] = INCGFX_U16("graphics/interface/option_menu_text.pal", ".gbapal");
 // note: this is only used in the Japanese release
 static const u8 sEqualSignGfx[] = INCGFX_U8("graphics/interface/option_menu_equals_sign.png", ".4bpp");
@@ -214,6 +222,7 @@ static const u8 *const sOptionMenuItemsNames[MENUITEM_COUNT] =
     [MENUITEM_EDITMENU]    = sText_EditMenu,
     [MENUITEM_FREETUTORS]  = sText_FreeTutors,
     [MENUITEM_FACTORYIVS]  = sText_FactoryIVs,
+    [MENUITEM_FACTORYGLITCH] = sText_FactoryGlitch,
     [MENUITEM_KEEPSTREAK]  = sText_KeepStreak,
     [MENUITEM_GUIDE]       = sText_Guide,
     [MENUITEM_CANCEL]      = gText_OptionMenuCancel,
@@ -235,7 +244,7 @@ static const struct WindowTemplate sOptionMenuWinTemplates[] =
         .tilemapLeft = 2,
         .tilemapTop = 0, // v1.39: the list is taller than the screen; BG0 is scrolled to place it
         .width = 26,
-        .height = MENUITEM_CANCEL * 2,
+        .height = TOP_WINDOW_ITEMS * 2,
         .paletteNum = 1,
         .baseBlock = 0x36
     },
@@ -248,14 +257,14 @@ static const struct WindowTemplate sOptionMenuWinTemplates[] =
         .paletteNum = 1,
         .baseBlock = GUIDE_TILES
     },
-    [WIN_CANCEL] = {
+    [WIN_BOTTOM] = {
         .bg = 0,
         .tilemapLeft = 2,
-        .tilemapTop = MENUITEM_CANCEL * 2,
+        .tilemapTop = TOP_WINDOW_ITEMS * 2,
         .width = 26,
-        .height = 2,
+        .height = (MENUITEM_COUNT - TOP_WINDOW_ITEMS) * 2,
         .paletteNum = 1,
-        .baseBlock = 0x36 + 26 * MENUITEM_CANCEL * 2
+        .baseBlock = 0x36 + 26 * TOP_WINDOW_ITEMS * 2
     },
     DUMMY_WIN_TEMPLATE
 };
@@ -413,10 +422,9 @@ void CB2_InitOptionMenu(void)
                 FlagOption_DrawChoices(i, gTasks[taskId].tFlagOptions(i));
             }
         }
-        DrawOptionMenuChoice(sText_GuideRead, GetStringRightAlignXOffset(FONT_NORMAL, sText_GuideRead, 198), MENUITEM_GUIDE * 16, 0);
         sScrollTop = 0;
         ChangeBgY(0, 0, BG_COORD_SET);
-        gTasks[taskId].tArrowTaskId = AddScrollIndicatorArrowPairParameterized(SCROLL_ARROW_UP, DISPLAY_WIDTH / 2, LIST_TOP_Y - 6,
+        sArrowTaskId = AddScrollIndicatorArrowPairParameterized(SCROLL_ARROW_UP, DISPLAY_WIDTH / 2, LIST_TOP_Y - 6,
                                                                               LIST_TOP_Y + VISIBLE_ITEMS * 16 + 5, MENUITEM_COUNT - VISIBLE_ITEMS,
                                                                               SCROLL_ARROW_TAG, SCROLL_ARROW_TAG, &sScrollTop);
         HighlightOptionMenuItem(gTasks[taskId].tMenuSelection);
@@ -545,6 +553,7 @@ static void Task_OptionMenuProcessInput(u8 taskId)
         case MENUITEM_EDITMENU:
         case MENUITEM_FREETUTORS:
         case MENUITEM_FACTORYIVS:
+        case MENUITEM_FACTORYGLITCH:
         case MENUITEM_KEEPSTREAK:
         {
             u8 i;
@@ -592,7 +601,7 @@ static void Task_OptionMenuSave(u8 taskId)
     gSaveBlock2Ptr->optionsWindowFrameType = gTasks[taskId].tWindowFrameType;
     gSaveBlock2Ptr->optionsDamagePreviewOff = gTasks[taskId].tDamagePreviewOff;
     gSaveBlock2Ptr->optionsInfoStartYours = gTasks[taskId].tInfoStartYours;
-    RemoveScrollIndicatorArrowPair(gTasks[taskId].tArrowTaskId);
+    RemoveScrollIndicatorArrowPair(sArrowTaskId);
     {
         u8 i;
 
@@ -976,13 +985,16 @@ static void DrawOptionMenuTexts(void)
     u8 i;
 
     FillWindowPixelBuffer(WIN_OPTIONS, PIXEL_FILL(1));
-    for (i = 0; i < MENUITEM_CANCEL; i++)
+    for (i = 0; i < TOP_WINDOW_ITEMS; i++)
         AddTextPrinterParameterized(WIN_OPTIONS, FONT_NORMAL, sOptionMenuItemsNames[i], 8, (i * 16) + 1, TEXT_SKIP_DRAW, NULL);
     CopyWindowToVram(WIN_OPTIONS, COPYWIN_FULL);
-    FillWindowPixelBuffer(WIN_CANCEL, PIXEL_FILL(1));
-    AddTextPrinterParameterized(WIN_CANCEL, FONT_NORMAL, sOptionMenuItemsNames[MENUITEM_CANCEL], 8, 1, TEXT_SKIP_DRAW, NULL);
-    PutWindowTilemap(WIN_CANCEL);
-    CopyWindowToVram(WIN_CANCEL, COPYWIN_FULL);
+    FillWindowPixelBuffer(WIN_BOTTOM, PIXEL_FILL(1));
+    for (i = TOP_WINDOW_ITEMS; i < MENUITEM_COUNT; i++)
+        AddTextPrinterParameterized(WIN_BOTTOM, FONT_NORMAL, sOptionMenuItemsNames[i], 8, (i - TOP_WINDOW_ITEMS) * 16 + 1, TEXT_SKIP_DRAW, NULL);
+    AddTextPrinterParameterized(WIN_BOTTOM, FONT_NORMAL, sText_GuideRead, GetStringRightAlignXOffset(FONT_NORMAL, sText_GuideRead, 198),
+                                (MENUITEM_GUIDE - TOP_WINDOW_ITEMS) * 16 + 1, TEXT_SKIP_DRAW, NULL);
+    PutWindowTilemap(WIN_BOTTOM);
+    CopyWindowToVram(WIN_BOTTOM, COPYWIN_FULL);
 }
 
 #define TILE_TOP_CORNER_L (FRAME_TILES + 0)
@@ -1079,6 +1091,7 @@ struct SettingsPreset
     bool8 editOff;           // FLAG_OPT_EDIT_OFF
     bool8 tutorsCostBP;      // FLAG_OPT_TUTOR_COSTS_BP
     bool8 factoryIVVanilla;  // FLAG_OPT_FACTORY_IV_VANILLA
+    bool8 factoryGlitch;     // FLAG_OPT_FACTORY_GLITCH
     bool8 keepStreak;        // FLAG_OPT_KEEP_STREAK
 };
 
@@ -1099,6 +1112,7 @@ static const struct SettingsPreset sSettingsPresets[] =
         .editOff = TRUE,
         .tutorsCostBP = TRUE,
         .factoryIVVanilla = TRUE,
+        .factoryGlitch = TRUE,
         .keepStreak = FALSE,
     },
     [SETTINGS_PRESET_VANILLA_PLUS] =
@@ -1115,6 +1129,7 @@ static const struct SettingsPreset sSettingsPresets[] =
         .editOff = FALSE,
         .tutorsCostBP = FALSE,
         .factoryIVVanilla = FALSE,
+        .factoryGlitch = FALSE,
         .keepStreak = FALSE,
     },
     [SETTINGS_PRESET_MODERN] =
@@ -1132,6 +1147,7 @@ static const struct SettingsPreset sSettingsPresets[] =
         .editOff = FALSE,
         .tutorsCostBP = FALSE,
         .factoryIVVanilla = FALSE,
+        .factoryGlitch = FALSE,
         .keepStreak = TRUE,
     },
 };
@@ -1166,6 +1182,7 @@ void ApplySettingsPreset(void)
     SetFlagTo(FLAG_OPT_EDIT_OFF, preset->editOff);
     SetFlagTo(FLAG_OPT_TUTOR_COSTS_BP, preset->tutorsCostBP);
     SetFlagTo(FLAG_OPT_FACTORY_IV_VANILLA, preset->factoryIVVanilla);
+    SetFlagTo(FLAG_OPT_FACTORY_GLITCH, preset->factoryGlitch);
     SetFlagTo(FLAG_OPT_KEEP_STREAK, preset->keepStreak);
 
     SetPokemonCryStereo(gSaveBlock2Ptr->optionsSound);
```
