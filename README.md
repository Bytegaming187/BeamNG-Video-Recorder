
<p align="center"><img src="docs/banner.svg" alt="BeamNG Video Recorder" width="100%"></p>

<p align="center"><a href="https://claude.com/claude-code"><img alt="Made with Claude Code" src="https://img.shields.io/badge/Made%20with-Claude%20Code-d97757?style=for-the-badge&logo=claude&logoColor=white"></a></p>

<p align="center">
  <img alt="BeamNG.drive 0.41" src="https://img.shields.io/badge/BeamNG.drive-0.41-ff7a1a">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10+-3776ab?logo=python&logoColor=white">
  <img alt="Lua" src="https://img.shields.io/badge/Mod-Lua-2c2d72?logo=lua&logoColor=white">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/Lizenz-MIT-3fb950"></a>
  <img alt="v0.01 BETA" src="https://img.shields.io/badge/Version-v0.01%20BETA-d29922">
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

**1. Installieren**

➡️ **[Installer herunterladen](https://github.com/Bytegaming187/BeamNG-Video-Recorder/releases)** (Windows 10 oder 11, keine Adminrechte nötig)

<p align="center"><img src="docs/installer.png" alt="Installer mit Auswahl der Pakete" width="560"></p>

Der Installer prüft, was schon da ist, und du wählst aus, was du brauchst. FFmpeg lädt er direkt von der
[Originalquelle](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) und vergleicht die Prüfsumme.

> [!NOTE]
> Windows zeigt beim Start vielleicht „Der Computer wurde durch Windows geschützt“. Das liegt am fehlenden
> Zertifikat, der Installer funktioniert trotzdem. [Mehr dazu](#-windows-warnung-und-sha-256)

**2. Aufnehmen**

1. **BeamNG Video Recorder** starten, danach BeamNG. Die Mod installiert sich von selbst.
2. Replay öffnen und Kamera wählen.
3. **Aufnahme starten** drücken und im Spiel nichts mehr anfassen.
4. Mit **Videos öffnen** kommst du zum fertigen Video.

Alle Einstellungen und Tipps stehen in der [Anleitung](helper/ANLEITUNG.txt).

**🔄 Updates:** Gibt es eine neue Version, fragt das Programm beim Start, ob du sie haben möchtest. Erst dann lädt es
sie herunter, prüft sie und installiert sie. Videos und Einstellungen bleiben erhalten. Wer eine Beta benutzt,
bekommt auch neue Betas angeboten. Das lässt sich im Installer abschalten.

## ⚙️ So funktioniert es

Eine Bildschirmaufnahme filmt mit, was der PC gerade schafft. Schafft er nur 15 Bilder pro Sekunde, ruckelt auch das
Video. Der Video Recorder dreht das um: **Nicht das Video wartet auf den PC, sondern das Replay.**

1. **Vorrücken:** Die Mod bewegt das Replay um genau 1/60 Sekunde weiter (bei 60 FPS).
2. **Rendern:** BeamNG berechnet dieses eine Bild in voller Qualität. Ob das 0,1 oder 5 Sekunden dauert, ist egal.
3. **Speichern:** Das Bild wird gespeichert, und es geht mit Schritt 1 weiter.
4. **Zusammensetzen:** Das Programm macht aus allen Bildern ein Video, in dem jedes genau 1/60 Sekunde zu sehen ist.

**Beispiel:** 10 Sekunden Video mit 60 FPS sind 600 Bilder. Braucht dein PC 2 Sekunden pro Bild, dauert die Aufnahme
etwa 20 Minuten. Das fertige Video läuft trotzdem 10 Sekunden lang flüssig.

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

**Wer macht was?**

| Teil | Aufgabe |
|---|---|
| Mod in BeamNG | bewegt das Replay, speichert die Bilder, stellt die Grafik um und wieder zurück |
| Programm mit Fenster | nimmt deine Einstellungen an, startet und überwacht die Aufnahme |
| FFmpeg | packt die Bilder und macht daraus die MP4 |

Packen und Kodieren laufen, während das Spiel schon das nächste Bild rendert. Mod und Programm tauschen sich nur
über Dateien aus. Ins Internet geht das Programm nur für die Update-Suche.

## 🔐 Windows-Warnung und SHA-256

**Warum warnt Windows?** Mit einem Zertifikat kann ein Entwickler seine Programme digital unterschreiben. Solche
Zertifikate kosten in der Regel jedes Jahr Geld, und dieses kostenlose Fanprojekt hat **keins**. Windows kennt den
Herausgeber deshalb nicht und warnt vorsichtshalber. Die Warnung bedeutet nicht, dass ein Virus gefunden wurde.

**Es geht trotzdem:** Wenn du den Installer von der
[Release-Seite](https://github.com/Bytegaming187/BeamNG-Video-Recorder/releases) dieses Projekts hast, klicke auf
**Weitere Informationen** und dann auf **Trotzdem ausführen**. Ist unter Windows 11 die „Intelligente App-Steuerung“
eingeschaltet, kann sie Programme ohne Zertifikat ganz blockieren. Meldet dein Virenscanner einen konkreten Fund,
starte die Datei nicht und schreib ein [Issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

**Was ist die SHA-256 beim Release?** Das ist der Fingerabdruck der Datei. Ändert sich an der Datei auch nur ein
Zeichen, kommt ein völlig anderer Wert heraus. Damit kannst du prüfen, ob dein Download vollständig und unverändert ist:

```powershell
Get-FileHash "$HOME\Downloads\BeamNG-Video-Recorder-Setup-0.01-beta.exe"
```

Steht dort derselbe Wert wie beim Release, hast du genau diese Datei. Groß- und Kleinschreibung ist egal. Das ist
freiwillig: Bei Updates vergleicht das Programm den Wert selbst, und der Installer macht dasselbe mit FFmpeg.

## 📊 Stand der Dinge

Getestet auf einem Laptop mit RTX 3050 Ti und BeamNG.drive 0.41:

| | Ergebnis |
|---|---|
| Aufnahme | 15 Sekunden, 1440p60, Ultra |
| Bilder | 900 von 900 |
| Größter Zeitfehler | 1,5 ms |
| Tempo (frühere Testversion) | rund 2 Sekunden pro Bild |

> [!IMPORTANT]
> **v0.01 BETA:** Das gleichzeitige Speichern und die Warteschlange sind bisher nur mit einem simulierten Spiel
> getestet, noch nicht in BeamNG selbst. Das Video hat noch keinen Ton.

## 🗺️ Roadmap

- [x] Replays Bild für Bild als MP4
- [x] Fenster mit allen Einstellungen
- [x] Warteschlange und Herunterfahren
- [ ] Motion Blur
- [ ] Kamerawechsel vorher aufzeichnen, später mit Keyframes
- [ ] Ton
- [x] Installer und Updates
- [ ] Programm auch auf Englisch

Die Einzelheiten stehen in der [CLAUDE.md](CLAUDE.md).

## 🛠️ Für Entwickler

| Ordner | Inhalt |
|---|---|
| `mod/` | Mod für BeamNG (Lua) |
| `helper/` | Programm mit Fenster (Python, nur Standardbibliothek) |
| `tests/` | Simuliertes Spiel und automatische Tests |
| `installer/` | Installer (C#) |
| `tools/` | Build-Skripte |
| `diag/` | Diagnose-Mod aus der ersten Testphase |

```powershell
python tools/build_installer.py     # Installer nach dist/
python -m pytest tests -q
```

Zum Bauen reichen Windows und Python ab 3.10, den C#-Compiler bringt Windows mit.

Die Tests brauchen pytest, numpy, Pillow, Lua und FFmpeg, aber kein BeamNG. Fehler gefunden oder eine Idee?
Schreib ein [Issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

## 📄 Lizenz

[MIT](LICENSE) © 2026 Bytegaming187. FFmpeg und Python gehören nicht zu diesem Repository und haben eigene Lizenzen.

<sub>Inoffizielles Fanprojekt, keine Verbindung zur BeamNG GmbH.</sub>
