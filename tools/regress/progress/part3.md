# Part 3: boxes and editor. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 3.1 PC driver, BOX, XF-01, XF-02 | done | this | `bash tools/regress/run.sh --only BOX,XF-01,XF-02 --no-build --jobs 2 --force` | 12 PASS, 3 XFAIL | XF-01's 277 trainer IDs confirmed by the port; live, 0xFFFE0000 loses all 83 and stands still for 9,677 frames |
| 3.2 EDT | doing | | `bash tools/regress/run.sh --only EDT --no-build --jobs 2` | | next: `tests/test_editor.py`, state `editor:<slot>` from `parties/edit_party.txt` |
| 3.3 mutants | todo | | `bash tools/regress/run.sh --mutants part3 --jobs 3` | | |
