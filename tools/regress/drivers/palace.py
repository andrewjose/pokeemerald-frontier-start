"""Battle Palace: the Pokemon choose their own moves, so a battle has an action menu and no move menu."""
from drivers.lobby import Facility


class Palace(Facility):
    NAME = 'palace'


DRIVER = Palace
