# Part 9: saves. built: yes

| step | status | commit | verify command | verified result | note |
|---|---|---|---|---|---|
| 9.1 SAV-01 to SAV-06, SAV-08, SAV-11 to SAV-13 | done | this | `run.sh --only SAV --force` | 11 PASS, 3 SKIP (no v1.46 release save or ROM here) | Section 15, 16: the list was not complete; the measured one is in section 8.10. SAV-04, SAV-05[v1.46-rel] and SAV-12 were tried in a scratch run with stand-ins (the v1.48 ROM without its ELF, a save made with it) and passed. |
| 9.2 make_fixture.py | done | this | `run.sh --make-fixture v1.46-rel` (says what is missing without the ROM) | exit 2 | With the v1.48 ROM and no ELF it makes a save whose every field equals `v1.48-save.gz`, trainer ID included. Section 15, 14 stays open until Andrew runs it with v1.46. |
| 9.3 SAV-07, SAV-09, SAV-10 | done | this | `run.sh --only SAV --force` | 14 PASS, 3 SKIP | with part 6's Tower driver and part 2's OPTION driver. A playback clears gBattleOutcome at its end, so SAV-10 compares gBattleResults with v1.48's. |
| 9.4 MUT-69 to MUT-71 | done | this | `run.sh --mutants part9` | 3 of 3 killed, by every test their rows name | Left: Andrew makes `fixtures/v1.46-rel-save.gz` (section 8.10); then `run.sh --only SAV --force` runs SAV-04, SAV-05[v1.46-rel] and SAV-12. |
