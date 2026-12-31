# Part 4: battle tools. built: yes

Drivers: `drivers/calculator.py` asks the damage calculator and plays the same move with chosen random numbers. Shared by the three test files.

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 4.1 CALC-01 to CALC-10, XF-04 | done | this | `run.sh --only CALC,XF-04 --force` | 77 PASS, 1 XFAIL, 131 s with 2 jobs | |
| 4.2 INF-01 to INF-15 | done | this | `run.sh --only INF --force` | 24 PASS, INF-07 FAIL | INF-07 fails for a real reason: looking at a Pokemon that is not in battle changes `gLastUsedAbility` (`GetAbilityBySpecies`, `src/pokemon.c:4566`, called by `GatherPageData` and `DamageCalc_InitMon`). Nothing reads that value before setting it, so no battle goes differently: writing 45 and 22 to it at every action menu changed none of 7 debug battles (single, double, multi). Now XF-08 (step 4.6). |
| 4.3 INF-16 to INF-19 | done | this | `run.sh --only INF-16,INF-17,INF-18,INF-19 --force` | 4 PASS, INF-16 SKIP | INF-16 waits for Andrew: look at the two `picture.ppm`, then `run.sh --only INF-16 --bless` |
| 4.4 PRV-01 to PRV-08 | done | this | `run.sh --only PRV --force` | 21 PASS, 39 s with 2 jobs | |
| 4.5 mutants | done | this | `run.sh --mutants part4` | 14 of 14 killed, each by every test its row names | |
| 4.6 INF-07, XF-08 | done | this | `run.sh --only INF,XF-08 --force` | 29 PASS, 1 XFAIL, INF-16 SKIP | The owner's default for suspected bugs (Appendix B, 2): `gLastUsedAbility` moved to section 9 as BUG-08; INF-07 compares the 30 other pieces. `check_unchanged(t, g)` and `KNOWN_CHANGED` in `tests/test_info.py` are for XFC-02 too. |
| INF-16 | blocked | | `run.sh --only INF-16` | SKIP | a person looks at the two pictures, then `run.sh --only INF-16 --bless` and commit `fixtures/pixel_hashes.json` |
| v1.50: CALC-11 (was XF-04); XF-08 folded into INF-07 | done | this | `run.sh --only HAR-13,HAR-02,BOX,EDT-06,INF-07,NG-15,NG-19,NG-20,SAV,CALC-10,CALC-11,FAC-12,PYR-04,SPX-14,SPX-15,XFC-02 --force`; `run.sh --mutants MUT-47,MUT-104,MUT-109,MUT-110` | all PASS; 4 of 4 killed | BUG-04 and 08 fixed. MUT-47 made again for `IsPlayerChoosing`. |

Section 15: 6 `read_window` reads the screen's text reliably (O and 0 are drawn alike). 8 the picture after closing equals the one before. 2 not needed here: `runto` stops at the very command that draws. 12 MUT-47 is killed by INF-13[f].
