"""Writes one readable .log file when something went wrong.

It contains what is needed to find the reason, and nothing that says who the user is:
names of the user, the computer and private folders are replaced.
"""
import getpass
import os
import platform
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# text in the logs: explanation for the user
KNOWN = [
    (r"out of memory|E_OUTOFMEMORY|not enough memory|bad_alloc",
     "Der Arbeitsspeicher oder Grafikspeicher war voll. Andere Programme schließen, eine niedrigere Auflösung oder "
     "„Maximum gleichzeitig“ kleiner wählen."),
    (r"DXGI_ERROR_DEVICE|device (was )?(removed|lost|hung)|DEVICE_REMOVED|DEVICE_HUNG",
     "Der Grafiktreiber ist ausgefallen. Treiber aktualisieren, Übertaktung ausschalten, Grafikstufe verringern."),
    (r"Fatal-ISV|Fatal Assert|\|E\|assert\|", "BeamNG hat sich wegen eines internen Fehlers selbst beendet (siehe „assert“ unten)."),
    (r"No space left|not enough space|disk full", "Die Festplatte war voll."),
    (r"OpenEncodeSessionEx failed|No capable devices|Cannot load nvcuda",
     "Der Encoder der Grafikkarte war nicht verfügbar. Einen Encoder mit „Prozessor“ wählen oder den Treiber aktualisieren."),
]


def read(path, limit=8_000_000):
    """The end of a text file, also while another program writes it."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - limit))
            return f.read().decode("utf-8", "replace").replace("\r", "")
    except OSError:
        return ""


def anonymous(text):
    """Replaces everything that identifies the user or the computer."""
    text = re.sub(r"(?i)([a-z]:[\\/]+Users[\\/]+)[^\\/\r\n\"'|<>:*?]+", r"\1<Benutzer>", text)
    text = re.sub(r"(?<![\w\\])\\\\[\w.$-]+\\[^\\\s]+", r"\\\\<Netzlaufwerk>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "<E-Mail>", text)
    text = re.sub(r"\b7656119\d{10}\b", "<Steam-ID>", text)
    for name, word in ((os.environ.get("USERNAME") or getpass.getuser(), "<Benutzer>"),
                       (os.environ.get("COMPUTERNAME", ""), "<PC>")):
        if len(name) > 2:
            text = re.sub(rf"(?i)(?<!\w){re.escape(name)}(?!\w)", word, text)
    return text


def computer():
    lines = [f"Windows: {platform.platform()}", f"Prozessor-Threads: {os.cpu_count()}"]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            lines.append("Prozessor: " + winreg.QueryValueEx(key, "ProcessorNameString")[0].strip())
    except OSError:
        pass
    return lines


def windows_events(since):
    """What Windows itself noted about a crash of the game: which file and which error."""
    minutes = max(5, int((time.time() - since) / 60) + 5)
    query = ("*[System[Provider[@Name='Application Error' or @Name='Application Hang' or @Name='Windows Error Reporting']"
             f" and TimeCreated[timediff(@SystemTime) <= {minutes * 60000}]]]")
    try:
        r = subprocess.run(["wevtutil", "qe", "Application", f"/q:{query}", "/f:text", "/rd:true", "/c:20"],
                           capture_output=True, creationflags=QUIET, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    text = r.stdout.decode("mbcs" if os.name == "nt" else "utf-8", "replace").replace("\r", "")
    events = [e.strip() for e in re.split(r"(?m)^Event\[\d+\]:?\s*$", text) if "beamng" in e.lower()]
    return "\n\n".join(events[:3])


def game_log(text):
    """Start, errors without repetition and the end of beamng.log."""
    lines = text.split("\n")
    about = [line for line in lines[:3000] if re.search(
        r"Log started|Physical memory|  GPU \d+:|Dedicated VRAM|Using GPU|Graphics API", line)]
    counted = {}
    for line in lines:
        match = re.match(r"\s*[\d.]+\|E\|(.*)", line)
        if match:
            counted[match[1]] = counted.get(match[1], 0) + 1
    errors = [f"{n}x {line}" for line, n in counted.items()][-40:]
    return about, errors, [line[:400] for line in lines[-120:]]


def crash_files(user, since):
    """The reports that the game itself writes stay where they are, only their names are listed."""
    found = []
    for path in (Path(user) / "temp/crashReports").rglob("*"):
        try:
            if path.is_file() and path.stat().st_mtime >= since:
                found.append(f"{path} ({path.stat().st_size / 1024:.0f} KB)")
        except OSError:
            pass
    return found


def section(title, lines):
    text = lines if isinstance(lines, str) else "\n".join(lines)
    return f"\n===== {title} =====\n{text.strip() or '(nichts vorhanden)'}\n"


def explain(text):
    return [hint for pattern, hint in KNOWN if re.search(pattern, text, re.I)]


def compose(reason, parts, searched):
    import recorder
    import updater
    hints = explain(searched) or ["Keine bekannte Ursache gefunden. Die Abschnitte unten helfen bei der Suche."]
    text = ("BeamNG Video Recorder - Absturzbericht\n"
            f"Zeit: {datetime.now():%d.%m.%Y %H:%M:%S}\n"
            f"Programm: {updater.label()} (Mod-Version {recorder.MOD_VERSION})\n"
            f"Was ist passiert: {reason}\n"
            + section("Mögliche Ursache", hints) + section("Computer", computer())
            + "".join(section(title, lines) for title, lines in parts))
    return anonymous(text)


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8-sig")
    return path


def write_job_report(job):
    """Report about a recording. Never raises, a report must not cause the next problem."""
    try:
        beamng = read(job.link.user / "beamng.log")
        about, errors, ending = game_log(beamng)
        events = windows_events(job.began)
        program, mod = read(job.report / "programm.txt"), read(job.report / "log.txt")
        ffmpeg = [line for name in sorted(job.report.glob("ffmpeg_*.txt")) for line in
                  (f"--- {name.name}", *read(name).split("\n")[-12:])] if job.error else []
        reason = job.error or job.trouble
        trace = ("".join(traceback.format_exception(type(job.failure), job.failure, job.failure.__traceback__))
                 if job.failure else "")
        parts = [("Aufnahme", [f"Schritt: {job.stage}   Weg: {job.method or '-'}   Format: {job.format}",
                               f"Bilder: {job.done} von {job.total}, verarbeitet {job.packed}, im Video {job.encoded}",
                               f"Video gerettet: {'ja' if job.result else 'nein'}",
                               f"Gleichzeitig: {job.governor.level} von höchstens {job.max_parallel}",
                               f"Freier Arbeitsspeicher: {job.meter.free_memory() / 2 ** 30:.1f} GB   "
                               f"Freier Speicherplatz: {job.free() / 2 ** 30:.1f} GB", f"Einstellungen: {job.settings}"]),
                 ("Programm", program.split("\n")[-60:]), ("Fehler im Programm", trace), ("Mod", mod.split("\n")[-80:]),
                 ("FFmpeg", ffmpeg), ("Meldung von Windows", events),
                 ("Absturzdateien von BeamNG", crash_files(job.link.user, job.began)),
                 ("BeamNG: Version und Grafik", about), ("BeamNG: Fehler (zusammengefasst)", errors),
                 ("BeamNG: Ende des Logs", ending)]
        searched = "\n".join([reason, trace, events, "\n".join(ffmpeg), "\n".join(ending), "\n".join(
            e for e in errors if "assert" in e.lower() or "memory" in e.lower() or "device" in e.lower())])
        return save(job.report / f"Absturzbericht_{job.id[4:]}.log", compose(reason, parts, searched))
    except Exception as e:
        try:
            job.log(f"report: {e!r}")
        except OSError:
            pass
        return None


def write_program_report(base, error):
    """Report about an unexpected error of this program itself. error: (type, value, traceback)"""
    try:
        trace = "".join(traceback.format_exception(*error))
        text = compose(f"Unerwarteter Fehler im Programm: {error[1]}", [("Fehler", trace), ("Python", sys.version)], trace)
        return save(Path(base) / "ergebnisse" / f"Absturzbericht_Programm_{datetime.now():%Y%m%d_%H%M%S}.log", text)
    except Exception:
        return None
