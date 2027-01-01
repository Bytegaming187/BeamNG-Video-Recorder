"""Connects to the mod, packs the images without loss, encodes the video and cleans up.

Only the standard library is used. The window is in videorekorder.py.

Pipeline, all stages at the same time:
  game:  renders image N+1 while several get saved    frames/frame_000123.png
  check: every image is complete and no flash         holes, taken again at the end
  code:  group of images -> video part, images deleted  video/000120_50.mp4
         if that fails: images -> FFV1 (lossless) first  pack/000120_50.mkv
  sound: the replay runs once more in normal speed    sound.wav
  end:   parts -> one MP4, frame count checked, temporary files deleted
A finished file always has its final name, so the state can be read from the disk.
"""
import ctypes
import filecmp
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import report
import sound

MOD_VERSION = 6
GROUP = 50                  # images per video part if the user does not choose
MAX_RETAKES = 60            # more broken images than that are a problem of the computer
RETAKE_ROUNDS = 2
GB = 1024 ** 3
MOST_PARALLEL = 12
PROCESS_NAME = "BeamNG.drive*"
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

# name: (label, quality argument, arguments per speed: fast, balanced, best)
ENCODERS = {
    "h264_nvenc": ("H.264 – Grafikkarte (NVIDIA)", "-cq", ("p2", "p5", "p7")),
    "hevc_nvenc": ("H.265 – Grafikkarte (NVIDIA)", "-cq", ("p2", "p5", "p7")),
    "av1_nvenc": ("AV1 – Grafikkarte (NVIDIA)", "-cq", ("p2", "p5", "p7")),
    "libx264": ("H.264 – Prozessor", "-crf", ("veryfast", "fast", "slow")),
    "libx265": ("H.265 – Prozessor", "-crf", ("ultrafast", "fast", "medium")),
}


@dataclass
class Settings:
    width: int = 2560
    height: int = 1440
    fps: int = 60
    start: str = "current"      # "current" or seconds
    max_seconds: float = 0      # 0 = up to the end of the replay
    encoder: str = "h264_nvenc"
    quality: int = 19           # lower = better and larger
    speed: int = 1              # index into the encoder presets
    preset: str = ""            # graphics preset of the game, empty = keep
    detail: str = "normal"      # normal, high, max
    substeps: int = 1           # rendered frames per image
    method: str = "auto"        # auto, view, main, engine
    image_format: str = "png"   # png (lossless) or jpg (faster, small losses)
    max_parallel: int = 0       # images saved at once at most, 0 = recommended number
    always_max: bool = False    # False = the number is decided while recording
    replay: str = ""            # replay to open, empty = the one that is open
    camera: str = ""            # camera for a replay from the queue
    pack_workers: int = 2
    group: int = 0              # images that get processed together, 0 = GROUP
    lossless: bool = False      # True = lossless files in between, slower
    upscale: bool = False       # True = window size is enough, the program enlarges the images
    sound: bool = True
    output: str = ""


class RecorderError(Exception):
    pass


# ---------------------------------------------------------------- small helpers

def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def write_text(path, text):
    for attempt in range(40):
        try:
            Path(path).write_text(text, encoding="utf-8", newline="\n")
            return
        except PermissionError:  # the game reads the file right now
            if attempt == 39:
                raise
            time.sleep(0.05)


def remove(path):
    for _ in range(20):
        try:
            os.remove(path)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            time.sleep(0.05)


def parse_line(text):
    """Status lines look like a=1;b=2;end. Returns {} while a line is incomplete."""
    text = text.strip()
    if not text.endswith(";end"):
        return {}
    return dict(part.split("=", 1) for part in text.split(";") if "=" in part)


def image_problem(path):
    """None if the image file is complete and undamaged, otherwise what is wrong.

    Every block of a PNG has a checksum, so even one wrong byte is found.
    """
    try:
        data = Path(path).read_bytes()
    except OSError:
        return "missing"
    if path.suffix == ".jpg":
        return None if data[:2] == b"\xff\xd8" and data[-2:] == b"\xff\xd9" else "incomplete"
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return "no image"
    i, view = 8, memoryview(data)
    while i + 12 <= len(data):
        size = int.from_bytes(data[i:i + 4], "big")
        end = i + 8 + size
        if end + 4 > len(data):
            break
        if zlib.crc32(view[i + 4:end]) != int.from_bytes(data[end:end + 4], "big"):
            return "damaged"
        if data[i + 4:i + 8] == b"IEND":
            return None
        i = end + 4
    return "incomplete"


def is_outlier(value, before, after):
    """One image much brighter or darker than both neighbours, which resemble each other."""
    limit = max(12, 0.25 * max(before, after))
    a, b = value - before, value - after
    return a * b > 0 and min(abs(a), abs(b)) > limit and abs(before - after) < limit / 2


def find_outliers(levels):
    found = []
    if len(levels) >= 3:
        # the first and the last one are compared with the two images next to them
        padded = [levels[2], *levels, levels[-3]]
        found = [i for i in range(len(levels)) if is_outlier(padded[i + 1], padded[i], padded[i + 2])]
    return found


def runs(numbers):
    """[3, 4, 5, 9] -> (3, 3), (9, 1)"""
    result = []
    for n in sorted(numbers):
        if result and n == result[-1][0] + result[-1][1]:
            result[-1][1] += 1
        else:
            result.append([n, 1])
    return [tuple(x) for x in result]


def find_user_folder():
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    roots = [local / "BeamNG/BeamNG.drive", local / "BeamNG.drive"]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\BeamNG\BeamNG.drive") as key:
            value = winreg.QueryValueEx(key, "userpath_override")[0]
            if value:
                roots.insert(0, Path(value))
    except OSError:
        pass
    logs = [log for root in roots for log in [root / "beamng.log", *root.glob("*/beamng.log")] if log.is_file()]
    return max(logs, key=lambda p: p.stat().st_mtime).parent if logs else None


def game_pid(name=PROCESS_NAME):
    """Process that plays the sound. The small starter program has nearly the same name."""
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH", "/FO", "CSV"],
                       capture_output=True, creationflags=QUIET)
    rows = re.findall(r'^"([^"]+)","(\d+)"', r.stdout.decode("utf-8", "replace"), re.M)
    rows.sort(key=lambda row: "x64" not in row[0].lower())
    return int(rows[0][1]) if rows else None


def game_running(name=PROCESS_NAME):
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH", "/FO", "CSV"],
                       capture_output=True, creationflags=QUIET)
    return name.rstrip("*").lower().encode()[:20] in r.stdout.lower()


class LoadMeter:
    """CPU load since the last call and free memory of the whole computer."""

    def __init__(self):
        self.last = self._times()

    @staticmethod
    def _times():
        values = [ctypes.c_ulonglong() for _ in range(3)]
        ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(v) for v in values))
        idle, kernel, user = (v.value for v in values)
        return idle, kernel + user  # kernel time contains the idle time

    def cpu(self):
        now, before = self._times(), self.last
        total = now[1] - before[1]
        if total <= 0:
            return 0.0
        self.last = now
        return 100 * (1 - (now[0] - before[0]) / total)

    @staticmethod
    def free_memory(total=False):
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (n, ctypes.c_ulonglong) for n in ("total", "free", "f1", "f2", "f3", "f4", "f5")]
        status = Status(length=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.total if total else status.free


def recommend_parallel(threads, free, width, height):
    """How many images this computer can probably save at once while the game renders.

    Compressing keeps one processor thread busy per image. The game, packing and encoding
    need some as well. The engine may take pictures up to four times as large as the video.
    """
    by_cpu = max(1, threads // 2, threads - 4)
    by_memory = int((free - Governor.MEMORY_OK) / (width * height * 4 * 4 * 2))
    return max(1, min(by_cpu, by_memory, MOST_PARALLEL))


def load_measured(path, width, height):
    """The number that was the fastest in an earlier recording with this size."""
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))[f"{width}x{height}"]
        return value if 1 <= value <= MOST_PARALLEL else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_measured(path, width, height, value):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        assert isinstance(data, dict)
    except (OSError, ValueError, AssertionError):
        data = {}
    data[f"{width}x{height}"] = value
    write_text(path, json.dumps(data))


class Governor:
    """Decides while recording how many images the game may save at the same time.

    One more is tried while the computer has reserves. It stays only if the recording
    really gets faster. Little free memory reduces the number at once.
    """
    SETTLE = 4        # seconds after a change that are not measured
    MEASURE = 12      # seconds per measurement
    MIN_IMAGES = 8
    RETRY = 90        # seconds until a number that did not help is tried again
    GAIN = 1.05
    CPU_LIMIT = 92
    MEMORY_LOW, MEMORY_OK = 0.35 * GB, 0.7 * GB

    def __init__(self, highest=3, fixed=False, begin=1):
        self.highest = highest
        self.fixed = highest if fixed else 0
        self.level = self.fixed or max(1, min(highest, begin))
        self.reason = "fest eingestellt" if fixed else "Start"
        self.best = None        # number after which one more did not help
        self.previous = None    # (level, rate) before the last step up
        self.blocked = {}       # level -> time until it is not tried again
        self.begin = None
        self.loads = []

    def _set(self, level, now, reason):
        self.level, self.reason, self.begin, self.loads = level, reason, None, []
        self.changed = now

    def update(self, now, done, cpu, free):
        if self.begin is None:
            if now - getattr(self, "changed", now - self.SETTLE) >= self.SETTLE:
                self.begin = (now, done)
        else:
            self.loads.append(cpu)
        if free < self.MEMORY_LOW and self.level > 1:
            self.blocked[self.level] = now + self.RETRY
            self.previous = None
            self._set(self.level - 1, now, "wenig Arbeitsspeicher")
            return self.level
        if self.fixed:
            if self.level < self.fixed and free > self.MEMORY_OK and now >= self.blocked.get(self.level + 1, 0):
                self._set(self.level + 1, now, "fest eingestellt")
            return self.level
        if self.begin is None or now - self.begin[0] < self.MEASURE or done - self.begin[1] < self.MIN_IMAGES:
            return self.level
        rate = (done - self.begin[1]) / (now - self.begin[0])
        load = sum(self.loads) / max(1, len(self.loads))
        if self.previous and rate < self.previous[1] * self.GAIN:
            before = self.previous[0]
            self.previous = None
            self.best = before
            self.blocked[self.level] = now + self.RETRY
            self._set(before, now, "mehr war nicht schneller")
        elif (self.level < self.highest and load < self.CPU_LIMIT and free > self.MEMORY_OK
              and now >= self.blocked.get(self.level + 1, 0)):
            self.previous = (self.level, rate)
            self._set(self.level + 1, now, "Leistung frei")
        else:
            self.previous = None
            self.begin, self.loads = (now, done), []
        return self.level


def keep_awake(on):
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000003 if on else 0x80000000)
    except (AttributeError, OSError):
        pass


# ---------------------------------------------------------------- FFmpeg

class FFmpeg:
    def __init__(self, exe):
        self.exe = str(exe)
        self.running = set()
        self.lock = threading.Lock()
        self.stopped = False

    def run(self, args, log=None):
        """Returns the number of written frames. Raises if FFmpeg reports an error."""
        with self.lock:
            if self.stopped:
                raise RecorderError("Abgebrochen")
            p = subprocess.Popen([self.exe, "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", *map(str, args)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 creationflags=QUIET)
            self.running.add(p)
        out, err = p.communicate()
        with self.lock:
            self.running.discard(p)
        if log:
            Path(log).write_bytes(err)
        if p.returncode:
            raise RecorderError("FFmpeg meldet einen Fehler: " + err.decode("utf-8", "replace").strip()[-400:])
        frames = re.findall(rb"^frame=\s*(\d+)", out, re.M)
        return int(frames[-1]) if frames else 0

    def kill(self):
        with self.lock:
            self.stopped = True
            for p in self.running:
                p.kill()

    def works(self, encoder):
        try:
            self.run(["-f", "lavfi", "-i", "color=black:s=640x360:r=60", "-frames:v", 3,
                      *encoder_args(encoder, 19, 1), "-pix_fmt", "yuv420p", "-f", "null", "-"])
            return True
        except (RecorderError, OSError):
            return False

    def available_encoders(self):
        with ThreadPoolExecutor(len(ENCODERS)) as pool:
            return [name for name, ok in zip(ENCODERS, pool.map(self.works, ENCODERS)) if ok]

    def small(self, path, size="240:135"):
        """Brightness of every point of a small version."""
        r = subprocess.run([self.exe, "-v", "error", "-i", str(path), "-vf", f"scale={size}:flags=area,format=gray",
                            "-f", "rawvideo", "-"], capture_output=True, creationflags=QUIET)
        if not r.stdout:
            raise RecorderError(f"Bild nicht lesbar: {path}")
        return r.stdout

    def brightness(self, path):
        points = self.small(path, "64:36")
        return sum(points) / len(points)


def encoder_args(name, quality, speed):
    _, flag, presets = ENCODERS[name]
    args = ["-c:v", name, "-preset", presets[speed], flag, quality]
    if name.endswith("_nvenc"):
        args += ["-rc", "vbr", "-b:v", 0]
    # without B frames the parts can be joined without gaps
    args += ["-x265-params", "bframes=0:log-level=error"] if name == "libx265" else ["-bf", 0]
    if name in ("hevc_nvenc", "libx265"):
        args += ["-tag:v", "hvc1"]
    return args


# ---------------------------------------------------------------- connection to the game

class Link:
    """Installs the mod, tells it that this program runs and reads what it reports."""

    def __init__(self, base, user):
        self.base, self.user = Path(base), Path(user)
        self.root = self.user / "videoRekorder"
        self.root.mkdir(parents=True, exist_ok=True)
        for name in ("game.txt", "info.txt", "job.txt"):  # from an earlier start
            remove(self.root / name)
        self.closing = threading.Event()
        self.thread = threading.Thread(target=self._beat, daemon=True)
        self.thread.start()

    def _beat(self):
        n = 0
        while True:
            n += 1
            try:
                write_text(self.root / "heartbeat.txt", f"{time.time():.0f}_{n}")
            except OSError:
                pass
            if self.closing.wait(4):
                return

    def install(self):
        """Returns True if the game already uses exactly this version."""
        source, mods = self.base / "videoRekorder.zip", self.user / "mods"
        target = mods / "videoRekorder.zip"
        mods.mkdir(exist_ok=True)
        try:
            os.remove(mods / "videoRekorderDiag.zip")  # our own test mod from the first round
        except OSError:
            pass
        if target.exists() and filecmp.cmp(source, target, shallow=False):
            return True
        for path in self.root.glob("attempt_*.txt"):
            remove(path)  # a new version may try again what failed before
        try:
            shutil.copyfile(source, target)
        except PermissionError:
            raise RecorderError("Eine ältere Version der Mod ist gerade geladen. "
                                "Bitte BeamNG beenden und dieses Programm neu starten.")
        return False

    def game(self):
        return parse_line(read_text(self.root / "game.txt"))

    def presets(self):
        match = re.search(r"^presets=(.+)$", read_text(self.root / "info.txt"), re.M)
        return [entry.split("|")[0] for entry in match[1].split(",")] if match else []

    def replays(self):
        return sorted((f"replays/{p.name}" for p in (self.user / "replays").glob("*.rpl")), reverse=True)

    def unfinished(self):
        return sorted(p.parent for p in self.root.glob("job_*/settings.json"))

    def close(self):
        self.closing.set()
        self.thread.join()
        remove(self.root / "job.txt")
        remove(self.root / "heartbeat.txt")


# ---------------------------------------------------------------- one recording

class Job(threading.Thread):
    """Records and creates the MP4. With "folder" it finishes an interrupted recording."""

    def __init__(self, link, ffmpeg_exe, settings, folder=None, process_name=PROCESS_NAME,
                 pack_frames=None, timeout=120):
        super().__init__(daemon=True)
        self.link, self.settings = link, settings
        self.ffmpeg = FFmpeg(ffmpeg_exe)
        self.recover = folder is not None
        self.process_name, self.timeout = process_name, timeout
        self.id = folder.name if folder else "job_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        self.dir = link.root / self.id
        self.frames, self.packs, self.videos = (self.dir / n for n in ("frames", "pack", "video"))
        self.report = link.base / "ergebnisse" / self.id
        # shown by the window
        self.stage = "start"
        self.message = ""
        self.done = self.packed = self.encoded = self.total = 0
        self.rate = 0.0
        self.error = None
        self.result = None
        self.stop_requested = False
        self.pack_frames = pack_frames or settings.group or GROUP
        self.max_pending = max(120, 3 * self.pack_frames)
        self.replay = ""
        self.format = "png"
        self.method = ""
        s = settings
        self.measured_file = link.base / "leistung.json"
        measured = load_measured(self.measured_file, s.width, s.height)
        recommended = recommend_parallel(os.cpu_count() or 4, LoadMeter.free_memory(), s.width, s.height)
        self.max_parallel = s.max_parallel or measured or recommended
        # starting near the right number saves the time to get there step by step
        self.governor = Governor(self.max_parallel, s.always_max, measured or (recommended + 1) // 2)
        self.meter = LoadMeter()
        self.cpu = 0.0
        self.packers = settings.pack_workers
        self.rendering = True
        self.failure = None
        self.history = []
        self.lock = threading.Lock()
        self.direct = not s.lossless
        self.holes = {}             # image -> why it has to be taken again
        self.looked_at = set()      # these may be brighter than their neighbours
        self.copies = set()
        self.retaken = self.replaced = 0
        self.verifying = False      # the game waits for the result of the check
        self.game_detail = ""
        self.threads = []
        self.sound_step = ""        # "", "running", "ready"
        self.sound_note = ""
        self.sound_file = self.dir / "sound.wav"
        self.capture = None
        self.clock_pairs = []
        self.tip = ""
        self.began = time.time()
        self.crash_report = None
        self.trouble = ""           # what went wrong in the game

    # -- control

    def stop(self):
        """Ends the recording. The images so far become a video, with sound unless it is stopped as well."""
        if self.stage == "sound":
            write_text(self.dir / "sound_skip.txt", "1")
            return
        self.stop_requested = True
        if self.dir.exists():
            write_text(self.dir / "stop.txt", "1")

    def free(self):
        return shutil.disk_usage(self.link.root).free

    def log(self, text):
        with open(self.report / "programm.txt", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%H:%M:%S} {text}\n")

    # -- files; names carry first image and number of images

    @staticmethod
    def parts(folder, suffix):
        found = {}
        for p in folder.glob("*_*" + suffix):
            match = re.fullmatch(r"(\d+)_(\d+)", p.stem)
            if match:
                found[int(match[1])] = (int(match[2]), p)
        return found

    def frame(self, i):
        return self.frames / f"frame_{i:06d}.{self.format}"

    def covered(self):
        """Parts that exist as video or as lossless file."""
        return {**self.parts(self.packs, ".mkv"), **self.parts(self.videos, ".mp4")}

    def uncovered(self, end):
        """Images before "end" that are in no part yet."""
        have = bytearray(end)
        for start, (count, _) in self.covered().items():
            have[start:min(end, start + count)] = b"\1" * max(0, min(end, start + count) - start)
        return [i for i in range(end) if not have[i]]

    # -- stages

    def fit(self):
        """The engine takes larger pictures than needed; the same size stays untouched."""
        s = self.settings
        return ["-vf", f"scale={s.width}:{s.height}:flags=lanczos+accurate_rnd+full_chroma_int"]

    def convert(self, start, count):
        """Images that are known to be complete become a part. They are deleted once it is finished."""
        levels = None
        if self.direct:
            try:
                levels = self.encode(start, count)
            except RecorderError as e:
                if self.ffmpeg.stopped:
                    raise
                # for example no free graphics memory while the game runs: encode later instead
                self.log(f"direct encoding failed, using lossless files: {e}")
                self.direct = False
        if levels is None:
            levels = self.pack(start, count)
        if levels is False:
            return
        for i in range(start, start + count):
            remove(self.frame(i))

    def _finish_part(self, start, count, temp, target, frames):
        """Looks for single flashes before the part counts. Returns False if images were put aside."""
        measured = temp.with_suffix(".gray")
        data = measured.read_bytes()
        remove(measured)
        size = 16 * 9
        if frames != count or len(data) != count * size:
            remove(temp)
            raise RecorderError(f"Beim Verarbeiten fehlen Bilder ({frames} von {count}).")
        levels = [sum(data[i * size:(i + 1) * size]) / size for i in range(count)]
        strange = [start + i for i in find_outliers(levels) if start + i not in self.looked_at]
        if strange and not self.recover:
            remove(temp)
            with self.lock:
                for i in strange:
                    self.looked_at.add(i)
                    self.holes[i] = "flash"
                    os.replace(self.frame(i), self.original(i))
            self.log(f"brighter or darker than the images around: {strange}")
            for first, n in runs(set(range(start, start + count)) - set(strange)):
                self.convert(first, n)
            return False
        os.replace(temp, target)
        return levels

    def original(self, i):
        return self.frames / f"first_{i:06d}.{self.format}"

    def _measure(self, temp):
        return ["-map", "0:v", "-vf", "scale=16:9:flags=area,format=gray", "-f", "rawvideo", temp.with_suffix(".gray")]

    def images(self, start):
        return ["-framerate", self.settings.fps, "-start_number", start, "-i", self.frames / f"frame_%06d.{self.format}"]

    def pack(self, start, count):
        target = self.packs / f"{start:06d}_{count}.mkv"
        temp = self.packs / f"{start:06d}_{count}.tmp"
        threads = max(2, (os.cpu_count() or 4) // 2)
        frames = self.ffmpeg.run(
            [*self.images(start), "-map", "0:v", "-frames:v", count, *self.fit(), "-c:v", "ffv1", "-level", 3, "-g", 1,
             "-slices", 16, "-slicecrc", 1, "-threads", threads, "-pix_fmt", "bgr0", "-f", "matroska", temp,
             "-frames:v", count, *self._measure(temp)], self.report / "ffmpeg_pack.txt")
        return self._finish_part(start, count, temp, target, frames)

    def encode(self, start, count, source=None):
        """Creates a video part, from the images or from a lossless file. Both give the same video."""
        s = self.settings
        target = self.videos / f"{start:06d}_{count}.mp4"
        temp = self.videos / f"{start:06d}_{count}.tmp"
        scale = (f"scale={s.width}:{s.height}:flags=lanczos:out_color_matrix=bt709:out_range=tv,format=yuv420p")
        if source:
            origin = ["-r", s.fps, "-i", source, "-vf", scale]
            extra = []
        else:
            origin = [*self.images(start), "-map", "0:v", "-frames:v", count, "-vf", f"{self.fit()[1]},format=bgr0,{scale}"]
            extra = ["-frames:v", count, *self._measure(temp)]
        frames = self.ffmpeg.run(
            [*origin, *encoder_args(s.encoder, s.quality, s.speed), "-color_primaries", "bt709",
             "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
             "-video_track_timescale", 90000, "-f", "mp4", temp, *extra], self.report / f"ffmpeg_video{start % 2}.txt")
        if not source:
            return self._finish_part(start, count, temp, target, frames)
        if frames != count:
            raise RecorderError(f"Beim Kodieren fehlen Bilder ({frames} von {count}).")
        os.replace(temp, target)

    def process(self, start, count):
        """One group: checks every file, puts broken ones aside and converts the rest."""
        good = []
        for i in range(start, start + count):
            problem = image_problem(self.frame(i))
            if problem is None:
                good.append(i)
                continue
            self.log(f"image {i} is {problem}")
            with self.lock:
                self.holes[i] = problem
            remove(self.frame(i))  # otherwise the game would wait for it
        for first, n in runs(good):
            self.convert(first, n)

    # -- broken images

    def ask_for_retake(self, number, wanted):
        """The game takes these images again. Returns False if it cannot."""
        for i in wanted:
            remove(self.frame(i))
        write_text(self.dir / "retake.txt", f"round={number};images={' '.join(map(str, wanted))};end")
        while self.verifying and not self.failure:
            if self.game_detail == f"round {number}":
                return True
            time.sleep(0.1)
        return False

    def repair(self):
        """Broken images are taken again after the recording, so that it is not disturbed."""
        for number in range(1, RETAKE_ROUNDS + 1):
            wanted = sorted(self.holes)[:MAX_RETAKES]
            if not wanted or not self.verifying:
                break
            self.log(f"taking {len(wanted)} images again: {wanted}")
            if not self.ask_for_retake(number, wanted):
                break
            for i in wanted:
                if image_problem(self.frame(i)) is not None:
                    continue
                if self.original(i).exists():
                    new, old = (self.ffmpeg.brightness(p) for p in (self.frame(i), self.original(i)))
                    if abs(new - old) < 8:  # it really looks like that, for example lightning
                        os.replace(self.original(i), self.frame(i))
                        self.log(f"image {i} was right")
                del self.holes[i]
                remove(self.original(i))
                self.convert(i, 1)
                self.retaken += 1
        for i in sorted(self.holes):
            self.replace_by_neighbour(i)
        if self.retaken or self.replaced:
            self.log(f"taken again: {self.retaken}, replaced by the image next to them: {self.replaced}")

    def replace_by_neighbour(self, i):
        """The video keeps its length even if one image could not be taken."""
        if self.original(i).exists():       # undamaged, only brighter than the others
            os.replace(self.original(i), self.frame(i))
        else:
            # copies of copies would lose quality
            parts = {k: v for k, v in self.covered().items() if k not in self.copies}
            if not parts:
                raise RecorderError("Kein Bild der Aufnahme ist lesbar.")
            distance = lambda s: max(0, i - (s + parts[s][0] - 1), s - i)  # noqa: E731
            start = min(parts, key=distance)
            count, path = parts[start]
            index = max(0, min(count - 1, i - start))
            self.format = "png"
            self.ffmpeg.run(["-i", path, "-vf", f"select=eq(n\\,{index}),scale=in_color_matrix=bt709:in_range=tv:flags=accurate_rnd+full_chroma_int,format=rgb24",
                             "-frames:v", 1, "-update", 1, self.frame(i)])
            self.replaced += 1
            self.copies.add(i)
        self.looked_at.add(i)
        del self.holes[i]
        self.convert(i, 1)

    def _guard(self, work):
        try:
            work()
        except Exception as e:  # reported by the main thread of the job
            self.failure = self.failure or e

    def pack_loop(self):
        """Processes groups of images in the background, several groups at the same time."""
        active, position = {}, 0
        if self.recover:
            todo = runs(self.uncovered(self.done))
        with ThreadPoolExecutor(self.settings.pack_workers) as pool:
            while not self.failure:
                final = not self.rendering
                while len(active) < (self.settings.pack_workers if final else self.packers):
                    if self.recover:
                        if not todo:
                            break
                        start, count = todo.pop(0)
                        if count > self.pack_frames:
                            todo.insert(0, (start + self.pack_frames, count - self.pack_frames))
                            count = self.pack_frames
                    else:
                        start, count = position, min(self.pack_frames, self.done - position)
                        if count <= 0 or (count < self.pack_frames and not final):
                            break
                        position += count
                    active[pool.submit(self.process, start, count)] = count
                for future in [f for f in active if f.done()]:
                    self.packed += active.pop(future)
                    future.result()
                if final and not active and (not todo if self.recover else position >= self.done):
                    self.repair()
                    self.packing = False
                    return
                time.sleep(0.05)

    def encode_loop(self):
        """Counts finished parts and encodes what was only packed."""
        while not self.failure:
            finished = not self.packing
            videos = self.parts(self.videos, ".mp4")
            self.encoded = sum(count for count, _ in videos.values())
            todo = {k: v for k, v in self.parts(self.packs, ".mkv").items() if k not in videos}
            if todo:
                first = min(todo)
                self.encode(first, *todo[first])
            elif finished:
                return
            else:
                time.sleep(0.1)

    def make_room(self):
        """Lossless images stay until the video is finished, unless the disk gets full."""
        free = self.free()
        if free < 5 * GB:
            videos = self.parts(self.videos, ".mp4")
            for start, (_, path) in sorted(self.parts(self.packs, ".mkv").items()):
                if start in videos:
                    remove(path)
        if free < 1.5 * GB and not self.stop_requested:
            self.message = "Der Speicherplatz ist fast voll. Die Aufnahme wurde beendet."
            self.log(self.message)
            self.stop()

    # -- phases

    def check_exposure(self, wanted, second):
        """Accepts the wanted way only if its picture is as bright as the game itself."""
        bright = {}
        for name in ("main", wanted, second):
            if name and name not in bright:
                bright[name] = self.ffmpeg.brightness(self.dir / f"check_{name}.png")
        good = [n for n in (wanted, second) if n and abs(bright[n] - bright["main"]) <= 25]
        method = good[0] if good else "main"
        self.log("brightness " + " ".join(f"{k}={v:.1f}" for k, v in bright.items()) + f" method={method}")
        write_text(self.dir / "method.txt", method + ";")

    def balance(self, now):
        """Shares the computer between the game and this program, about once per second."""
        self.cpu = self.meter.cpu()
        before = self.governor.level
        level = self.governor.update(now, self.done, self.cpu, self.meter.free_memory())
        if level != before:
            self.log(f"at once {before} -> {level}: {self.governor.reason} (cpu {self.cpu:.0f} %, "
                     f"memory {self.meter.free_memory() / GB:.1f} GB, {self.done} images)")
            write_text(self.dir / "parallel.txt", f"{level};")
        behind = self.done - self.packed > 2 * self.pack_frames
        self.packers = self.settings.pack_workers if behind or self.cpu < 80 else 1

    def create(self):
        s = self.settings
        free = self.free()
        if free < 6 * GB:
            raise RecorderError(f"Zu wenig Speicherplatz ({free / GB:.1f} GB frei). Mindestens 6 GB werden gebraucht.")
        # images that are not packed yet need room too, so limit how many may wait
        fitting = int(min(4 * GB, free - 3 * GB) / (s.width * s.height * 5))
        self.max_pending = min(self.max_pending, max(30, fitting))
        self.pack_frames = min(self.pack_frames, self.max_pending // 3)
        for folder in (self.frames, self.packs, self.videos):
            folder.mkdir(parents=True)
        write_text(self.dir / "settings.json", json.dumps(asdict(s)))
        lines = {"id": self.id, "fps": s.fps, "width": s.width, "height": s.height, "start": s.start,
                 "maxSeconds": s.max_seconds, "substeps": s.substeps, "preset": s.preset, "detail": s.detail,
                 "method": s.method,
                 "imageFormat": s.image_format, "replayFile": s.replay, "camera": s.camera,
                 "maxParallel": self.max_parallel, "upscale": int(s.upscale), "sound": int(s.sound),
                 "maxPending": self.max_pending, "complete": 1}
        write_text(self.dir / "parallel.txt", f"{self.governor.level};")
        write_text(self.link.root / "job.txt", "".join(f"{k}={v}\n" for k, v in lines.items()))

    def follow_game(self):
        """Waits until the game has finished rendering, checking and playing the sound."""
        last_text, last_change, last_process, last_balance = "", time.monotonic(), 0, 0
        gone = False
        while True:
            text = read_text(self.dir / "status.txt")
            now = time.monotonic()
            if text != last_text:
                last_text, last_change = text, now
            status = parse_line(text)
            state = status.get("state", "")
            if status:
                self.total = int(status["total"])
                self.replay = status["replay"] or self.replay
                self.done = int(status["frame"])
                self.format = status["format"] or self.format
                self.method = status["method"]
                self.game_detail = status.get("detail", "")
                if status.get("hint") == "memory" and not self.tip:
                    self.tip = ("Tipp: Für diese Auflösung reicht der Grafikspeicher nicht zum parallelen Speichern. "
                                "Viel schneller geht es mit „Tempo: Schnell“ oder mit der Auflösung des Spielfensters.")
            if state and state != self.stage:
                self.log(f"stage {state} {status.get('detail', '')}")
                self.stage = state
                if state == "check":
                    self.check_exposure(status["method"], status["detail"])
            if state == "render":
                self.history = [h for h in self.history if now - h[0] < 20] + [(now, self.done)]
                t0, n0 = self.history[0]
                self.rate = (self.done - n0) / (now - t0) if now > t0 else 0
                if now - last_balance > 1:
                    last_balance = now
                    if self.method == "engine":
                        self.balance(now)
                    self.make_room()
            if state == "render" and self.method == "engine":
                self.compare_fast()
            if state in ("verify", "sound", "done") and self.rendering:
                self.log(f"{self.done} images after {time.time() - self.began:.0f} s")
                self.verifying = state == "verify"
                self.complete = True
                self.rendering = False
            if self.failure:
                raise self.failure
            if state == "verify" and not self.packing:
                write_text(self.dir / "checked.txt", "1")
            if state == "sound":
                self.follow_sound()
            if state == "done":
                return
            if state == "error":
                self.message = self.trouble = "Die Mod meldet: " + status["detail"]
                return
            if now - last_process > 2:
                last_process = now
                was_gone, gone = gone, not game_running(self.process_name)
                if gone and was_gone:
                    self.message = self.trouble = "BeamNG wurde beendet oder ist abgestürzt."
                    return
            if not state and (self.stop_requested or now - last_change > 20):
                if not self.stop_requested:
                    self.message = self.trouble = "Die Mod antwortet nicht. Bitte BeamNG neu starten."
                return
            if now - last_change > (660 if state == "load" else self.timeout):
                # waiting for this program is no problem of the game
                if self.done - self.packed < self.max_pending:
                    self.message = self.trouble = "BeamNG reagiert nicht mehr."
                    return
            time.sleep(0.1)

    def compare_fast(self):
        """The mod asks whether an image that was taken at once equals the one taken after a pause."""
        number = read_text(self.dir / "compare.txt").strip()
        answer = self.dir / "fast.txt"
        if not number.endswith(";") or read_text(answer).startswith(number):
            return
        try:
            fast, before, now = (self.ffmpeg.small(next(self.dir.glob(f"compare_{n}.*")))
                                 for n in ("fast", "before", "now"))
            difference = lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / len(a)  # noqa: E731
            right, wrong, motion = difference(fast, now), difference(fast, before), difference(before, now)
            result = "unclear" if motion < 0.15 else "yes" if right < 0.35 * wrong else "no"
            self.log(f"taken at once: difference {right:.2f}, to the image before {wrong:.2f}, motion {motion:.2f}: {result}")
        except (RecorderError, StopIteration, OSError) as e:
            result = "no"
            self.log(f"taken at once: {e}")
        write_text(answer, number + result + ";")

    # -- sound

    def follow_sound(self):
        """A problem here never harms the video, it only stays silent."""
        try:
            if self.sound_step == "" and self.game_detail == "ready" and not self.threads[1].is_alive():
                self.sound_step = "running"
                self.capture = sound.Capture(game_pid(self.process_name))
                self.capture.start()
                self.capture.ready.wait(15)
                if self.capture.error:
                    raise RecorderError(self.capture.error)
                threading.Thread(target=self.watch_clock, daemon=True).start()
                write_text(self.dir / "sound_go.txt", "1")
            elif self.capture and self.capture.error:
                raise RecorderError(self.capture.error)
        except Exception as e:
            self.sound_problem(e)
            write_text(self.dir / "sound_skip.txt", "1")

    def sound_problem(self, e):
        self.log(f"sound: {e!r}")
        self.sound_step = "failed"
        self.sound_note = "Das Video hat keinen Ton, weil die Tonaufnahme nicht geklappt hat."

    def watch_clock(self):
        """Compares the clock of the game with the one of this computer, exact to a few milliseconds."""
        winmm = ctypes.windll.winmm
        winmm.timeBeginPeriod(1)
        try:
            last = ""
            while self.sound_step == "running" and self.stage == "sound":
                text = read_text(self.dir / "sound_clock.txt")
                if text != last and text.endswith(";"):
                    self.clock_pairs.append((sound.clock(), float(text[:-1])))
                    last = text
                time.sleep(0.001)
        except (ValueError, OSError) as e:
            self.log(f"clock: {e!r}")
        finally:
            winmm.timeEndPeriod(1)

    def finish_sound(self):
        if self.capture:
            self.capture.finish()
        if self.sound_step != "running":
            return
        try:
            lines = read_text(self.dir / "sound_log.txt").split("\n")
            if lines[-1] != "end":
                raise RecorderError("the replay was not played to the end")
            offset = sound.find_offset(self.clock_pairs)
            moments = [(float(a) + offset, float(b)) for a, b in (line.split() for line in lines[:-1])]
            track, jumps = sound.make_track(self.capture.data, self.capture.begin, moments, self.done / self.settings.fps)
            level = sound.loudest(track)
            self.log(f"sound of the {self.capture.kind}: {len(self.capture.data) / sound.FRAME / sound.RATE:.1f} s, "
                     f"loudest {level:.3f}, jumps {jumps}, clock pairs {len(self.clock_pairs)}")
            if level < 0.0005:
                self.sound_note = "Es war kein Ton zu hören. Ist BeamNG in Windows oder im Spiel stummgeschaltet?"
                return
            sound.save_wave(self.sound_file, track)
            if self.capture.kind == "computer":
                self.sound_note = "Der Ton enthält alles, was der PC abgespielt hat."
        except Exception as e:
            self.sound_problem(e)

    # -- end

    def count_images(self):
        """After a crash the status can lag behind and the last image can be incomplete."""
        covered = self.covered()
        i = max([self.done, *(start + count for start, (count, _) in covered.items())])
        if next(self.frames.glob("frame_*.jpg"), None):
            self.format = "jpg"
        # several images can be incomplete if they were being saved at the same time
        while image_problem(self.frame(i)) is None:
            i += 1
        return i

    def join_parts(self):
        parts = self.parts(self.videos, ".mp4")
        write_text(self.videos / "list.txt", "".join(f"file '{parts[k][1].name}'\n" for k in sorted(parts)))
        name = re.sub(r"[^\w\-. ]", "_", Path(self.replay).stem) or "replay"
        folder = Path(self.settings.output or self.link.base / "videos")
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{name} {self.id[4:]}.mp4"
        temp = target.with_suffix(".tmp")
        music = (["-i", self.sound_file, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "256k"]
                 if self.sound_file.exists() else [])
        frames = self.ffmpeg.run(["-f", "concat", "-safe", 0, "-i", self.videos / "list.txt", *music, "-c:v", "copy",
                                  "-movflags", "+faststart", "-f", "mp4", temp], self.report / "ffmpeg_ende.txt")
        if frames != self.done:
            raise RecorderError(f"Das Video hat {frames} statt {self.done} Bilder. Die Teile bleiben erhalten.")
        os.replace(temp, target)
        self.result = target
        digest = hashlib.sha256()
        with open(target, "rb") as f:
            while block := f.read(1 << 20):
                digest.update(block)
        # shows later whether a copy of the video was damaged on its way
        self.log(f"sha256 of the video {digest.hexdigest()}")

    def save_report(self):
        for name in ("log.txt", "status.txt", "settings.json", "settings_before.txt", "check_view.png", "check_main.png", "check_engine.png",
                     "sound_log.txt", "camera.txt"):
            if (self.dir / name).exists():
                shutil.copy(self.dir / name, self.report)
        for path in (self.link.root / "info.txt", self.link.user / "beamng.log"):
            if path.exists():
                shutil.copy(path, self.report)

    def run(self):
        keep_awake(True)
        self.packing, self.complete = True, False
        threads = self.threads
        try:
            self.report.mkdir(parents=True, exist_ok=True)
            self.log(f"{'recover' if self.recover else 'record'} {asdict(self.settings)} free={self.free() / GB:.1f} GB")
            if self.recover:
                status = parse_line(read_text(self.dir / "status.txt"))
                self.replay = status.get("replay", "")
                self.done = int(status.get("frame", 0))
                self.done = self.total = self.count_images()
                self.packed = self.done - len(self.uncovered(self.done))
                for i in range(self.done):  # put aside for a retake that never happened
                    if self.original(i).exists():
                        os.replace(self.original(i), self.frame(i))
            else:
                self.create()
            if self.recover:
                self.rendering = False
            for loop in (self.pack_loop, self.encode_loop):
                threads.append(threading.Thread(target=self._guard, args=(loop,), daemon=True))
            for thread in threads:
                thread.start()
            began = time.monotonic()
            if not self.recover:
                self.follow_game()
                self.verifying = False
                if not self.complete:
                    self.done = self.count_images()
                if self.governor.best:
                    save_measured(self.measured_file, self.settings.width, self.settings.height, self.governor.best)
                self.log(f"at once: allowed {self.max_parallel}, best {self.governor.best}, last {self.governor.level}")
            self.rendering = False
            self.stage = "finish"
            for thread in threads:
                thread.join()
            if self.failure:
                raise self.failure
            self.finish_sound()
            if self.done:
                self.join_parts()
                self.log(f"video finished after {time.monotonic() - began:.0f} s: {self.result}")
            elif not self.message:
                self.message = "Es wurden keine Bilder aufgenommen."
        except Exception as e:
            self.error = str(e) or repr(e)
            self.failure = self.failure or e
        finally:
            self.rendering = self.verifying = False
            if self.error:
                self.ffmpeg.kill()
            if self.capture:
                self.capture.finish()
            for thread in threads:
                thread.join()
            try:
                if self.error:
                    self.log("error " + self.error)
                if self.dir.exists():
                    for name in ("stop.txt", "checked.txt", "sound_skip.txt"):  # the game must not wait any more
                        write_text(self.dir / name, "1")
                remove(self.link.root / "job.txt")
                self.save_report()
                if self.error or self.trouble:
                    self.crash_report = report.write_job_report(self)
                # only the folder of this recording, and only once the video is safe
                if self.dir.exists() and (self.result or (not self.done and not self.error)):
                    shutil.rmtree(self.dir, ignore_errors=True)
            except OSError as e:
                self.message = self.message or f"Hinweis: {e}"
            notes = [self.message, self.sound_note, self.tip]
            if self.replaced:
                notes.insert(1, f"{self.replaced} fehlerhafte Bilder ließen sich nicht neu aufnehmen und wurden durch das "
                                "Bild daneben ersetzt.")
            elif self.retaken:
                notes.insert(1, f"{self.retaken} Bilder wurden geprüft und neu aufgenommen.")
            self.message = "\n".join(n for n in notes if n)
            keep_awake(False)
            self.stage = "end"


def load_settings(path):
    known = Settings.__dataclass_fields__
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return Settings(**{k: v for k, v in data.items() if k in known})
    except (OSError, ValueError, TypeError, AttributeError):
        return Settings()
