# Part 3: boxes and editor. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 3.1 PC driver, BOX, XF-01, XF-02 | done | 8de939c | `bash tools/regress/run.sh --only BOX,XF-01,XF-02 --no-build --jobs 2 --force` | 12 PASS, 3 XFAIL | XF-01: the 277 trainer IDs are confirmed by the port; live, 0xFFFE0000 loses all 83 and stands still for 9,677 frames. Read a Pokemon only after `pc.settle`: in the middle of a long redraw it may be half decrypted. |
| 3.2 EDT | done | this | `bash tools/regress/run.sh --only EDT --no-build --jobs 2 --force` | 138 PASS, 1 FAIL | EDT-06[friendship] fails on a real bug: R on Friendship jumps to 252, not 255 (`src/pokemon_editor.c:1482`: the EV rule also takes `CELL_FRIEND`, which is numbered after the EVs). Waits for a decision. |
| 3.3 mutants | done | this | `bash tools/regress/run.sh --mutants part3 --jobs 3` | 13 of 13 killed | MUT-40 without PIK-05 until part 7 has it. CONTINUE still works with MUT-94. |

Everything specified is written. `built` stays at no only because of EDT-06[friendship], a real bug in the hack. When it is decided (fix the source, or move the case to section 9 as an expected failure): run `bash tools/regress/run.sh --only part3 --force --jobs 2`, set `built: yes`, run `--only HAR-13,HAR-02`.
