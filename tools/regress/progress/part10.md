# Part 10: PokeDaisy table. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 10.1 tests and pinned key list | done | this | `bash tools/regress/run.sh --only PKD --force` | 11 PASS, 3 s | EWRAM ends at 0x0203D496 (limit 0x0203F800) |
| 10.2 mutants | done | this | `bash tools/regress/run.sh --mutants part10` | MUT-72 to MUT-75 killed | MUT-74 empties the table, so HAR-09's `call` can't run either: `error_counts` lets the run go on, PKD-03 itself reports FAIL. Nothing left to do. |
