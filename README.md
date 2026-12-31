# BeamNG Video Recorder

Rendert Replays aus BeamNG.drive **Bild für Bild** und macht daraus eine flüssige MP4.
Die Grafik darf dabei auf Maximum stehen, auch wenn der PC das live nicht flüssig schafft:
Ein Bild darf beliebig lange dauern, das Video läuft trotzdem mit genau 60 FPS.

*English: Renders BeamNG.drive replays frame by frame at maximum graphics quality and exports a
smooth MP4, even on PCs that cannot run those settings live. The window is currently German only.*

> **Status: in Entwicklung.** Getestet mit BeamNG.drive 0.41 auf einem PC. Eine Aufnahme mit 900 Bildern in
> 1440p60 lief mit Version 3 fehlerfrei. Das gleichzeitige Speichern mehrerer Bilder und die Warteschlange
> (Version 5) sind bisher nur mit einem simulierten Spiel getestet.

## Funktionen

- Aufnahme unabhängig vom Replay starten und stoppen, ab jeder Stelle und mit jeder Länge
- 720p bis 4K, 30 / 60 / 120 FPS, H.264, H.265 oder AV1, mit NVIDIA-Grafikkarte oder Prozessor
- Grafikstufe von BeamNG nur für die Aufnahme erhöhen, danach wird alles zurückgesetzt
- Bilder werden verlustfrei gepackt und nach dem fertigen Video gelöscht
- Mehrere Bilder gleichzeitig speichern: Das Programm regelt die Zahl nach der freien Leistung und empfiehlt ein Maximum
- Warteschlange für mehrere Replays, auf Wunsch fährt der PC danach herunter
- Unterbrochene Aufnahmen lassen sich als Video fertigstellen

Geplant sind Motion Blur, aufgezeichnete Kamerawechsel mit Keyframes und Ton. Den Stand zeigt die Roadmap in
[CLAUDE.md](CLAUDE.md).

## Paket bauen

Ein fertiges Paket gibt es hier noch nicht. Zum Bauen braucht man Windows, Python 3.10 oder neuer und eine
`ffmpeg.exe`:

```powershell
python tools/build.py --ffmpeg C:\Pfad\zu\ffmpeg.exe
```

Das Ergebnis liegt in `dist/BeamNG-Video-Rekorder`. Der Ordner enthält ein eigenes Python und läuft auf anderen
PCs ohne Installation.

## Benutzen

1. `BeamNG-Video-Rekorder.cmd` starten, danach BeamNG. Die Mod wird automatisch installiert.
2. Im Spiel ein Replay öffnen und die Kamera wählen.
3. Im Fenster die Einstellungen prüfen und „Aufnahme starten“ drücken.

Mehr dazu steht in der [Anleitung](helper/ANLEITUNG.txt).

## Aufbau

| Ordner | Inhalt |
|---|---|
| `mod/` | Mod für BeamNG (Lua) |
| `helper/` | Programm mit Fenster (Python) |
| `tests/` | Simuliertes Spiel und automatische Tests |
| `tools/` | Build-Skripte |
| `diag/` | Diagnose-Mod aus der ersten Testphase |

Tests: `python -m pytest tests -q` (braucht pytest, numpy, Pillow, Lua und FFmpeg).

Dies ist ein inoffizielles Fanprojekt und steht in keiner Verbindung zur BeamNG GmbH.

## Lizenz

[MIT](LICENSE). FFmpeg und Python gehören nicht zu diesem Repository und haben eigene Lizenzen.
