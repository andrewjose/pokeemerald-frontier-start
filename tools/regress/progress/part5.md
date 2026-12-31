# Part 5: battle speed and hold R. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 5.1 SPX-02, SPX-03, SPX-07 to SPX-14 | done | this | `bash tools/regress/run.sh --only SPX-02,SPX-03,SPX-07,SPX-08,SPX-09,SPX-10,SPX-11,SPX-12,SPX-13,SPX-14 --force` | 30 PASS | `runto GetSpecialBattleTransition`, then one draw: the chosen entry runs (section 15, 11). Every 3x frame of the circles is a 1x frame (13). `lostStarts` is 0 at every speed in that battle (10). |
| 5.2 SPX-04, SPX-05, SPX-06 | done | this | `bash tools/regress/run.sh --only SPX-04,SPX-05,SPX-06 --force` | 8 PASS | |
| 5.3 SPX-01 | done | this | `bash tools/regress/run.sh --only SPX --force` | 39 PASS, SPX-01 among them (300 s on 4 cores) | |
| 5.4 mutants | done | this | `bash tools/regress/run.sh --mutants part5` | 10 of 10 killed | MUT-51: every double, multi and sound battle notices, no single one does. MUT-52 hangs every debug battle at 2x. Nothing left to do. |
