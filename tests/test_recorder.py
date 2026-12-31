"""Run: python -m pytest tests -q   (faster in parallel parts: -k "replay" / -k "not replay")

Uses a simulated game but the real program and the real FFmpeg.
Set LUA and FFMPEG if they are not found.
"""
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "helper")]
from build import build  # noqa: E402
from recorder import (GB, Governor, Job, Link, LoadMeter, Settings, load_measured,  # noqa: E402
                      recommend_parallel, save_measured, write_text)

EXT = ROOT / "mod/lua/ge/extensions/videoRekorder.lua"
LUA = Path(os.environ.get("LUA") or shutil.which("lua") or r"C:\Program Files\edb\pem\httpd\apache\bin\lua.exe")
FFMPEG = Path(os.environ.get("FFMPEG") or shutil.which("ffmpeg")
              or Path(os.environ["LOCALAPPDATA"]) / "Programs/YouTubeZuMP3/_internal/bin/ffmpeg.exe")
pytestmark = pytest.mark.skipif(not (LUA.exists() and FFMPEG.exists()), reason="lua or ffmpeg missing")
W, H = 320, 180


@pytest.fixture(scope="session")
def templates(tmp_path_factory):
    folder = tmp_path_factory.mktemp("templates")
    for i in range(256):
        # brightness encodes the video frame number
        image = Image.new("RGBA", (W, H), (i // 2 + 20,) * 3 + (255,))
        image.save(folder / f"{i:03d}.png")
        image.convert("RGB").save(folder / f"{i:03d}.jpg", quality=95)
    Image.new("RGBA", (W, H), (252, 252, 252, 255)).save(folder / "white.png")
    Image.new("RGBA", (W // 2, H // 2), (20, 20, 20, 255)).save(folder / "small.png")
    return folder


def decode(video):
    raw = subprocess.run([str(FFMPEG), "-v", "error", "-i", str(video), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).mean((1, 2))


class Game:
    def __init__(self, tmp_path, templates, scenario, length):
        self.base = build(tmp_path / "package with space", python=False)
        self.user = tmp_path / "current"
        (self.user / "mods").mkdir(parents=True)
        (self.user / "beamng.log").write_text("x")
        (self.user / "mods/videoRekorderDiag.zip").write_text("old")
        self.exe = tmp_path / f"vrgame{os.getpid()}_{abs(hash(tmp_path)) % 10000}.exe"
        shutil.copy(LUA, self.exe)
        for dll in LUA.parent.glob("lua*.dll"):
            shutil.copy(dll, tmp_path)
        self.link = Link(self.base, self.user)
        self.link.install()
        self.process = subprocess.Popen(
            [str(self.exe), str(ROOT / "tests/fake_game.lua"), str(EXT), self.user.as_posix(),
             templates.as_posix(), scenario, str(length)], stderr=subprocess.PIPE)

    def job(self, folder=None, **settings):
        values = dict(width=W, height=H, start="0", encoder="libx264", quality=16)
        return Job(self.link, FFMPEG, Settings(**{**values, **settings}), folder, self.exe.stem + "*", 50)

    def end(self):
        """Stops the simulated game and returns what it says about its final state."""
        (self.user / "stop.txt").write_text("1")
        _, err = self.process.communicate(timeout=10)
        assert not err, err.decode()
        return (self.user / "end.txt").read_text()


@pytest.fixture
def start(tmp_path, templates, monkeypatch):
    monkeypatch.setattr(Job, "free", lambda self: 50 * GB)  # independent of this computer
    games = []

    def factory(scenario, length):
        games.append(Game(tmp_path, templates, scenario, length))
        return games[-1]
    yield factory
    for game in games:
        game.process.kill()
        game.link.close()


def finish(job):
    job.start()
    job.join(50)
    assert not job.is_alive()
    log = (job.report / "log.txt")
    text = log.read_text() if log.exists() else ""
    print(text, (job.report / "programm.txt").read_text(encoding="utf-8"))
    return text


@pytest.mark.parametrize("scenario,method", [
    ("normal", "view"), ("slow", "view"), ("stayopen", "view"),
    ("movelate", "view"), ("lag", "view"), ("bright", "main"), ("noview", "main"),
    ("engine", "engine"), ("enginesmall", "engine"), ("enginegpu", "view")])
def test_whole_replay(scenario, method, start):
    game = start(scenario, 3.0)
    job = game.job(preset="Ultra", detail="high")
    log = finish(job)
    assert job.error is None and job.result, job.message
    levels = decode(job.result)
    # length minus the first reachable position 0.0265 s; the last image may be missing
    assert 176 <= len(levels) == job.done <= 178
    # every image shows its own moment: right order, none missing, none repeated
    shift = 1 if scenario == "movelate" else 0  # the whole video starts one image later
    expected = np.minimum(np.arange(len(levels)) + shift, 178) // 2 + 20
    late = np.abs(levels - expected)
    if scenario == "lag":
        late = late[25:]  # the delay has to be noticed first
    assert late.max() <= 2
    assert f"method {method}, format png" in log
    end = game.end()
    assert "ui=true,true diag=nil view=nil speed=1" in end
    # graphics were raised for the recording and are as before afterwards
    if method == "view":
        assert "during=Ultra4" in end
        assert "largest time error 0.00" in log or scenario in ("lag", "engine")
    assert "after=Low1 lod=1.5,0.75,1 display=1920 1080 limit=true" in end
    assert int(end.split("events=")[1].split(",")[1].split()[0]) == 0  # other mods were left alone
    assert not (game.user / "videoRekorder/restore.txt").exists()
    assert not list((game.user / "videoRekorder").glob("job*"))  # temporary files are gone
    assert not (game.user / "mods/videoRekorderDiag.zip").exists()


def test_camera_gets_the_replay_time(start):
    """In spite of uneven frame times: 3 s of replay are 3 s for the camera."""
    game = start("slow", 3.0)
    finish(game.job())
    end = game.end()
    total = float(end.split("camera=")[1].split()[0])
    assert total > 2.9  # the rest is the constant step while the picture settles and real time before


def test_number_of_images_at_once_changes_while_recording(start, monkeypatch):
    game = start("engineslow", 4.0)
    job = game.job(max_parallel=7)
    monkeypatch.setattr(job, "balance", lambda now: write_text(
        job.dir / "parallel.txt", "5;" if 40 < job.done < 200 else "1;"))
    log = finish(job)
    assert job.method == "engine" and job.error is None
    levels = decode(job.result)
    assert np.abs(levels - np.minimum(np.arange(len(levels)), 255) // 2 - 20)[:250].max() <= 2
    assert "most at once 5" in log


def test_jpg_images(start):
    game = start("engine", 2.0)
    job = game.job(image_format="jpg", max_parallel=3, always_max=True)
    log = finish(job)
    assert "method engine, format jpg" in log and job.error is None
    assert len(decode(job.result)) == job.done >= 116


def test_crash_while_trying_parallel_saving(start, templates):
    game = start("enginecrash", 3.0)
    job = game.job()
    finish(job)
    assert "abgestürzt" in job.message and job.result is None
    # after a restart of the game the same way is not tried again
    game.process = subprocess.Popen(
        [str(game.exe), str(ROOT / "tests/fake_game.lua"), str(EXT), game.user.as_posix(),
         templates.as_posix(), "engine", "3.0"], stderr=subprocess.PIPE)
    second = game.job()
    second.id += "b"
    second.dir, second.report = game.link.root / second.id, game.base / "ergebnisse" / second.id
    second.frames, second.packs, second.videos = (second.dir / n for n in ("frames", "pack", "video"))
    assert "method view" in finish(second) and second.result


def test_replay_from_the_queue_is_opened(start):
    game = start("enginemenu", 3.0)
    source = EXT.read_text(encoding="utf-8")
    assert "now() - t0 < 10 do" in source
    job = game.job(replay="replays/other race.rpl", camera="chase", start="1")
    log = finish(job)
    assert job.error is None and "other race" in job.result.name, job.message
    assert "camera wanted=chase active=chase" in log
    assert abs(decode(job.result)[0] - (20 + (1 - 0.0265) * 60 // 2)) <= 1.5


def simulate(governor, speeds, seconds, cpu=lambda level, t: 50, free=lambda t: 4 * GB):
    """speeds: images per second for 1, 2, 3 ... at once."""
    done, levels = 0.0, []
    for t in range(seconds):
        level = governor.level
        done += speeds[level - 1]
        governor.update(float(t), int(done), cpu(level, t), free(t))
        levels.append(governor.level)
    return levels


def test_governor_uses_what_the_computer_can_do():
    assert simulate(Governor(), (1, 2, 3), 120)[-1] == 3
    # three are no faster than two: stays at two apart from short attempts
    levels = simulate(Governor(), (1, 2, 2), 600)
    assert levels.count(2) > 400 and 3 in levels and levels[-1] in (2, 3)
    assert set(simulate(Governor(), (1, 2, 3), 200, cpu=lambda level, t: 98)) == {1}
    # another program needs memory in the middle of the recording
    levels = simulate(Governor(), (1, 2, 3), 400, free=lambda t: 0.2 * GB if 150 < t < 200 else 4 * GB)
    assert levels[149] == 3 and levels[199] == 1 and levels[-1] == 3
    assert set(simulate(Governor(2, True), (1, 2, 3), 100)) == {2}
    # goes beyond three, but never above the chosen maximum
    eight = [1, 2, 3, 4, 5, 6, 7, 8]
    assert max(simulate(Governor(6), eight, 400)) == 6
    governor = Governor(8)
    levels = simulate(governor, [1, 2, 3, 4, 4, 4, 4, 4], 400)
    assert max(levels) == 5 and levels.count(4) > 200 and governor.best == 4


def test_recommendation(tmp_path):
    qhd = (2560, 1440)
    assert recommend_parallel(8, 3 * GB, *qhd) == 4      # the test laptop
    assert recommend_parallel(4, 3 * GB, *qhd) == 2
    assert recommend_parallel(16, 16 * GB, *qhd) == 12
    assert recommend_parallel(16, 1 * GB, *qhd) < 4      # memory is the limit
    assert recommend_parallel(8, 0, *qhd) == 1
    file = tmp_path / "leistung.json"
    assert load_measured(file, *qhd) is None
    save_measured(file, *qhd, 5)
    save_measured(file, 1920, 1080, 7)
    assert load_measured(file, *qhd) == 5 and load_measured(file, 1920, 1080) == 7
    file.write_text("[broken")
    assert load_measured(file, *qhd) is None


def test_load_meter():
    meter = LoadMeter()
    time.sleep(0.3)
    assert 0 <= meter.cpu() <= 100 and 0.01 * GB < meter.free_memory() < 4096 * GB


def test_start_and_stop_by_hand(start):
    game = start("slow", 60.0)
    time.sleep(1)
    assert game.link.game()["state"] == "playback"  # an open replay does not start anything
    assert not list((game.user / "videoRekorder").glob("job*"))
    job = game.job(start="1.5")
    job.start()
    while job.done < 30:
        time.sleep(0.05)
        assert job.is_alive()
    job.stop()
    job.join(20)
    levels = decode(job.result)
    assert 30 <= len(levels) == job.done < 200
    assert abs(levels[0] - ((1.5 - 0.0265) * 60 // 2 + 20)) <= 1.5
    assert game.process.poll() is None
    # a second recording works without restarting anything
    time.sleep(1)
    second = game.job(max_seconds=0.5, start="current", substeps=2)
    finish(second)
    assert len(decode(second.result)) == 30


def test_packed_images_are_identical(start, tmp_path):
    game = start("normal", 3.0)
    job = game.job()
    folder = tmp_path / "x"
    job.frames = job.packs = folder
    job.report = folder
    folder.mkdir()
    pixels = np.random.default_rng(1).integers(0, 256, (5, H, W, 3), np.uint8)
    for i, p in enumerate(pixels):
        Image.fromarray(p).save(folder / f"frame_{i:06d}.png")
    job.pack(0, 5)
    assert not list(folder.glob("*.png"))
    raw = subprocess.run([str(FFMPEG), "-v", "error", "-i", str(folder / "000000_5.mkv"), "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    assert raw == pixels.tobytes()


def test_game_crash_keeps_partial_video(start):
    game = start("crash", 30.0)
    job = game.job()
    finish(job)
    assert job.message == "BeamNG wurde beendet oder ist abgestürzt."
    assert 180 <= len(decode(job.result)) <= 201


def test_interrupted_recording_can_be_finished(start, monkeypatch):
    game = start("normal", 3.0)
    job = game.job()
    monkeypatch.setattr(job, "join_parts", lambda: 1 / 0)
    finish(job)
    assert job.error and [job.dir] == game.link.unfinished()
    # as if the program had stopped before the second part was in the video
    (job.videos / "000050_50.mp4").unlink()
    again = game.job(folder=job.dir)
    finish(again)
    assert again.error is None
    assert len(decode(again.result)) == job.done and not again.dir.exists()


def test_slow_encoder_does_not_fill_the_disk(start, monkeypatch):
    game = start("normal", 4.0)
    job = game.job()
    job.max_pending = 60
    most = 0
    pack = job.pack

    def slow(*args):
        nonlocal most
        time.sleep(0.8)
        most = max(most, len(list(job.frames.iterdir())))
        pack(*args)
    monkeypatch.setattr(job, "pack", slow)
    log = finish(job)
    levels = decode(job.result)
    assert most <= 112 and "waited for encoder 0 times" not in log
    assert np.abs(levels - (np.arange(len(levels)) // 2 + 20)).max() <= 2


def test_mod_gives_everything_back_when_program_disappears(tmp_path, templates):
    job = tmp_path / "videoRekorder/job_1"
    (job / "frames").mkdir(parents=True)
    (tmp_path / "videoRekorder/heartbeat.txt").write_text("1")
    (tmp_path / "videoRekorder/job.txt").write_text(
        f"id=job_1\nfps=60\nwidth={W}\nheight={H}\npreset=Ultra\nmaxPending=20\ncomplete=1\n")
    (job / "method.txt").write_text("view;")
    source = EXT.read_text(encoding="utf-8").replace("HEARTBEAT_TIMEOUT = 60", "HEARTBEAT_TIMEOUT = 9")
    short = tmp_path / "short.lua"
    short.write_text(source, encoding="utf-8")
    game = subprocess.Popen([str(LUA), str(ROOT / "tests/fake_game.lua"), str(short), tmp_path.as_posix(),
                             templates.as_posix(), "normal", "100"])
    try:
        time.sleep(13)
        (tmp_path / "stop.txt").write_text("1")
        assert game.wait(10) == 0
    finally:
        game.kill()
    assert "helper program is gone" in (job / "status.txt").read_text()
    end = (tmp_path / "end.txt").read_text()
    assert "ui=true,true" in end and "during=Ultra4" in end and "after=Low1" in end


def test_settings_come_back_after_a_crash(tmp_path, templates):
    (tmp_path / "videoRekorder").mkdir()
    restore = tmp_path / "videoRekorder/restore.txt"
    restore.write_text("SGraphicShaderQuality=sLow\nG=n1\nV$pref::TS::detailAdjust=n1.5\nend\n")
    game = subprocess.Popen([str(LUA), str(ROOT / "tests/fake_game.lua"), str(EXT), tmp_path.as_posix(),
                             templates.as_posix(), "restore", "100"])
    time.sleep(5)
    (tmp_path / "stop.txt").write_text("1")
    assert game.wait(10) == 0
    assert "after=Low1" in (tmp_path / "end.txt").read_text()
    assert not restore.exists()


def test_window(tmp_path):
    """The packaged program starts with its own Python and shows a usable window."""
    package = build(tmp_path / "p ä", FFMPEG)
    with zipfile.ZipFile(package / "videoRekorder.zip") as z:
        assert set(z.namelist()) == {"lua/ge/extensions/videoRekorder.lua", "scripts/videoRekorder/modScript.lua"}
    user = tmp_path / "local/BeamNG/BeamNG.drive/current"
    (user / "mods").mkdir(parents=True)
    (user / "beamng.log").write_text("x")
    (user / "replays").mkdir()
    (user / "replays/old race.rpl").write_text("x")
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import videorekorder as v, recorder, updater, time\n"
        "updater.find_update = lambda: updater.Release('9.0', 'Neu:\\n- alles', '', 5, '')\n"
        "recorder.game_running = lambda name='': True\n"
        "assert v.parse_time('1:30') == 90 and v.format_time(3725) == '1:02:05'\n"
        "w = v.Window(); end = time.time() + 12\n"
        "while time.time() < end and w.encoders is None: w.update(); time.sleep(.05)\n"
        "(w.link.root / 'info.txt').write_text('presets=Low|9,Ultra|9\\n')\n"
        "(w.link.root / 'game.txt').write_text('version=5;state=playback;position=5.0;total=90.0;paused=true;camera=chase;replay=replays/b.rpl;end')\n"
        "end = time.time() + 1.5\n"
        "while time.time() < end: w.update(); time.sleep(.05)\n"
        "assert w.update_window and not w.update_window.on_skip() and not w.update_window\n"
        "assert v.updater.Choice(v.UPDATES).skip == '9.0'\n"
        "w.on_add(); assert w.queue[0].start == '5.0' and w.queue[0].camera == 'chase', w.queue\n"
        "assert w.queue[0].replay == 'replays/b.rpl' and v.Window.load_queue() == w.queue\n"
        "assert 'old race' in w.replay.options, w.replay.options\n"
        "w.list.selection_set(0); w.on_remove(); assert not w.queue\n"
        "assert 'Empfehlung' in w.advice.get(), w.advice.get()\n"
        "w.maximum.set('9'); assert w.read_inputs().max_parallel == 9\n"
        "s = w.read_inputs(); print(s, w.game_text.get().encode('ascii','replace'), str(w.start_button['state']))\n"
        "w.shutdown()\n")
    r = subprocess.run([str(package / "python/python.exe"), "-I", "-c", code, str(package / "programm")],
                       env={**os.environ, "LOCALAPPDATA": str(tmp_path / "local")}, capture_output=True, text=True, timeout=50)
    print(r.stdout, r.stderr)
    assert r.returncode == 0, r.stderr
    assert "width=2560, height=1440, fps=60" in r.stdout and "preset='Ultra'" in r.stdout
    assert "Bereit: b   0:00:05 / 0:01:30" in r.stdout and "normal" in r.stdout
    assert (user / "mods/videoRekorder.zip").exists()
