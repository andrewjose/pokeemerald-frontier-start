# Part 6: facilities A. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 6.1 lobby and Tower drivers, TWR-01, TWR-06 | done | this | `run.sh --only TWR-01,TWR-06 --force` | 2 PASS, 16 s and 18 s | `drivers/lobby.py` is for all seven facilities: read its docstring. States `lobby:<facility>` (all seven) and `first:<facility>:<mode>`. |
| 6.2 the other TWR rows | done | this | `run.sh --only TWR --force` | 8 PASS | |
| 6.3 Arena and Palace | done | this | `run.sh --only ARE,PAL --force` | 8 PASS | ARE-02: all three bouts of the battle go to the judges, at 1x and at 3x, with the same pairs |
| 6.4 Dome | done | this | `run.sh --only DOM --force` | 4 PASS | |
| 6.5 mutants | done | this | `run.sh --mutants part6` | 4 of 4 killed | each fails on the Battle Points, in the game and in the save file |
| 6.6 `rest_and_continue` compares statistics, flags and vars | done | this | `run.sh --only TWR,DOM,PAL,ARE --force`; `run.sh --mutants MUT-77,MUT-100` | 20 PASS; 2 of 2 killed | After two reviews; `progress` and `check_progress` in `tests/test_fac_a.py`, also used by PIK-04 and PYR-07 |

Last full run: `run.sh --only TWR,DOM,PAL,ARE --force --jobs 2`: 20 of 20 PASS, 553 s on a busy machine (a Tower singles round takes 15 s alone).

For parts 8 and 9: `quit()` was tried in all four facilities with KEEP STREAK on and off, and a round that ends with the Frontier Brain was played from streaks 28, 4, 14 and 21 (Tower, Dome, Palace, Arena): opponent 1022, silver symbol flag set, streaks 35, 5, 21, 28, Battle Points 15, 13, 15, 12, as BRN-01 wants (section 15, 9). `curChallengeBattleNum` stays one lower after a Brain win.
