# Status and roadmap

## Current state

Version **v0.01 BETA** includes a Windows interface, mod installation, frame-by-frame capture, FFmpeg encoding, queue support and updates.

A test with BeamNG.drive 0.41 on an RTX 3050 Ti PC produced:

- 900 frames for a 15-second 1440p60 Ultra recording
- 900 of 900 frames
- largest measured timing error: 1.5 ms
- earlier performance: about 2 seconds per frame

## Beta limitations

- parallel saving and queue support have not been fully verified in BeamNG itself
- audio is not included
- motion blur is not included
- camera changes and camera paths are not included
- the program window is primarily German

## Completed

- Replay to MP4, frame by frame
- Window with capture options
- Queue and optional shutdown
- Graphics settings saved and restored
- Intermediate packing and MP4 parts
- Recovery for interrupted recordings
- Installer and update discovery

## Planned

- Motion blur with multiple subframes
- Recording and replaying camera changes
- Keyframe camera paths
- Audio capture and synchronization
- Complete English interface
- Testing on a fresh Windows system
