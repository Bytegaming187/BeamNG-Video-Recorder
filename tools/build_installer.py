"""Builds dist/BeamNG-Video-Recorder-Setup-<version>.exe with the C# compiler that belongs to Windows.

Usage: python tools/build_installer.py
FFmpeg is not part of the installer. It gets downloaded from its own release page and must have
exactly the checksums below.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import HELPER, ROOT, build, version  # noqa: E402
sys.path.insert(0, str(HELPER))
from updater import label, parse_version  # noqa: E402

CSC = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
SOURCE = ROOT / "installer"
FFMPEG = {
    "FfmpegVersion": "9.1",
    "FfmpegUrl": "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip",
    "FfmpegZipSize": 119467219,
    "FfmpegZipSha": "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
    "FfmpegExeSha": "ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07",
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compile_exe(target, work, app_version, ffmpeg, resources=(), define=""):
    values = {"Version": app_version, "Label": label(app_version), **ffmpeg}
    number = ".".join(map(str, parse_version(app_version)))
    lines = [f'    public const {"long" if isinstance(v, int) else "string"} {k} = {v if isinstance(v, int) else chr(34) + v + chr(34)};'
             for k, v in values.items()]
    constants = Path(work) / "Build.cs"
    constants.write_text(
        "using System.Reflection;\n"
        '[assembly: AssemblyTitle("BeamNG Video Recorder Setup")]\n[assembly: AssemblyProduct("BeamNG Video Recorder")]\n'
        '[assembly: AssemblyCompany("Bytegaming187")]\n[assembly: AssemblyCopyright("(c) 2026 Bytegaming187, MIT")]\n'
        f'[assembly: AssemblyVersion("{number}")]\n[assembly: AssemblyFileVersion("{number}")]\n[assembly: AssemblyInformationalVersion("{label(app_version)}")]\n'
        "static class Build\n{\n" + "\n".join(lines) + "\n}\n", encoding="utf-8")
    arguments = ["/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001", f"/out:{target}",
                 f"/win32icon:{SOURCE / 'app.ico'}", f"/win32manifest:{SOURCE / 'app.manifest'}",
                 *(f"/reference:{name}.dll" for name in ("System.Windows.Forms", "System.Drawing", "System.Core", "Microsoft.CSharp",
                                                         "System.IO.Compression", "System.IO.Compression.FileSystem")),
                 *(f"/resource:{path},{Path(path).name}" for path in resources),
                 *([f"/define:{define}"] if define else []),
                 str(constants), str(SOURCE / "Setup.cs"), str(SOURCE / "Engine.cs")]
    r = subprocess.run([str(CSC), *arguments], capture_output=True)
    if r.returncode:
        raise SystemExit(r.stdout.decode("cp850", "replace"))


def build_installer(folder, app_version=None, ffmpeg=None):
    app_version, ffmpeg = app_version or version(), ffmpeg or FFMPEG
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"BeamNG-Video-Recorder-Setup-{app_version}.exe"
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        package = build(work / "package")
        (package / "version.txt").write_text(app_version)
        compile_exe(package / "Uninstall.exe", work, app_version, ffmpeg)
        files = sorted(p for p in package.rglob("*") if p.is_file())
        manifest = "".join(f"{sha256(p)}  {p.relative_to(package).as_posix()}\n" for p in files)
        for path in (work / "manifest.txt", package / "manifest.txt"):
            path.write_text(manifest, encoding="utf-8", newline="\n")
        with zipfile.ZipFile(work / "payload.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for path in [*files, package / "manifest.txt"]:
                z.write(path, path.relative_to(package).as_posix())
        compile_exe(target, work, app_version, ffmpeg,
                    (work / "payload.zip", work / "manifest.txt", SOURCE / "banner.png"), "SETUP")
    return target


if __name__ == "__main__":
    exe = build_installer(ROOT / "dist")
    print(f"{exe}\n{exe.stat().st_size / 1024 ** 2:.1f} MB\nSHA-256 {sha256(exe)}")
