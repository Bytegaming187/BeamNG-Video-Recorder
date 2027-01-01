# BeamNG Video Rekorder

Mod für BeamNG.drive, die Replays **Bild für Bild** (offline) rendert und als `.mp4` exportiert.
Die Grafik darf dabei auf Maximum stehen, auch wenn der PC das live nicht flüssig schafft:
Ein Bild darf beliebig lange dauern, das fertige Video läuft trotzdem mit exakt 60 FPS.

## Zusammenarbeit

- Mit dem Nutzer Deutsch sprechen, einfach erklären, Schritte zum Testen genau angeben.
- Code, Bezeichner und Code-Kommentare auf Englisch. Oberfläche auf Deutsch und Englisch.
- **BeamNG läuft nicht auf dem Entwicklungs-PC.** Im Spiel testet nur der Nutzer auf dem Test-PC.
  Nie behaupten, etwas funktioniere im Spiel, solange kein Log oder Ergebnis vom Test-PC vorliegt.
- Testrunden sind teuer: pro Runde mehrere Fragen klären, viel loggen, kurze Testanleitung mitgeben.
- Nach jeder Testrunde Roadmap und "Gesicherte Erkenntnisse" hier aktualisieren.
- gebe dem Benutzer die fertige mod und er legt diese Mod in das NAS

## Anforderungen

| Thema | Entscheidung |
|---|---|
| BeamNG-Version | Neueste (Stand Dezember 2026: 0.41) |
| Standardformat | 2560x1440, 60 FPS, MP4 |
| Bedienung | Fenster im Spiel, Hilfsprogramm erzeugt im Hintergrund die MP4 |
| Ablauf | Nutzer startet BeamNG und danach genau ein Programm, das den Rest übernimmt |
| Extras | Ton, Motion Blur, Kamerafahrten, Warteschlange |
| Zielgruppe | Spätere Veröffentlichung |

## Geplante Architektur

1. **Mod (GE-Lua)**: sichert die Grafikeinstellungen, rückt das Replay pro Spielbild um exakt `1/fps`
   weiter, speichert das jeweils vorige Bild und meldet den Fortschritt. Startet nur auf Auftrag.
2. **Programm (Python, `helper/`)**: `videorekorder.py` ist das Fenster (tkinter), `recorder.py` der Kern.
   Nur Standardbibliothek. Das Paket enthält ein eigenes Python, auf dem Test-PC wird nichts installiert.
   `sound.py` nimmt den Ton auf (WASAPI über ctypes), `report.py` schreibt den Absturzbericht.
   Gleichzeitig laufende Stufen: Bilder prüfen -> Videoteile (`video/`, Gruppen von 50) -> MP4. Schlägt das direkte
   Kodieren fehl (oder auf Wunsch), entsteht vorher FFV1 (verlustfrei, `pack/`). Beide Wege geben bitgleiche Videos.
   Fertige Teile heißen `<erstes Bild>_<Anzahl>`, daraus lässt sich eine unterbrochene Aufnahme fortsetzen.
3. **Austausch über Dateien** im BeamNG-Benutzerordner `videoRekorder/`: `job.txt` (Auftrag), `heartbeat.txt`
   (Programm lebt), `game.txt` (Replay und Stelle), `info.txt` (Grafikstufen), `restore.txt` (gesicherte Grafik),
   `<job>/status.txt`, `<job>/stop.txt`, nummerierte Bilder. Keine Netzwerkverbindung nötig.

Struktur:

```
mod/        Inhalt der Mod-ZIP
helper/     Programm (Fenster und Kern) für den PC mit BeamNG und Anleitung
tests/      Simuliertes Spiel und Tests (nur lokal, im Repo vom Nutzer gelöscht: nicht wieder hochladen)
tools/      Build-Skripte
diag/       Diagnose-Mod aus Phase 0
```

### Ablauf pro Bild

1. In `onUpdate` das Tempo so setzen, dass das nächste Spielbild genau auf `start + n / fps` liegt.
   Immer aus dem Index rechnen, nie `dt` aufaddieren. Das Replay hält dabei nicht an.
2. Die Ansicht zeigt in `onUpdate` noch die Stelle des vorigen `onUpdate`. Dieses Bild wird gespeichert.
3. Die Kamera bekommt über `core_camera.onPreRender` die Replay-Zeit, die wirklich vergangen ist.
4. Schneller Weg "engine": Das Replay steht kurz, `createScreenshot2` nimmt auf und speichert im Hintergrund.
   Wie viele Bilder gleichzeitig gespeichert werden (1 bis zum gewählten Maximum, höchstens 12), entscheidet `Governor` in `recorder.py` laufend
   nach gemessenem Tempo, Prozessorlast und freiem Speicher und schreibt es in `<job>/parallel.txt`.
   Das empfohlene Maximum kommt aus `leistung.json` (gemessen) oder aus `recommend_parallel` (Threads, RAM).
   Welcher Weg schneller ist, misst die Mod vor jeder Aufnahme. Danach Punkt 1 und 2 als Weg "view".
5. Nach dem letzten Bild: Zustand `verify`. Das Programm prüft jedes Bild (PNG-Prüfsummen, Helligkeitsausreißer) und
   schreibt fehlerhafte in `retake.txt`, die Mod nimmt sie neu auf (`approach`: 1,5 s vorher einsteigen). `checked.txt` beendet das.
   Was sich nicht neu aufnehmen lässt, wird durch das Nachbarbild ersetzt und gemeldet.
6. Zustand `sound`: Grafik zurücksetzen, Replay einmal in normalem Tempo. Uhrenabgleich über `sound_clock.txt`
   (`os.clock` gegen QPC), Positionen in `sound_log.txt`. Fehler beim Ton dürfen das Video nie gefährden.
7. Nur wenn das Packen nicht nachkommt, hält das Replay an. Ersatzweg ohne eigene Ansicht: anhalten, Screenshot.

## Regeln

- **Keine BeamNG-API raten.** Funktionsnamen erst verwenden, wenn sie in den Lua-Dateien der
  installierten Version, der offiziellen Doku oder einem Log vom Test-PC belegt sind.
- API-Zugriffe in einem Modul kapseln, damit Spiel-Updates nur eine Stelle betreffen.
- Keine Spieldateien verändern. Geänderte Spieleinstellungen nach Ende, Abbruch und Fehler zurücksetzen.
- Lua darf die Spielschleife nicht blockieren: Zustandsautomat über Update-Hooks, keine Warteschleifen.
- Bilder zuerst unter temporärem Namen schreiben und dann umbenennen, falls die API das erlaubt.
  Sonst muss der Helfer die Vollständigkeit prüfen.
- Bilder nur löschen, wenn sie erfolgreich im Video sind. Nie Dateien außerhalb des Auftragsordners löschen.
- Speicherplatz vor und während des Renderns prüfen. 1440p-PNGs brauchen grob geschätzt
  10 bis 25 GB pro Videominute, deshalb laufend encodieren.
- Lokal rendern, nicht direkt auf das NAS.
- Mod-ZIP mit Python `zipfile` und `/` als Pfadtrenner bauen, nicht mit `Compress-Archive`.
- Benutzerordner nicht fest eintragen, der Pfad hängt von der BeamNG-Version ab.
- Keinen Code und keine Dateien aus dem Spiel oder fremden Mods übernehmen, wenn die Lizenz das nicht erlaubt.

## Roadmap

### Phase 0: Machbarkeit (erledigt am 31.12.2026)
- [x] Diagnose auf dem Test-PC gelaufen, Ergebnisse unter "Gesicherte Erkenntnisse"
- [x] Weg festgelegt: Replay über das Tempo Bild für Bild vorrücken (Ausweichweg 1 und 2 kombiniert)
- [ ] Offen: Partikel, Rauch und Räder im fertigen Video beurteilen

### Phase 1: Grundversion (MVP)
- [x] Ganzes Replay rendern, Belichtung der Hauptansicht übernehmen, laufend kodieren, MP4 erzeugen
- [x] Automatische Tests ohne BeamNG
- [x] Probelauf (10 Sekunden) am 31.12.2026: 600 Bilder, Helligkeit stimmt, aber 2,5 s pro Bild und Ruckler
- [x] Zweiter Test: Absturz durch BMP, in Version 3 behoben
- [x] Dritter Test (Version 3): 900 Bilder, 1440p60, laut Nutzer "perfekt", Grafik zurückgesetzt, aber 2,0 s pro Bild
- [x] Vierter Test (Version 5, 01.01.2027): 600 Bilder, aber Weg "view" mit 2,1 s pro Bild, parallel war nicht möglich
- [ ] Fünfter Test (Version 6): "Tempo: Schnell", 1080p, Ton, Kamerasprünge (`camera.txt`)
- [ ] Ganzes Replay auf dem Test-PC

**Fertig, wenn:** 10 Sekunden Replay genau 600 Bilder und eine flüssige 1440p60-MP4 ergeben.

### Phase 2: Fenster (als Python-Programm neben dem Spiel)
- [x] Start, Länge, Auflösung, FPS, Encoder, Qualität, Grafikstufe, Fortschritt, Restzeit, Stopp
- [x] Aufnahme unabhängig vom Replay starten und stoppen
- [x] Spiel-UI ausblenden, Grafik sichern und zurücksetzen (auch nach Absturz)
- [x] Auf dem Test-PC bestätigt (Version 3)

### Phase 3: Warteschlange und Fortsetzen
- [x] Mehrere Replays nacheinander rendern (im Spiel noch nicht geprüft)
- [x] Unterbrochene Aufnahme als Video fertigstellen
- [ ] Nach Absturz beim letzten vollständigen Bild weiterrendern
- [x] Optional PC nach Abschluss herunterfahren

### GitHub-Issues (P3 = höchste, P1 = niedrigste Priorität)
Alles in Version 6 (v0.02 BETA) eingebaut und mit dem simulierten Spiel getestet, **im Spiel noch nicht geprüft**:
- [x] #6 Renderdauer, #3 Parallel/Gruppen, #4 fehlerhafte Bilder neu aufnehmen, #1 Ton, #11 Absturzbericht
- [ ] P2: #5 Performance-Monitor, #7 BeamNG-Version in den Releases und im Updater, Changelogs
- [ ] P1: #2 Wiki, #8 Entwickler-API, #10 Sicherheitsrichtlinie

### Phase 4: Motion Blur
- [ ] Mehrere Zwischenbilder pro Videobild rendern und mischen (z. B. 8 oder 16)
- [ ] Shutter-Winkel einstellbar, Vorgabe 180 Grad
- [ ] Mehrfache Renderzeit im Fenster anzeigen

### Phase 5: Kamera-Aufnahme und Kamerafahrten (Wunsch vom 31.12.2026)
Ziel: Die Kameraregie wird **vor** dem Rendern in Echtzeit aufgezeichnet und beim Rendern exakt wiederholt.
- [ ] Im Programm "Play" drücken: Das Replay läuft in normalem Tempo, der Nutzer schaltet im Spiel wie gewohnt um
- [ ] Jeden Kamerawechsel mit Replay-Zeit und Kameraname speichern, pro Replay als Datei
- [ ] Beim Rendern zur gespeicherten Replay-Zeit umschalten, genau auf das Videobild
- [ ] Liste der Wechsel im Programm zeigen: Zeit ändern, Kamera ändern, löschen, neu aufnehmen
- [ ] Später Keyframes: Zeit, Position, Richtung, Sichtfeld, weiche Übergänge
- [ ] Später mehr Kameraeinstellungen: Sichtfeld, Abstand, Glättung, Tiefenschärfe
- [ ] Vorher prüfen, ob vorhandene Kamerapfade (`core_paths`, `cameraModes/path.lua`) nutzbar sind
- Bekannt: `core_camera.getActiveCamName()` ist belegt, `setByName` noch nicht (Version 4 schreibt die
  vorhandenen `set…`-Funktionen als "camera function" in `info.txt`)

### Phase 6: Ton
- [x] Replay zusätzlich in Echtzeit mit normaler Grafik abspielen und nur den Ton aufnehmen (im Spiel noch nicht geprüft)
- [x] Ton automatisch mit dem Video synchronisieren (Versatz durch die Tonpuffer des Spiels noch messen)
- [ ] Bei Kamerafahrten denselben Kamerapfad für die Tonaufnahme verwenden

### Phase 7: Veröffentlichung
- [ ] Deutsch und Englisch vollständig
- [ ] Aktuelle Regeln des BeamNG-Repositorys prüfen, besonders zu externen Programmen
- [ ] Helfer voraussichtlich getrennt von der Mod anbieten, FFmpeg-Lizenz beachten
- [x] Installer (`installer/`, C#) mit Paketauswahl, Prüfung, Reparatur und Entfernen
  (v0.01 BETA laut Nutzer in Ordnung; nicht signiert, Windows-Warnung ist in der README erklärt)
- [x] Update-Suche im Programm (`helper/updater.py`)
- [ ] Anleitung, Fehlerhilfe und Test auf einem frischen System

## Gesicherte Erkenntnisse

- Laut offizieller Doku sind Replays keine Videos. Für Videos wird dort externe Aufnahmesoftware empfohlen.
- Ein vorhandener Mod (glTF Sequence Exporter) exportiert Replays bereits bildweise als 3D-Daten.
  Sein Autor warnt vor nicht ganz genauer Bildfolge.
- Laut demselben Mod hängt die Replay-Bildrate von den FPS bei der Aufnahme ab. Replays also
  möglichst mit niedriger Grafik und hohen FPS aufnehmen und erst zum Rendern hochstellen.

Gemessen auf dem Test-PC mit 0.41.0.0 (31.12.2026):
- `core_replay.seek(0..1)` springt nur auf grobe Stützpunkte (ca. 1 pro Sekunde). Für Einzelbilder ungeeignet.
- Das Replay rückt pro Spielbild um `dtReal` des vorigen Bildes mal Tempo vor (Abweichung ca. 1 %).
  `core_replay.setSpeed` nimmt beliebige Werte, getestet bis 0.02.
- `core_replay.state` enthält `positionSeconds`, `totalSeconds`, `paused`, `state` ("playback") und `loadedFile`.
- `render_renderViews.takeScreenshot` speichert 1440p, legt aber jedes Mal eine neue Ansicht an. Deren
  Belichtung startet falsch, die Bilder sind viel zu hell. Das Spiel löst das mit `copyMainViewExposure`.
  Die Mod behält deshalb eine Ansicht und überträgt `currentExposure` der Ansicht "main".
- `screenshot.doScreenshot(nil, nil, pfadOhneEndung, "png")` ist der normale Screenshot in Fenstergröße (Ersatzweg).
- Neue ZIPs im Ordner `mods` lädt BeamNG sofort im laufenden Spiel.
- Benutzerordner: `%LOCALAPPDATA%\BeamNG\BeamNG.drive\current`.
- Ein PNG in 1440p braucht ca. 4,5 MB, also ca. 16 GB pro Videominute.

Aus dem ersten Probelauf (Version 1, 10 Sekunden, 31.12.2026):
- Ansicht mit übertragener Belichtung stimmt (view 111,2 / main 111,2). Zeitfehler über das Tempo: 0,00 ms.
- 600 Bilder brauchten rund 25 Minuten. Etwa 2 s pro Bild entstanden beim Anhalten, Warten und PNG-Speichern.
- `dtReal` ist begrenzt (ca. 0,1 s) und taugt nicht als Uhr. Echte Dauer mit `os.clock` messen.
- Jede neue Datei löst `onFileChanged` in allen Mods aus (`customLightFlares` schreibt dann Fehler ins Log).
- Harte Bildsprünge im Video waren Kamerawechsel im Spiel (Zeilen `Camera switched to` in `beamng.log`).

Aus dem zweiten Test (Version 2, 31.12.2026, Absturz vor dem ersten Bild):
- `view:saveToDisk` mit `.bmp` beendet das Spiel mit einem Fatal-Assert ("only support R8G8B8"). `pcall` hilft
  dagegen nicht. **Nur PNG verwenden, nie andere Formate im Spiel ausprobieren.**
- `getOverallQualityPresets()` liefert flache Tabellen: Lowest, Low, Normal, High, Ultra, SteamDeck.
  "Ultra" ließ sich mit allen 17 Werten setzen. Der Kamera-Haken wird aufgerufen.
- FPS-Bremsen heißen `fpsLimitEnabled`, `fpsLimitBackgroundEnabled` (30 FPS im Hintergrund) und `vsync`.
- Der Filter für `onFileChanged` griff nicht (Vermutung: andere Schreibweise des Pfads). Version 3 protokolliert die Pfade.

Aus dem dritten Test (Version 3, 15 s in 1440p60 mit "Ultra", 31.12.2026):
- 900 Bilder in 1799 s. Davon **1664 s nur `view:saveToDisk`** (1,85 s pro Bild, PNG auf dem Hauptthread).
  Rendern kostet nur ca. 0,15 s pro Bild. Größter Zeitfehler 1,54 ms, alle Einstellungen zurückgesetzt.
- Mehrere Spielinstanzen sind auf dem Test-PC nicht möglich: beim Laden waren nur 0,8 GB RAM frei, 4 GB VRAM.
- Das Spielfenster hat 1920x1080. Für 1440p muss `createScreenshot2` mit Faktor 2 aufnehmen (4K), das
  Programm verkleinert beim Packen.
- Die Engine hält eine eigene Referenz auf das globale `onFileChanged`, Ersetzen in `_G` wirkt nicht.
  Version 4 filtert deshalb in `extensions.hook`.
- `createScreenshot2(p)` liefert eine Nummer, danach ruft die Engine `screenshot.screenshotTaken(id)` und
  `screenshot.screenshotSaved(id, result, datei)` auf (aus `screenshot.lua`).
- `core_replay.loadFile(datei, autoplay)` lädt auch die passende Karte.

Aus dem vierten Test (Version 5, 10 s in 1440p60 mit "Ultra", 01.01.2027):
- `getMaxSafeScreenshotSuperSampling` erlaubt auf der 4-GB-Karte keinen Faktor 2. `createScreenshot2` geht dort also nur in
  Fenstergröße. Deshalb gibt es "Tempo: Schnell" (Faktor 1, Programm rechnet hoch).
- 600 Bilder in 1255 s, davon 1185 s `view:saveToDisk`. 608 Zwischenschritte ohne Bild.
- Der Filter in `extensions.hook` wirkt: 3372 Dateimeldungen abgefangen. `core_camera.setByName` existiert.
- Kamera "external" springt in den ersten ca. 30 Bildern stark und später leicht. Verdacht: eine andere Mod im Spiel legt
  einen Wackelfilter über alle Kameras. `camera.txt` zeichnet ab Version 6 Position und Zeitschritt auf.
- `beamng.log` hat Zeilen `Zeit|Stufe|Quelle|Text`, Absturzdateien liegen in `temp/crashReports`.

Auf dem Entwicklungs-PC gemessen (Version 6, 1440p):
- Direkt kodieren statt FFV1 dazwischen: 0,08 statt 0,40 s Rechenzeit pro Bild, Video bitgleich (gleiche MD5).
- Gruppen von 10 / 25 / 50 Bildern: 2,9 / 2,0 / 1,8 s für 50 Bilder. Bildprüfung: ca. 8 ms pro Bild.
- Tonaufnahme eines einzelnen Programms funktioniert unter Windows 10 19045, andere Programme sind nicht zu hören.

Noch **nicht** im Spiel geprüft (Version 4): ob die Engine wirklich im Hintergrund und parallel speichert,
Bildeindruck mit Faktor 2, Filter in `extensions.hook`, `core_camera.setByName`, Laden aus der Warteschlange.
Alles wird vorher ausprobiert, hat einen Ersatzweg und steht im Log.

## Entwicklungs-PC

- Windows 10, Python 3.10, Node.js und Git vorhanden. FFmpeg ist nicht im PATH.
- Git-Repository: https://github.com/Bytegaming187/BeamNG-Video-Recorder (**öffentlich**). Nur auf Wunsch des Nutzers hochladen.
  Persönliches (NAS-Pfad, PC-Daten, Namen) gehört in `CLAUDE.local.md`, die nicht hochgeladen wird.
- Tests: `python -m pytest tests -q` (ca. 5 Minuten; mit `-k` in höchstens 4 Teile auf einmal, sonst ist der PC überlastet) und für die Diagnose `python -m pytest diag/tests -q` (Lua 5.4 aus der EDB-Installation, sonst Variable `LUA` setzen).
- Paket bauen: `python tools/build.py --ffmpeg <pfad zu ffmpeg.exe>` nach `dist/BeamNG-Video-Rekorder`
  (vorher `mod/`, `helper/` und `MOD_VERSION` in beiden Teilen abgleichen).
  Die beigelegte `ffmpeg.exe` ist ein GPL-Build, vor einer Veröffentlichung Lizenz klären.
- Diagnose bauen: `python tools/build_diag.py dist/BeamNG-Diagnose` (nicht selbst auf das NAS legen)
- Installer bauen: `python tools/build_installer.py`. Version steht nur in `helper/updater.py` (`VERSION`, z. B. `0.01-beta`),
  Release-Tag ist `v0.01-beta`, Betas sind Prereleases. Reihenfolge: 0.01-beta < 0.01 < 0.02 < 0.1 < 1.0.
  Die Datei muss `BeamNG-Video-Recorder-Setup-<version>.exe` heißen, sonst findet die Update-Suche sie nicht.
  FFmpeg wird nie mitgeliefert, sondern mit fester Prüfsumme von gyan.dev (GitHub) geladen.
- `diag/tests/fake_game.lua` prüft nur die Logik und belegt nichts über die echte BeamNG-API.
- Ergebnisse vom Test-PC enthalten Kopien von Spieldateien (`gamesrc__*`): nur lesen, nie veröffentlichen.
