# Part 0: harness. built: no

"built" turns to yes at gate 0b, after the other parts. Gate 0a is open: the other parts can build on this.

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 0.1 vendored libmgba | done | 448c4d9 | `cd tools/regress/vendor && sha256sum -c *.sha256` | OK | `cinema/` left out, see VENDORED.md. The library is the same byte for byte with and without it. |
| 0.2 setup.sh | done | this | `bash tools/regress/setup.sh --no-apt` | Ready in 99 s from nothing; second run 25 s | v1.48 rebuilds to its released MD5 with gcc 13.2.1 (section 15, 4). v1.46 needs Andrew's clean ROM. |
| 0.3 interactive gbarun | done | this | `run.sh --only HAR-03,HAR-09 --force` | 2 PASS | `runto` was added: it stops at a function's first instruction, so a random number can be written for the very call that draws it |
| 0.4 call stub | done | this | `run.sh --only HAR-10 --force` | PASS | six arguments checked with CreateMon |
| 0.5 sym, sav, mon, text, probe, private tables | done | this | `run.sh --only HAR-07,HAR-08 --force` | 3 PASS | `read_window` reads the info screen (section 15, 6). O and 0 are drawn alike: compare with `font.canon`. |
| 0.6 drive, route, battle, states | done | this | `run.sh --only HAR-11 --force` | PASS | new game to free roam: 2,273 frames, 2 s |
| 0.7 registry, journal, report, run.sh | done | this | `run.sh --only HAR-04,HAR-13 --force` | 4 PASS | |
| 0.8 wrapper, SPD mapping | done | this | `run.sh --only SPD,HAR-14 --force` | 51 PASS, 233 s on 4 cores | |
| 0.9 offline | done | this | `run.sh --only HAR-01,HAR-02,HAR-06 --force` | 4 PASS | |
| 0.10 mutate.py, MUT-87 | done | this | `run.sh --mutants MUT-87` | killed by SPD-28 | OPT-01[R BOOST] joins when part 2 is built |
| 0b HAR-05, HAR-12 | done | this | `run.sh --only HAR --force` | 18 PASS | both held at the first run: 10 of 10 cases have the same status, key and digest with 1 job and with 4; after a kill 2 cases of 22 came from the journal and the rest ran. They now delete their work folders if they pass. |
| 0b HAR-13 over all parts | todo | | `run.sh --only HAR-13 --force` | | PASS for every part marked built. Left: parts 8 and 11 marked built, then `built: yes` here. |
| `.gitignore`: `__pycache__/` | done | this | `git ls-files \| grep pyc` | nothing | from part 6: compiled Python files had been committed by several parts and made every rebase conflict |
| `drive.py`: names, `start_playing` | done | this | `run.sh --only NG-03 --force` | 4 PASS | from part 1: `type_name`; the default name is really taken (START came before the naming screen listened, and the name was AAAAAAA); `start_playing` is `new_game` from the name's YES/NO on; `start_menu(check=...)` |
| `main.py`: `--strict` | done | this | `run.sh --only SAV-05 --strict` | exit 0 | from part 9: a single case may also skip for the missing v1.46 release save (`needs` covers only whole tests) |
| `context.py`: the guard | done | this | `run.sh --only INF-01,CALC-01 --force` | PASS | from part 4: `context.guard` lets a test read `offsets/private/` (it is in every key), and in a mutation run the real tree's copy of the files the test declares |
| `registry.py`: XF-07, XF-08 | done | this | `run.sh --only HAR-13 --force` | PASS | two bugs that parts 3 and 4 found became rows of section 9 (Appendix B, 2: suspected bugs stay as expected failures); HAR-13 counts 286 rows |
| `registry.py`: `load` | done | this | `run.sh --only HAR-13,XFC-04 --force` | 3 PASS | from part 8: a test file may import one that comes later in the alphabet (it was loaded twice, and its tests declared twice) |
| `registry.py`, `context.py`: `runs` | done | this | `run.sh --only CAN,HAR-05,HAR-12 --force` | 10 PASS | from part 11: a test that runs other tests names them, and what those read is in its key. Before, a changed party file did not rerun HAR-05. |
| 12.1, 12.2 the runner after two reviews | done | this | `run.sh --only HAR,XF,TXT,CAN,SPD-01 --force`, `run.sh --mutants MUT-74,MUT-75,MUT-87` | 31 PASS, 10 XFAIL, 219 s with 2 jobs; 3 of 3 killed | `t.known_bug`: the only check that can give XFAIL. Journal lines carry the keys of the states a case used. A case is a session, killed as a whole. Exit 1 for a game that doesn't compile, 130 for Ctrl+C. The summary counts against the spec. `registry.part_of` gave no part for XFC. |
