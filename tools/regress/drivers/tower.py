"""Battle Tower."""
from drivers.lobby import CHOSEN_PARTNER, GROUP, STRONG, YES_NO_MENU, Facility

PARTNER_ROOM = 15


class Tower(Facility):
    NAME = 'tower'

    def enter(self, mode='singles', level=50, party=STRONG, picks=None):
        super().enter(mode, level, party, picks)
        if mode == 'multi':
            self.find_partner()

    def find_partner(self):
        """In the partner room: the trainer at (10, 11), YES."""
        g = self.g
        g.wait_until(lambda: g.map() == (GROUP, PARTNER_ROOM), 3000, what='partner room')
        self.proceed(lambda: g.var(0x4001) == 1 and g.in_field(), 3000, 'free to walk')  # VAR_TEMP_1: the entry script is over
        x, y = g.position()
        g.walk_to(x, y + 7)
        g.talk('DOWN')
        g.read_text(lambda: g.multichoice() is not None, 3000)
        g.choose(YES_NO_MENU, 0)  # YES; the box starts on NO
        g.read_text(lambda: g.flag(CHOSEN_PARTNER), 3000)


DRIVER = Tower
