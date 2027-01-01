# Für Entwickler

## Ordnerstruktur

| Pfad | Inhalt |
|---|---|
| `mod/` | BeamNG-Mod als Lua-Dateien |
| `helper/` | Python-Fenster und Aufnahme-/Encodierungskern |
| `installer/` | C#-Installer |
| `tools/` | Build-Skripte |
| `diag/` | Diagnose-Mod |
| `docs/` | Bilder und Projekt-Dokumentation |

## Komponenten

- `helper/videorekorder.py`: Tkinter-Benutzeroberfläche
- `helper/recorder.py`: Auftragsverwaltung, Rendering-Pipeline, FFmpeg und Warteschlange
- `helper/updater.py`: Update-Suche und Installation
- `mod/lua/ge/extensions/videoRekorder.lua`: Replay-Steuerung und Mod-Zustandsautomat
- `installer/Setup.cs`: Windows-Installer

## Voraussetzungen

- Windows
- Python 3.10 oder neuer
- pytest
- numpy
- Pillow
- Lua für die Diagnose und Mod-Tests
- FFmpeg

## Tests

```powershell
python -m pytest tests -q
python -m pytest diag/tests -q
```

Die normalen automatisierten Tests benötigen kein BeamNG. Probeläufe im Spiel müssen separat auf einem Test-PC durchgeführt werden.

## Bauen

```powershell
python tools/build_installer.py
python tools/build.py --ffmpeg <Pfad zu ffmpeg.exe>
python tools/build_diag.py dist/BeamNG-Diagnose
```

Mod- und Helper-Versionen müssen vor einem Paketbau übereinstimmen. Mod-ZIPs werden mit Python `zipfile` und `/` als Pfadtrenner erzeugt.

## Entwicklungsregeln

- Keine BeamNG-API auf Vermutung verwenden.
- Keine Spielcode- oder fremden Mod-Dateien lizenzwidrig übernehmen.
- Grafikeinstellungen immer sichern und zurücksetzen.
- Keine Warteschleifen in der Lua-Game-Schleife.
- Bilder erst löschen, nachdem sie erfolgreich in Videoausgabe integriert wurden.
