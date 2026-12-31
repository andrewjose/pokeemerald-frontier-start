"""Battle Factory: the rental screen, the swap screen, and battles won with rentals (section 7.9)."""
import struct

import mon
from drive import make_party
from drivers.lobby import Facility
from errors import Stuck
from private import Struct

RENTS, RENTALS = 0xDF2, 0xE70  # from *gSaveBlock2Ptr

# Moves that a fixed-choice player should not pick: they fail, wait, or cost the user its life
AVOID = {make_party.MOVES[f'MOVE_{name}'] for name in ('EXPLOSION SELF_DESTRUCT FOCUS_PUNCH DREAM_EATER SNORE FAKE_OUT SPIT_UP FUTURE_SIGHT '
                                             'DOOM_DESIRE').split()}
GROUND, FIRE, WATER, ELECTRIC, NONE = 4, 10, 11, 13, 9
IMMUNE = {26: GROUND, 10: ELECTRIC, 11: WATER, 18: FIRE}  # Levitate, Volt Absorb, Water Absorb, Flash Fire
WONDER_GUARD = 25
FOES_AND_ALLY = 0x20


class BestMove:
    """PICK for play(): the strongest move against who stands opposite, by the ROM's own tables. Tries another when one does nothing."""

    def __init__(self, g):
        self.g, self.dex, self.chart, self.tried = g, mon.Dex(g.rom), g.rom.read('gTypeEffectiveness'), {}

    def factor(self, kind, foe):
        """Tenths: 10 is neutral."""
        base = self.g.rom.addr('gBattleMons') + 0x58 * foe
        ability, types, out = self.g.r8(base + 0x20), set(self.g.r8(base + 0x21, 2)), 10
        if IMMUNE.get(ability) == kind:
            return 0
        for i in range(0, len(self.chart) - 2, 3):
            attack, defend, times = self.chart[i:i + 3]
            if attack == kind and defend in types:
                out = out * times // 10
        return 0 if ability == WONDER_GUARD and out <= 10 and kind != NONE else out

    def __call__(self, battler):
        g = self.g
        double = g.r8('gBattlersCount') == 4
        absent = g.r8('gAbsentBattlerFlags')
        foes = [b for b in ((1, 3) if double else (1,)) if not absent >> b & 1] or [1]
        scores = []
        for slot, (number, pp) in enumerate(g.moves_of(battler)):
            if not number or not pp:
                continue
            move = self.dex.move(number)
            score = move['power'] * max(self.factor(move['type'], foe) for foe in foes)
            if number in AVOID or double and move['target'] == FOES_AND_ALLY:
                score = 0
            tries = self.tried.get((g.r16(f'gBattlerPartyIndexes+{2 * battler}'), g.r16(f'gBattlerPartyIndexes+{2 * foes[0]}'), slot), 0)
            scores.append((score / (1 + tries), -slot))
        if not scores:
            return 0
        slot = -max(scores)[1]
        key = g.r16(f'gBattlerPartyIndexes+{2 * battler}'), g.r16(f'gBattlerPartyIndexes+{2 * foes[0]}'), slot
        self.tried[key] = self.tried.get(key, 0) + 1
        return slot


class Rental:
    """One entry of frontier.rentalMons."""

    def __init__(self, raw):
        self.id, self.personality, self.ivs, self.ability = struct.unpack('<HxxIBBxx', raw)

    def __eq__(self, other):
        return vars(self) == vars(other)

    def __repr__(self):
        return f'monId {self.id} personality 0x{self.personality:08x} ivs {self.ivs} ability {self.ability}'


class Factory(Facility):
    """RENT: the slots to pick on the rental screen. SWAP: (own, foe) to swap at the next question, once; else the team is kept."""
    NAME = 'factory'

    def __init__(self, g):
        super().__init__(g)
        self.rent, self.swap = (0, 2, 4), None
        self.select_screen, self.swap_screen = (Struct(g, 'battle_factory_screen', part) for part in ('select', 'swap'))

    # --- What the save block says -------------------------------------------
    def rents(self):
        return self.g.r16(f'*gSaveBlock2Ptr+0x{RENTS + 4 * self.mode + 2 * self.level:x}')

    def rentals(self):
        """frontier.rentalMons: yours in 0 to 2, the beaten party's in 3 to 5."""
        raw = self.g.rd(f'*gSaveBlock2Ptr+0x{RENTALS:x}', 72)
        return [Rental(raw[i:i + 12]) for i in range(0, 72, 12)]

    # --- Going on -----------------------------------------------------------
    def yes_no_answer(self):
        """The only YES/NO box on the way is 'swap a POKeMON?'."""
        return self.swap is not None

    def other_screen(self):
        g = self.g
        if g.task('Select_Task_HandleChooseMons'):
            self.rent_all()
        elif g.task('Swap_Task_HandleChooseMons'):
            own, foe = self.swap or (0, 0)
            self.give(own)
            self.take(foe)
        else:
            return False
        return True

    def resume(self, save):
        super().resume(save)
        self.strengthen()  # the game has built the party again

    def strengthen(self):
        """How a rented team wins: high stat words, which leave rentalMons, the IVs and the personalities as the game made them."""
        for i in range(3):
            self.g.wr(f'gPlayerParty+{100 * i + 0x56}', struct.pack('<7H', *[999] * 7))

    def fight(self):
        """As the others, but the moves of a rented team need choosing."""
        g = self.g
        g.set_speed(2)
        g.set_bits8('*gSaveBlock2Ptr+0x15', 0x04, 0x04)
        self.outcomes.append(g.play(BestMove(g)) & 0x7F)
        g.wait_cb2('CB2_Overworld', 1200)
        return self.outcomes[-1]

    # --- The rental screen --------------------------------------------------
    def to_rentals(self):
        """From the lobby's door to the rental screen, ready for keys."""
        self.proceed(lambda: self.g.task('Select_Task_HandleChooseMons') is not None, what='rental screen')
        self.at_rentals()

    def at_rentals(self, check=None):
        self.g.wait_task_data('Select_Task_HandleChooseMons', 0, 1, 1200, check=check)

    def offered(self):
        """The screen's six records: [{'id', 'picked' (0, or 1 to 3 in order), 'mon' (100 bytes), 'raw' (without the ball's sprite)}]."""
        info = self.select_screen.info['mon']
        raw = self.g.rd(self.select_screen.at('mons'), 6 * info['size'])
        out = []
        for i in range(0, len(raw), info['size']):
            record = raw[i:i + info['size']]
            ball = info['ballSpriteId']
            out.append({'id': struct.unpack_from('<H', record, info['monId'])[0], 'picked': record[info['selectedId']],
                        'mon': record[info['data']:info['data'] + 100], 'raw': record[:ball] + record[ball + 2:]})
        return out

    def rent_one(self, slot):
        """RENT on the Pokemon at SLOT."""
        g, screen = self.g, self.select_screen
        self.at_rentals()
        g.move_cursor(lambda: screen.cursorPos, slot, forward='RIGHT', back='LEFT')
        g.press_until('A', lambda: not g.task('Select_Task_HandleChooseMons'), 200, what=f'rental {slot}')
        g.wait_task_data('Select_Task_HandleMenu', 0, 3)
        g.move_cursor(lambda: screen.menuCursorPos, 1)
        g.press_until('A', lambda: not g.task('Select_Task_HandleMenu'), 200, what='RENT')

    def rent_all(self, slots=None):
        """Picks what is still to pick and answers YES; ends on the map."""
        g = self.g
        for slot in self.rent if slots is None else slots:
            self.rent_one(slot)
        g.wait_task_data('Select_Task_HandleYesNo', 0, 5)
        g.press_until('A', lambda: not g.task('Select_Task_HandleYesNo'), 200, what='YES to the three')
        g.wait_cb2('CB2_Overworld')
        self.strengthen()

    # --- The swap screen ----------------------------------------------------
    def to_question(self):
        """GO ON at the menu between battles, up to 'swap a POKeMON?'."""
        if not self.to_menu():
            raise Stuck('no next battle in the Factory')
        self.g.choose(self.g.multichoice(), 0)
        self.g.read_text(lambda: self.g.task('Task_HandleYesNoInput') is not None, 3000)

    def open_swap(self):
        self.to_question()
        self.g.yes_no(True)
        self.at_swap(1200)

    def at_swap(self, max=600, check=None):
        self.g.wait_task_data('Swap_Task_HandleChooseMons', 0, 1, max, check=check)

    def swap_cursor(self, to):
        self.g.move_cursor(lambda: self.swap_screen.cursorPos, to, forward='RIGHT', back='LEFT')

    def give(self, own):
        """On your side: SWAP on the Pokemon to give away; ends on the foe's side."""
        g, screen = self.g, self.swap_screen
        self.at_swap()
        self.swap_cursor(own)
        g.press_until('A', lambda: not g.task('Swap_Task_HandleChooseMons'), 200, what=f'own Pokemon {own}')
        g.wait_task_data('Swap_Task_HandleMenu', 0, 3)
        g.move_cursor(lambda: screen.menuCursorPos, 1)
        g.press_until('A', lambda: not g.task('Swap_Task_HandleMenu'), 200, what='SWAP')
        self.at_swap()
        if not screen.inEnemyScreen:
            raise Stuck("SWAP did not lead to the foe's side")

    def take(self, foe):
        """On the foe's side: the Pokemon to get, YES; ends on the map."""
        g = self.g
        self.at_swap()
        self.swap_cursor(foe)
        g.press_until('A', lambda: not g.task('Swap_Task_HandleChooseMons'), 200, what=f'foe Pokemon {foe}')
        g.wait_task_data('Swap_Task_HandleYesNo', 0, 5)
        g.press_until('A', lambda: not g.task('Swap_Task_HandleYesNo'), 200, what='YES to the swap')
        g.wait_cb2('CB2_Overworld')
        self.swap = None
        self.swapped = self.g.rd('gPlayerParty', 300)  # before the stats are raised
        self.strengthen()


DRIVER = Factory
