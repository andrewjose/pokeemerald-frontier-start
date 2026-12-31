# Part 5: battle speed and hold R. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 5.1 SPX-02, SPX-03, SPX-07 to SPX-14 | done | this | `bash tools/regress/run.sh --only SPX-02,SPX-03,SPX-07,SPX-08,SPX-09,SPX-10,SPX-11,SPX-12,SPX-13,SPX-14 --force` | 30 PASS | `runto GetSpecialBattleTransition`, then one draw: the chosen entry runs (section 15, 11). Every 3x frame of the circles is a 1x frame (13). `lostStarts` is 0 at every speed in that battle (10). |
| 5.2 SPX-04, SPX-05, SPX-06 | done | this | `bash tools/regress/run.sh --only SPX-04,SPX-05,SPX-06 --force` | 8 PASS | |
| 5.3 SPX-01 | done | this | `bash tools/regress/run.sh --only SPX --force` | 39 PASS, SPX-01 among them (300 s on 4 cores) | |
| 5.4 mutants | done | this | `bash tools/regress/run.sh --mutants part5` | 10 of 10 killed | MUT-51: every double, multi and sound battle notices, no single one does. MUT-52 hangs every debug battle at 2x. Nothing left to do. |
| 5.5 SPX-03, SPX-06, SPX-14 made stricter | done | this | `run.sh --only SPX --force`; `run.sh --mutants MUT-45,MUT-46,MUT-47,MUT-53` | PASS; 4 of 4 killed | After two reviews. SPX-14 counts the steps of the menus on the statistics ROM and asks "forfeit?" in the Tower; SPX-06 plays with L. Without `gMain.newKeys = 0` nothing but the time a letter appears was seen to change (section 11.3). Appendix A, 21: "switch?" is not kept at 1x. |
| 5.6 XF-09 | done | this | `run.sh --only XF-09,HAR-13 --force` | 1 XFAIL, 1 PASS | the "switch?" question runs at battle speed and keeps the HOLD R tab: BUG-09 in section 9 (Appendix B, 2: suspected bugs stay as expected failures) |
| v1.50: SPX-15 (was XF-09); SPX-14 checks the "switch?" box | done | this | `run.sh --only HAR-13,HAR-02,BOX,EDT-06,INF-07,NG-15,NG-19,NG-20,SAV,CALC-10,CALC-11,FAC-12,PYR-04,SPX-14,SPX-15,XFC-02 --force`; `run.sh --mutants MUT-50,MUT-111` | all PASS; 2 of 2 killed | BUG-09 fixed. MUT-50 made again. |
