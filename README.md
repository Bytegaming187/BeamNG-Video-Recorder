<p align="center"><img src="docs/banner.svg" alt="BeamNG Video Recorder" width="100%"></p>

<p align="center">
  <img alt="BeamNG.drive 0.41" src="https://img.shields.io/badge/BeamNG.drive-0.41-ff7a1a">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10+-3776ab?logo=python&logoColor=white">
  <img alt="Lua" src="https://img.shields.io/badge/Mod-Lua-2c2d72?logo=lua&logoColor=white">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/Lizenz-MIT-3fb950"></a>
  <img alt="Status" src="https://img.shields.io/badge/Status-in%20Entwicklung-d29922">
</p>

<p align="center"><b>Deutsch</b> · <a href="README.en.md">English</a></p>

**Dein PC schafft BeamNG auf Ultra nur mit 15 FPS? Dein Video läuft trotzdem mit flüssigen 60.**

Der BeamNG Video Recorder nimmt nicht den Bildschirm auf. Er rendert dein Replay **Bild für Bild** und macht daraus
eine MP4. Jedes Bild darf so lange dauern, wie es braucht, im fertigen Video sitzt es trotzdem genau an der
richtigen Stelle.

| | Bildschirmaufnahme | BeamNG Video Recorder |
|---|---|---|
| Grafik | so hoch, wie dein PC live schafft | bis Ultra |
| Ruckler im Spiel | landen im Video | spielen keine Rolle |
| Auflösung | meist die des Monitors | 720p bis 4K |
| Dauer | Echtzeit | länger als Echtzeit |

## ✨ Funktionen

- 🎬 **Bis 4K und 120 FPS** in H.264 oder H.265 (NVIDIA-Grafikkarte oder Prozessor), AV1 mit passender NVIDIA-Karte
- 🎨 **Ultra nur für die Aufnahme:** Deine Grafikeinstellungen werden gesichert und danach zurückgesetzt
- ⏱️ **Start und Stopp, wann du willst,** ab jeder Stelle im Replay und mit jeder Länge
- ⚡ **Mehrere Bilder gleichzeitig speichern:** Das Programm regelt die Zahl nach freier Leistung und empfiehlt ein Maximum
- 📋 **Warteschlange:** mehrere Replays nacheinander aufnehmen, auf Wunsch fährt der PC danach herunter
- 💾 **Platzsparend:** Bilder werden verlustfrei gepackt und nach dem fertigen Video gelöscht
- 🛟 **Unterbrochen?** Aus den schon fertigen Bildern lässt sich trotzdem ein Video machen

## 🖥️ Das Programm

<p align="center"><img src="docs/fenster.png" alt="Fenster des Programms während einer Aufnahme" width="620"></p>
<p align="center"><sub>Ansicht mit Beispieldaten. Das Tempo hängt von deinem PC und den Einstellungen ab.</sub></p>

## 🚀 Loslegen

> [!NOTE]
> Einen fertigen Download gibt es noch nicht. Bis dahin baust du das Paket mit einem Befehl selbst.

**1. Paket bauen** (Windows, Python ab 3.10 und eine `ffmpeg.exe`):

```powershell
git clone https://github.com/Bytegaming187/BeamNG-Video-Recorder.git
cd BeamNG-Video-Recorder
python tools/build.py --ffmpeg C:\Pfad\zu\ffmpeg.exe
```

Der fertige Ordner ist `dist/BeamNG-Video-Rekorder`. Er bringt sein eigenes Python mit und läuft auch auf anderen
PCs, ohne dass dort etwas installiert werden muss.

**2. Aufnehmen**

1. `BeamNG-Video-Rekorder.cmd` starten, danach BeamNG. Die Mod installiert sich von selbst.
2. Replay öffnen und Kamera wählen.
3. **Aufnahme starten** drücken und im Spiel nichts mehr anfassen.
4. Das fertige Video liegt im Ordner `videos`.

Alle Einstellungen und Tipps stehen in der [Anleitung](helper/ANLEITUNG.txt).

## ⚙️ So funktioniert es

```mermaid
flowchart LR
    A[Replay] --> B[Mod rückt genau<br/>1/60 Sekunde vor]
    B --> C[BeamNG rendert<br/>das Bild in Ruhe]
    C --> D[Bild speichern]
    D --> B
    D --> E[Verlustfrei packen]
    E --> F[Video kodieren]
    F --> G[Fertige MP4]
```

Packen und Kodieren laufen, während das Spiel schon das nächste Bild rendert. Mod und Programm tauschen sich nur
über Dateien aus, ganz ohne Netzwerkverbindung.

## 📊 Stand der Dinge

Getestet auf einem Laptop mit RTX 3050 Ti und BeamNG.drive 0.41:

| | Ergebnis |
|---|---|
| Aufnahme | 15 Sekunden, 1440p60, Ultra |
| Bilder | 900 von 900 |
| Größter Zeitfehler | 1,5 ms |
| Tempo (Version 3) | rund 2 Sekunden pro Bild |

> [!IMPORTANT]
> Das gleichzeitige Speichern und die Warteschlange (Version 5) sind bisher nur mit einem simulierten Spiel
> getestet, noch nicht in BeamNG selbst. Das Video hat noch keinen Ton.

## 🗺️ Roadmap

- [x] Replays Bild für Bild als MP4
- [x] Fenster mit allen Einstellungen
- [x] Warteschlange und Herunterfahren
- [ ] Motion Blur
- [ ] Kamerawechsel vorher aufzeichnen, später mit Keyframes
- [ ] Ton
- [ ] Fertiger Download, Programm auch auf Englisch

Die Einzelheiten stehen in der [CLAUDE.md](CLAUDE.md).

## 🛠️ Für Entwickler

| Ordner | Inhalt |
|---|---|
| `mod/` | Mod für BeamNG (Lua) |
| `helper/` | Programm mit Fenster (Python, nur Standardbibliothek) |
| `tests/` | Simuliertes Spiel und automatische Tests |
| `tools/` | Build-Skripte |
| `diag/` | Diagnose-Mod aus der ersten Testphase |

```powershell
python -m pytest tests -q
```

Die Tests brauchen pytest, numpy, Pillow, Lua und FFmpeg, aber kein BeamNG. Fehler gefunden oder eine Idee?
Schreib ein [Issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

## 📄 Lizenz

[MIT](LICENSE) © 2026 Bytegaming187. FFmpeg und Python gehören nicht zu diesem Repository und haben eigene Lizenzen.

<sub>Inoffizielles Fanprojekt, keine Verbindung zur BeamNG GmbH.</sub>
