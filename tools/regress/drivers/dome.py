"""Battle Dome: a menu, two Pokemon to pick and a tournament tree around each of the four battles."""
from drivers.lobby import TOURNEY_MENU, TOURNEY_NO_RECORD_MENU, Facility
from errors import Stuck

OPPONENT_INFO, TOURNEY_TREE, BATTLE = 0, 1, 2  # rows of both menus
STATIC_TREE, TREE, INFO_CARD = 'Task_HandleStaticTourneyTreeInput', 'Task_HandleTourneyTreeInput', 'Task_HandleInfoCardInput'


class Dome(Facility):
    NAME = 'dome'
    ANSWERS = {**Facility.ANSWERS, TOURNEY_MENU: BATTLE, TOURNEY_NO_RECORD_MENU: BATTLE}
    BETWEEN = {TOURNEY_MENU: 4, TOURNEY_NO_RECORD_MENU: 3}  # also open before the first battle
    BATTLE_PICKS = (0, 1)  # which of the three fight

    def other_screen(self):
        g = self.g
        if g.r32('gMain+4') == g.rom.fn('CB2_UpdatePartyMenu'):
            self.pick(self.BATTLE_PICKS)
            return True
        tree = g.task(STATIC_TREE)  # the results after a battle
        if tree and tree[1][0] == 3:  # waiting for a button
            g.press_until('A', lambda: (g.task(STATIC_TREE) or (0, [4]))[1][0] == 4, 200, what='closing the tree')
            return True
        return False

    def look(self, row, check=None):
        """At the menu before a battle: OPPONENT_INFO or TOURNEY_TREE, B, and back at the menu. CHECK: as in lib/gba.py's waits."""
        g, menu = self.g, self.g.multichoice()
        if menu not in self.BETWEEN:
            raise Stuck(f'menu {menu} is open, not the one before a battle')
        screen = INFO_CARD if row == OPPONENT_INFO else TREE
        g.choose(menu, row)
        g.read_text(lambda: g.task(screen) is not None, 1500, check=check and f'{check}: the screen opens')
        g.wait_task_data(screen, 0, 2, 600)  # takes input
        g.press_until('B', lambda: (g.task(screen) or (0, [0]))[1][0] != 2, 200, what='closing the screen')
        g.wait_until(lambda: g.multichoice() == menu, 1200, what='the menu again', check=check and f'{check}: the menu is back')


DRIVER = Dome
