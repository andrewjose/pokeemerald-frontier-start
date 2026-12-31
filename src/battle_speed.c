#include "global.h"
#include "battle.h"
#include "battle_anim.h"
#include "battle_controllers.h"
#include "battle_main.h"
#include "battle_speed.h"
#include "battle_transition.h"
#include "bg.h"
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
// battle's own code has to know. The screen transition into the battle is sped up the same way.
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

static void CountStep(u32 cost, u32 vblanks, u32 line)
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
    if (vblanks != 0)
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

// The battle itself, or the screen transition on the field that leads into it
static bool32 IsSpeedPhase(void)
{
    if (gMain.inBattle)
        return IsBattleMainLoopRunning();
    return IsBattleTransitionAnimating();
}

// The intro's sliding background keeps a scanline effect running all along, and so does the
// Battle Pyramid's darkness under the transition, which doesn't touch it. The others are left
// at one step per frame.
static bool32 IsScanlineEffectWaiting(void)
{
    if (gScanlineEffect.state == 0)
        return FALSE;
    if (gScanlineEffect.state != 1) // 3: about to stop
        return TRUE;
    return gMain.inBattle && !IsBattleIntroSliding();
}

// The player is choosing something: at a menu of a battler's controller, or at a YES/NO box of the
// battle script ("Will you change POKeMON?"), which no controller knows about
static bool32 IsPlayerChoosing(void)
{
    if (PlayerControllerWantsInput())
        return TRUE;
    return gBattlescriptCurrInstr != NULL && *gBattlescriptCurrInstr == B_SCR_OP_YESNOBOX && gBattleCommunication[0] == 1;
}

static u32 BaseSpeed(void)
{
    u32 speed = gSaveBlock2Ptr->optionsBattleSpeed;

    return speed > OPTIONS_BATTLE_SPEED_3X ? OPTIONS_BATTLE_SPEED_1X : speed;
}

static u32 BoostSpeed(void)
{
    return gSaveBlock2Ptr->optionsBoost2x ? OPTIONS_BATTLE_SPEED_2X : OPTIONS_BATTLE_SPEED_3X;
}

// The speed holding R would give this battle, or 0 if holding it changes nothing
u32 BattleSpeed_BoostAvailable(void)
{
    if (!IsBattleKindEligible() || BoostSpeed() <= BaseSpeed())
        return 0;
    return BoostSpeed() + 1;
}

// How many steps this frame may take.
u32 BattleSpeed_BeginFrame(void)
{
    u32 speed;

    gBattleSpeedSubStep = 0;
    sTiming = FALSE;
    if (!IsSpeedPhase() || !IsBattleKindEligible())
        return 1;

    speed = BaseSpeed();
    // Read every frame, so pressing or letting go of R takes effect at once. It never slows a battle down.
    if ((gMain.heldKeysRaw & R_BUTTON) && BoostSpeed() > speed)
        speed = BoostSpeed();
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
    return speed + 1;
}

static u32 GetStopReason(u32 now, u32 vblanks)
{
    if (!IsSpeedPhase())
        return STOP_NOT_IN_BATTLE;
    if (gMain.inBattle && IsPlayerChoosing())
        return STOP_MENU;
    if (IsScanlineEffectWaiting())
        return STOP_SCANLINE;
    // A transition's queued copies all come from buffers that outlive it and run in order, so
    // they may pile up for one VBlank. Without this the squares wipes hardly speed up.
    if (gMain.inBattle && IsDma3RequestPending())
        return STOP_DMA3;
    if (AreSpriteCopyRequestsPending())
        return STOP_SPRITE_COPY;
    if (!PaletteFade_CanStepWithoutVBlank())
        return STOP_HARDWARE_FADE;
    if (IsSoundStartPending())
        return STOP_SOUND_START;
    if (vblanks != 0)
        return STOP_VBLANK;
    if (now + sWorstStep + BUDGET_MARGIN > LINES_PER_FRAME)
        return STOP_TIME;
    return STOP_NONE;
}

// Called after every step. TRUE if another one may run in this frame.
bool32 BattleSpeed_StepDone(u32 stepsLeft)
{
    u32 now, vblanks, cost, stop;

    if (!sTiming)
        return FALSE;

    now = LinesSinceVBlank();
    vblanks = ReadVBlankCounter() - sFrameVBlank;
    if (vblanks == 0 && now < sLastLine) // it has begun, but its interrupt hasn't run yet
        vblanks = 1;
    cost = vblanks * LINES_PER_FRAME + now - sLastLine;
    sLastLine = now;
#if BATTLE_SPEED_STATS == 1
    CountStep(cost, vblanks, now);
#endif
    // The last step counts too: the next frames must know about a heavy one
    if (cost > 255)
        cost = 255;
    if (cost > sWorstStep)
        sWorstStep = cost;

    stop = (stepsLeft != 0) ? GetStopReason(now, vblanks) : STOP_NONE;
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

// "HOLD R >> 3x", in the bottom border of the message box. The menus are drawn on other pages
// of BG0, so it scrolls away with the box. Its tiles are drawn with the box's palette.
#define PROMPT_TILE     0x60 // free between the Arena's referee box (0x30) and the message window (0x90)
#define PROMPT_WIDTH    7
#define PROMPT_LEFT     21
#define PROMPT_TOP      19
#define TILE_BOX_BOTTOM 0x0F // the message box's plain bottom border

static const u32 sBoostPromptGfx[] = INCGFX_U32("graphics/battle_interface/boost_prompt.png", ".4bpp"); // 2x, 2x held, 3x, 3x held

void BattleSpeed_LoadBoostPromptGfx(void)
{
    LoadBgTiles(0, sBoostPromptGfx, sizeof(sBoostPromptGfx), PROMPT_TILE);
}

// The tilemap itself remembers what is shown, so whatever redraws the box also resets this.
static void UpdateBoostPrompt(void)
{
    u32 i, boost, shown, tile = TILE_BOX_BOTTOM;
    u16 *buffer;
    vu16 *vram;

    // The end-of-battle fade frees BG0's buffer (with gBattleResources) but leaves the pointer
    if (!gMain.inBattle || !IsBattleMainLoopRunning() || gBattleResources == NULL)
        return;
    buffer = GetBgTilemapBuffer(0);
    if (buffer == NULL)
        return;
    buffer += PROMPT_TOP * 32 + PROMPT_LEFT;
    shown = buffer[0];
    // Something else is drawn there: the Arena's referee box
    if (shown != TILE_BOX_BOTTOM && (shown < PROMPT_TILE || shown >= PROMPT_TILE + 4 * PROMPT_WIDTH))
        return;

    boost = BattleSpeed_BoostAvailable();
    if (boost != 0 && !IsPlayerChoosing())
    {
        tile = PROMPT_TILE + (boost - 2) * 2 * PROMPT_WIDTH;
        if (gMain.heldKeysRaw & R_BUTTON)
            tile += PROMPT_WIDTH;
    }
    if (shown == tile)
        return;

    // Straight to VRAM as well: a queued copy would keep the next step waiting for VBlank
    vram = (vu16 *)BG_SCREEN_ADDR(24) + PROMPT_TOP * 32 + PROMPT_LEFT;
    for (i = 0; i < PROMPT_WIDTH; i++)
        vram[i] = buffer[i] = (tile == TILE_BOX_BOTTOM) ? TILE_BOX_BOTTOM : tile + i;
}

void BattleSpeed_EndFrame(void)
{
    gBattleSpeedSubStep = 0;
    UpdateBoostPrompt();
#if BATTLE_SPEED_STATS == 1
    if (sTiming)
    {
        gBattleSpeedStats.stepsHist[sSteps & 3]++;
        gBattleSpeedStats.lostFrames += ReadVBlankCounter() - sFrameVBlank;
    }
#endif
    FlushDeferredTextWindowCopies();
}
