# Part 11: canaries and closing. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 11.1 CAN-01 to CAN-08 | done | this | `bash tools/regress/run.sh --only CAN --force` | 8 PASS | Each also checks that the test failed with the message this damage gives. CAN-01 (section 15, 12): without the stop it is the double and multi battles that lose a cry, not the sound battle; the spec's row is corrected. |
| 11.2 the closing paragraphs, `tools/regress/README.md` checked against the runner | done | this | read `tools/headless/README.md` and `docs/1-*`, `2-*`, `3-*` at the end | | no pass counts or run times in them |
| 11.3 the full mutation run (section 11.1) | done | this | `bash tools/regress/run.sh --mutants` | 100 of 100 killed | run in four clones at once, 25 mutants each, then all 100 verdicts read together in one: no mutant left, none survived |
| 11.4 full runs, numbers in section 1 of the spec, `RESUME.md`, built: yes | done | this | `bash tools/regress/run.sh --tier quick --force`; `bash tools/regress/run.sh --force` | quick 239 PASS, 1 SKIP, 2 XFAIL (396 s); full 665 PASS, 5 SKIP, 11 XFAIL (904 s) | on 4 cores. Left for Andrew: the first run on his WSL; the v1.46 release save (section 8.10, three SKIPs); a look at the pictures of INF-16 and `--bless`; what to do with BUG-01 to BUG-09 (section 9). |
| v1.50 review: full run and all mutants | done | this | `run.sh --force`; `run.sh --mutants --force` | full 675 PASS, 5 SKIP (1,804 s, 2 cores); 112 of 112 killed | The mutants ran in two clones and one call for MUT-87. Left: the v1.46 release save (three SKIPs) and the two pictures of INF-16. |
| v1.50: FACTORY GLITCH, spec counts 288 IDs and 686 cases | done | this | `run.sh --only HAR-13,HAR-02,OPT,PRE,NG-11,NG-13,SAV,FAC --force` | 92 PASS, 3 SKIP of 95 (94 s) | Left: the full run and `--mutants` (118). |
