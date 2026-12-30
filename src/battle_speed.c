#include "global.h"
#include "battle.h"
#include "battle_main.h"
#include "battle_speed.h"
#include "main.h"

// Measuring only, for now: what one step of a battle (callback1 + callback2) costs.

#if TX_DEBUG_SYSTEM_ENABLE == TRUE
EWRAM_DATA bool8 gDebugFrontierRules = FALSE; // tests only: debug-menu battles follow the Frontier's rules
#endif

#if BATTLE_SPEED_STATS == 1

#define VBLANK_LINE     160
#define LINES_PER_FRAME 228

// Link battles are out of scope; a recorded battle plays back at the speed of the original
#define BATTLE_SPEED_EXCLUDED (BATTLE_TYPE_RECORDED | BATTLE_TYPE_LINK)

EWRAM_DATA struct BattleSpeedStats gBattleSpeedStats = {0};
static EWRAM_DATA bool8 sMeasuring = FALSE;
static EWRAM_DATA u8 sLastLine = 0;
static EWRAM_DATA u8 sSteps = 0;
static EWRAM_DATA u32 sFrameVBlank = 0;

static u32 LinesSinceVBlank(void)
{
    u32 line = REG_VCOUNT & 0xFF;

    return line >= VBLANK_LINE ? line - VBLANK_LINE : line + (LINES_PER_FRAME - VBLANK_LINE);
}

static u32 ReadVBlankCounter(void) // an interrupt writes it, and the field isn't volatile
{
    return *(vu32 *)&gMain.vblankCounter1;
}

static bool32 IsBattleKindEligible(void)
{
    if (gBattleTypeFlags & BATTLE_SPEED_EXCLUDED)
        return FALSE;
    return (gBattleTypeFlags & BATTLE_TYPE_FRONTIER) || DEBUG_FRONTIER_RULES;
}

static void CountStep(u32 cost, bool32 frameOver, u32 line)
{
    u32 bucket = cost / 16;

    sSteps++;
    gBattleSpeedStats.steps++;
    gBattleSpeedStats.sumStepLines += cost;
    gBattleSpeedStats.lastStepLines = cost;
    if (cost > gBattleSpeedStats.maxStepLines)
        gBattleSpeedStats.maxStepLines = cost;
    if (bucket >= ARRAY_COUNT(gBattleSpeedStats.costHist))
        bucket = ARRAY_COUNT(gBattleSpeedStats.costHist) - 1;
    gBattleSpeedStats.costHist[bucket]++;
    if (frameOver)
        gBattleSpeedStats.overruns++;
    else if (line > gBattleSpeedStats.maxEndLine)
        gBattleSpeedStats.maxEndLine = line;
}

u32 BattleSpeed_BeginFrame(void)
{
    sMeasuring = (gMain.inBattle && IsBattleMainLoopRunning() && IsBattleKindEligible());
    if (sMeasuring)
    {
        gBattleSpeedStats.frames++;
        sSteps = 0;
        sFrameVBlank = ReadVBlankCounter();
        sLastLine = LinesSinceVBlank();
    }
    return 1;
}

bool32 BattleSpeed_StepDone(u32 stepsLeft)
{
    u32 now, cost;
    bool32 frameOver;

    if (!sMeasuring)
        return FALSE;

    now = LinesSinceVBlank();
    frameOver = (ReadVBlankCounter() != sFrameVBlank || now < sLastLine);
    cost = frameOver ? now + LINES_PER_FRAME - sLastLine : now - sLastLine;
    sLastLine = now;
    CountStep(cost, frameOver, now);
    if (stepsLeft == 0)
        gBattleSpeedStats.stopReason[0]++;
    return FALSE;
}

void BattleSpeed_EndFrame(void)
{
    if (sMeasuring)
    {
        gBattleSpeedStats.stepsHist[sSteps & 3]++;
        if (ReadVBlankCounter() != sFrameVBlank)
            gBattleSpeedStats.lostFrames++;
    }
}

#endif // BATTLE_SPEED_STATS
