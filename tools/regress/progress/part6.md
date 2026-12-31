# Part 6: facilities A. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 6.1 lobby and Tower drivers, TWR-01, TWR-06 | done | this | `run.sh --only TWR-01,TWR-06 --force` | 2 PASS, 16 s and 18 s | `drivers/lobby.py` is for all seven facilities: read its docstring. States `lobby:<facility>` (all seven) and `first:<facility>:<mode>`. |
| 6.2 the other TWR rows | todo | | `run.sh --only TWR --force` | | next: TWR-02 to TWR-05, TWR-07, TWR-08 in `tests/test_fac_a.py` |
| 6.3 Arena and Palace | todo | | `run.sh --only ARE,PAL --force` | | |
| 6.4 Dome | todo | | `run.sh --only DOM --force` | | |
| 6.5 mutants | todo | | `run.sh --mutants part6` | | MUT-76 to MUT-79 |
