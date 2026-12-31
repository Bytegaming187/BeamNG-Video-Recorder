"""Connects to the mod, packs the images without loss, encodes the video and cleans up.

Only the standard library is used. The window is in videorekorder.py.

Pipeline, all stages at the same time:
  game: renders image N+1 while several get saved   frames/frame_000123.png
  pack: images -> FFV1 (lossless), images deleted    pack/000120_120.mkv
  code: FFV1 -> video part                           video/000120_120.mp4
  end:  parts -> one MP4, frame count checked, temporary files deleted
A finished file always has its final name, so the state can be read from the disk.
"""
import ctypes
import filecmp
import json
import os
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

MOD_VERSION = 5
PACK_FRAMES = 120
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

    def __init__(self, highest=3, fixed=False):
        self.highest = highest
        self.fixed = highest if fixed else 0
        self.level = self.fixed or 1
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

    def brightness(self, path):
        r = subprocess.run([self.exe, "-v", "error", "-i", str(path), "-vf", "scale=64:36:flags=area,format=gray",
                            "-f", "rawvideo", "-"], capture_output=True, creationflags=QUIET)
        if not r.stdout:
            raise RecorderError(f"Bild nicht lesbar: {path}")
        return sum(r.stdout) / len(r.stdout)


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
                 pack_frames=PACK_FRAMES, timeout=120):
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
        self.pack_frames = pack_frames
        self.max_pending = 3 * pack_frames
        self.replay = ""
        self.format = "png"
        self.method = ""
        s = settings
        self.measured_file = link.base / "leistung.json"
        self.max_parallel = (s.max_parallel or load_measured(self.measured_file, s.width, s.height)
                             or recommend_parallel(os.cpu_count() or 4, LoadMeter.free_memory(), s.width, s.height))
        self.governor = Governor(self.max_parallel, s.always_max)
        self.meter = LoadMeter()
        self.cpu = 0.0
        self.packers = settings.pack_workers
        self.rendering = True
        self.failure = None
        self.history = []

    # -- control

    def stop(self):
        """Ends the recording. The images so far become a video."""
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

    def coverage(self):
        """First image that is not packed yet."""
        have = {**self.parts(self.videos, ".mp4"), **self.parts(self.packs, ".mkv")}
        i = 0
        while i in have:
            i += have[i][0]
        return i

    # -- stages

    def fit(self):
        """The engine takes larger pictures than needed; the same size stays untouched."""
        s = self.settings
        return ["-vf", f"scale={s.width}:{s.height}:flags=lanczos+accurate_rnd+full_chroma_int"]

    def pack(self, start, count):
        target = self.packs / f"{start:06d}_{count}.mkv"
        temp = target.with_suffix(".tmp")
        threads = max(2, (os.cpu_count() or 4) // 2)
        frames = self.ffmpeg.run(
            ["-framerate", self.settings.fps, "-start_number", start, "-i", self.frames / f"frame_%06d.{self.format}",
             "-frames:v", count, *self.fit(), "-c:v", "ffv1", "-level", 3, "-g", 1, "-slices", 16, "-slicecrc", 1,
             "-threads", threads, "-pix_fmt", "bgr0", "-f", "matroska", temp], self.report / "ffmpeg_pack.txt")
        if frames != count:
            raise RecorderError(f"Beim Packen fehlen Bilder ({frames} von {count}).")
        os.replace(temp, target)
        for i in range(start, start + count):
            remove(self.frame(i))

    def encode(self, start, count, source):
        s = self.settings
        target = self.videos / f"{start:06d}_{count}.mp4"
        temp = target.with_suffix(".tmp")
        frames = self.ffmpeg.run(
            ["-r", s.fps, "-i", source, "-vf", f"scale={s.width}:{s.height}:flags=lanczos:out_color_matrix=bt709:out_range=tv,"
             "format=yuv420p", *encoder_args(s.encoder, s.quality, s.speed), "-color_primaries", "bt709",
             "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
             "-video_track_timescale", 90000, "-f", "mp4", temp], self.report / "ffmpeg_video.txt")
        if frames != count:
            raise RecorderError(f"Beim Kodieren fehlen Bilder ({frames} von {count}).")
        os.replace(temp, target)

    def _guard(self, work):
        try:
            work()
        except Exception as e:  # reported by the main thread of the job
            self.failure = self.failure or e

    def pack_loop(self):
        position = self.coverage()
        active = {}
        with ThreadPoolExecutor(self.settings.pack_workers) as pool:
            while not self.failure:
                final = not self.rendering
                available = self.done
                while len(active) < (self.settings.pack_workers if final else self.packers):
                    count = min(self.pack_frames, available - position)
                    if count <= 0 or (count < self.pack_frames and not final):
                        break
                    active[pool.submit(self.pack, position, count)] = count
                    position += count
                for future in [f for f in active if f.done()]:
                    self.packed += active.pop(future)
                    future.result()
                if final and not active and position >= available:
                    self.packing = False
                    return
                time.sleep(0.05)

    def encode_loop(self):
        position = 0
        while not self.failure:
            videos = self.parts(self.videos, ".mp4")
            if position in videos:
                position += videos[position][0]
                self.encoded = position
                continue
            finished = not self.packing
            packs = self.parts(self.packs, ".mkv")
            if position in packs:
                self.encode(position, *packs[position])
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
                 "maxParallel": self.max_parallel, "maxPending": self.max_pending, "complete": 1}
        write_text(self.dir / "parallel.txt", f"{self.governor.level};")
        write_text(self.link.root / "job.txt", "".join(f"{k}={v}\n" for k, v in lines.items()))

    def follow_game(self):
        """Waits until the game has finished rendering."""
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
            if self.failure:
                raise self.failure
            if state == "done":
                return
            if state == "error":
                self.message = "Die Mod meldet: " + status["detail"]
                return
            if now - last_process > 2:
                last_process = now
                was_gone, gone = gone, not game_running(self.process_name)
                if gone and was_gone:
                    self.message = "BeamNG wurde beendet oder ist abgestürzt."
                    return
            if not state and (self.stop_requested or now - last_change > 20):
                if not self.stop_requested:
                    self.message = "Die Mod antwortet nicht. Bitte BeamNG neu starten."
                return
            if now - last_change > (660 if state == "load" else self.timeout):
                # waiting for this program is no problem of the game
                if self.done - self.packed < self.max_pending:
                    self.message = "BeamNG reagiert nicht mehr."
                    return
            time.sleep(0.1)

    def count_images(self):
        """After a crash the status can lag behind and the last image can be incomplete."""
        i = self.coverage()
        if next(self.frames.glob("frame_*.jpg"), None):
            self.format = "jpg"
        ending = b"\xff\xd9" if self.format == "jpg" else b"IEND"
        # several images can be incomplete if they were being saved at the same time
        while self.frame(i).exists() and (i < self.done or ending in self.frame(i).read_bytes()[-12:]):
            i += 1
        return max(i, self.done)

    def join_parts(self):
        parts = self.parts(self.videos, ".mp4")
        write_text(self.videos / "list.txt", "".join(f"file '{parts[k][1].name}'\n" for k in sorted(parts)))
        name = re.sub(r"[^\w\-. ]", "_", Path(self.replay).stem) or "replay"
        folder = Path(self.settings.output or self.link.base / "videos")
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{name} {self.id[4:]}.mp4"
        temp = target.with_suffix(".tmp")
        frames = self.ffmpeg.run(["-f", "concat", "-safe", 0, "-i", self.videos / "list.txt", "-c", "copy",
                                  "-movflags", "+faststart", "-f", "mp4", temp], self.report / "ffmpeg_ende.txt")
        if frames != self.done:
            raise RecorderError(f"Das Video hat {frames} statt {self.done} Bilder. Die Teile bleiben erhalten.")
        os.replace(temp, target)
        self.result = target

    def save_report(self):
        for name in ("log.txt", "status.txt", "settings.json", "settings_before.txt", "check_view.png", "check_main.png", "check_engine.png"):
            if (self.dir / name).exists():
                shutil.copy(self.dir / name, self.report)
        for path in (self.link.root / "info.txt", self.link.user / "beamng.log"):
            if path.exists():
                shutil.copy(path, self.report)

    def run(self):
        keep_awake(True)
        self.packing = True
        threads = []
        try:
            self.report.mkdir(parents=True, exist_ok=True)
            self.log(f"{'recover' if self.recover else 'record'} {asdict(self.settings)} free={self.free() / GB:.1f} GB")
            if self.recover:
                self.replay = parse_line(read_text(self.dir / "status.txt")).get("replay", "")
                self.packed = self.coverage()
                self.done = self.total = self.count_images()
            else:
                self.create()
            for loop in (self.pack_loop, self.encode_loop):
                threads.append(threading.Thread(target=self._guard, args=(loop,), daemon=True))
                threads[-1].start()
            began = time.monotonic()
            if not self.recover:
                self.follow_game()
                self.done = self.count_images()
                if self.governor.best:
                    save_measured(self.measured_file, self.settings.width, self.settings.height, self.governor.best)
                self.log(f"at once: allowed {self.max_parallel}, best {self.governor.best}, last {self.governor.level}")
                self.log(f"{self.done} images after {time.monotonic() - began:.0f} s")
            self.rendering = False
            self.stage = "finish"
            for thread in threads:
                thread.join()
            if self.failure:
                raise self.failure
            if self.done:
                self.join_parts()
                self.log(f"video finished after {time.monotonic() - began:.0f} s: {self.result}")
            elif not self.message:
                self.message = "Es wurden keine Bilder aufgenommen."
        except Exception as e:
            self.error = str(e) or repr(e)
            self.failure = self.failure or e
        finally:
            self.rendering = False
            if self.error:
                self.ffmpeg.kill()
            for thread in threads:
                thread.join()
            try:
                if self.error:
                    self.log("error " + self.error)
                if self.dir.exists():
                    write_text(self.dir / "stop.txt", "1")
                remove(self.link.root / "job.txt")
                self.save_report()
                # only the folder of this recording, and only once the video is safe
                if self.dir.exists() and (self.result or (not self.done and not self.error)):
                    shutil.rmtree(self.dir, ignore_errors=True)
            except OSError as e:
                self.message = self.message or f"Hinweis: {e}"
            keep_awake(False)
            self.stage = "end"


def load_settings(path):
    known = Settings.__dataclass_fields__
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return Settings(**{k: v for k, v in data.items() if k in known})
    except (OSError, ValueError, TypeError, AttributeError):
        return Settings()
