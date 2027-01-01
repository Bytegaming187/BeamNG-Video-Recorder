"""Records what the game plays and turns it into a sound track that fits the video.

The images are rendered far too slowly to record sound at the same time. So the replay runs
once more in normal speed afterwards. Windows can capture a single program ("process
loopback", Windows 10 2004 and newer); otherwise everything the computer plays is captured.

Only the standard library is used, so the Windows audio interfaces are called with ctypes.
"""
import array
import ctypes
import threading
import time
import uuid
import wave
from ctypes import POINTER, byref, c_int, c_int64, c_long, c_uint16, c_uint32, c_uint64, c_ulong, c_void_p, c_wchar_p

RATE, CHANNELS = 48000, 2
FRAME = 2 * CHANNELS            # bytes per sample of all channels
GAP = 0.03                      # a packet that is this late is really late, in seconds


class SoundError(Exception):
    pass


def clock():
    """Seconds of the clock that Windows also uses for the time of sound packets."""
    count, frequency = c_int64(), c_int64()
    ctypes.windll.kernel32.QueryPerformanceCounter(byref(count))
    ctypes.windll.kernel32.QueryPerformanceFrequency(byref(frequency))
    return count.value / frequency.value


# ---------------------------------------------------------------- COM

class GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]

    def __init__(self, text):
        super().__init__((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


class WaveFormat(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", c_uint16), ("channels", c_uint16), ("rate", c_uint32), ("bytes", c_uint32),
                ("align", c_uint16), ("bits", c_uint16), ("extra", c_uint16)]


class ActivationParams(ctypes.Structure):
    _fields_ = [("type", c_int), ("pid", c_uint32), ("mode", c_int)]


class PropVariant(ctypes.Structure):  # only the form that carries a block of bytes
    _fields_ = [("kind", c_uint16), ("reserved", c_uint16 * 3), ("size", c_uint32), ("data", c_void_p)]


ENUMERATOR = GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")
I_ENUMERATOR = GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")
I_CLIENT = GUID("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
I_CAPTURE = GUID("C8ADBD64-E71E-48A0-A4DE-185C395CD317")
I_UNKNOWN = GUID("00000000-0000-0000-C000-000000000046")
I_AGILE = GUID("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")
I_HANDLER = GUID("41D949AB-9862-444A-80F6-C261334DA5EB")

LOOPBACK, EVENT, CONVERT = 0x00020000, 0x00040000, 0x80000000 | 0x08000000


def call(obj, index, *args):
    """Calls method number "index" of a COM object; args are (type, value) pairs."""
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    method = ctypes.WINFUNCTYPE(c_long, c_void_p, *(t for t, _ in args))(table[index])
    result = method(obj, *(v for _, v in args))
    if result < 0:
        raise SoundError(f"Windows audio error 0x{result & 0xFFFFFFFF:08X}")
    return result


class Handler:
    """The object that Windows calls once the capture of a program is ready."""

    def __init__(self):
        self.ready = threading.Event()
        pointer = c_void_p
        query = ctypes.WINFUNCTYPE(c_long, pointer, POINTER(GUID), POINTER(c_void_p))
        count = ctypes.WINFUNCTYPE(c_ulong, pointer)
        done = ctypes.WINFUNCTYPE(c_long, pointer, pointer)
        known = {bytes(i.data) for i in (I_UNKNOWN, I_AGILE, I_HANDLER)}

        def query_interface(this, iid, result):
            if bytes(iid[0].data) in known:
                result[0] = this
                return 0
            result[0] = None
            return -2147467262  # E_NOINTERFACE

        def completed(this, operation):
            self.ready.set()
            return 0
        # Python keeps this object alive, so nothing has to be counted
        self.functions = (query(query_interface), count(lambda this: 1), count(lambda this: 1), done(completed))
        self.table = (c_void_p * 4)(*(ctypes.cast(f, c_void_p).value for f in self.functions))
        self.object = (c_void_p * 1)(ctypes.addressof(self.table))


def open_process(pid):
    """Capture of one program including the programs it started."""
    activate = ctypes.WinDLL("Mmdevapi.dll").ActivateAudioInterfaceAsync
    activate.argtypes = [c_wchar_p, POINTER(GUID), POINTER(PropVariant), c_void_p, POINTER(c_void_p)]
    activate.restype = c_long
    params = ActivationParams(1, pid, 0)
    variant = PropVariant(kind=65, size=ctypes.sizeof(params), data=ctypes.addressof(params))
    handler, operation = Handler(), c_void_p()
    result = activate("VAD\\Process_Loopback", byref(I_CLIENT), byref(variant), handler.object, byref(operation))
    if result < 0 or not handler.ready.wait(10):
        raise SoundError(f"capture of a program is not possible (0x{result & 0xFFFFFFFF:08X})")
    status, client = c_long(), c_void_p()
    call(operation, 3, (POINTER(c_long), byref(status)), (POINTER(c_void_p), byref(client)))
    call(operation, 2)
    if status.value < 0 or not client:
        raise SoundError(f"capture of a program is not possible (0x{status.value & 0xFFFFFFFF:08X})")
    return client


def open_device():
    """Capture of everything that the computer plays."""
    enumerator, device, client = c_void_p(), c_void_p(), c_void_p()
    create = ctypes.windll.ole32.CoCreateInstance
    create.argtypes = [POINTER(GUID), c_void_p, c_ulong, POINTER(GUID), POINTER(c_void_p)]
    create.restype = c_long
    if create(byref(ENUMERATOR), None, 23, byref(I_ENUMERATOR), byref(enumerator)) < 0:
        raise SoundError("no sound system")
    call(enumerator, 4, (c_int, 0), (c_int, 0), (POINTER(c_void_p), byref(device)))
    call(device, 3, (POINTER(GUID), byref(I_CLIENT)), (c_ulong, 23), (c_void_p, None),
         (POINTER(c_void_p), byref(client)))
    call(device, 2)
    call(enumerator, 2)
    return client


class Capture(threading.Thread):
    """Records from start() to finish(). "data" are samples, the first one was played at "begin"."""

    def __init__(self, pid=None):
        super().__init__(daemon=True)
        self.pid = pid
        self.kind = ""          # "game" or "computer"
        self.begin = None
        self.data = bytearray()
        self.error = None
        self.ready = threading.Event()
        self.ending = threading.Event()

    def run(self):
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        try:
            self._record()
        except Exception as e:  # shown by whoever asked for the sound
            self.error = str(e) or repr(e)
        finally:
            self.ready.set()
            ctypes.windll.ole32.CoUninitialize()

    def _open(self):
        sound = WaveFormat(1, CHANNELS, RATE, RATE * FRAME, FRAME, 16, 0)
        ways = [("computer", open_device, LOOPBACK | CONVERT)]
        if self.pid:
            ways.insert(0, ("game", lambda: open_process(self.pid), LOOPBACK | CONVERT | EVENT))
        for number, (kind, opener, flags) in enumerate(ways, 1):
            try:
                client = opener()
                call(client, 3, (c_int, 0), (c_ulong, flags), (c_int64, 5_000_000), (c_int64, 0),
                     (POINTER(WaveFormat), byref(sound)), (c_void_p, None))
                event = None
                if flags & EVENT:
                    create = ctypes.windll.kernel32.CreateEventW
                    create.restype = c_void_p
                    event = c_void_p(create(None, False, False, None))
                    call(client, 13, (c_void_p, event))
                capture = c_void_p()
                call(client, 14, (POINTER(GUID), byref(I_CAPTURE)), (POINTER(c_void_p), byref(capture)))
                self.kind = kind
                return client, capture, event
            except (SoundError, OSError, AttributeError):
                if number == len(ways):
                    raise

    def _record(self):
        client, capture, event = self._open()
        call(client, 10)
        self.begin = clock()
        self.ready.set()
        try:
            while not self.ending.is_set():
                time.sleep(0.01)
                self._drain(capture)
        finally:
            call(client, 11)
            call(capture, 2)
            call(client, 2)
            if event:
                ctypes.windll.kernel32.CloseHandle(event)

    def _drain(self, capture):
        while True:
            size = c_uint32()
            call(capture, 5, (POINTER(c_uint32), byref(size)))
            if not size.value:
                return
            data, frames, flags = c_void_p(), c_uint32(), c_ulong()
            position, moment = c_uint64(), c_uint64()
            call(capture, 3, (POINTER(c_void_p), byref(data)), (POINTER(c_uint32), byref(frames)),
                 (POINTER(c_ulong), byref(flags)), (POINTER(c_uint64), byref(position)), (POINTER(c_uint64), byref(moment)))
            length = frames.value * FRAME
            silent = flags.value & 2
            samples = bytes(length) if silent else ctypes.string_at(data, length)
            call(capture, 4, (c_uint32, frames))
            self._add(samples, moment.value / 1e7)

    def _add(self, samples, moment):
        """Nothing arrives while nothing is played, so every packet goes where it belongs."""
        now = clock()
        if not now - 2 < moment <= now + 0.1:       # not every Windows reports the time
            moment = now - len(samples) / FRAME / RATE
        expected = self.begin + len(self.data) / FRAME / RATE
        if moment - expected > GAP:
            self.data += bytes(round((moment - expected) * RATE) * FRAME)
        self.data += samples

    def finish(self):
        self.ending.set()
        self.join(10)


# ---------------------------------------------------------------- fitting to the video

def find_offset(pairs):
    """pairs: (own clock when a line was read, clock of the game in this line).

    Reading always happens after writing, so the smallest difference is the closest to the truth.
    """
    if not pairs:
        raise SoundError("no connection to the clock of the game")
    return min(own - game for own, game in pairs)


def make_track(data, begin, moments, seconds):
    """Cuts the sound so that it fits a video of this length.

    moments: (own clock, time in the video) while the replay was running. If the game
    stuttered, the replay fell behind the sound; such jumps are cut out.
    """
    total = round(seconds * RATE)
    track = bytearray(total * FRAME)
    parts = []          # (first sample in the video, own clock minus video time)
    for own, video in moments:
        shift = own - video
        if not parts or abs(shift - parts[-1][1]) > GAP:
            parts.append((0 if not parts else max(0, round(video * RATE)), shift))
    if not parts:
        raise SoundError("the replay did not run")
    fade = RATE // 200
    for number, (first, shift) in enumerate(parts):
        last = min(total, parts[number + 1][0] if number + 1 < len(parts) else total)
        source = round((first / RATE + shift - begin) * RATE)
        if source < 0:
            first, source = first - source, 0
        count = min(last - first, len(data) // FRAME - source)
        if count <= 0:
            continue
        piece = array.array("h", bytes(data[source * FRAME:(source + count) * FRAME]))
        if len(parts) > 1:      # no clicks where parts meet
            for k in range(min(fade, count // 2)):
                for c in range(CHANNELS):
                    piece[k * CHANNELS + c] = piece[k * CHANNELS + c] * k // fade
                    piece[-1 - k * CHANNELS - c] = piece[-1 - k * CHANNELS - c] * k // fade
        track[first * FRAME:(first + count) * FRAME] = piece.tobytes()
    return bytes(track), len(parts) - 1


def loudest(track):
    """0 for silence, 1 for the maximum."""
    samples = array.array("h", track)
    return max(max(samples), -min(samples)) / 32768 if samples else 0.0


def save_wave(path, track):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(CHANNELS)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(track)
