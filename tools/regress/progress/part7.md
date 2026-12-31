# Part 7: facilities B. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 7.1 Factory driver, FAC, XF-06 | done | this | `run.sh --only FAC,XF-06 --force` | 19 PASS, 1 XFAIL, 122 s | The two Factory structs of section 7.6 are right as seeded (section 15, 1); `menuCursorPos` was added. States `factory-rentals`, `factory-question`, `factory-swap` are in `tests/test_fac_b.py`. |
| 7.2 Pike driver, PIK | done | this | `run.sh --only PIK --force` | 6 PASS, 84 s | `Pike.next_room(kind, door)`; states `first:pike:single` and `first:pike:wild`. The first Pokemon is made slow and soft (`slow_and_soft`) so that rooms leave marks to compare. |
| 7.3 Pyramid driver, PYR | current | | `run.sh --only PYR --force` | | next |
| 7.4 mutants | todo | | `run.sh --mutants part7` | | MUT-62 to 68, 80 to 83 |
