# Troubleshooting

## Recording will not start

1. Check that BeamNG.drive is running.
2. Close old BeamNG sessions.
3. Restart the helper program, then start BeamNG.
4. Reload the replay.
5. Read `status.txt` or `log.txt` for the current job.

## Replay or map does not load

- Use the current BeamNG user folder.
- Make sure the replay still exists.
- Check that queue replay files are accessible.
- Check unusual characters and spaces in paths.

## Graphics settings were not restored

After a game crash, the next BeamNG session can restore the saved settings from `restore.txt`. If values remain wrong, reset them manually and provide the job log.

## Disk space is low

- Use JPG for smaller intermediate data if some compression loss is acceptable.
- Select a lower resolution.
- Use local storage rather than NAS storage for frames and encoding.
- Never delete an active job folder manually.

## Video is incomplete

- Try the recovery function for interrupted recordings.
- Keep all finished intermediate parts.
- Review FFmpeg errors in `log.txt`.

## Windows protection warning

The project does not use a paid signing certificate. The warning does not prove that a virus was found. For the official release installer, use **More info → Run anyway**.
