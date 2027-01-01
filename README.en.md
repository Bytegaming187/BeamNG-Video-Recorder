<p align="center"><img src="docs/banner.svg" alt="BeamNG Video Recorder" width="100%"></p>

<p align="center"><a href="https://claude.com/claude-code"><img alt="Made with Claude Code" src="https://img.shields.io/badge/Made%20with-Claude%20Code-d97757?style=for-the-badge&logo=claude&logoColor=white"></a></p>

<p align="center">
  <img alt="BeamNG.drive 0.41" src="https://img.shields.io/badge/BeamNG.drive-0.41-ff7a1a">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10+-3776ab?logo=python&logoColor=white">
  <img alt="Lua" src="https://img.shields.io/badge/Mod-Lua-2c2d72?logo=lua&logoColor=white">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/License-MIT-3fb950"></a>
  <img alt="v0.01 BETA" src="https://img.shields.io/badge/Version-v0.01%20BETA-d29922">
</p>

<p align="center"><a href="README.md">Deutsch</a> · <b>English</b></p>

**Your PC only manages 15 FPS in BeamNG on Ultra? Your video still runs at a smooth 60.**

BeamNG Video Recorder does not capture your screen. It renders your replay **frame by frame** and turns it into an
MP4. Every frame can take as long as it needs and still lands at exactly the right moment in the finished video.

| | Screen capture | BeamNG Video Recorder |
|---|---|---|
| Graphics | whatever your PC can run live | up to Ultra |
| Stutter in the game | ends up in the video | does not matter |
| Resolution | usually that of your monitor | 720p to 4K |
| Time needed | real time | longer than real time |

## ✨ Features

- 🎬 **Up to 4K and 120 FPS** in H.264 or H.265 (NVIDIA graphics card or processor), AV1 with a supported NVIDIA card
- 🎨 **Ultra just for the recording:** your graphics settings are saved and restored afterwards
- ⏱️ **Start and stop whenever you like,** from any point of the replay and for any length
- ⚡ **Saves several frames at once:** the program adapts the number to the free computing power and recommends a maximum
- 🔊 **Sound:** the replay runs once more in normal speed, and only BeamNG gets recorded
- 🔍 **Every frame is checked:** broken frames are taken again automatically
- 📋 **Queue:** record several replays in a row, and shut down the PC afterwards if you want
- 💾 **Saves space:** frames go into the video all the time and are deleted afterwards
- 🛟 **Interrupted?** The frames that are already done can still become a video, and a crash report (.log) helps
  to find the reason

## 🖥️ The program

<p align="center"><img src="docs/fenster.png" alt="Window of the program during a recording" width="620"></p>
<p align="center"><sub>Shown with sample data. Speed depends on your PC and settings. The window is German only for now.</sub></p>

## 🚀 Getting started

**1. Install**

➡️ **[Download the installer](https://github.com/Bytegaming187/BeamNG-Video-Recorder/releases)** (Windows 10 or 11, no administrator rights needed)

<p align="center"><img src="docs/installer.png" alt="Installer with a choice of packages" width="560"></p>

The installer checks what is already there and lets you choose what you need. It is in German on a German Windows and
in English everywhere else. FFmpeg is downloaded from its
[original source](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) and compared with a checksum.

> [!NOTE]
> Windows may show "Windows protected your PC". The reason is a missing certificate, the installer works anyway.
> [Read more](#-windows-warning)

**2. Record**

1. Start **BeamNG Video Recorder**, then BeamNG. The mod installs itself.
2. Open a replay and choose the camera.
3. Press **Aufnahme starten** (start recording) and leave the game alone.
4. **Videos öffnen** (open videos) shows the finished video.

Detailed documentation is available in the **[Wiki](docs/wiki/Home-en.md)**:
[Installation](docs/wiki/Installation-en.md) · [Quick start](docs/wiki/Quick-Start-en.md) ·
[Troubleshooting](docs/wiki/Troubleshooting-en.md) · [Development](docs/wiki/Development-en.md)

**🔄 Updates:** When there is a new version, the program asks at the start whether you want it. Only then it downloads,
checks and installs it. Videos and settings are kept. Beta users are offered new betas as well. You can switch this off
in the installer.

## ⚙️ How it works

### Why the video does not stutter

A normal screen capture runs live. If your PC only manages 15 frames per second, the video has only 15 as well.

The video recorder does **not record live**. A replay can be stopped and moved forward in tiny steps. BeamNG gets all
the time it needs for each frame, and only then continues with the next one.

<p align="center"><img src="docs/zeit.en.svg" alt="While recording every frame takes a different time, in the video all are shown equally long" width="100%"></p>

**Example:** 10 seconds of video at 60 FPS are 600 frames. If your PC needs 2 seconds per frame, the recording takes
about 20 minutes. The finished video still plays smoothly for 10 seconds.

### Who does what

Three parts work together: the **mod** in the game, the **program** next to it and **FFmpeg** for the video.

<p align="center"><img src="docs/ablauf.en.svg" alt="How BeamNG, mod, program and FFmpeg work together" width="100%"></p>

**🖥️ The program** is the window you use. It copies the mod into BeamNG by itself. When you start a recording, it puts
an order into a shared folder **(1)**. Then it watches everything and shows you the progress and the remaining time.

**🧩 The mod** runs invisibly in BeamNG and waits for that order. It remembers your graphics settings and switches to the
level you chose **(2)**. Then it moves the replay forward a tiny bit **(3)**, saves the frame **(4)** and starts again at
(3). At the end it restores your graphics **(5)**. Without an order it does nothing.

**🎞️ FFmpeg** is a well-known free video tool controlled by the program. It packs the frames without loss **(6)** and
turns them into pieces of video **(7)** while the game keeps rendering. Finally it joins everything into one MP4
**(8)**. The remaining frames are only deleted once the video is finished. If disk space runs low, frames that are
already in the video are deleted earlier.

**Why two programs?** A mod can control the replay and the camera in BeamNG, but it cannot create an MP4. The program can
create videos, but it cannot reach into the game. Together they can do both. They only exchange files on your PC, and the
program uses the internet only to look for updates.

## 🔐 Windows warning

**Why does Windows warn?** With a certificate, developers can sign their programs digitally. Such certificates usually
cost money every year, and this free fan project has **none**. Windows therefore does not know the publisher and warns
to be on the safe side. The warning does not mean that a virus was found.

**It works anyway:** if you got the installer from the
[release page](https://github.com/Bytegaming187/BeamNG-Video-Recorder/releases) of this project, click **More info**
and then **Run anyway**. On Windows 11, "Smart App Control" can block programs without a certificate completely if it is
switched on. If your virus scanner reports a specific threat, do not start the file and open an
[issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

## 📊 Current state

Tested on a PC with an RTX 3050 Ti and BeamNG.drive 0.41:

| | Result |
|---|---|
| Recording | 15 seconds, 1440p60, Ultra |
| Frames | 900 of 900 |
| Largest timing error | 1.5 ms |
| Speed (earlier test version) | about 2 seconds per frame |

> [!IMPORTANT]
> **v0.02 BETA:** sound, retaking broken frames, saving several frames at once and the queue have only been tested with a
> simulated game so far, not in BeamNG itself.

## 🗺️ Roadmap

- [x] Replays to MP4, frame by frame
- [x] Window with all settings
- [x] Queue and automatic shutdown
- [ ] Motion blur
- [ ] Record camera changes beforehand, later with keyframes
- [x] Sound (still to be tested in BeamNG)
- [x] Installer and updates
- [ ] Program in English

## 🛠️ For developers

`mod/` holds the mod (Lua), `helper/` the program (Python, standard library only), `tests/` a simulated game with
automatic tests, `installer/` the installer (C#) and `tools/` the build scripts.

```powershell
python tools/build_installer.py     # installer into dist/
python -m pytest tests -q
```

Building only takes Windows and Python 3.10 or newer, the C# compiler is part of Windows.

The tests need pytest, numpy, Pillow, Lua and FFmpeg, but not BeamNG. Found a bug or have an idea? Open an
[issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

## 📄 License

[MIT](LICENSE) © 2026 Bytegaming187. FFmpeg and Python are not part of this repository and have their own licenses.

<sub>Unofficial fan project, not affiliated with BeamNG GmbH.</sub>
