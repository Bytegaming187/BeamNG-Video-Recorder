# BeamNG Video Recorder

BeamNG Video Recorder rendert BeamNG-Replays **Bild für Bild** und erstellt daraus eine MP4. Die Aufnahme läuft nicht in Echtzeit: Jedes Spielbild darf beliebig lange berechnet werden, im fertigen Video erscheint es in der eingestellten FPS-Rate.

> [!IMPORTANT]
> Das Projekt befindet sich in der Beta. Einige Funktionen wurden nur mit der vorhandenen Testumgebung oder auf einem einzelnen Test-PC geprüft.

## Inhalt

- [Installation](Installation): Voraussetzungen, Installer und Windows-Hinweise
- [Schnellstart](Schnellstart): Von der ersten Aufnahme zum fertigen Video
- [Einstellungen](Einstellungen): Auflösung, FPS, Encoder, Grafik und Bildformat
- [Warteschlange](Warteschlange): Mehrere Replays und automatisches Herunterfahren
- [Technik](Technik): Zusammenspiel von Mod, Programm und FFmpeg
- [Fehlerhilfe](Fehlerhilfe): Abbruch, Grafikeinstellungen, Speicherplatz und Windows
- [Für Entwickler](Entwicklung): Aufbau, Tests und Build
- [Status und Roadmap](Status-und-Roadmap): Geprüfte Funktionen und bekannte Grenzen
- [FAQ](FAQ): Häufige Fragen

## Kurz erklärt

| Rolle | Aufgabe |
|---|---|
| BeamNG-Mod | Steuert das Replay, ändert die Grafik und nimmt Bilder auf |
| Python-Programm | Verwaltet Aufträge, Warteschlange, Fortschritt und Updates |
| FFmpeg | Packt Bilder und erstellt MP4-Videoteile und die fertige Datei |

Die Software verwendet auf dem PC keinen dauerhaften Netzdienst. Nur die Update-Suche braucht eine Internetverbindung.
