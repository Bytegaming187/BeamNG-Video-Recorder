# How it works

## Why it does not capture live

A normal screen capture follows real time. If the game drops to 15 FPS, the capture has 15 FPS too. The recorder instead advances the replay in tiny steps and gives each frame enough time to render. Replay timestamps are distributed across the target FPS.

For example, 10 seconds at 60 FPS require 600 frames. If each frame needs 2 seconds, capture takes about 20 minutes, but the finished video still plays 600 equally spaced frames in 10 seconds.

## Three components

**1. The BeamNG mod**

- Checks and loads jobs
- Saves graphics settings
- Moves the replay
- Captures frames
- Reports progress and errors
- Restores graphics settings

**2. The Python program**

- Provides the window
- Creates jobs and queue entries
- Watches heartbeat, status and disk space
- Runs FFmpeg
- Handles updates

**3. FFmpeg**

- Packs PNG/JPG sequences into intermediate containers
- Creates MP4 parts
- Joins the parts into the final MP4

## File exchange

The components exchange files in the BeamNG user folder without a network service:

- `videoRekorder/job.txt`: job
- `videoRekorder/heartbeat.txt`: helper heartbeat
- `videoRekorder/game.txt`: replay and camera data
- `videoRekorder/info.txt`: camera and graphics data
- `videoRekorder/restore.txt`: settings to restore
- `<job>/status.txt`: current recording state

The user folder is resolved at runtime rather than embedded as a fixed path.
