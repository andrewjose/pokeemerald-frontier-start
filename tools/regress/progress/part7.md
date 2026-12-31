# Part 7: facilities B. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 7.1 Factory driver, FAC, XF-06 | done | this | `run.sh --only FAC,XF-06 --force` | 19 PASS, 1 XFAIL, 122 s | The two Factory structs of section 7.6 are right as seeded (section 15, 1); `menuCursorPos` was added. States `factory-rentals`, `factory-question`, `factory-swap` are in `tests/test_fac_b.py`. |
| 7.2 Pike driver, PIK | current | | `run.sh --only PIK --force` | | next |
| 7.3 Pyramid driver, PYR | todo | | `run.sh --only PYR --force` | | |
| 7.4 mutants | todo | | `run.sh --mutants part7` | | MUT-62 to 68, 80 to 83 |
