"""Battle Arena: three turns to a bout, then the judges decide."""
from drivers.lobby import Facility
from errors import Stuck

JUDGMENT_LENGTH = 0x20  # bytes of BattleScript_ArenaDoJudgment before its first branch: several pauses, so a frame cannot miss it


class Arena(Facility):
    NAME = 'arena'

    def fight_watching(self, max=60000):
        """Plays the battle the game is in and notes what the judges do. Returns (gBattleOutcome, bouts).

        A bout is {'turns', 'judged', 'pair': party indexes of the two}: it ends when either side's Pokemon changes.
        """
        g = self.g
        action = g.rom.fn('HandleInputChooseAction@battle_controller_player.o')
        move, target = g.rom.fn('HandleInputChooseMove'), g.rom.fn('HandleInputChooseTarget')
        judging = g.rom.addr('BattleScript_ArenaDoJudgment')
        bouts, start = [], g.frames()
        while g.r8('gMain+0x439') & 2:
            if g.frame - start > max:
                raise Stuck(f'the battle did not end in {max} frames; bouts {bouts}')
            now = g.battler_function(0)
            if now == action:
                pair = g.r16('gBattlerPartyIndexes', 2)
                if not bouts or bouts[-1]['pair'] != pair:
                    bouts.append({'turns': 0, 'judged': False, 'pair': pair})
                bouts[-1]['turns'] += 1
                g.take_action(0)
            elif now == move:
                g.take_move(0, 0)
            elif now == target:
                g.take_target(0)
            else:
                if bouts and 0 <= g.r32('gBattlescriptCurrInstr') - judging < JUDGMENT_LENGTH:
                    bouts[-1]['judged'] = True
                g.run(1, 'A' if g.frame % 48 < 4 else '')
        self.outcomes.append(g.r8('gBattleOutcome') & 0x7F)
        g.wait_cb2('CB2_Overworld', 1200)
        return self.outcomes[-1], bouts


DRIVER = Arena
