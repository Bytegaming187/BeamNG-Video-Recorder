"""Run: python -m pytest diag/tests -q   (needs lua and Windows; set LUA to the lua.exe path)"""
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from build_diag import build  # noqa: E402

EXT = ROOT / "diag/mod/lua/ge/extensions/videoRekorderDiag.lua"
LUA = os.environ.get("LUA") or shutil.which("lua") or r"C:\Program Files\edb\pem\httpd\apache\bin\lua.exe"
needs_lua = pytest.mark.skipif(not Path(LUA).exists(), reason="no lua found")


def run(scenario, tmp_path):
    r = subprocess.run(
        [LUA, str(ROOT / "diag/tests/fake_game.lua"), str(EXT), tmp_path.as_posix(), scenario],
        capture_output=True, timeout=50,
    )
    text = r.stdout.decode("utf-8", "replace")
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    assert "JOB ERROR" not in text, text
    return text


@needs_lua
@pytest.mark.parametrize("scenario,mode", [("normal", "fraction"), ("seconds", "seconds"), ("noimgui", "fraction")])
def test_full_run(scenario, mode, tmp_path):
    text = run(scenario, tmp_path)
    assert "TEST FINISHED" in text
    assert text.count("TEST FINISHED") == 1
    assert f"SEEK mode={mode} hit=true" in text
    assert "usable method: createScreenshot" in text
    assert "width=2560" in text and "height=1440" in text
    names = [p.name for p in tmp_path.iterdir()]
    assert sum("__seek_" in n for n in names) == 10
    assert sum("__slow_" in n for n in names) == 10
    assert any("gamesrc" in n for n in names)
    csv = next(p for p in tmp_path.iterdir() if p.name.endswith("samples.csv")).read_text().splitlines()
    assert {len(line.split(",")) for line in csv} == {12}
    report = next(p for p in tmp_path.iterdir() if p.name.endswith("report.txt")).read_text()
    assert "TEST FINISHED" in report


@needs_lua
@pytest.mark.parametrize("scenario,expected", [
    ("noseek", "TEST FINISHED"),
    ("nocapture", "usable method: none"),
    ("closed", "TEST FAILED: replay was closed"),
    ("noreplay", "core_replay not found"),
    ("noio", "TEST FINISHED"),
])
def test_degraded(scenario, expected, tmp_path):
    assert expected in run(scenario, tmp_path)
    assert any(p.name.endswith("report.txt") for p in tmp_path.iterdir())


@needs_lua
def test_crash_marker_skips_method(tmp_path):
    (tmp_path / "videoRekorderDiag__attempt_createScreenshot.txt").write_text("running")
    text = run("normal", tmp_path)
    assert "createScreenshot SKIPPED" in text and "TEST FINISHED" in text


def test_build(tmp_path):
    share = tmp_path / "share"
    with zipfile.ZipFile(build(share)) as z:
        assert set(z.namelist()) == {
            "lua/ge/extensions/videoRekorderDiag.lua", "scripts/videoRekorderDiag/modScript.lua"}
    assert (share / "videorekorder.ps1").read_bytes().isascii()
    assert (share / "BeamNG-Diagnose.cmd").exists()


def wait_for(cond, seconds=25):
    end = time.monotonic() + seconds
    while not cond():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.1)


@pytest.mark.parametrize("ending,expected", [
    ("[1] TEST FINISHED", "FERTIG"),
    ("[1] TEST FAILED: replay too short", "replay too short"),
    (None, "waehrend des Tests beendet"),
])
def test_program_next_to_running_game(ending, expected, tmp_path):
    share = tmp_path / "share with space"
    build(share)
    # LOCALAPPDATA points to a fake profile, so the real user folder is never touched
    local = tmp_path / "local"
    old = local / "BeamNG.drive" / "0.32"
    new = local / "BeamNG" / "BeamNG.drive" / "current"
    for i, d in enumerate((old, new)):
        d.mkdir(parents=True)
        (d / "beamng.log").write_text("x")
        os.utime(d / "beamng.log", (1_700_000_000 + i * 1000,) * 2)
    # a finished report from an earlier session must be ignored
    stale = new / "videoRekorderDiag/old/report.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("TEST FINISHED")
    os.utime(stale, (1_700_000_000,) * 2)

    game_exe = tmp_path / f"vrfake{os.getpid()}.exe"
    shutil.copy(Path(os.environ["SystemRoot"]) / "System32/PING.EXE", game_exe)
    game = subprocess.Popen([str(game_exe), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL)
    out = tmp_path / "out.txt"
    try:
        with out.open("wb") as f:
            program = subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(share / "videorekorder.ps1"),
                 "-ProcessName", game_exe.stem, "-HintSeconds", "1", "-TimeoutMinutes", "1"],
                env={**os.environ, "LOCALAPPDATA": str(local)}, stdin=subprocess.DEVNULL, stdout=f, stderr=f)
        seen = lambda text: text in out.read_text("cp850", errors="replace")  # noqa: E731
        try:
            wait_for(lambda: seen("noch nicht geladen"))
            assert (new / "mods/videoRekorderDiag.zip").exists() and not (old / "mods").exists()
            run_dir = new / "videoRekorderDiag/run"
            run_dir.mkdir()
            # keep the report open like the game might do
            with (run_dir / "report.txt").open("a") as report:
                report.write("[1] DIAG version 1\n")
                report.flush()
                wait_for(lambda: seen("Mod ist aktiv"))
                report.write("[1] REPLAY state {}\n")
                report.flush()
                wait_for(lambda: seen("Test laeuft"))
                if ending:
                    report.write(ending + "\n")
                    report.flush()
                else:
                    game.kill()
                    game.wait()
            assert program.wait(25) == 0
        finally:
            program.kill()
    finally:
        game.kill()
        game.wait()
    assert seen(expected), out.read_text("cp850")
    result = next((share / "ergebnisse").iterdir())
    assert (result / "videoRekorderDiag/run/report.txt").exists()
    assert (result / "beamng.log").exists()
    assert "GPU" in (result / "pc.txt").read_text(encoding="utf-8-sig")
