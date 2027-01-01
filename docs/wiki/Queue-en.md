# Queue

The queue captures several replays one after another.

## Create a queue

1. Open or select a replay.
2. Set start position, duration, camera and settings.
3. Click **Hinzufügen** (Add).
4. Repeat for additional replays.
5. Click **Alle aufnehmen** (Capture all).

After all queue jobs finish, the PC shuts down if **PC danach herunterfahren** is enabled.

## Interrupted recording

At the next start, the program offers to finish a recording from frames that have already been saved. Finished frame blocks can continue through FFV1 and MP4 intermediate parts.

## Status files

Every job has its own folder containing:

- `status.txt`: state, frame count and selected method
- `stop.txt`: stop request
- `log.txt`: job log
- `parallel.txt`: current parallel-saving limit
- numbered images
- `pack/`: lossless intermediate frames
- `video/`: generated MP4 parts
