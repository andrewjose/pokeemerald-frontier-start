# Part 6: facilities A. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 6.1 lobby and Tower drivers, TWR-01, TWR-06 | done | this | `run.sh --only TWR-01,TWR-06 --force` | 2 PASS, 16 s and 18 s | `drivers/lobby.py` is for all seven facilities: read its docstring. States `lobby:<facility>` (all seven) and `first:<facility>:<mode>`. |
| 6.2 the other TWR rows | done | this | `run.sh --only TWR --force` | 8 PASS | |
| 6.3 Arena and Palace | done | this | `run.sh --only ARE,PAL --force` | 8 PASS | ARE-02: all three bouts of the battle go to the judges, at 1x and at 3x, with the same pairs |
| 6.4 Dome | done | this | `run.sh --only DOM --force` | 4 PASS | |
| 6.5 mutants | todo | | `run.sh --mutants part6` | | MUT-76 to MUT-79 |
