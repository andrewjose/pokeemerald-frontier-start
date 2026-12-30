#include "global.h"
#include "battle.h"
#include "battle_controllers.h"
#include "battle_main.h"
#include "battle_speed.h"
#include "dma3.h"
#include "m4a.h"
#include "main.h"
#include "palette.h"
#include "scanline_effect.h"
#include "sprite.h"
#include "text.h"

// Battle speed (OPTION > BATTLE SPEED): at 2x and 3x, a Battle Frontier battle takes up to
// two or three steps (gMain.callback1, then callback2) per video frame instead of one.
// Everything in a battle counts steps, so all of it speeds up together and nothing in the
// battle's own code has to know.
//
// Code written for one step per frame assumes that VBlank has dealt with whatever the last
// step left for it: queued VRAM copies, scanline effects, the start of a sound. So another
// step runs only when nothing like that is waiting; if something is, the frame ends and the
// next one starts afresh. Input menus always run at one step per frame.
//
// The loop itself is CallCallbacks in main.c. docs/3-technical.md has the details.

#define VBLANK_LINE     160
#define LINES_PER_FRAME 228
#define BUDGET_MARGIN   16 // lines kept for the rest of AgbMain's loop

// Link battles are out of scope; a recorded battle plays back at 1x
#define BATTLE_SPEED_EXCLUDED (BATTLE_TYPE_RECORDED | BATTLE_TYPE_LINK)

// Why a frame takes no further step. The order is the one they are tested in.
enum
{
    STOP_NONE,
    STOP_NOT_IN_BATTLE,  // bag, party menu, info screen, end of the battle
    STOP_MENU,           // the player is choosing something
    STOP_SCANLINE,       // the rest are waiting for VBlank...
    STOP_DMA3,
    STOP_SPRITE_COPY,
    STOP_HARDWARE_FADE,
    STOP_SOUND_START,
    STOP_VBLANK,         // ...or out of time
    STOP_TIME,
};

EWRAM_DATA u8 gBattleSpeedSubStep = 0; // 0 on a frame's first step, 1 or 2 on repeated ones
#if TX_DEBUG_SYSTEM_ENABLE == TRUE
EWRAM_DATA bool8 gDebugFrontierRules = FALSE; // tests only: debug-menu battles follow the Frontier's rules
#endif
static EWRAM_DATA bool8 sTiming = FALSE; // this frame's steps are timed: it may repeat, or it is being measured
static EWRAM_DATA u8 sLastLine = 0;
static EWRAM_DATA u8 sWorstStep = 0;
static EWRAM_DATA u32 sFrameVBlank = 0;

#if BATTLE_SPEED_STATS == 1
EWRAM_DATA struct BattleSpeedStats gBattleSpeedStats = {0};
static EWRAM_DATA u8 sSteps = 0;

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
#endif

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
    // Outside the Frontier, VBlank draws random numbers: a shorter battle would be a different one
    return (gBattleTypeFlags & BATTLE_TYPE_FRONTIER) || DEBUG_FRONTIER_RULES;
}

// How many steps this frame may take.
u32 BattleSpeed_BeginFrame(void)
{
    u32 speed;

    gBattleSpeedSubStep = 0;
    sTiming = FALSE;
    if (!gMain.inBattle || !IsBattleMainLoopRunning() || !IsBattleKindEligible())
        return 1;

    speed = gSaveBlock2Ptr->optionsBattleSpeed;
    if (speed > OPTIONS_BATTLE_SPEED_3X)
        speed = OPTIONS_BATTLE_SPEED_1X;
    if (speed == OPTIONS_BATTLE_SPEED_1X && !BATTLE_SPEED_STATS)
        return 1;

    sTiming = TRUE;
    sFrameVBlank = ReadVBlankCounter();
    sLastLine = LinesSinceVBlank();
    sWorstStep -= sWorstStep / 4; // a heavy step holds back the next few frames too
#if BATTLE_SPEED_STATS == 1
    gBattleSpeedStats.frames++;
    sSteps = 0;
#endif
    if (speed != OPTIONS_BATTLE_SPEED_1X)
        gDeferTextWindowCopies = TRUE;
    return speed == OPTIONS_BATTLE_SPEED_1X ? 1 : 2; // 3x runs as 2x for now
}

static u32 GetStopReason(u32 now, bool32 frameOver)
{
    if (!IsBattleMainLoopRunning())
        return STOP_NOT_IN_BATTLE;
    if (PlayerControllerWantsInput())
        return STOP_MENU;
    if (gScanlineEffect.state != 0)
        return STOP_SCANLINE;
    if (IsDma3RequestPending())
        return STOP_DMA3;
    if (AreSpriteCopyRequestsPending())
        return STOP_SPRITE_COPY;
    if (!PaletteFade_CanStepWithoutVBlank())
        return STOP_HARDWARE_FADE;
    if (IsSoundStartPending())
        return STOP_SOUND_START;
    if (frameOver)
        return STOP_VBLANK;
    if (now + sWorstStep + BUDGET_MARGIN > LINES_PER_FRAME)
        return STOP_TIME;
    return STOP_NONE;
}

// Called after every step. TRUE if another one may run in this frame.
bool32 BattleSpeed_StepDone(u32 stepsLeft)
{
    u32 now, cost, stop;
    bool32 frameOver;

    if (!sTiming)
        return FALSE;

    now = LinesSinceVBlank();
    frameOver = (ReadVBlankCounter() != sFrameVBlank || now < sLastLine);
    cost = frameOver ? now + LINES_PER_FRAME - sLastLine : now - sLastLine;
    sLastLine = now;
#if BATTLE_SPEED_STATS == 1
    CountStep(cost, frameOver, now);
#endif
    // The last step counts too: the next frames must know about a heavy one
    if (cost > 255)
        cost = 255;
    if (cost > sWorstStep)
        sWorstStep = cost;

    stop = (stepsLeft != 0) ? GetStopReason(now, frameOver) : STOP_NONE;
#if BATTLE_SPEED_STATS == 1
    if (stop != STOP_NONE || stepsLeft == 0)
        gBattleSpeedStats.stopReason[stop]++;
#endif
    return stepsLeft != 0 && stop == STOP_NONE;
}

void BattleSpeed_PrepareNextStep(void)
{
    gBattleSpeedSubStep++;
    // A press belongs to the frame's first step only, or one A would choose FIGHT and then a move
    gMain.newKeys = 0;
    gMain.newKeysRaw = 0;
    gMain.newAndRepeatedKeys = 0;
    PaletteFade_ReleaseVBlankGate();
}

void BattleSpeed_EndFrame(void)
{
    gBattleSpeedSubStep = 0;
#if BATTLE_SPEED_STATS == 1
    if (sTiming)
    {
        gBattleSpeedStats.stepsHist[sSteps & 3]++;
        if (ReadVBlankCounter() != sFrameVBlank)
            gBattleSpeedStats.lostFrames++;
    }
#endif
    FlushDeferredTextWindowCopies();
}
