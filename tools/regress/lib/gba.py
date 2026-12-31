"""One emulator: `gbarun -i` behind a pipe. Addresses can be numbers or gbarun's names (NAME+OFF, *NAME+OFF, NAME@file.o)."""
import os
import struct
import subprocess
import tempfile

import env
from errors import Fail, Stuck


class Timeout(Exception):
    """A wait ran out. `Gba.wait...` turns it into Stuck (a step) or Fail (a check)."""


class CommandError(Exception):
    """gbarun answered ERR: nothing was changed."""


def text_of(address):
    return address if isinstance(address, str) else f'0x{address:08x}'


class Gba:
    def __init__(self, rom, save=None, log=None, rtc=env.RTC_MS, runner=None, timezone='UTC'):
        self.rom, self.log, self.frame = rom, log, 0
        command = [runner or env.RUNNER, rom.path, '-i', '--stub', env.STUB]
        if rom.has_symbols:
            command += ['--symbols', rom.names_file, '--map', rom.map]
        if save:
            command += ['--save', save]
        if rtc is not None:
            command += ['--rtc', str(rtc)]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        text=True, env={'PATH': os.environ.get('PATH', ''), 'TZ': timezone})
        self.ready = self.process.stdout.readline().strip()
        if not self.ready.startswith('READY'):
            raise Stuck(f'gbarun did not start: {self.process.stderr.read().strip()}')
        self.note('# ' + self.ready)

    # --- Talking ------------------------------------------------------------
    def note(self, line):
        if self.log:
            self.log.write(line + '\n')

    def cmd(self, line):
        """Sends one command; returns what follows OK. Raises CommandError, Timeout, or Fail for `expect`."""
        try:
            self.process.stdin.write(line + '\n')
            self.process.stdin.flush()
            reply = self.process.stdout.readline()
        except BrokenPipeError:
            reply = ''
        if not reply:
            raise Stuck(f'gbarun died at: {line[:200]}')
        reply = reply.rstrip('\n')
        self.note(f'{line[:200]} -> {reply[:200]}')
        word, _, rest = reply.partition(' ')
        if 'frame=' in rest:
            self.frame = int(rest.split('frame=')[1].split()[0])
        if word == 'OK':
            return rest
        if word == 'ERR':
            raise CommandError(f'{line[:200]}: {rest}')
        if word == 'TIMEOUT':
            raise Timeout(rest)
        if word == 'FAIL':
            raise Fail(f'{line[:200]}: {rest}')
        raise Stuck(f'gbarun answered {reply[:200]!r}')

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.close()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process.stdout.close()
        self.process.stderr.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    # --- Time and buttons ---------------------------------------------------
    def run(self, frames, keys=''):
        self.cmd(f'run {frames} {keys}')

    def press(self, keys, down=4, up=8):
        self.cmd(f'press {keys} {down} {up}')

    def frames(self):
        """The runner's frame counter."""
        self.cmd('run 0')
        return self.frame

    # --- Memory -------------------------------------------------------------
    def rd(self, address, size):
        """Bytes. A pointer (*NAME+OFF) is followed once, then read in pieces of 4096."""
        if size > 4096 and isinstance(address, str):
            address = self.address(address)
        out = b''
        while len(out) < size:
            piece = min(4096, size - len(out))
            out += bytes.fromhex(self.cmd(f'rd {text_of(address)} {piece}') if size <= 4096
                                 else self.cmd(f'rd 0x{address + len(out):08x} {piece}'))
        return out

    def wr(self, address, data):
        if len(data) > 4096:
            address = self.address(address)
            for i in range(0, len(data), 4096):
                self.wr(address + i, data[i:i + 4096])
        elif data:
            self.cmd(f'wr {text_of(address)} {bytes(data).hex()}')

    def address(self, expression):
        """The address an expression means now."""
        if isinstance(expression, int):
            return expression
        if not expression.startswith('*'):
            name, _, offset = expression.partition('+')
            base = int(name, 0) if name[0].isdigit() else self.rom.addr(name)
            return base + sum(int(o, 0) for o in offset.split('+') if o)
        name, _, offset = expression[1:].partition('+')
        return self.r32(name) + sum(int(o, 0) for o in offset.split('+') if o)

    def _read(self, size, address, count):
        values = [int(v, 16) for v in self.cmd(f'r{size} {text_of(address)} {count or 1}').split()]
        return values[0] if count is None else values

    def r8(self, address, count=None):
        return self._read(8, address, count)

    def r16(self, address, count=None):
        return self._read(16, address, count)

    def r32(self, address, count=None):
        return self._read(32, address, count)

    def s8(self, address):
        return struct.unpack('b', self.rd(address, 1))[0]

    def s16(self, address):
        return struct.unpack('<h', self.rd(address, 2))[0]

    def w8(self, address, value):
        self.wr(address, struct.pack('<B', value & 0xFF))

    def w16(self, address, value):
        self.wr(address, struct.pack('<H', value & 0xFFFF))

    def w32(self, address, value):
        self.wr(address, struct.pack('<I', value & 0xFFFFFFFF))

    def set_bits8(self, address, mask, value):
        self.w8(address, self.r8(address) & ~mask | value)

    # --- Waits: check=None is a step (running out is ERROR), check='text' is the check itself (running out is FAIL)
    def _wait(self, command, check):
        try:
            reply = self.cmd(command)
        except Timeout as error:
            if check:
                raise Fail(f'{check}: not within the limit ({error})')
            raise Stuck(f'timed out: {command} ({error})')
        fields = dict(f.split('=') for f in reply.split())
        return int(fields['frames']) if 'id' not in fields else (int(fields['frames']), int(fields['id']))

    def wait8(self, address, value, max=600, keys='', mask=0xFF, check=None):
        return self._wait(f'waitfor8 {text_of(address)} 0x{mask:x} {value} {max} {keys}', check)

    def wait16(self, address, value, max=600, keys='', mask=0xFFFF, check=None):
        return self._wait(f'waitfor16 {text_of(address)} 0x{mask:x} {value} {max} {keys}', check)

    def wait32(self, address, value, max=600, keys='', check=None):
        return self._wait(f'waitfor32 {text_of(address)} {value} {max} {keys}', check)

    def wait_cb2(self, function, max=600, keys='', check=None):
        """Until gMain.callback2 is this function."""
        return self.wait32('gMain+4', f'{function}|1', max, keys, check)

    def wait_task(self, function, max=600, keys='', check=None):
        """Returns (frames, task id)."""
        return self._wait(f'waittask {function} {max} {keys}', check)

    def wait_task_gone(self, function, max=600, keys='', check=None):
        return self._wait(f'waittaskgone {function} {max} {keys}', check)

    def wait_task_data(self, function, index, value, max=600, keys='', check=None):
        return self._wait(f'waittaskdata {function} {index} {value} {max} {keys}', check)

    def wait_until(self, condition, max=600, keys='', what='', check=None, every=1):
        """Any Python condition, tested before each frame; KEYS are tapped 4 frames in 24."""
        for n in range(0, max, every):
            if condition():
                return n
            self.run(every, keys if n % 24 < 4 else '')
        if condition():
            return max
        if check:
            raise Fail(f'{check}: not within {max} frames')
        raise Stuck(f'timed out after {max} frames: {what or condition}')

    def press_until(self, keys, condition, max=300, settle=16, down=4, what='', check=None):
        """Presses, waits for the effect, and presses again only if the game dropped the press (rule D2)."""
        start = tries = 0
        while start < max:
            if condition():
                return tries
            self.run(down, keys)
            tries += 1
            for _ in range(settle):
                self.run(1)
                if condition():
                    return tries
            start += down + settle
        if check:
            raise Fail(f'{check}: {keys} had no effect in {max} frames')
        raise Stuck(f'{keys} had no effect in {max} frames: {what}')

    # --- Tasks, calls, state ------------------------------------------------
    def task(self, function):
        """(id, [16 data values]) or None."""
        reply = self.cmd(f'task {function}')
        if reply == 'none':
            return None
        fields = dict(f.split('=') for f in reply.split())
        return int(fields['id']), [int(v) for v in fields['d'].split(',')]

    def tasks(self):
        return [self.rom.at(int(v, 16)) for v in self.cmd('tasks').split()]

    def cb2(self):
        return self.rom.at(self.r32('gMain+4'))

    def call(self, function, *arguments, max=60):
        """r0 of a game function run inside the main loop."""
        values = ' '.join(a if isinstance(a, str) else str(a & 0xFFFFFFFF) for a in arguments)
        try:
            return int(self.cmd(f'call {text_of(function)} {max} {values}').split()[0].split('=')[1], 16)
        except Timeout as error:
            raise Stuck(f'call {function}: {error}')

    def run_to(self, function, max=600, keys=''):
        """Stops at a function's first instruction, in the middle of a frame."""
        try:
            return self.cmd(f'runto {text_of(function)} {max} {keys}')
        except Timeout as error:
            raise Stuck(str(error))

    def snap(self, slot=0):
        self.cmd(f'snap {slot}')

    def back(self, slot=0):
        self.cmd(f'back {slot}')

    def save_state(self, path):
        self.cmd(f'state_save {path}')

    def load_state(self, path):
        self.cmd(f'state_load {path}')

    def reset(self, save=None):
        """Power off and on, with this battery save (a path) or an erased one."""
        self.cmd(f'reset {save or ""}')

    def sav(self, path=None):
        """The battery save's 128 KB; kept at PATH if given."""
        temporary = path or tempfile.mktemp(suffix='.sav')
        self.cmd(f'sav_out {temporary}')
        with open(temporary, 'rb') as f:
            data = f.read()
        if not path:
            os.unlink(temporary)
        return data[:0x20000]

    def shot(self, path=None):
        """The picture as 160 rows of 720 bytes (RGB)."""
        temporary = path or tempfile.mktemp(suffix='.ppm')
        self.cmd(f'shot {temporary}')
        with open(temporary, 'rb') as f:
            data = f.read()
        if not path:
            os.unlink(temporary)
        pixels = data[-240 * 160 * 3:]
        return [pixels[y * 720:(y + 1) * 720] for y in range(160)]

    def script(self, text):
        """Runs lines in the script language of tools/headless (comments allowed)."""
        for line in text.splitlines():
            line = line.split('#')[0].strip()
            if line:
                try:
                    self.cmd(line)
                except Timeout as error:
                    raise Stuck(f'{line}: {error}')
