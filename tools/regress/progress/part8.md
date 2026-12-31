# Part 8: rules that span all seven facilities. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 8.1 KS, BRN, XFC | done | this | `run.sh --only KS,BRN,XFC --force` | 66 PASS (334 s with 3 jobs on a busy machine) | All 11 IDs in `tests/test_rules.py`; states `ks-challenge:<facility>:<on or off>`, `brn-draw`, `xfc-draw:<dome or pyramid>`. Next: 8.2, the ten mutants in `mutants/part8/`, then the spec rows (BRN-01's "confirm", XFC-03's setup). |
| 8.2 mutants | todo | | `run.sh --mutants part8` | | |
| 8.3 spec, built: yes | todo | | `run.sh --only HAR-13,HAR-02 --force` | | |
