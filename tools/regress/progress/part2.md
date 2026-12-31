# Part 2: OPTION, INSTANT text, tutors. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 2.1 OPTION driver, OPT-01 | done | this | `run.sh --only OPT-01 --force` | 14 PASS, 4 s | The slots of `offsets/private/option_menu.json` are right as seeded (section 15, 1). The driver is in `tests/test_options.py`; state `option` = the menu, just opened. |
| 2.2 OPT-02 to OPT-10 | current | | `run.sh --only OPT --force` | | next |
| 2.3 TXT | todo | | `run.sh --only TXT --force` | | |
| 2.4 TUT | todo | | `run.sh --only TUT --force` | | `tests/test_tutors.py`, `parties/tutor_*.txt` |
| 2.5 mutants | todo | | `run.sh --mutants part2` | | MUT-14 to 19, 29, 42, 43, 84, 85, 95 |
