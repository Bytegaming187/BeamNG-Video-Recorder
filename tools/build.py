"""Builds the package for the PC with BeamNG.

Usage: python tools/build.py [target folder] [--ffmpeg path/to/ffmpeg.exe] [--no-python]
Default target: dist/BeamNG-Video-Rekorder

The package contains the Python that runs this script, reduced to what the program
needs, so nothing has to be installed on the other PC.
"""
import argparse
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "mod"
HELPER = ROOT / "helper"
PROGRAM = ("start.pyw", "videorekorder.py", "recorder.py", "report.py", "sound.py", "updater.py")
# files of earlier versions of this package
OBSOLETE = ("videorekorder.ps1", "Probelauf 10 Sekunden.cmd")
UNUSED = {"site-packages", "test", "tests", "idlelib", "lib2to3", "ensurepip", "turtledemo", "pydoc_data",
          "distutils", "venv", "__pycache__",
          # nothing here uses these; downloads go through the curl.exe of Windows
          "_ssl.pyd", "libssl-1_1.dll", "libssl-3.dll", "_sqlite3.pyd", "sqlite3.dll", "sqlite3", "_msi.pyd", "msilib"}

CMD = ('@echo off\r\n'
       'start "" "%~dp0python\\pythonw.exe" -I "%~dp0programm\\start.pyw"\r\n')


def copy_python(target: Path):
    source = Path(sys.base_prefix)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for name in ("python.exe", "pythonw.exe", "python3.dll", f"python3{sys.version_info[1]}.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(source / name, target)

    def skip(folder, names):
        return [n for n in names if n in UNUSED or n.endswith((".pdb", ".lib")) or n.startswith("_test")]

    shutil.copytree(source / "Lib", target / "Lib", ignore=skip)
    shutil.copytree(source / "DLLs", target / "DLLs", ignore=skip)
    shutil.copytree(source / "tcl", target / "tcl", ignore=lambda f, n: [
        x for x in n if x.endswith((".lib", ".sh")) or x in ("tix8.4.3", "nmake", "demos", "tzdata")])


def version():
    return re.search(r'^VERSION = "([\w.-]+)"', (HELPER / "updater.py").read_text(encoding="utf-8"), re.M)[1]


def build(target: Path, ffmpeg: Path | None = None, python: bool = True) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target / "videoRekorder.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(p for p in MOD.rglob("*") if p.is_file()):
            z.write(path, path.relative_to(MOD).as_posix())
    (target / "programm").mkdir(exist_ok=True)
    for name in PROGRAM:
        shutil.copy2(HELPER / name, target / "programm")
    for name in OBSOLETE:
        (target / name).unlink(missing_ok=True)
    # BOM so that Notepad on any Windows version shows umlauts correctly
    text = (HELPER / "ANLEITUNG.txt").read_text(encoding="utf-8")
    (target / "ANLEITUNG.txt").write_text(text, encoding="utf-8-sig")
    shutil.copy2(ROOT / "installer/app.ico", target)
    (target / "version.txt").write_text(version())
    (target / "BeamNG-Video-Rekorder.cmd").write_bytes(CMD.encode())
    if python:
        copy_python(target / "python")
    if ffmpeg:
        shutil.copy2(ffmpeg, target / "ffmpeg.exe")
        licence = ffmpeg.with_name("ffmpeg-LICENSE.txt")
        if licence.exists():
            shutil.copy2(licence, target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", nargs="?", type=Path, default=ROOT / "dist" / "BeamNG-Video-Rekorder")
    parser.add_argument("--ffmpeg", type=Path)
    parser.add_argument("--no-python", action="store_true")
    args = parser.parse_args()
    print(build(args.target, args.ffmpeg, not args.no_python))
