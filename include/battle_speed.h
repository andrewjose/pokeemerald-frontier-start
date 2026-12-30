#ifndef GUARD_BATTLE_SPEED_H
#define GUARD_BATTLE_SPEED_H

#include "debug.h"

// Step costs, dropped frames and stop reasons, for the tests: make modern BATTLE_SPEED_STATS=1
#ifndef BATTLE_SPEED_STATS
#define BATTLE_SPEED_STATS 0
#endif

#if TX_DEBUG_SYSTEM_ENABLE == TRUE
extern bool8 gDebugFrontierRules;
#define DEBUG_FRONTIER_RULES gDebugFrontierRules
#else
#define DEBUG_FRONTIER_RULES FALSE
#endif

extern u8 gBattleSpeedSubStep;

u32 BattleSpeed_BoostAvailable(void); // 2 or 3, else 0
u32 BattleSpeed_BeginFrame(void);
bool32 BattleSpeed_StepDone(u32 stepsLeft);
void BattleSpeed_PrepareNextStep(void);
void BattleSpeed_EndFrame(void);
void BattleSpeed_LoadBoostPromptGfx(void);

#if BATTLE_SPEED_STATS == 1
// tools/headless/battle_speed.py reads this by offset
struct BattleSpeedStats
{
    /*0x00*/ u32 frames;         // frames of an eligible battle's main loop
    /*0x04*/ u32 steps;
    /*0x08*/ u32 sumStepLines;   // step costs are in scanlines, 228 to a frame
    /*0x0C*/ u32 stepsHist[4];   // frames that took 1, 2 or 3 steps ([0] unused)
    /*0x1C*/ u16 stopReason[12]; // STOP_* in battle_speed.c; [0]: took every step asked for
    /*0x34*/ u16 overruns;       // steps during which VBlank fired
    /*0x36*/ u16 maxStepLines;
    /*0x38*/ u16 maxEndLine;     // the latest line at which a step ended in time
    /*0x3A*/ u16 lastStepLines;
    /*0x3C*/ u16 costHist[24];   // step cost in units of 16 lines, the last one for anything longer
    /*0x6C*/ u16 soundStarts;
    /*0x6E*/ u16 lostStarts;     // a sound replaced before the sound engine ran it
    /*0x70*/ u16 lostFrames;     // dropped frames: VBlanks that fired before the main loop was ready for them
};
extern struct BattleSpeedStats gBattleSpeedStats;
#endif

#endif // GUARD_BATTLE_SPEED_H
