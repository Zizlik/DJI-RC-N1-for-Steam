import argparse
import atexit
import ctypes
import os
import re
import shutil
import struct
import sys
import time
from threading import Thread

VERSION = '3.1.0'

parser = argparse.ArgumentParser(description='Use a DJI RC-N1 (RC231) remote controller as an Xbox 360 gamepad for simulators')
parser.add_argument('-p', '--port', default=None, help='Serial port of the RC, e.g. COM4 (default: found automatically)')
parser.add_argument('-l', '--log', action='store_true', help='Write a timing log (CSV) into the logs folder, for diagnosing stutter')
# Defaults 16 / 0.5 were picked by replaying a recorded flight: about as close to the real
# stick position as the raw 25 ms steps, but roughly 8x smoother.
parser.add_argument('-s', '--smooth', type=float, default=16.0, help='Smoothing time in ms: glide between the 25 ms steps of the RC (default 16, 0 = off)')
parser.add_argument('-P', '--predict', type=float, default=0.5, help='Prediction 0..1: aim ahead of the last reported position to make up for the delay of smoothing (default 0.5, 0 = off)')
parser.add_argument('--test-deadzone', action='store_true', help='Measure the dead zone of the game around stick centre (see the comment above DeadzoneTest)')

parser.add_argument('--lang', choices=('cs', 'en'), default=None, help='Language of the window (default: Czech on a Czech Windows, otherwise English)')
parser.add_argument('--plain', action='store_true', help='Plain text output: no colours and no live stick display')

args = parser.parse_args()

# ---------------------------------------------------------------------------
# Language, colours and texts of the window
def system_language():
    try:
        # primary language of the Windows user interface; 0x05 = Czech
        return 'cs' if (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff) == 0x05 else 'en'
    except Exception:
        return 'en'

LANG = args.lang or system_language()

TEXTS = {
    # key: (English, Czech)
    'gamepad':        ('Virtual gamepad', 'Virtuální gamepad'),
    'gamepad_ok':     ('ready (Xbox 360)', 'připraven (Xbox 360)'),
    'rc':             ('RC-N1 controller', 'Ovladač RC-N1'),
    'smoothing':      ('Smoothing', 'Vyhlazení'),
    'smooth_on':      ('%s ms, prediction %s', '%s ms, předvídání %s'),
    'smooth_off':     ('off', 'vypnuto'),
    'left':           ('Left stick', 'Levá páčka'),
    'right':          ('Right stick', 'Pravá páčka'),
    'wheel':          ('Camera wheel', 'Kolečko kamery'),
    'wheel_note':     ('gamepad buttons', 'tlačítka gamepadu'),
    # state of the RC (at most 40 characters)
    'search':         ('looking for the controller', 'hledám ovladač'),
    'driver':         ('DJI device without a "For Protocol" port', 'zařízení DJI bez portu „For Protocol“'),
    'busy':           ('port %s is used by another program', 'port %s používá jiný program'),
    'error':          ('cannot open port %s', 'port %s nejde otevřít'),
    'opening':        ('connecting on %s', 'připojuji se na %s'),
    'connected':      ('connected on %s', 'připojen na %s'),
    'rate':           ('%d reads/s', '%d čtení/s'),
    'silent':         ('%s does not answer', '%s neodpovídá'),
    # what to do in each state (two lines, at most 64 characters each)
    'hint_search':    (('Power on the RC-N1 and plug its bottom USB-C port into the PC.',
                        'First time? Install DJI Assistant 2 (USB driver) and close it.'),
                       ('Zapni RC-N1 a připoj ho k PC spodním USB-C konektorem.',
                        'Poprvé? Nainstaluj DJI Assistant 2 (ovladač USB) a zavři ho.')),
    'hint_driver':    (('USB driver from DJI Assistant 2 (Consumer Drones) is missing.',
                        'Install it, close it and plug the RC-N1 in again (bottom USB-C).'),
                       ('Chybí ovladač USB z programu DJI Assistant 2 (Consumer Drones).',
                        'Nainstaluj ho, zavři a připoj RC-N1 znovu spodním USB-C.')),
    'hint_busy':      (('DJI Assistant 2 is probably running. Close it,',
                        'the connection is then made automatically.'),
                       ('Nejspíš běží DJI Assistant 2. Zavři ho,',
                        'připojím se pak sám.')),
    'hint_error':     ('Trying again every second.', 'Zkouším to znovu každou sekundu.'),
    'hint_opening':   (('Waiting for the first answer of the controller.', ''),
                       ('Čekám na první odpověď ovladače.', '')),
    'hint_silent':    (('The port is open, but the controller does not answer.',
                        'Switch it off and on and plug it in again (bottom USB-C).'),
                       ('Port je otevřený, ale ovladač neodpovídá.',
                        'Vypni ho, zapni a připoj znovu spodním USB-C.')),
    'hint_connected': (('Keep this window open and start your simulator. Quit: Ctrl+C.',
                        'Before flying the real drone, switch the controller off and on.'),
                       ('Nech tohle okno otevřené a spusť simulátor. Konec: Ctrl+C.',
                        'Před letem s dronem ovladač vypni a znovu zapni.')),
    'dz_intro':       (('DEAD ZONE TEST: take off, move the right stick once, then hover',
                        'and let it go. After the beep the drone slowly starts to roll:',
                        'flick the right stick as soon as you see it. Repeats 3 times.'),
                       ('TEST MRTVÉ ZÓNY: vzlétni, jednou pohni pravou páčkou, pak drž dron',
                        've visu a páčku pusť. Po pípnutí se dron začne pomalu naklánět:',
                        'jakmile to uvidíš, cvakni pravou páčkou. Opakuje se třikrát.')),
    'log':            ('Timing log:', 'Záznam časování:'),
    'stopped':        ('Stopped.', 'Ukončeno.'),
    'credit_project': ('Original project: https://t.me/DJI_RC_N1_SIMULATOR_FLY_DC',
                       'Původní projekt: https://t.me/DJI_RC_N1_SIMULATOR_FLY_DC'),
    'credit_donate':  ('Donate to its author: https://www.buymeacoffee.com/ivanyakymenko',
                       'Podpoř jeho autora: https://www.buymeacoffee.com/ivanyakymenko'),
    'no_pyserial':    ('The Python package "pyserial" is missing. Install it with:',
                       'Chybí balíček Pythonu „pyserial“. Nainstaluj ho příkazem:'),
    'no_vgamepad':    ('The Python package "vgamepad" is missing. Install it with:',
                       'Chybí balíček Pythonu „vgamepad“. Nainstaluj ho příkazem:'),
    'no_vigem':       ('The ViGEmBus driver for the virtual gamepad is not installed.',
                       'Není nainstalovaný ovladač ViGEmBus pro virtuální gamepad.'),
    'no_vigem_hint':  ('Install it and start this program again:',
                       'Nainstaluj ho a spusť tenhle program znovu:'),
    'gamepad_failed': ('The virtual gamepad could not be created:',
                       'Virtuální gamepad se nepodařilo vytvořit:'),
}

def tr(key):
    english, czech = TEXTS[key]
    return czech if LANG == 'cs' else english

# True when the window understands colours and cursor movement and is big enough for
# the live panel. Otherwise the program prints plain lines.
def enable_ansi():
    if args.plain or not sys.stdout.isatty():
        return False
    size = shutil.get_terminal_size((80, 24))
    if size.columns < 68 or size.lines < 24:
        return False
    if os.name != 'nt':
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetStdHandle.restype = ctypes.c_void_p
        handle = ctypes.c_void_p(kernel32.GetStdHandle(-11))
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        # 0x0004 = ENABLE_VIRTUAL_TERMINAL_PROCESSING
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False

try:
    # box characters and Czech letters must not crash the program when the output is redirected
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass
ANSI = enable_ansi()
GREEN, YELLOW, RED, CYAN, DIM, BOLD = '92', '93', '91', '96', '90', '1'

def paint(text, colour):
    return '\x1b[%sm%s\x1b[0m' % (colour, text) if ANSI else text

def print_header():
    title = 'DJI RC-N1  ►  Xbox 360 gamepad'
    version = 'v' + VERSION
    print()
    if ANSI:
        inner = 62
        gap = ' ' * (inner - 4 - len(title) - len(version))
        sys.stdout.write('\x1b]0;DJI RC-N1 - gamepad\x07')  # window title
        print('  ' + paint('┌' + '─' * inner + '┐', CYAN))
        print('  ' + paint('│', CYAN) + '  ' + paint(title, BOLD) + gap + paint(version, DIM) + '  ' + paint('│', CYAN))
        print('  ' + paint('└' + '─' * inner + '┘', CYAN))
    else:
        print('   %s  %s' % (title, version))
    print('   ' + paint(tr('credit_project'), DIM))
    print('   ' + paint(tr('credit_donate'), DIM))
    sys.stdout.flush()

# Prints an error (first line in red) and ends the program.
def fail(*lines):
    print()
    print('   ' + paint(lines[0], RED))
    for line in lines[1:]:
        print('   ' + line)
    print()
    sys.exit(1)

print_header()

# Third-party packages and the virtual gamepad, with a readable message when one is missing
try:
    import serial
    import serial.tools.list_ports
except ImportError:
    fail(tr('no_pyserial'), '    pip install -r requirements.txt')
try:
    import vgamepad as vg
    gamepad = vg.VX360Gamepad()
except ImportError:
    fail(tr('no_vgamepad'), '    pip install -r requirements.txt')
except Exception as e:
    if 'BUS_NOT_FOUND' in str(e):
        fail(tr('no_vigem'), tr('no_vigem_hint'), '    https://github.com/nefarius/ViGEmBus/releases')
    fail(tr('gamepad_failed'), '    ' + str(e))

gamepad.reset()
time.sleep(1)

def calc_checksum(packet, plength):

    crc = [0x0000, 0x1189, 0x2312, 0x329b, 0x4624, 0x57ad, 0x6536, 0x74bf,
    0x8c48, 0x9dc1, 0xaf5a, 0xbed3, 0xca6c, 0xdbe5, 0xe97e, 0xf8f7,
    0x1081, 0x0108, 0x3393, 0x221a, 0x56a5, 0x472c, 0x75b7, 0x643e,
    0x9cc9, 0x8d40, 0xbfdb, 0xae52, 0xdaed, 0xcb64, 0xf9ff, 0xe876,
    0x2102, 0x308b, 0x0210, 0x1399, 0x6726, 0x76af, 0x4434, 0x55bd,
    0xad4a, 0xbcc3, 0x8e58, 0x9fd1, 0xeb6e, 0xfae7, 0xc87c, 0xd9f5,
    0x3183, 0x200a, 0x1291, 0x0318, 0x77a7, 0x662e, 0x54b5, 0x453c,
    0xbdcb, 0xac42, 0x9ed9, 0x8f50, 0xfbef, 0xea66, 0xd8fd, 0xc974,
    0x4204, 0x538d, 0x6116, 0x709f, 0x0420, 0x15a9, 0x2732, 0x36bb,
    0xce4c, 0xdfc5, 0xed5e, 0xfcd7, 0x8868, 0x99e1, 0xab7a, 0xbaf3,
    0x5285, 0x430c, 0x7197, 0x601e, 0x14a1, 0x0528, 0x37b3, 0x263a,
    0xdecd, 0xcf44, 0xfddf, 0xec56, 0x98e9, 0x8960, 0xbbfb, 0xaa72,
    0x6306, 0x728f, 0x4014, 0x519d, 0x2522, 0x34ab, 0x0630, 0x17b9,
    0xef4e, 0xfec7, 0xcc5c, 0xddd5, 0xa96a, 0xb8e3, 0x8a78, 0x9bf1,
    0x7387, 0x620e, 0x5095, 0x411c, 0x35a3, 0x242a, 0x16b1, 0x0738,
    0xffcf, 0xee46, 0xdcdd, 0xcd54, 0xb9eb, 0xa862, 0x9af9, 0x8b70,
    0x8408, 0x9581, 0xa71a, 0xb693, 0xc22c, 0xd3a5, 0xe13e, 0xf0b7,
    0x0840, 0x19c9, 0x2b52, 0x3adb, 0x4e64, 0x5fed, 0x6d76, 0x7cff,
    0x9489, 0x8500, 0xb79b, 0xa612, 0xd2ad, 0xc324, 0xf1bf, 0xe036,
    0x18c1, 0x0948, 0x3bd3, 0x2a5a, 0x5ee5, 0x4f6c, 0x7df7, 0x6c7e,
    0xa50a, 0xb483, 0x8618, 0x9791, 0xe32e, 0xf2a7, 0xc03c, 0xd1b5,
    0x2942, 0x38cb, 0x0a50, 0x1bd9, 0x6f66, 0x7eef, 0x4c74, 0x5dfd,
    0xb58b, 0xa402, 0x9699, 0x8710, 0xf3af, 0xe226, 0xd0bd, 0xc134,
    0x39c3, 0x284a, 0x1ad1, 0x0b58, 0x7fe7, 0x6e6e, 0x5cf5, 0x4d7c,
    0xc60c, 0xd785, 0xe51e, 0xf497, 0x8028, 0x91a1, 0xa33a, 0xb2b3,
    0x4a44, 0x5bcd, 0x6956, 0x78df, 0x0c60, 0x1de9, 0x2f72, 0x3efb,
    0xd68d, 0xc704, 0xf59f, 0xe416, 0x90a9, 0x8120, 0xb3bb, 0xa232,
    0x5ac5, 0x4b4c, 0x79d7, 0x685e, 0x1ce1, 0x0d68, 0x3ff3, 0x2e7a,
    0xe70e, 0xf687, 0xc41c, 0xd595, 0xa12a, 0xb0a3, 0x8238, 0x93b1,
    0x6b46, 0x7acf, 0x4854, 0x59dd, 0x2d62, 0x3ceb, 0x0e70, 0x1ff9,
    0xf78f, 0xe606, 0xd49d, 0xc514, 0xb1ab, 0xa022, 0x92b9, 0x8330,
    0x7bc7, 0x6a4e, 0x58d5, 0x495c, 0x3de3, 0x2c6a, 0x1ef1, 0x0f78]

    # Seeds
    # v = 0x1012 #Naza M
    # v = 0x1013 #Phantom 2
    # v = 0x7000 #Naza M V2
    v = 0x3692  #P3/P4/Mavic 

    for i in range(0, plength):
        vv = v >> 8
        v = vv ^ crc[((packet[i] ^ v) & 0xFF)]
    return v

def calc_pkt55_hdr_checksum(seed, packet, plength):
    arr_2A103 = [0x00,0x5E,0xBC,0xE2,0x61,0x3F,0xDD,0x83,0xC2,0x9C,0x7E,0x20,0xA3,0xFD,0x1F,0x41,
        0x9D,0xC3,0x21,0x7F,0xFC,0xA2,0x40,0x1E,0x5F,0x01,0xE3,0xBD,0x3E,0x60,0x82,0xDC,
        0x23,0x7D,0x9F,0xC1,0x42,0x1C,0xFE,0xA0,0xE1,0xBF,0x5D,0x03,0x80,0xDE,0x3C,0x62,
        0xBE,0xE0,0x02,0x5C,0xDF,0x81,0x63,0x3D,0x7C,0x22,0xC0,0x9E,0x1D,0x43,0xA1,0xFF,
        0x46,0x18,0xFA,0xA4,0x27,0x79,0x9B,0xC5,0x84,0xDA,0x38,0x66,0xE5,0xBB,0x59,0x07,
        0xDB,0x85,0x67,0x39,0xBA,0xE4,0x06,0x58,0x19,0x47,0xA5,0xFB,0x78,0x26,0xC4,0x9A,
        0x65,0x3B,0xD9,0x87,0x04,0x5A,0xB8,0xE6,0xA7,0xF9,0x1B,0x45,0xC6,0x98,0x7A,0x24,
        0xF8,0xA6,0x44,0x1A,0x99,0xC7,0x25,0x7B,0x3A,0x64,0x86,0xD8,0x5B,0x05,0xE7,0xB9,
        0x8C,0xD2,0x30,0x6E,0xED,0xB3,0x51,0x0F,0x4E,0x10,0xF2,0xAC,0x2F,0x71,0x93,0xCD,
        0x11,0x4F,0xAD,0xF3,0x70,0x2E,0xCC,0x92,0xD3,0x8D,0x6F,0x31,0xB2,0xEC,0x0E,0x50,
        0xAF,0xF1,0x13,0x4D,0xCE,0x90,0x72,0x2C,0x6D,0x33,0xD1,0x8F,0x0C,0x52,0xB0,0xEE,
        0x32,0x6C,0x8E,0xD0,0x53,0x0D,0xEF,0xB1,0xF0,0xAE,0x4C,0x12,0x91,0xCF,0x2D,0x73,
        0xCA,0x94,0x76,0x28,0xAB,0xF5,0x17,0x49,0x08,0x56,0xB4,0xEA,0x69,0x37,0xD5,0x8B,
        0x57,0x09,0xEB,0xB5,0x36,0x68,0x8A,0xD4,0x95,0xCB,0x29,0x77,0xF4,0xAA,0x48,0x16,
        0xE9,0xB7,0x55,0x0B,0x88,0xD6,0x34,0x6A,0x2B,0x75,0x97,0xC9,0x4A,0x14,0xF6,0xA8,
        0x74,0x2A,0xC8,0x96,0x15,0x4B,0xA9,0xF7,0xB6,0xE8,0x0A,0x54,0xD7,0x89,0x6B,0x35]

    chksum = seed
    for i in range(0, plength):
        chksum = arr_2A103[((packet[i] ^ chksum) & 0xFF)];
    return chksum

def send_duml(s, source, target, cmd_type, cmd_set, cmd_id, payload = None):
    global sequence_number
    sequence_number = 0x34eb
    packet = bytearray.fromhex(u'55')
    length = 13
    if payload is not None:
        length = length + len(payload)

    if length > 0x3ff:
        print("Packet too large")
        exit(1)

    packet += struct.pack('B', length & 0xff)
    packet += struct.pack('B', (length >> 8) | 0x4) # MSB of length and protocol version
    hdr_crc = calc_pkt55_hdr_checksum(0x77, packet, 3)
    packet += struct.pack('B', hdr_crc)
    packet += struct.pack('B', source)
    packet += struct.pack('B', target)
    packet += struct.pack('<H', sequence_number)
    packet += struct.pack('B', cmd_type)
    packet += struct.pack('B', cmd_set)
    packet += struct.pack('B', cmd_id)

    if payload is not None:
        packet += payload

    crc = calc_checksum(packet, len(packet))
    packet += struct.pack('<H',crc)
    s.write(packet)
    #print(' '.join(format(x, '02x') for x in packet))

    sequence_number += 1

# Process input (min 364, center 1024, max 1684) -> (min -32768, center 0, max 32767)
def parseInput(input, name):
    output = (int.from_bytes(input, byteorder='little') - 1024) * 2 * 4096 // 165
    if output >= 32768:
        output = 32767
    if output < -32768:
        output = -32768

    return output

# Read one DUML packet from the RC.
# Returns None on timeout or when the packet is damaged (bad header / checksum).
def read_packet(s):
    # skip everything up to the packet start byte
    while True:
        b = s.read(1)
        if len(b) == 0:
            return None
        if b[0] == 0x55:
            break

    hdr = s.read(3)  # length + protocol version (2 bytes), header checksum (1 byte)
    if len(hdr) < 3:
        return None
    packet = b'\x55' + hdr
    if calc_pkt55_hdr_checksum(0x77, packet, 3) != packet[3]:
        return None

    pl = struct.unpack('<H', hdr[0:2])[0] & 0b0000001111111111
    if pl < 13:
        return None
    body = s.read(pl - 4)
    if len(body) < pl - 4:
        return None
    packet += body
    if calc_checksum(packet, pl - 2) != struct.unpack('<H', packet[-2:])[0]:
        return None

    return packet

def apply_to_gamepad(lh, lv, rh, rv, camera):
    gamepad.left_joystick(lh, lv)
    gamepad.right_joystick(rh, rv)
    if camera > 32000:
        gamepad.press_button(vg.XUSB_BUTTON.XUSB_GAMEPAD_Y) #restart race
    if camera < -32000:
        gamepad.press_button(vg.XUSB_BUTTON.XUSB_GAMEPAD_B) #recover drone
    if camera == 0:
        gamepad.release_button(vg.XUSB_BUTTON.XUSB_GAMEPAD_Y)
        gamepad.release_button(vg.XUSB_BUTTON.XUSB_GAMEPAD_B)
    gamepad.update()

# Smoothing (--smooth, in milliseconds; 0 = off).
# The RC only changes its stick values every 25 ms (40 Hz), so the game would see the
# sticks move in steps. With smoothing on, this thread glides from the previous position
# to the new one over SMOOTH ms and feeds the gamepad about 500 times per second.
# Cost: the sticks lag by about half of SMOOTH on average.
#
# Prediction (--predict, 0..1; needs smoothing on). Plain smoothing always arrives one
# 25 ms step late. With prediction the output does not aim at the position the RC just
# reported, but at where the stick will be one step later if it keeps moving the same way.
# 1 = full compensation of the delay, 0 = off. Cost: a short overshoot when the stick
# stops or reverses abruptly.
OUTPUT_PERIOD = 0.002
latest = None  # (arrival time, (lh, lv, rh, rv, camera)); replaced as a whole by the main loop

class Smoother:
    TICK = 0.025        # the RC produces a new stick position every 25 ms
    HOLD = 2.2 * TICK   # no new position for this long = the stick has stopped

    def __init__(self, ramp, predict):
        self.ramp = ramp          # seconds to glide to a new target
        self.predict = predict    # 0..1, share of the expected movement during the next step
        self.sample = None        # last position reported by the RC (4 axes)
        self.sample_t = 0.0
        self.start = self.target = self.out = None
        self.t0 = 0.0
        self.settled = True       # False while the target still contains a prediction

    def on_sample(self, t, vals):
        if self.sample is None:
            self.start = self.target = self.out = tuple(float(v) for v in vals)
        else:
            self.out = self._glide(t)
            # speed of each axis since the previous position; positions normally come
            # 25 ms apart, a longer gap means the stick rested or one step went missing
            dt = min(max(t - self.sample_t, self.TICK), 2 * self.TICK)
            lead = self.predict * self.TICK / dt
            self.target = tuple(max(-32768.0, min(32767.0, v + (v - p) * lead))
                                for v, p in zip(vals, self.sample))
            self.start = self.out
            self.t0 = t
            self.settled = self.target == tuple(float(v) for v in vals)
        self.sample = vals
        self.sample_t = t

    def output(self, t):
        if not self.settled and t - self.sample_t > self.HOLD:
            # the stick stopped: give up the prediction and glide to the real position
            self.start = self._glide(t)
            self.target = tuple(float(v) for v in self.sample)
            self.t0 = t
            self.settled = True
        self.out = self._glide(t)
        return self.out

    def _glide(self, t):
        k = (t - self.t0) / self.ramp
        if k >= 1.0:
            return self.target
        if k <= 0.0:
            return self.start
        return tuple(a + (b - a) * k for a, b in zip(self.start, self.target))

def smoothing_thread():
    sm = Smoother(args.smooth / 1000.0, args.predict)
    seen = None
    camera = 0
    sent = None
    next_t = time.perf_counter()
    while True:
        next_t += OUTPUT_PERIOD
        delay = next_t - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        else:
            next_t = time.perf_counter()  # running late: do not try to catch up

        cur = latest
        if cur is None:
            continue
        if cur is not seen:
            # new position from the RC
            seen = cur
            sm.on_sample(cur[0], cur[1][0:4])
            camera = cur[1][4]

        out = sm.output(time.perf_counter())
        state = (round(out[0]), round(out[1]), round(out[2]), round(out[3]), camera)
        if state != sent:
            sent = state
            apply_to_gamepad(*state)

# Dead zone test (--test-deadzone): finds out whether the game ignores small stick
# movements around the centre.
#   1. Take off, move the right stick at least once, then hover and let go of the
#      right stick. After 3 s there is one beep.
#   2. The script now feeds a slowly growing roll (1 % of full stick per second) to the
#      game instead of the real right stick. Left stick (throttle, yaw) stays yours.
#   3. As soon as the drone starts to roll, flick the real right stick to any side.
#      Two beeps = recorded. Let the stick go; the next run starts by itself.
#   4. After DeadzoneTest.RUNS runs there are three beeps and the results are written to
#      logs/deadzone_test.txt. The script then works normally again (without smoothing).
def beep(count):
    def run():
        import winsound
        for _ in range(count):
            winsound.Beep(1200, 150)
            time.sleep(0.12)
    Thread(target=run, daemon=True).start()

class DeadzoneTest:
    RATE = 1.0      # percent of full stick per second
    LIMIT = 40.0    # give up at this many percent
    RUNS = 3
    CENTRE = 3300   # about 10 %: the right stick counts as released below this
    FLICK = 16000   # about 50 %: the right stick counts as flicked above this

    def __init__(self, result_path):
        self.result_path = result_path
        self.phase = 'wait'
        self.armed = False
        self.calm_since = None
        self.t0 = 0.0
        self.results = []
        self.finished = False
        self.done = False
        with open(self.result_path, 'w') as f:
            f.write('started\n')

    def step(self, now, lh, lv, rh, rv):
        if self.done:
            return lh, lv, rh, rv
        released = abs(rh) < self.CENTRE and abs(rv) < self.CENTRE

        if self.phase == 'wait':
            # normal flying; a run starts once the right stick has been used at least
            # once (so the drone is in the air) and then left alone for 3 s
            if not released:
                self.armed = True
                self.calm_since = None
            elif self.armed:
                if self.calm_since is None:
                    self.calm_since = now
                elif now - self.calm_since >= 3.0:
                    self.phase = 'ramp'
                    self.t0 = now
                    beep(1)
            return lh, lv, rh, rv

        if self.phase == 'ramp':
            level = (now - self.t0) * self.RATE
            flicked = abs(rh) > self.FLICK or abs(rv) > self.FLICK
            if flicked or level >= self.LIMIT:
                self.results.append(round(level, 1) if flicked else None)
                print('Dead zone test run', len(self.results), ':',
                      ('%.1f %%' % level) if flicked else 'no reaction up to %d %%' % self.LIMIT)
                with open(self.result_path, 'a') as f:
                    f.write('run %d: %s\n' % (len(self.results), ('%.1f' % level) if flicked else 'none'))
                self.phase = 'release'
                if len(self.results) >= self.RUNS:
                    self.finished = True
                    with open(self.result_path, 'a') as f:
                        f.write('done\n')
                    beep(3)
                else:
                    beep(2)
                return lh, lv, 0, 0
            return lh, lv, int(level / 100.0 * 32767), 0

        # 'release': keep the flick away from the game until the stick is back at centre
        if released:
            self.phase = 'wait'
            self.calm_since = None
            if self.finished:
                self.done = True
                print('Dead zone test finished:', self.results)
        return lh, lv, 0, 0

# ---------------------------------------------------------------------------
# Connection state: written by the main loop, read by the window.
class Status:
    def __init__(self):
        self.state = 'search'   # search | driver | busy | error | opening | connected | silent
        self.port = ''
        self.detail = ''        # error text for the state 'error'
        self.packets = 0        # stick packets received since the start
        self.sticks = (0, 0, 0, 0, 0)

status = Status()

# Finding the RC. It shows up as two serial ports, "... USB VCOM For Protocol" and
# "... USB VCOM For Debug". Only the protocol port is ever opened; nothing is sent to
# any other port.
PROTOCOL_PORT = 'For Protocol'
DJI_USB_VENDOR = 0x2CA3

# Returns (port name, None), or (None, state to show while the port is missing).
def find_rc_port():
    if args.port:
        return args.port, None
    ports = list(serial.tools.list_ports.comports())
    for port in ports:
        if PROTOCOL_PORT in (port.description or ''):
            return port.device, None
    if any(port.vid == DJI_USB_VENDOR for port in ports):
        return None, 'driver'  # a DJI device is there, but without the driver of DJI Assistant 2
    return None, 'search'

# Waits until the RC is there and its port can be opened; returns the open port.
def connect():
    while True:
        name, missing = find_rc_port()
        if name is None:
            status.state = missing
        else:
            status.port = name
            try:
                s = serial.Serial(port=name, baudrate=115200)
                # never block forever: if the RC stays silent, the request is simply sent again
                s.timeout = 0.1
                if status.state != 'silent':
                    status.state = 'opening'
                return s
            except (OSError, serial.SerialException) as e:
                text = str(e)
                # pyserial wraps the Windows error: "could not open port 'COM4': PermissionError(13, 'Access is denied.', ...)"
                reason = re.search(r"\(\d+, '([^']+)'", text)
                status.detail = reason.group(1) if reason else text
                status.state = 'busy' if ('PermissionError' in text or 'denied' in text) else 'error'
        time.sleep(1.0)

# ---------------------------------------------------------------------------
# The window: a status panel that is redrawn in place. It runs in its own thread, so a
# slow or blocked console (for example while text is selected in the window) never holds
# up the sticks.
TRACK = '├' + '─' * 9 + '┼' + '─' * 9 + '┤'  # 21 cells, the centre is marked

def number(value):
    text = '%g' % value
    return text.replace('.', ',') if LANG == 'cs' else text

def smoothing_text():
    if args.smooth > 0:
        return tr('smooth_on') % (number(args.smooth), number(args.predict))
    return tr('smooth_off')

def row(colour, label, value):
    return '   %s  %s%s' % (paint('●', colour), label.ljust(20), value)

# Colour and text for the state of the RC; phase animates the dots while waiting.
def rc_row(rate, phase):
    state, port = status.state, status.port
    dots = '.' * (1 + phase % 3)
    if state == 'connected':
        text = tr('connected') % port
        if rate:
            text += ' · ' + tr('rate') % rate
        return GREEN, text
    if state == 'search':
        return YELLOW, tr('search') + ' ' + dots
    if state == 'driver':
        return YELLOW, tr('driver')
    if state == 'busy':
        return RED, tr('busy') % port
    if state == 'error':
        return RED, tr('error') % port
    if state == 'silent':
        return YELLOW, tr('silent') % port
    return YELLOW, tr('opening') % port + ' ' + dots

def hints():
    state = status.state
    if state == 'error':
        return (status.detail, tr('hint_error'))
    return tr('hint_' + state)

# One stick axis, 30 characters wide: a track with a marker and the position in percent.
def axis(arrow, value, active):
    if not active:
        return paint('%s %s' % (arrow, TRACK), DIM) + ' ' * 7
    pos = max(0, min(20, int(round((value + 32768) / 65535.0 * 20))))
    percent = max(-100, min(100, int(round(value / 327.67))))
    text = ('%+d' % percent if percent else '0').rjust(4) + ' %'
    return '%s %s%s%s %s' % (arrow, paint(TRACK[:pos], DIM), paint('█', CYAN), paint(TRACK[pos + 1:], DIM), text)

def build_panel(rate, phase):
    active = status.state == 'connected'
    lh, lv, rh, rv, camera = status.sticks if active else (0, 0, 0, 0, 0)
    colour, text = rc_row(rate, phase)
    pressed = '30;102'  # black on green
    lines = [
        '',
        row(GREEN, tr('gamepad'), tr('gamepad_ok')),
        row(colour, tr('rc'), text if active else paint(text, colour)),
        row(DIM, tr('smoothing'), smoothing_text()),
        '',
        '   ' + tr('left').ljust(33) + tr('right'),
        '   ' + axis('↔', lh, active) + '   ' + axis('↔', rh, active),
        '   ' + axis('↕', lv, active) + '   ' + axis('↕', rv, active),
        '',
        '   %s%s  %s   %s' % (tr('wheel').ljust(18),
                             paint('[ B ]', pressed if camera < -32000 else DIM),
                             paint('[ Y ]', pressed if camera > 32000 else DIM),
                             paint(tr('wheel_note'), DIM)),
        '',
    ]
    for hint in hints():
        lines.append('   ' + (paint(hint[:64], DIM) if active else hint[:64]))
    lines.append('')
    return lines

window_open = True

def live_window():
    shown = None
    rate = 0
    count = status.packets
    since = time.perf_counter()
    while window_open:
        now = time.perf_counter()
        if now - since >= 1.0:
            packets = status.packets
            rate = int(round((packets - count) / (now - since)))
            count = packets
            since = now
        frame = build_panel(rate, int(now * 2))
        if frame != shown:
            # one write per frame; "\x1b[K" clears what is left of the old line
            text = ''.join(line + '\x1b[K\n' for line in frame)
            if shown is not None:
                text = '\x1b[%dA' % len(frame) + text  # back up to the first line of the panel
            sys.stdout.write(text)
            sys.stdout.flush()
            shown = frame
        time.sleep(1.0 / 15)

# Without colours and cursor movement: one line whenever the state changes.
def plain_window():
    shown = None
    while window_open:
        key = (status.state, status.port)
        if key != shown:
            shown = key
            print('   %s: %s' % (tr('rc'), rc_row(0, 2)[1]))
            if key[0] != 'connected':
                for hint in hints():
                    if hint:
                        print('      ' + hint)
            sys.stdout.flush()
        time.sleep(0.2)

dz_test = None
if args.test_deadzone:
    args.smooth = 0  # the test feeds the gamepad directly
    _log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
    os.makedirs(_log_dir, exist_ok=True)
    dz_test = DeadzoneTest(os.path.join(_log_dir, 'deadzone_test.txt'))
    print()
    for line in tr('dz_intro'):
        print('   ' + line)

if args.smooth > 0:
    Thread(target=smoothing_thread, daemon=True).start()

# Optional timing log (--log): one CSV row per stick packet, for diagnosing stutter.
# Nothing is printed to the console inside the loop on purpose: a console write can
# block the whole loop (e.g. when text is selected in the terminal window).
log = None
if args.log:
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, time.strftime('rc_%Y%m%d_%H%M%S.csv'))
    log = open(log_path, 'w')
    # changed: 1 = values changed and were sent to the gamepad, 0 = same as before,
    #          -1 = no valid packet arrived (timeout or damaged packet)
    log.write('t_ms,lh,lv,rh,rv,cam,changed,update_ms\n')
    print('   ' + tr('log'), log_path)
t_start = time.perf_counter()

SILENCE = 3.0  # seconds without a stick packet before the connection is built up again

# Polls the RC and feeds the gamepad until the connection breaks (SerialException).
def pump(s):
    global latest
    last_state = None
    last_valid = last_flush = time.perf_counter()

    # enable simulator mode for RC (without this stick positions are sent very slow by RC)
    send_duml(s, 0x0a, 0x06, 0x40, 0x06, 0x24, bytearray.fromhex('01'))

    while True:

        # read channel values (the RC answers about 230 times per second)
        send_duml(s, 0x0a, 0x06, 0x40, 0x06, 0x01, bytearray.fromhex(''))
        data = read_packet(s)
        now = time.perf_counter()

        # Reverse-engineered. Stick positions are the reply to cmd set 0x06 / cmd id 0x01,
        # always 38 bytes long. Everything else the RC sends is ignored.
        if data is None or len(data) != 38 or data[9] != 0x06 or data[10] != 0x01:
            if log is not None and data is None:
                log.write('%.2f,,,,,,-1,\n' % ((now - t_start) * 1000))
            if now - last_valid > SILENCE:
                status.state = 'silent'
                raise serial.SerialException('no answer from the RC')
            continue

        last_valid = now
        status.packets += 1
        status.state = 'connected'

        rh = parseInput(data[13:15], 'rh')
        rv = parseInput(data[16:18], 'rv')
        lv = parseInput(data[19:21], 'lv')
        lh = parseInput(data[22:24], 'lh')
        camera = parseInput(data[25:27], 'cam')

        if dz_test is not None:
            lh, lv, rh, rv = dz_test.step(now, lh, lv, rh, rv)

        state = (lh, lv, rh, rv, camera)
        status.sticks = state
        changed = state != last_state
        update_ms = 0.0

        if changed:
            last_state = state

            if args.smooth > 0:
                # hand the new position to the smoothing thread
                latest = (now, state)
            else:
                # no smoothing: push every change to the virtual gamepad right away
                apply_to_gamepad(*state)
                update_ms = (time.perf_counter() - now) * 1000

        if log is not None:
            log.write('%.2f,%d,%d,%d,%d,%d,%d,%.2f\n' % ((now - t_start) * 1000, lh, lv, rh, rv, camera, changed, update_ms))
            if now - last_flush > 1.0:
                log.flush()
                last_flush = now

# Lets go of the sticks for the game, so that a lost connection does not leave the drone
# flying on with the last stick position.
def centre_sticks():
    global latest
    status.sticks = (0, 0, 0, 0, 0)
    if args.smooth > 0:
        latest = (time.perf_counter(), (0, 0, 0, 0, 0))
    else:
        apply_to_gamepad(0, 0, 0, 0, 0)

# first look for the RC, so the window does not open with "looking for the controller"
# when the RC is already there
_name, _missing = find_rc_port()
status.port = _name or ''
status.state = _missing or 'opening'

LIVE = ANSI and not args.test_deadzone  # the dead zone test prints its own lines
if LIVE:
    sys.stdout.write('\x1b[?25l')  # hide the cursor while the panel is being redrawn
    atexit.register(lambda: sys.stdout.write('\x1b[?25h'))
else:
    print()
    print('   %s: %s' % (tr('gamepad'), tr('gamepad_ok')))
    print('   %s: %s' % (tr('smoothing'), smoothing_text()))
Thread(target=live_window if LIVE else plain_window, daemon=True).start()

# Runs until the window is closed: when the RC is unplugged or switched off, the program
# waits for it and connects again by itself.
try:
    while True:
        s = connect()
        try:
            pump(s)
        except (OSError, serial.SerialException):
            pass
        finally:
            try:
                s.close()
            except Exception:
                pass
        centre_sticks()
        if status.state != 'silent':
            status.state = 'search'
        time.sleep(0.5)
except KeyboardInterrupt:
    pass

window_open = False
time.sleep(0.2)
if log is not None:
    log.close()
print('\n   ' + tr('stopped'))
