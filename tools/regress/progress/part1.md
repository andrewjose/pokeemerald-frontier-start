# Part 1: new game. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 1.1 drive.py: names, start_playing | done | see log | `run.sh --only HAR-04,HAR-06,NG-03 --force` | 9 PASS | |
| 1.2 tests/test_newgame.py: every row of section 8.2, XF-03, XF-05 | done | this | `run.sh --only TTL,NG,PRE,STY,MNU,XF-03,XF-05 --force` | 44 PASS, 3 XFAIL | next: 1.3, the patches of MUT-01 to 13, 20, 21, 27, 28 in mutants/part1/, then `run.sh --mutants part1 --jobs 3` |
| 1.3 mutants | todo | | `run.sh --mutants part1 --jobs 3` | | |
| 1.4 spec corrections, built: yes | todo | | `run.sh --only HAR-13,HAR-02` | | |
