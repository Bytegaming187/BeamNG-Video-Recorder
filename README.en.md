<p align="center"><img src="docs/banner.svg" alt="BeamNG Video Recorder" width="100%"></p>

<p align="center">
  <img alt="BeamNG.drive 0.41" src="https://img.shields.io/badge/BeamNG.drive-0.41-ff7a1a">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10+-3776ab?logo=python&logoColor=white">
  <img alt="Lua" src="https://img.shields.io/badge/Mod-Lua-2c2d72?logo=lua&logoColor=white">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/License-MIT-3fb950"></a>
  <img alt="Status" src="https://img.shields.io/badge/Status-in%20development-d29922">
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

> [!NOTE]
> There is no ready-made download yet. Until then, one command builds the package.

**1. Build the package** (Windows, Python 3.10 or newer and an `ffmpeg.exe`):

```powershell
git clone https://github.com/Bytegaming187/BeamNG-Video-Recorder.git
cd BeamNG-Video-Recorder
python tools/build.py --ffmpeg C:\path\to\ffmpeg.exe
```

The result is the folder `dist/BeamNG-Video-Rekorder`. It brings its own Python and also runs on other PCs without
installing anything there.

**2. Record**

1. Start `BeamNG-Video-Rekorder.cmd`, then BeamNG. The mod installs itself.
2. Open a replay and choose the camera.
3. Press **Aufnahme starten** (start recording) and leave the game alone.
4. The finished video is in the folder `videos`.

## ⚙️ How it works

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

Packing and encoding run while the game already renders the next frame. Mod and program only exchange files, no
network connection is needed.

## 📊 Current state

Tested on a laptop with an RTX 3050 Ti and BeamNG.drive 0.41:

| | Result |
|---|---|
| Recording | 15 seconds, 1440p60, Ultra |
| Frames | 900 of 900 |
| Largest timing error | 1.5 ms |
| Speed (version 3) | about 2 seconds per frame |

> [!IMPORTANT]
> Saving several frames at once and the queue (version 5) have only been tested with a simulated game so far, not in
> BeamNG itself. Videos have no sound yet.

## 🗺️ Roadmap

- [x] Replays to MP4, frame by frame
- [x] Window with all settings
- [x] Queue and automatic shutdown
- [ ] Motion blur
- [ ] Record camera changes beforehand, later with keyframes
- [ ] Sound
- [ ] Ready-made download, program in English

## 🛠️ For developers

`mod/` holds the mod (Lua), `helper/` the program (Python, standard library only), `tests/` a simulated game with
automatic tests and `tools/` the build scripts.

```powershell
python -m pytest tests -q
```

The tests need pytest, numpy, Pillow, Lua and FFmpeg, but not BeamNG. Found a bug or have an idea? Open an
[issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

## 📄 License

[MIT](LICENSE) © 2026 Bytegaming187. FFmpeg and Python are not part of this repository and have their own licenses.

<sub>Unofficial fan project, not affiliated with BeamNG GmbH.</sub>
