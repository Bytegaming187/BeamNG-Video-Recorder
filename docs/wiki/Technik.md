# Wie das Programm funktioniert

## Warum es nicht live aufnimmt

Eine normale Bildschirmaufnahme läuft mit der Echtzeit des PCs. Die Bildrate sinkt, wenn das Spiel langsamer läuft. Der Recorder bewegt das Replay stattdessen in kleinen Schritten weiter und gibt jedem Spielbild Zeit zum Rendern. Der genaue Replay-Timestamp wird auf die Ziel-FPS verteilt.

Ein Beispiel: 10 Sekunden bei 60 FPS bedeuten 600 Frames. Falls ein Frame 2 Sekunden benötigt, dauert die Aufnahme etwa 20 Minuten. Das fertige Video enthält trotzdem 600 gleich lange Frame-Zeitpunkte.

## Drei Komponenten

**1. Die BeamNG-Mod**

- Prüft und lädt Aufträge
- Sichert Grafikeinstellungen
- Bewegt das Replay
- Speichert Bilder
- Meldet Fortschritt und Fehler
- Stellt Grafikeinstellungen zurück

**2. Das Python-Programm**

- Bietet das Fenster
- Erstellt Aufträge und Warteschlangen
- Überwacht Heartbeat, Status und Speicherplatz
- Führt FFmpeg aus
- Verwaltet Updates

**3. FFmpeg**

- Packt PNG/JPG-Folgen verlustfrei als FFV1 beziehungsweise verlustfrei über Zwischencontainer
- Erstellt Videoteile
- Fügt die Teile zur fertigen MP4 zusammen

## Dateiaustausch

Ohne Netzwerkkommunikation werden Dateien im BeamNG-Benutzerordner ausgetauscht:

- `videoRekorder/job.txt`: Auftrag
- `videoRekorder/heartbeat.txt`: Lebenszeichen des Helfers
- `videoRekorder/game.txt`: Replay- und Kameradaten
- `videoRekorder/info.txt`: verfügbare Kamera- und Grafikdaten
- `videoRekorder/restore.txt`: zu restaurierende Grafikeinstellungen
- `<job>/status.txt`: aktueller Aufnahmezustand

Der genaue Benutzerordner wird zur Laufzeit ermittelt und nicht fest in den Programmcode geschrieben.
