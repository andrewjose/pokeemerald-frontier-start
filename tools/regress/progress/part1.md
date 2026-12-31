# Part 1: new game. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 1.1 drive.py: names, start_playing | done | this | `run.sh --only HAR-04,HAR-06,NG-03 --force` | 9 PASS | |
| 1.2 tests/test_newgame.py: every row of section 8.2, XF-03, XF-05 | done | this | `run.sh --only TTL,NG,PRE,STY,MNU,XF-03,XF-05 --force` | 44 PASS, 3 XFAIL |  |
| 1.3 mutants | done | this | `run.sh --mutants part1 --jobs 3 --force` | 17 of 17 killed, 350 s | each by every test its row names, SPD-40 included. |
| 1.4 spec corrections, built: yes | done | this | `run.sh --only HAR-13,HAR-02,TTL,NG,PRE,STY,MNU,XF-03,XF-05 --force` | 46 PASS, 3 XFAIL | nothing left |
| v1.50: NG-19, NG-20 (were XF-03, XF-05) | done | this | `run.sh --only HAR-13,HAR-02,BOX,EDT-06,INF-07,NG-15,NG-19,NG-20,SAV,CALC-10,CALC-11,FAC-12,PYR-04,SPX-14,SPX-15,XFC-02 --force`; `run.sh --mutants MUT-103,MUT-105` | all PASS; 2 of 2 killed | BUG-03 and BUG-05 fixed. |
| v1.50: FACTORY GLITCH in the presets (PRE, NG-13 flag mask), MUT-115; MUT-11, MUT-13 made again | done | this | `run.sh --only HAR-13,HAR-02,OPT,PRE,NG-11,NG-13,SAV,FAC --force` | PRE-01 to 04, NG-11, NG-13 PASS | MUT-11, MUT-13, MUT-115 killed in the review (part 11). |

Section 15: 1 START menu offsets right. 2 rule D3: `call` draws first at once with the Frontier's rules, second on the field, third in another battle. 5 equal but for the nickname's
bytes after its terminator. 7 NG-02 takes 29 of 300 frames. 17 FLY opens the fly map. BUG-03 and BUG-05 happen in the running game.
