"""Builds the diagnostic mod and the folder for the test PC.

Usage: python tools/build_diag.py [target folder]   (default: dist/diag)
"""
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "diag" / "mod"
TESTPC = ROOT / "diag" / "testpc"

CMD = (
    "@echo off\r\n"
    'powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0videorekorder.ps1"\r\n'
    "pause\r\n"
)


def build(target: Path) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    archive = target / "videoRekorderDiag.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(p for p in MOD.rglob("*") if p.is_file()):
            z.write(path, path.relative_to(MOD).as_posix())
    shutil.copy2(TESTPC / "videorekorder.ps1", target)
    # BOM so that Notepad on any Windows version shows umlauts correctly
    text = (TESTPC / "ANLEITUNG.txt").read_text(encoding="utf-8")
    (target / "ANLEITUNG.txt").write_text(text, encoding="utf-8-sig")
    (target / "BeamNG-Diagnose.cmd").write_bytes(CMD.encode())
    return archive


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "diag"
    print(build(out))
