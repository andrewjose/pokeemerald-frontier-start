# Part 2: OPTION, INSTANT text, tutors. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 2.1 OPTION driver, OPT-01 | done | 92b509d5c | `run.sh --only OPT-01 --force` | 14 PASS, 4 s | The slots of `offsets/private/option_menu.json` are right as seeded (section 15, 1). The driver is in `tests/test_options.py` (part 9 uses it); state `option` = the menu, just opened. |
| 2.2 OPT-02 to OPT-10 | done | 53bb496a2 | `run.sh --only OPT --force` | 44 PASS | OPT-08 and TXT-02 count the page breaks in the ROM's texts |
| 2.3 TXT | done | 53bb496a2 | `run.sh --only TXT --force` | 4 PASS | TXT-01 counts passes of the loop, not frames: spec corrected |
| 2.4 TUT | done | 51b2505ec | `run.sh --only TUT --force` | 32 PASS, 55 s | `tests/test_tutors.py`, `parties/tutor_*.txt`; states `house`, `tutor:<who>` |
| 2.5 mutants | done | 5b7f44d69 | `run.sh --mutants part2` | 12 of 12 killed, about 20 s each | MUT-14 to 19, 29, 42, 43, 84, 85, 95 |
