# Part 7: facilities B. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 7.1 Factory driver, FAC, XF-06 | done | this | `run.sh --only FAC,XF-06 --force` | 19 PASS, 1 XFAIL, 122 s | The two Factory structs of section 7.6 are right as seeded (section 15, 1); `menuCursorPos` was added. States `factory-rentals`, `factory-question`, `factory-swap` are in `tests/test_fac_b.py`. |
| 7.2 Pike driver, PIK | done | this | `run.sh --only PIK --force` | 6 PASS, 84 s | `Pike.next_room(kind, door)`; states `first:pike:single` and `first:pike:wild`. The first Pokemon is made slow and soft (`slow_and_soft`) so that rooms leave marks to compare. |
| 7.3 Pyramid driver, PYR | done | this | `run.sh --only PYR --force` | 12 PASS | `Pyramid.next_floor()`; states `first:pyramid:trainer`, `first:pyramid:wild`, and `pyramid-floor` in the test file. A floor takes at most 340 frames (section 15, 7). No party file is needed: `lobby.py` takes the items off. |
| 7.4 mutants | done | this | `run.sh --mutants part7` | 11 of 11 killed | MUT-62 to 68, 80 to 83, each by every test its row names |
| 7.5 all of it on the merged tree, built: yes | done | this | `run.sh --only part7 --force`, `run.sh --only HAR-13,HAR-02 --force` | 37 PASS, 1 XFAIL (77 s with 3 jobs); 2 PASS | nothing is left. For part 8: `quit()`, a Brain round and the next challenge after it were tried by hand with `Factory`, `Pike` (both 14: streak 21 and 28, 14 and 11 Battle Points) and a Brain round with `Pyramid` (21, 16 points). |
| 7.6 FAC-06, PIK-04, PYR-01, PYR-03, PYR-07 made stricter | done | this | `run.sh --only FAC,PIK,PYR --force`; `run.sh --mutants MUT-64,MUT-65,MUT-66,MUT-67,MUT-68,MUT-80,MUT-81,MUT-83` | 37 PASS; 8 of 8 killed | After two reviews: another light is written before each exit, and FAC-06 compares the whole party on the foe's side too. Both were seen to fail on scratch breaks (no light set on a new floor; the swap written to another slot). |
