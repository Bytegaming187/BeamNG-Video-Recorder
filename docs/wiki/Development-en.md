# Development

## Folder structure

| Path | Content |
|---|---|
| `mod/` | BeamNG mod Lua files |
| `helper/` | Python window and recording/encoding core |
| `installer/` | C# installer |
| `tools/` | Build scripts |
| `diag/` | Diagnostic mod |
| `docs/` | Images and project documentation |

## Components

- `helper/videorekorder.py`: Tkinter interface
- `helper/recorder.py`: jobs, pipeline, FFmpeg and queue
- `helper/updater.py`: update discovery and installation
- `mod/lua/ge/extensions/videoRekorder.lua`: replay control and mod state machine
- `installer/Setup.cs`: Windows installer

## Requirements

- Windows
- Python 3.10 or newer
- pytest
- numpy
- Pillow
- Lua for diagnostic and mod tests
- FFmpeg

## Tests

```powershell
python -m pytest tests -q
python -m pytest diag/tests -q
```

Automated tests do not require BeamNG. In-game test runs need a separate BeamNG test PC.

## Build

```powershell
python tools/build_installer.py
python tools/build.py --ffmpeg <path to ffmpeg.exe>
python tools/build_diag.py dist/BeamNG-Diagnose
```

Mod and helper versions must match before packaging. Mod ZIPs are created with Python `zipfile` and `/` path separators.

## Development rules

- Do not guess BeamNG API calls.
- Do not copy game or third-party mod files without a suitable license.
- Always save and restore graphics settings.
- Do not block the Lua game loop with waiting loops.
- Delete frames only after they have been incorporated into a successful video output.
