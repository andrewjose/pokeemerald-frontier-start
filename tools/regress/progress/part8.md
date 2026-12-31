# Part 8: rules that span all seven facilities. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 8.1 KS, BRN, XFC | done | this | `run.sh --only KS,BRN,XFC --force` | 66 PASS (334 s with 3 jobs on a busy machine) | All 11 IDs in `tests/test_rules.py`; states `ks-challenge:<facility>:<on or off>`, `brn-draw`, `xfc-draw:<dome or pyramid>`. XFC-02 is `check_unchanged` of `tests/test_info.py`, so it leaves out `gLastUsedAbility` as INF-07 does (BUG-08, XF-08). |
| 8.2 mutants and spec | done | this | `run.sh --mutants part8 --jobs 3` | 10 of 10 killed, 250 s | MUT-54 to 61, 92, 93, each by every test its row names. Section 15, 9 is confirmed in all seven facilities. Next: 8.3, the whole part on the merged tree. |
| 8.3 all of it on the merged tree, built: yes | todo | | `run.sh --only part8 --force`, `run.sh --only HAR-13,HAR-02 --force` | | |
