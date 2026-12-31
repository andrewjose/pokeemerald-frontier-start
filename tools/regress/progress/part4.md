# Part 4: battle tools. built: yes

Drivers: `drivers/calculator.py` asks the damage calculator and plays the same move with chosen random numbers. Shared by the three test files.

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 4.1 CALC-01 to CALC-10, XF-04 | done | this | `run.sh --only CALC,XF-04 --force` | 77 PASS, 1 XFAIL, 131 s with 2 jobs | |
| 4.2 INF-01 to INF-15 | done | this | `run.sh --only INF --force` | 24 PASS, INF-07 FAIL | INF-07 fails for a real reason: looking at a Pokemon that is not in battle changes `gLastUsedAbility` (`GetAbilityBySpecies`, `src/pokemon.c:4566`, called by `GatherPageData` and `DamageCalc_InitMon`). Nothing reads that value before setting it, so no battle goes differently. Left failing. |
| 4.3 INF-16 to INF-19 | done | this | `run.sh --only INF-16,INF-17,INF-18,INF-19 --force` | 4 PASS, INF-16 SKIP | INF-16 waits for Andrew: look at the two `picture.ppm`, then `run.sh --only INF-16 --bless` |
| 4.4 PRV-01 to PRV-08 | done | this | `run.sh --only PRV --force` | 21 PASS, 39 s with 2 jobs | |
| 4.5 mutants | done | this | `run.sh --mutants part4` | 14 of 14 killed, each by every test its row names | |
| INF-07 | blocked | | `run.sh --only INF-07` | FAIL | Andrew decides: put `gLastUsedAbility` back in the game (as `RestoreGlobals` does), or move it to the spec's "allowed to change" list with `gBattlerInMenuId`. Writing 45 and 22 to it at every action menu changed none of 7 debug battles (single, double, multi). |
| INF-16 | blocked | | `run.sh --only INF-16` | SKIP | a person looks at the two pictures, then `run.sh --only INF-16 --bless` and commit `fixtures/pixel_hashes.json` |

Section 15: 6 `read_window` reads the screen's text reliably (O and 0 are drawn alike). 8 the picture after closing equals the one before. 2 not needed here: `runto` stops at the very command that draws. 12 MUT-47 is killed by INF-13[f].
