// Struct offsets the tests use, asked from the ROM's own compiler (section 5.4 of docs/4-regression-spec.md).
// lib/probe.py compiles this and writes build/regress/offsets.json. OFFSET and SIZE become absolute
// symbols; BITS becomes a constant whose set bits show where a bit-field lies.
#include "global.h"
#include "battle.h"
#include "battle_info_damage.h"
#include "main.h"
#include "pokemon.h"
#include "pokemon_storage_system.h"
#include "sprite.h"
#include "task.h"
#include "text.h"
#include "window.h"

#define SYMBOL(name, value) asm(".globl \"" name "\"\n.set \"" name "\", %c0" :: "i"(value));
#define OFFSET(type, field) SYMBOL(#type "." #field, __builtin_offsetof(struct type, field))
#define SIZE(type) SYMBOL("sizeof." #type, sizeof(struct type))
#define BITS(type, field) const struct type bits_##type##__##field = { .field = ~0 };
#define FRONTIER_BITS(field) const struct BattleFrontier bits_BattleFrontier__##field = { .field = ~0 };

BITS(SaveBlock2, optionsTextSpeed)
BITS(SaveBlock2, optionsWindowFrameType)
BITS(SaveBlock2, optionsSound)
BITS(SaveBlock2, optionsBattleStyle)
BITS(SaveBlock2, optionsBattleSceneOff)
BITS(SaveBlock2, regionMapZoom)
BITS(SaveBlock2, optionsDamagePreviewOff)
BITS(SaveBlock2, optionsInfoStartYours)
BITS(SaveBlock2, optionsBattleSpeed)
BITS(SaveBlock2, optionsBoost2x)
FRONTIER_BITS(lvlMode)
FRONTIER_BITS(challengePaused)
FRONTIER_BITS(disableRecordBattle)
FRONTIER_BITS(domeAttemptedSingles50)
FRONTIER_BITS(domeAttemptedSinglesOpen)
FRONTIER_BITS(domeHasWonSingles50)
FRONTIER_BITS(domeHasWonSinglesOpen)
FRONTIER_BITS(domeAttemptedDoubles50)
FRONTIER_BITS(domeHasWonDoubles50)
FRONTIER_BITS(pikeHintedRoomIndex)
FRONTIER_BITS(pikeHintedRoomType)
FRONTIER_BITS(pikeHealingRoomsDisabled)

void Probe(void)
{
    SIZE(SaveBlock1) SIZE(SaveBlock2) SIZE(PokemonStorage) SIZE(BoxPokemon) SIZE(Pokemon)
    SIZE(BattlePokemon) SIZE(Main) SIZE(Task) SIZE(Sprite) SIZE(TextPrinter) SIZE(Window)
    SIZE(DamageCalcMon) SIZE(DamageCalcResult) SIZE(ObjectEvent) SIZE(ObjectEventTemplate) SIZE(RentalMon)

    OFFSET(SaveBlock2, playerName) OFFSET(SaveBlock2, playerGender) OFFSET(SaveBlock2, playerTrainerId)
    OFFSET(SaveBlock2, playTimeHours) OFFSET(SaveBlock2, playTimeVBlanks) OFFSET(SaveBlock2, optionsButtonMode)
    OFFSET(SaveBlock2, pokedex) OFFSET(SaveBlock2, pokedex.order) OFFSET(SaveBlock2, pokedex.mode)
    OFFSET(SaveBlock2, pokedex.nationalMagic) OFFSET(SaveBlock2, localTimeOffset) OFFSET(SaveBlock2, lastBerryTreeUpdate)
    OFFSET(SaveBlock2, encryptionKey) OFFSET(SaveBlock2, frontier)
    OFFSET(SaveBlock2, frontier.challengeStatus) OFFSET(SaveBlock2, frontier.selectedPartyMons)
    OFFSET(SaveBlock2, frontier.curChallengeBattleNum) OFFSET(SaveBlock2, frontier.trainerIds)
    OFFSET(SaveBlock2, frontier.winStreakActiveFlags) OFFSET(SaveBlock2, frontier.towerWinStreaks)
    OFFSET(SaveBlock2, frontier.towerRecordWinStreaks) OFFSET(SaveBlock2, frontier.battledBrainFlags)
    OFFSET(SaveBlock2, frontier.towerNumWins) OFFSET(SaveBlock2, frontier.domeWinStreaks)
    OFFSET(SaveBlock2, frontier.domeRecordWinStreaks) OFFSET(SaveBlock2, frontier.domeTotalChampionships)
    OFFSET(SaveBlock2, frontier.domeTrainers) OFFSET(SaveBlock2, frontier.palaceWinStreaks)
    OFFSET(SaveBlock2, frontier.palaceRecordWinStreaks) OFFSET(SaveBlock2, frontier.arenaWinStreaks)
    OFFSET(SaveBlock2, frontier.arenaRecordStreaks) OFFSET(SaveBlock2, frontier.factoryWinStreaks)
    OFFSET(SaveBlock2, frontier.factoryRecordWinStreaks) OFFSET(SaveBlock2, frontier.factoryRentsCount)
    OFFSET(SaveBlock2, frontier.factoryRecordRentsCount) OFFSET(SaveBlock2, frontier.pikeWinStreaks)
    OFFSET(SaveBlock2, frontier.pikeRecordStreaks) OFFSET(SaveBlock2, frontier.pikeTotalStreaks)
    OFFSET(SaveBlock2, frontier.pyramidWinStreaks) OFFSET(SaveBlock2, frontier.pyramidRecordStreaks)
    OFFSET(SaveBlock2, frontier.pyramidRandoms) OFFSET(SaveBlock2, frontier.pyramidTrainerFlags)
    OFFSET(SaveBlock2, frontier.pyramidBag) OFFSET(SaveBlock2, frontier.pyramidBag.quantity)
    OFFSET(SaveBlock2, frontier.pyramidLightRadius) OFFSET(SaveBlock2, frontier.rentalMons)
    OFFSET(SaveBlock2, frontier.battlePoints) OFFSET(SaveBlock2, frontier.cardBattlePoints)

    OFFSET(SaveBlock1, pos) OFFSET(SaveBlock1, location) OFFSET(SaveBlock1, lastHealLocation)
    OFFSET(SaveBlock1, playerPartyCount) OFFSET(SaveBlock1, playerParty) OFFSET(SaveBlock1, money)
    OFFSET(SaveBlock1, pcItems) OFFSET(SaveBlock1, bagPocket_Items) OFFSET(SaveBlock1, bagPocket_KeyItems)
    OFFSET(SaveBlock1, bagPocket_PokeBalls) OFFSET(SaveBlock1, bagPocket_TMHM) OFFSET(SaveBlock1, bagPocket_Berries)
    OFFSET(SaveBlock1, objectEventTemplates) OFFSET(SaveBlock1, flags) OFFSET(SaveBlock1, vars)

    OFFSET(PokemonStorage, currentBox) OFFSET(PokemonStorage, boxes) OFFSET(PokemonStorage, boxNames)
    OFFSET(PokemonStorage, boxWallpapers)

    OFFSET(Main, callback1) OFFSET(Main, callback2) OFFSET(Main, savedCallback) OFFSET(Main, newKeys)
    OFFSET(Task, func) OFFSET(Task, isActive) OFFSET(Task, data)
    OFFSET(Sprite, images) OFFSET(Sprite, callback) OFFSET(Sprite, x) OFFSET(Sprite, y) OFFSET(Sprite, data)
    OFFSET(TextPrinter, active) OFFSET(TextPrinter, state)
    OFFSET(BattlePokemon, statStages) OFFSET(BattlePokemon, hp) OFFSET(BattlePokemon, status1)
    OFFSET(DamageCalcMon, battler) OFFSET(DamageCalcMon, active) OFFSET(DamageCalcMon, party)
    OFFSET(DamageCalcResult, kind) OFFSET(DamageCalcResult, effectiveness) OFFSET(DamageCalcResult, hasCrit)
    OFFSET(DamageCalcResult, cantKO) OFFSET(DamageCalcResult, minHits) OFFSET(DamageCalcResult, maxHits)
    OFFSET(DamageCalcResult, min) OFFSET(DamageCalcResult, max) OFFSET(DamageCalcResult, critMin)
    OFFSET(DamageCalcResult, critMax)
}
