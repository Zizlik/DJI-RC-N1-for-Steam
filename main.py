import argparse
import os
import struct
import time
from threading import Thread

import serial.tools.list_ports
import vgamepad as vg

parser = argparse.ArgumentParser(description='DJI Mavic 3 RC231, RC-N1)')
parser.add_argument('-p', '--port', help='RC Serial Port', default="COM9")
parser.add_argument('-l', '--log', action='store_true', help='Write a timing log (CSV) into the logs folder, for diagnosing stutter')
# Defaults 16 / 0.5 were picked by replaying a recorded flight: about as close to the real
# stick position as the raw 25 ms steps, but roughly 8x smoother.
parser.add_argument('-s', '--smooth', type=float, default=16.0, help='Smoothing time in ms: glide between the 25 ms steps of the RC (default 16, 0 = off)')
parser.add_argument('-P', '--predict', type=float, default=0.5, help='Prediction 0..1: aim ahead of the last reported position to make up for the delay of smoothing (default 0.5, 0 = off)')
parser.add_argument('--test-deadzone', action='store_true', help='Measure the dead zone of the game around stick centre (see the comment above DeadzoneTest)')

args = parser.parse_args()
gamepad = vg.VX360Gamepad()
camera = 0

events = (
    gamepad.left_trigger,
    gamepad.left_joystick(-16384, 16384),
    gamepad.right_joystick(-16384, 16384),
    )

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

print('app version: 3.0.0\n')
# Open serial.
s = None
try:

    result = []
    ports = serial.tools.list_ports.comports(True)

    for port in ports:
        try:
            print(port.description)
            if port.description.find("For Protocol") != -1:
                print("found DJI USB VCOM For Protocol")
                s = serial.Serial(port=port.name, baudrate=115200)
                print('Opened serial port:', s.name)
            else:
                print("skip")
            result.append(port)
        except (OSError, serial.SerialException) as e:
            print('Could not open', port.name, '-', e)

except serial.SerialException as e:
    print('Could not open serial port:', e)
    exit(1)

if s is None:
    print('\nRC not found or its serial port is busy.')
    print('Power on the RC, connect it via the bottom USB-C port and close DJI Assistant 2.')
    exit(1)

# Stylistic: Newline for spacing.
print('\nDji RC231 emulation started...\n')
print('\nClose terminal to stop\n')

print('*******************************************************\n')
print('* Telegram: https://t.me/DJI_RC_N1_SIMULATOR_FLY_DC   *\n')
print('* Donate: https://www.buymeacoffee.com/ivanyakymenko  *\n')
print('*******************************************************\n')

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

dz_test = None
if args.test_deadzone:
    args.smooth = 0  # the test feeds the gamepad directly
    _log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
    os.makedirs(_log_dir, exist_ok=True)
    dz_test = DeadzoneTest(os.path.join(_log_dir, 'deadzone_test.txt'))
    print('DEAD ZONE TEST: hover, let go of the right stick, wait for the beep,')
    print('then flick the right stick as soon as the drone starts to roll.\n')

if args.smooth > 0:
    Thread(target=smoothing_thread, daemon=True).start()
    print('Smoothing:', args.smooth, 'ms, prediction:', args.predict, '\n')
else:
    print('Smoothing: off\n')

last_state = None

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
    print('Timing log:', log_path, '\n')
t_start = time.perf_counter()
last_flush = t_start

try:
    # never block forever: if the RC stays silent, the request is simply sent again
    s.timeout = 0.1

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
            continue

        rh = parseInput(data[13:15], 'rh')
        rv = parseInput(data[16:18], 'rv')
        lv = parseInput(data[19:21], 'lv')
        lh = parseInput(data[22:24], 'lh')
        camera = parseInput(data[25:27], 'cam')

        if dz_test is not None:
            lh, lv, rh, rv = dz_test.step(now, lh, lv, rh, rv)

        state = (lh, lv, rh, rv, camera)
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
except serial.SerialException as e:
    # Stylistic: Newline to stop data update and spacing.
    print('\n\nCould not read/write:', e)
except KeyboardInterrupt:
    # Stylistic: Newline to stop data update and spacing.
    print('\n\nDetected keyboard interrupt.')

    pass

print('Stopping.')
