# Part 3: boxes and editor. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 3.1 PC driver, BOX, XF-01, XF-02 | done | 8de939c | `bash tools/regress/run.sh --only BOX,XF-01,XF-02 --no-build --jobs 2 --force` | 12 PASS, 3 XFAIL | XF-01: the 277 trainer IDs are confirmed by the port; live, 0xFFFE0000 loses all 83 and stands still for 9,677 frames. Read a Pokemon only after `pc.settle`: in the middle of a long redraw it may be half decrypted. |
| 3.2 EDT | done | this | `bash tools/regress/run.sh --only EDT --no-build --jobs 2 --force` | 138 PASS, 1 FAIL | EDT-06[friendship] fails on a real bug: R on Friendship jumps to 252, not 255 (`src/pokemon_editor.c:1482`: the EV rule also takes `CELL_FRIEND`, which is numbered after the EVs). Now XF-07 (step 3.5). |
| 3.3 mutants | done | this | `bash tools/regress/run.sh --mutants part3 --jobs 3` | 13 of 13 killed | MUT-40 with PIK-05 too since part 7 has it (rerun in 3.5). CONTINUE still works with MUT-94. |
| 3.5 XF-07, built: yes | done | this | `run.sh --only part3 --force`, `run.sh --mutants MUT-40,MUT-41` | 151 PASS, 4 XFAIL; 2 of 2 killed | The owner's default for suspected bugs (Appendix B, 2): R on Friend moved to section 9 as BUG-07. EDT-06[friendship] now reaches 255 with R and three times UP and keeps its other checks. |

Nothing is left.
