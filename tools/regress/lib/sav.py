"""An independent reader and writer of the 128 KB battery save (section 7.10 of the spec), and a BPS reader.

Shares no code with the game: offsets and sizes are literals from the spec.
"""
import gzip
import hashlib
import struct
import zlib

SECTOR, DATA, SLOT_SECTORS = 0x1000, 3968, 14
SIGNATURE = 0x08012025
BLOCKS = {'SB2': (0, 1, 3884), 'SB1': (1, 4, 15752), 'PC': (5, 9, 33744)}  # first id, sectors, bytes used


def used(sector_id):
    for first, count, size in BLOCKS.values():
        if first <= sector_id < first + count:
            return min(DATA, size - (sector_id - first) * DATA)
    raise ValueError(sector_id)


def checksum(data):
    total = sum(struct.unpack(f'<{len(data) // 4}I', data)) & 0xFFFFFFFF
    return ((total >> 16) + total) & 0xFFFF


def load(path):
    data = open(path, 'rb').read()
    return Save(gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data)


class Save:
    def __init__(self, data):
        if len(data) < 32 * SECTOR:
            raise ValueError(f'a save of {len(data)} bytes')
        self.data = bytearray(data[:32 * SECTOR])

    @property
    def md5(self):
        return hashlib.md5(self.data).hexdigest()

    def sector(self, index):
        """(id, checksum, signature, counter, data) of a physical sector."""
        raw = self.data[index * SECTOR:(index + 1) * SECTOR]
        return struct.unpack_from('<HHII', raw, 0xFF4) + (bytes(raw[:DATA]),)

    def slot(self, number):
        """Slot 0 (sectors 0 to 13) or 1: {'counter', 'where': {id: physical sector}, 'good': valid checksums}, None if unused."""
        where, good, counters = {}, 0, set()
        for i in range(number * SLOT_SECTORS, (number + 1) * SLOT_SECTORS):
            sector_id, check, signature, counter, data = self.sector(i)
            if signature != SIGNATURE or sector_id >= SLOT_SECTORS:
                continue
            where[sector_id] = i
            counters.add(counter)
            good += check == checksum(data[:used(sector_id)])
        return {'counter': max(counters), 'counters': counters, 'where': where, 'good': good, 'number': number} if where else None

    def slots(self):
        return [s for s in (self.slot(0), self.slot(1)) if s]

    def newest(self):
        """The slot the game loads: the highest counter among the intact ones."""
        whole = [s for s in self.slots() if s['good'] == SLOT_SECTORS and len(s['where']) == SLOT_SECTORS]
        return max(whole, key=lambda s: s['counter']) if whole else None

    def block(self, name, slot=None):
        """The bytes of 'SB1', 'SB2' or 'PC' from a slot (default: the newest)."""
        slot = slot or self.newest()
        first, count, size = BLOCKS[name]
        return b''.join(self.sector(slot['where'][first + i])[4] for i in range(count))[:size]

    def set_block(self, name, data, slot=None):
        slot = slot or self.newest()
        first, count, size = BLOCKS[name]
        assert len(data) == size, (name, len(data))
        for i in range(count):
            at = slot['where'][first + i] * SECTOR
            piece = data[i * DATA:(i + 1) * DATA]
            self.data[at:at + len(piece)] = piece
            struct.pack_into('<H', self.data, at + 0xFF6, checksum(piece))

    def copy_slot(self, counter):
        """The newest slot again, with this counter, in the sectors where the game would put it."""
        source, half = self.newest(), counter % 2
        assert half != source['number']
        for sector_id, index in source['where'].items():
            to = (half * SLOT_SECTORS + index % SLOT_SECTORS) * SECTOR
            self.data[to:to + SECTOR] = self.data[index * SECTOR:(index + 1) * SECTOR]
            struct.pack_into('<I', self.data, to + 0xFFC, counter)
        return self.slot(half)

    def write(self, path):
        with open(path, 'wb') as f:
            f.write(self.data)
        return path


def apply_bps(source, patch):
    """Applies a BPS patch; checks all three CRCs."""
    if patch[:4] != b'BPS1':
        raise ValueError('not a BPS patch')
    crc_source, crc_target, crc_patch = struct.unpack('<3I', patch[-12:])
    if zlib.crc32(patch[:-4]) != crc_patch or zlib.crc32(source) != crc_source:
        raise ValueError('wrong source ROM or damaged patch')
    at = 4

    def number():
        nonlocal at
        value, shift = 0, 1
        while True:
            byte = patch[at]
            at += 1
            value += (byte & 0x7F) * shift
            if byte & 0x80:
                return value
            shift <<= 7
            value += shift

    number()
    size = number()
    at += number()  # metadata
    out, from_source, from_target = bytearray(), 0, 0
    while at < len(patch) - 12:
        command = number()
        length = (command >> 2) + 1
        kind = command & 3
        if kind == 0:
            out += source[len(out):len(out) + length]
        elif kind == 1:
            out += patch[at:at + length]
            at += length
        else:
            offset = number()
            offset = -(offset >> 1) if offset & 1 else offset >> 1
            if kind == 2:
                from_source += offset
                out += source[from_source:from_source + length]
                from_source += length
            else:
                from_target += offset
                for _ in range(length):  # may overlap what it writes
                    out.append(out[from_target])
                    from_target += 1
    if len(out) != size or zlib.crc32(bytes(out)) != crc_target:
        raise ValueError('the patched ROM is wrong')
    return bytes(out)
