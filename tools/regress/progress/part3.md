# Part 3: boxes and editor. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 3.1 PC driver, BOX, XF-01, XF-02 | done | this | `bash tools/regress/run.sh --only BOX,XF-01,XF-02 --no-build --jobs 2 --force` | 12 PASS, 3 XFAIL | XF-01's 277 trainer IDs confirmed by the port; live, 0xFFFE0000 loses all 83 and stands still for 9,677 frames |
| 3.2 EDT | done | this | `bash tools/regress/run.sh --only EDT --no-build --jobs 2 --force` | 138 PASS, 1 FAIL | EDT-06[friendship] fails on a real bug: R on Friendship jumps to 252, not 255 (`src/pokemon_editor.c:1480`: the EV rule also takes `CELL_FRIEND`, which is numbered after the EVs). Waits for a decision. |
| 3.3 mutants | doing | | `bash tools/regress/run.sh --mutants part3 --jobs 3` | | |
