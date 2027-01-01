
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
- 🔊 **Ton:** Das Replay läuft danach einmal in normalem Tempo, aufgenommen wird nur BeamNG
- 🔍 **Jedes Bild wird geprüft:** Fehlerhafte Bilder nimmt das Programm automatisch neu auf
- 📋 **Warteschlange:** mehrere Replays nacheinander aufnehmen, auf Wunsch fährt der PC danach herunter
- 💾 **Platzsparend:** Bilder werden laufend ins Video übernommen und danach gelöscht
- 🛟 **Unterbrochen?** Aus den schon fertigen Bildern lässt sich trotzdem ein Video machen, und ein Absturzbericht
  (.log) hilft bei der Ursache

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
> Zertifikat, der Installer funktioniert trotzdem. [Mehr dazu](#-windows-warnung)

**2. Aufnehmen**

1. **BeamNG Video Recorder** starten, danach BeamNG. Die Mod installiert sich von selbst.
2. Replay öffnen und Kamera wählen.
3. **Aufnahme starten** drücken und im Spiel nichts mehr anfassen.
4. Mit **Videos öffnen** kommst du zum fertigen Video.

Alle Einstellungen und Tipps stehen in der [Anleitung](helper/ANLEITUNG.txt).

Ausführliche Informationen findest du im **[Wiki](docs/wiki/Home.md)**:
[Installation](docs/wiki/Installation.md) · [Schnellstart](docs/wiki/Schnellstart.md) ·
[Fehlerhilfe](docs/wiki/Fehlerhilfe.md) · [Für Entwickler](docs/wiki/Entwicklung.md)

**🔄 Updates:** Gibt es eine neue Version, fragt das Programm beim Start, ob du sie haben möchtest. Erst dann lädt es
sie herunter, prüft sie und installiert sie. Videos und Einstellungen bleiben erhalten. Wer eine Beta benutzt,
bekommt auch neue Betas angeboten. Das lässt sich im Installer abschalten.

## ⚙️ So funktioniert es

### Warum das Video nicht ruckelt

Eine normale Bildschirmaufnahme läuft live mit. Schafft dein PC nur 15 Bilder pro Sekunde, hat auch das Video nur 15.

Der Video Recorder nimmt **nicht live** auf. Ein Replay lässt sich nämlich anhalten und in winzigen Schritten
weiterbewegen. BeamNG bekommt so für jedes Bild alle Zeit, die es braucht. Erst danach geht es zum nächsten.

<p align="center"><img src="docs/zeit.de.svg" alt="Beim Aufnehmen dauert jedes Bild unterschiedlich lange, im Video sind alle gleich lang zu sehen" width="100%"></p>

**Rechenbeispiel:** 10 Sekunden Video mit 60 FPS sind 600 Bilder. Braucht dein PC 2 Sekunden pro Bild, dauert die
Aufnahme etwa 20 Minuten. Das fertige Video läuft trotzdem 10 Sekunden lang flüssig.

### Wer dabei was macht

Drei Teile arbeiten zusammen: die **Mod** im Spiel, das **Programm** daneben und **FFmpeg** für das Video.

<p align="center"><img src="docs/ablauf.de.svg" alt="Zusammenspiel von BeamNG, Mod, Programm und FFmpeg" width="100%"></p>

**🖥️ Das Programm** ist das Fenster, das du bedienst. Es kopiert die Mod selbst in BeamNG. Drückst du auf „Aufnahme
starten“, legt es einen Auftrag in einen gemeinsamen Ordner **(1)**. Danach überwacht es alles und zeigt dir
Fortschritt und Restzeit.

**🧩 Die Mod** läuft unsichtbar in BeamNG und wartet auf diesen Auftrag. Sie merkt sich deine Grafikeinstellungen und
stellt die gewünschte Stufe ein **(2)**. Dann rückt sie das Replay ein winziges Stück vor **(3)**, speichert das Bild
**(4)** und fängt wieder bei (3) an. Am Ende stellt sie deine Grafik zurück **(5)**. Ohne Auftrag macht sie nichts.

**🎞️ FFmpeg** ist ein bekanntes, kostenloses Video-Werkzeug, das vom Programm gesteuert wird. Es packt die Bilder ohne
Qualitätsverlust **(6)** und macht daraus Videostücke **(7)**, während das Spiel schon weiterrendert. Zum Schluss fügt
es alles zu einer MP4 zusammen **(8)**. Erst wenn das Video fertig ist, werden die übrigen Bilder gelöscht. Nur bei
wenig Speicherplatz verschwinden Bilder früher, die schon im Video sind.

**Warum zwei Programme?** Eine Mod kann in BeamNG das Replay und die Kamera steuern, aber keine MP4 erzeugen. Das
Programm kann Videos erzeugen, aber nicht ins Spiel hineingreifen. Zusammen klappt beides. Sie tauschen nur Dateien auf
deinem PC aus, ins Internet geht das Programm nur für die Update-Suche.

## 🔐 Windows-Warnung

**Warum warnt Windows?** Mit einem Zertifikat kann ein Entwickler seine Programme digital unterschreiben. Solche
Zertifikate kosten in der Regel jedes Jahr Geld, und dieses kostenlose Fanprojekt hat **keins**. Windows kennt den
Herausgeber deshalb nicht und warnt vorsichtshalber. Die Warnung bedeutet nicht, dass ein Virus gefunden wurde.

**Es geht trotzdem:** Wenn du den Installer von der
[Release-Seite](https://github.com/Bytegaming187/BeamNG-Video-Recorder/releases) dieses Projekts hast, klicke auf
**Weitere Informationen** und dann auf **Trotzdem ausführen**. Ist unter Windows 11 die „Intelligente App-Steuerung“
eingeschaltet, kann sie Programme ohne Zertifikat ganz blockieren. Meldet dein Virenscanner einen konkreten Fund,
starte die Datei nicht und schreib ein [Issue](https://github.com/Bytegaming187/BeamNG-Video-Recorder/issues).

## 📊 Stand der Dinge

Getestet auf einem PC mit RTX 3050 Ti und BeamNG.drive 0.41:

| | Ergebnis |
|---|---|
| Aufnahme | 15 Sekunden, 1440p60, Ultra |
| Bilder | 900 von 900 |
| Größter Zeitfehler | 1,5 ms |
| Tempo (frühere Testversion) | rund 2 Sekunden pro Bild |

> [!IMPORTANT]
> **v0.02 BETA:** Ton, Neuaufnahme fehlerhafter Bilder, gleichzeitiges Speichern und Warteschlange sind bisher nur mit
> einem simulierten Spiel getestet, noch nicht in BeamNG selbst.

## 🗺️ Roadmap

- [x] Replays Bild für Bild als MP4
- [x] Fenster mit allen Einstellungen
- [x] Warteschlange und Herunterfahren
- [ ] Motion Blur
- [ ] Kamerawechsel vorher aufzeichnen, später mit Keyframes
- [x] Ton (wird noch in BeamNG getestet)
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
