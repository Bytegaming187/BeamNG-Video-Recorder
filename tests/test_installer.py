"""Run: python -m pytest tests/test_installer.py -q

Builds real installers and uses them in a temporary folder. Downloads come from a local server.
Nothing gets registered in Windows and no shortcut is created outside the temporary folder.
"""
import functools
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "helper"), str(ROOT / "tests")]
import updater  # noqa: E402
from build_installer import build_installer, sha256  # noqa: E402
from test_recorder import FFMPEG  # noqa: E402

pytestmark = pytest.mark.skipif(not FFMPEG.exists(), reason="ffmpeg missing")


def release(tag, prerelease=False, sha="a" * 64, name=None, url=None, **more):
    name = name or f"BeamNG-Video-Recorder-Setup-{tag.lstrip('v')}.exe"
    return {"tag_name": tag, "prerelease": prerelease, "body": "news", "assets": [
        {"name": name, "size": 5, "digest": f"sha256:{sha}", "browser_download_url": url or updater.DOWNLOADS + f"{tag}/{name}"}], **more}


def test_which_version_is_offered():
    order = ["0.01-beta", "0.01", "v0.02-beta", "0.1", "0.15", "0.15.1", "1.0-beta", "1.0"]
    numbers = [updater.parse_version(v) for v in order]
    assert numbers == sorted(set(numbers)) and updater.parse_version("0.1") == updater.parse_version("0.10")
    assert updater.parse_version("latest") is None and updater.label("0.01-beta") == "v0.01 BETA"

    def offered(releases, current):
        found = updater.newest(releases, current)
        return found and found.version
    both = [release("v0.03-beta", True), release("v0.02"), release("v0.01-beta", True)]
    assert offered(both, "0.01-beta") == "0.03-beta"    # beta users get betas
    assert offered(both, "0.01") == "0.02"              # others only finished versions
    assert offered(both, "0.03-beta") is None and offered([], "0.01") is None
    assert offered([release("v0.02", draft=True)], "0.01") is None
    # never without a checksum, from somewhere else or with another kind of file
    for bad in (release("v0.02", sha="x"), release("v0.02", url="https://example.com/a.exe"), release("v0.02", name="other.exe")):
        assert offered([bad], "0.01") is None


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    folder = tmp_path_factory.mktemp("www")
    hits = []

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            hits.append(self.path)
    http = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(folder)))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield folder, f"http://127.0.0.1:{http.server_port}/", hits
    http.shutdown()


def test_install_update_repair_remove(server, tmp_path):
    www, url, hits = server
    with zipfile.ZipFile(www / "ffmpeg.zip", "w") as z:
        z.write(FFMPEG, "ffmpeg-x/bin/ffmpeg.exe")
        z.writestr("ffmpeg-x/LICENSE", "GPL")
    ffmpeg = {"FfmpegVersion": "9.1", "FfmpegUrl": url + "ffmpeg.zip", "FfmpegZipSize": (www / "ffmpeg.zip").stat().st_size,
              "FfmpegZipSha": sha256(www / "ffmpeg.zip"), "FfmpegExeSha": sha256(FFMPEG)}
    first = build_installer(tmp_path / "a", "0.01-beta", ffmpeg)
    broken = build_installer(tmp_path / "b", "0.01-beta", {**ffmpeg, "FfmpegZipSha": "0" * 64})
    second = build_installer(www, "0.02-beta", ffmpeg)

    user = tmp_path / "local/BeamNG/BeamNG.drive/current"
    (user / "mods").mkdir(parents=True)
    (user / "beamng.log").write_text("x")
    (user / "mods/videoRekorder.zip").write_text("mod")
    env = {**os.environ, "LOCALAPPDATA": str(tmp_path / "local"), "TEMP": str(tmp_path), "TMP": str(tmp_path)}
    links = tmp_path / "links"
    log = tmp_path / "BeamNG-Video-Recorder-Setup.log"

    def run(exe, *args):
        log.unlink(missing_ok=True)
        code = subprocess.run([str(exe), "/silent", "/noregister", f"/links={links}", *args], env=env, timeout=80).returncode
        return code, log.read_text(encoding="utf-8") if log.exists() else ""

    # a folder with other files gets a folder of its own inside
    foreign = tmp_path / "Prögramme (x)"
    foreign.mkdir()
    (foreign / "python").mkdir()
    (foreign / "python/mine.txt").write_text("keep")
    base = foreign / "BeamNG Video Recorder"

    code, text = run(broken, f"/dir={foreign}")
    assert code == 1 and "FFmpeg" in text and not (base / "programm").exists() and not list(base.glob("ffmpeg*"))

    assert run(first, f"/dir={foreign}", "/packages=ffmpeg,desktop,updates") == (0, "")
    assert sha256(base / "ffmpeg.exe") == sha256(FFMPEG) and (base / "ffmpeg-LICENSE.txt").read_text() == "GPL"
    assert (base / "version.txt").read_text() == "0.01-beta" and json.loads((base / "updates.json").read_text())["check"]
    assert (links / "desktop/BeamNG Video Recorder.lnk").exists() and not (links / "startmenu").exists()
    assert not list(base.glob(".*")) and (foreign / "python/mine.txt").exists()

    # what belongs to the user
    (base / "videos").mkdir()
    (base / "videos/a.mp4").write_text("video")
    (base / "einstellungen.json").write_text("{}")

    # the program finds the new version, downloads it and the installer updates the folder
    api = [release("v0.02-beta", True, sha256(second), url=url + second.name)]
    api[0]["assets"][0]["size"] = second.stat().st_size
    (www / "releases.json").write_text(json.dumps(api))
    found = updater.find_update("0.01-beta", url + "releases.json", url)
    assert found.version == "0.02-beta"
    shares = []
    setup = updater.download(found, shares.append, folder=tmp_path)
    assert sha256(setup) == found.sha256
    downloads = hits_of(hits, "ffmpeg.zip")
    assert run(setup, f"/dir={base}", "/packages=ffmpeg,startmenu") == (0, "")
    assert (base / "version.txt").read_text() == "0.02-beta" and hits_of(hits, "ffmpeg.zip") == downloads   # not again
    assert (base / "videos/a.mp4").exists() and (base / "einstellungen.json").exists()
    assert not (links / "desktop/BeamNG Video Recorder.lnk").exists() and (links / "startmenu/BeamNG Video Recorder.lnk").exists()
    assert not json.loads((base / "updates.json").read_text())["check"]

    # a damaged download never survives
    found.sha256 = hashlib.sha256(b"other").hexdigest()
    with pytest.raises(updater.UpdateError):
        updater.download(found, folder=tmp_path / "links")
    assert not list((tmp_path / "links").glob("*.*"))

    # repair
    (base / "programm/recorder.py").write_text("broken")
    (base / "python/Lib/json/__init__.py").unlink()
    assert run(setup, f"/dir={base}", "/packages=ffmpeg,startmenu") == (0, "")
    assert (base / "programm/recorder.py").read_bytes() == (ROOT / "helper/recorder.py").read_bytes()

    # removal keeps videos and everything that is not ours
    assert run(base / "Uninstall.exe", "/uninstall")[0] == 0
    end = time.time() + 30
    while (base / "Uninstall.exe").exists() and time.time() < end:
        time.sleep(0.2)
    time.sleep(1)
    assert not log.exists(), log.read_text()
    assert [p.relative_to(base).as_posix() for p in base.rglob("*")] == ["videos", "videos/a.mp4"]
    assert not list(links.rglob("*.lnk")) and not (user / "mods/videoRekorder.zip").exists()
    assert (foreign / "python/mine.txt").exists()


def hits_of(hits, name):
    return sum(name in h for h in hits)
