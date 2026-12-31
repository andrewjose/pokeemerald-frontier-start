# Part 11: canaries and closing. built: no

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 11.1 CAN-01 to CAN-08 | done | this | `bash tools/regress/run.sh --only CAN --force` | 8 PASS | Each also checks that the test failed with the message this damage gives. CAN-01 (section 15, 12): without the stop it is the double and multi battles that lose a cry, not the sound battle; the spec's row is corrected. |
| 11.2 the closing paragraphs, `tools/regress/README.md` checked against the runner | done | this | read `tools/headless/README.md` and `docs/1-*`, `2-*`, `3-*` at the end | | no pass counts or run times in them |
| 11.3 the full mutation run (section 11.1) | todo | | `bash tools/regress/run.sh --mutants` | | when parts 8 to 10 are all in. It continues where it stopped. |
| 11.4 numbers in section 1 of the spec, `RESUME.md`, built: yes | todo | | `bash tools/regress/run.sh --write-resume`; `bash tools/regress/run.sh --only HAR-13,HAR-02` | | |
