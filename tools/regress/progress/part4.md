# Part 4: battle tools. built: no

Drivers: `drivers/calculator.py` asks the damage calculator and plays the same move with chosen random numbers. Shared by the three test files.

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 4.1 CALC-01 to CALC-10, XF-04 | done | this | `run.sh --only CALC,XF-04 --force` | 77 PASS, 1 XFAIL, 131 s with 2 jobs | |
| 4.2 INF-01 to INF-15 | doing | | `run.sh --only INF --force` | | `tests/test_info.py` is written, being tried |
| 4.3 INF-16 to INF-19 | todo | | `run.sh --only INF --force` | | party files `calc_yours.txt`, `calc_foes.txt` |
| 4.4 PRV-01 to PRV-08 | todo | | `run.sh --only PRV --force` | | |
| 4.5 mutants | todo | | `run.sh --mutants part4` | | |
