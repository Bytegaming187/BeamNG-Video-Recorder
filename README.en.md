<p align="center"><a href="https://claude.com/claude-code"><img alt="Made with Claude Code" src="https://img.shields.io/badge/Made%20with-Claude%20Code-d97757?style=for-the-badge&logo=claude&logoColor=white"></a></p>

<p align="center"><img src="docs/banner.svg" alt="BeamNG Video Recorder" width="100%"></p>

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
- 📋 **Queue:** record several replays in a row, and shut down the PC afterwards if you want
- 💾 **Saves space:** frames are packed without loss and deleted once the video is finished
- 🛟 **Interrupted?** The frames that are already done can still become a video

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
> [Read more](#-windows-warning-and-sha-256)

**2. Record**

1. Start **BeamNG Video Recorder**, then BeamNG. The mod installs itself.
2. Open a replay and choose the camera.
3. Press **Aufnahme starten** (start recording) and leave the game alone.
4. **Videos öffnen** (open videos) shows the finished video.

**🔄 Updates:** When there is a new version, the program asks at the start whether you want it. Only then it downloads,
checks and installs it. Videos and settings are kept. Beta users are offered new betas as well. You can switch this off
in the installer.

## ⚙️ How it works

A screen capture films whatever your PC manages at that moment. At 15 frames per second, the video stutters too. The
video recorder turns this around: **the video does not wait for the PC, the replay does.**

1. **Advance:** the mod moves the replay forward by exactly 1/60 second (at 60 FPS).
2. **Render:** BeamNG calculates this one frame in full quality. Whether it takes 0.1 or 5 seconds does not matter.
3. **Save:** the frame is saved and step 1 starts again.
4. **Assemble:** the program turns all frames into a video that shows each of them for exactly 1/60 second.

**Example:** 10 seconds of video at 60 FPS are 600 frames. If your PC needs 2 seconds per frame, the recording takes
about 20 minutes. The finished video still plays smoothly for 10 seconds.

```mermaid
flowchart LR
    A[Replay] --> B[Mod advances by<br/>exactly 1/60 second]
    B --> C[BeamNG takes its time<br/>to render the frame]
    C --> D[Save the frame]
    D --> B
    D --> E[Pack without loss]
    E --> F[Encode the video]
    F --> G[Finished MP4]
```

**Who does what?**

| Part | Job |
|---|---|
| Mod in BeamNG | moves the replay, saves the frames, changes the graphics settings and restores them |
| Program with a window | takes your settings, starts and watches the recording |
| FFmpeg | packs the frames and creates the MP4 |

Packing and encoding run while the game already renders the next frame. Mod and program only exchange files.
The program uses the internet only to look for updates.

## 🔐 Windows warning and SHA-256

**Why does Windows warn?** With a certificate, developers can sign their programs digitally. Such certificates usually
cost money every year, and this free fan project has **none**. Windows therefore does not know the publisher and warns
to be on the safe side. The warning does not mean that a virus was found.

**It works anyway:** if you got the installer from the
[release page](https://github.com/Bytegaming187/BeamNG-Video-Recorder/releases) of this project, click **More info**
and then **Run anyway**. On Windows 11, "Smart App Control" can block programs without a certificate completely if it is
switched on. If your virus scanner reports a specific threat, do not start the file and open an
[issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

**What is the SHA-256 of a release?** It is the fingerprint of the file. If even one character of the file changes, the
value is completely different. It lets you check that your download is complete and unchanged:

```powershell
Get-FileHash "$HOME\Downloads\BeamNG-Video-Recorder-Setup-0.01-beta.exe"
```

If it shows the same value as the release, you have exactly that file. Upper and lower case do not matter. This is
optional: the program compares the value itself for updates, and the installer does the same with FFmpeg.

## 📊 Current state

Tested on a laptop with an RTX 3050 Ti and BeamNG.drive 0.41:

| | Result |
|---|---|
| Recording | 15 seconds, 1440p60, Ultra |
| Frames | 900 of 900 |
| Largest timing error | 1.5 ms |
| Speed (earlier test version) | about 2 seconds per frame |

> [!IMPORTANT]
> **v0.01 BETA:** saving several frames at once and the queue have only been tested with a simulated game so far, not in
> BeamNG itself. Videos have no sound yet.

## 🗺️ Roadmap

- [x] Replays to MP4, frame by frame
- [x] Window with all settings
- [x] Queue and automatic shutdown
- [ ] Motion blur
- [ ] Record camera changes beforehand, later with keyframes
- [ ] Sound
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
