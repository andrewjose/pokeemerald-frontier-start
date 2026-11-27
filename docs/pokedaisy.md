# PokeDaisy support: the PKDAISY table

## In plain words

PokeDaisy (AJDaisy, andrewjose/ajdaisy) shows a second screen next to the game: your party, bag, boxes, map,
POKéDEX, battle buttons. To do that it has to know *where in memory* the game keeps each of those things, and those
places move every time this hack is rebuilt.

So every build of this hack now carries a small table inside the ROM that says where everything is. PokeDaisy reads
that table when the game starts. A new release of the hack therefore works in PokeDaisy right away, with no PokeDaisy
update. (v1.48 has no table; PokeDaisy recognises it by its fingerprint instead.)

Nothing changes in the game itself: the table is about 4.7 KB of data the game never reads.

## For software engineers (no game-dev background)

A GBA game has no operating system and no symbol lookup at run time: code and data sit at fixed addresses decided
when the ROM is linked. PokeDaisy reads the emulated memory directly, and even calls a few of the game's own
functions (to use an item, open the PC, fly), so it needs ~130 exact addresses - and the compiler and linker
reshuffle them on every change.

The fix is the same idea as a symbol table shipped with a binary, but tiny and purpose-made:

1. `src/pokedaisy_table.c` puts a constant struct in ROM: a magic string `PKDAISY`, the game name, and 129 named
   slots (`"config.playerParty"`, `"FLY.flagGet"`, ...), every address 0.
2. After linking, the Makefile runs `tools/pokedaisy/fill_table.py`. It reads the ELF's symbol table (`nm`) and the
   linker map, looks each slot's symbol up (`tools/pokedaisy/symbols.txt` says which symbol each slot is), and writes
   the addresses into the ROM file, before `gbafix`.
3. PokeDaisy, on an Emerald ROM it doesn't know by hash, scans the ROM for the magic, reads the slots, and builds its
   whole configuration from them. Safety checks that used to be hard-coded (a CRC of each function it may call) are
   computed from the ROM itself.

If a symbol is missing or ambiguous, the build **fails** instead of shipping a wrong address.

Maintenance: you rarely touch this. If you rename or remove one of the listed functions/variables, the build tells you
which slot broke; point that line of `symbols.txt` at the new name. If you change `struct PartyMenu` or `struct Main`,
recheck the two `+0x` field offsets.

## For ROM hackers (the details)

**Layout** (little-endian, 4-byte aligned, `.rodata`; v1.48+table build: at `0x087833DC`):

| Offset | Type | Field |
| --- | --- | --- |
| 0x00 | `char[8]` | `"PKDAISY\0"` |
| 0x08 | `char[24]` | game, `"BATTLE_FRONTIER_START"` |
| 0x20 | `u16` | version, 1 |
| 0x22 | `u16` | count (129) |
| 0x24 | `{ char key[32]; u32 addr; }[count]` | 36 bytes each |

**Keys** are PokeDaisy's record fields: `config.*` (NativeConfig: party, battle globals, battle controller handlers,
icon tables), `FIELD_ITEMS`, `PARTY_ITEMS`, `PC`, `FLY`, `HEAL_WARP`, `FLIGHT`, `FLASH`, `TM`, `POKEDEX`,
`GUIDE_TABLES`, plus `meta.ewramEnd` (the end of the last EWRAM symbol: PokeDaisy borrows 0x0203FD00+ for its PC-menu
script, FLIGHT's scratch and its item-call scratch, and turns those features off if this build's EWRAM reaches there).
The authoritative list is ajdaisy's `gamedata/gen3/descriptor_keys/frontier_start.txt`, generated with the Kotlin that
consumes it (`scripts/gen_descriptor.py`).

**symbols.txt syntax**: `KEY SYMBOL[@object.o][+0xOFF][|thumb]`.
- `@battle_controller_player.o`: two files define a static `HandleInputChooseAction` (player, safari). The pipeline
  compiles through stdin, so the ELF's `FILE` symbols are all `<stdin>`; the object is resolved from the link map's
  section ranges instead.
- `+0x9`: `gPartyMenu.slotId` (FLY/FLASH's party slot); `+0x4`: `gMain.callback2` (TM).
- `|thumb`: stored as a THUMB function pointer (`ShowPokemonStorageSystemPC|1` is what `gSpecials[63]` holds, which
  PokeDaisy compares; `SpriteCallbackDummy|1` for FLIGHT's sprite).
- `GetMonData3`, not `GetMonData2`: in a gcc build `GetMonData2` is a wrapper; PokeDaisy calls with `data = 0`, which is
  exactly retail's single function.

**What PokeDaisy still checks on its own**: every function it calls is CRC'd from the running ROM (first 32 bytes,
THUMB bit cleared) in each record's fixed order; `gSpecials[63] == pcFn`; the tables' data layouts are retail
Emerald's (structs unchanged: `offsetof` compiled against this tree - SaveBlock1/2, Pokemon, BattleStruct,
PartyMenu.slotId).

**How the v1.48 addresses were found and cross-checked** (for reference): pret's pokeemerald built with agbcc is
retail byte for byte (SHA-1 `f3ae0881…`), so each retail record address maps to a symbol (+ field offset), then to
this ELF. That independent path agrees with this table on 96 of 98 addresses; the two differences are
`sTMHMMoves` (static, no symbol in agbcc's ELF; the table's is right, its 58 moves match retail's) and `GetMonData`
(above).

**Print a ROM's table**: `python3 tools/pokedaisy/fill_table.py --print pokeemerald_modern.gba`
