# Settings

## Capture

| Setting | Meaning |
|---|---|
| Replay | Currently open replay or a replay in the queue |
| Start | Current position, beginning or specific replay time |
| Video length | Until replay end or fixed duration |
| Camera | Current camera in BeamNG |

## Video

- Resolution: 720p, 1080p, 1440p or 4K
- FPS: 30, 60 or 120
- Encoder: H.264, H.265 or AV1 on supported NVIDIA hardware
- Quality: lower values mean better quality and larger files
- Compression: fast, balanced or best compression

The default is 2560 x 1440 at 60 FPS. H.264 and H.265 can use NVIDIA or CPU encoders.

## Graphics

**Graphics preset** can remain unchanged or switch to an available preset. The mod saves relevant graphics settings while recording and restores them afterwards.

**View detail** changes detail and LOD settings. Higher detail needs more rendering time.

**Substeps** render multiple game states per video frame. Higher values smooth motion, smoke and shimmering edges but take proportionally longer.

**Image format** offers PNG for lossless frames or JPG for faster and smaller intermediate files.

## Parallel saving

“Automatically up to maximum” lets the program adapt frame-saving concurrency to CPU load, free memory and measured render speed.

- Maximum: 1 to 12
- **Recommended:** based on CPU threads and free RAM
- **Measured:** saved after longer recordings for the selected resolution
- The value is reduced when memory is low
