"""Looks for new releases on GitHub, downloads the installer and starts it.

Downloads use the curl.exe that belongs to Windows. Nothing is started unless it has exactly
the SHA-256 checksum that GitHub reports for the file.
"""
import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

VERSION = "0.02-beta"
REPOSITORY = "Bytegaming187/BeamNG-Video-Recorder"
RELEASES = f"https://api.github.com/repos/{REPOSITORY}/releases?per_page=20"
DOWNLOADS = f"https://github.com/{REPOSITORY}/releases/download/"
SETUP_NAME = re.compile(r"BeamNG-Video-Recorder-Setup-[\w.-]+\.exe")
CURL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class UpdateError(Exception):
    pass


@dataclass
class Release:
    version: str
    notes: str
    url: str
    size: int
    sha256: str


def parse_version(text):
    """Comparable form of "v0.01-beta", "0.2" or "1.0.3", None for anything else.

    The second number counts like decimals: 0.01 < 0.02 < 0.1 = 0.10 < 0.15 < 1.0.
    A beta is older than the finished version with the same number.
    """
    match = re.fullmatch(r"v?(\d+)\.(\d{1,2})(?:\.(\d+))?(-beta)?", text or "", re.I)
    if not match:
        return None
    return int(match[1]), int(match[2].ljust(2, "0")), int(match[3] or 0), 0 if match[4] else 1


def label(version=VERSION):
    """How the version is shown: v0.01 BETA"""
    return "v" + version.replace("-beta", " BETA")


def newest(releases, current=VERSION, downloads=DOWNLOADS):
    """The newest release above the current version that has a verifiable installer.

    Prereleases are only offered to those who already use a beta.
    """
    beta = parse_version(current)[3] == 0
    best = None
    for entry in releases:
        version = parse_version(entry.get("tag_name"))
        if not version or entry.get("draft") or (entry.get("prerelease") and not beta):
            continue
        if version <= parse_version(best.version if best else current):
            continue
        for asset in entry.get("assets", []):
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", asset.get("digest") or "")
            url = asset.get("browser_download_url", "")
            if SETUP_NAME.fullmatch(asset.get("name", "")) and digest and url.startswith(downloads):
                best = Release(entry["tag_name"].lower().lstrip("v"), entry.get("body") or "", url, asset["size"], digest[1])
                break
    return best


def curl(*args):
    return [str(CURL), "--fail", "--silent", "--show-error", "--location", "--connect-timeout", "10",
            "--user-agent", "BeamNG-Video-Recorder", *map(str, args)]


def find_update(current=VERSION, url=RELEASES, downloads=DOWNLOADS):
    try:
        r = subprocess.run(curl("--max-time", 20, url), capture_output=True, creationflags=QUIET)
        if r.returncode:
            raise UpdateError("GitHub ist gerade nicht erreichbar.")
        return newest(json.loads(r.stdout), current, downloads)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        raise UpdateError("Die Antwort von GitHub war nicht lesbar.") from e


def download(release, progress=lambda share: None, cancelled=lambda: False, folder=None):
    """Returns the path of the checked installer."""
    folder = Path(folder or tempfile.mkdtemp(prefix="BeamNG-Video-Recorder-"))
    target = folder / f"BeamNG-Video-Recorder-Setup-{release.version}.exe"
    partial = target.with_suffix(".part")
    try:
        process = subprocess.Popen(curl("--speed-limit", 1000, "--speed-time", 30, "--output", partial, release.url),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET)
    except OSError as e:
        raise UpdateError("Der Download konnte nicht gestartet werden.") from e
    try:
        while process.poll() is None:
            if cancelled():
                raise UpdateError("Abgebrochen.")
            if partial.exists():
                progress(min(1, partial.stat().st_size / max(1, release.size)))
            try:
                process.wait(0.2)
            except subprocess.TimeoutExpired:
                pass
        if process.returncode:
            raise UpdateError("Der Download ist fehlgeschlagen. Bitte später noch einmal versuchen.")
        if hashlib.sha256(partial.read_bytes()).hexdigest() != release.sha256:
            raise UpdateError("Die Datei ist beschädigt angekommen und wurde gelöscht.")
        os.replace(partial, target)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        partial.unlink(missing_ok=True)
    return target


def start_installer(path, base):
    """The installer waits until this program has ended, then updates its folder and starts it again."""
    subprocess.Popen([str(path), "/update", f"/dir={base}", f"/wait={os.getpid()}"], cwd=str(Path(path).parent))


class Choice:
    """What the user decided about updates, stored next to the program."""
    def __init__(self, path):
        self.path = Path(path)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            self.check, self.skip = bool(data.get("check", True)), str(data.get("skip", ""))
        except (OSError, ValueError, AttributeError):
            self.check, self.skip = True, ""

    def save(self):
        self.path.write_text(json.dumps({"check": self.check, "skip": self.skip}), encoding="utf-8")
