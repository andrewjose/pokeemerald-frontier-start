"""The emulator with everything a test can do with it."""
from battle import BattlePlayer
from drive import Drive
from gba import Gba
from route import Route


class Game(Drive, Route, BattlePlayer, Gba):
    pass
