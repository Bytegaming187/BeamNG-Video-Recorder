# BeamNG Video Recorder

BeamNG Video Recorder renders BeamNG replays **frame by frame** and turns them into an MP4. Recording is not real-time: each frame can take as long as it needs, while the finished video uses the selected target FPS.

> [!IMPORTANT]
> The project is in beta. Some features have only been tested with the project test setup or on one test PC.

## Contents

- [Installation-en](Installation-en): requirements, installer and Windows warnings
- [Quick Start-en](Quick-Start-en): from the first recording to the finished video
- [Settings-en](Settings-en): resolution, FPS, encoders, graphics and image format
- [Queue-en](Queue-en): multiple replays and automatic shutdown
- [How It Works-en](How-It-Works-en): the mod, helper program and FFmpeg
- [Troubleshooting-en](Troubleshooting-en): errors, graphics settings, disk space and Windows
- [Development-en](Development-en): architecture, tests and builds
- [Status and Roadmap-en](Status-and-Roadmap-en): tested features and known limits
- [FAQ-en](FAQ-en): frequently asked questions

## How the parts fit together

| Component | Role |
|---|---|
| BeamNG mod | Controls the replay, changes graphics and saves frames |
| Python program | Creates jobs, queue entries, progress and updates |
| FFmpeg | Packs frames and creates the final MP4 |

The software does not use a permanent network service. Internet is only needed to check for updates.
