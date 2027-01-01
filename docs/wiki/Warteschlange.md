# Warteschlange

Mit der Warteschlange können mehrere Replays hintereinander aufgenommen werden.

## Queue erstellen

1. Öffne ein Replay oder wähle es aus.
2. Stelle Start, Dauer, Kamera und Einstellungen ein.
3. Klicke auf **Hinzufügen**.
4. Wiederhole den Vorgang für weitere Replays.
5. Klicke auf **Alle aufnehmen**.

Die Warteschlange startet die Aufnahmen nacheinander. Beim Abschalten nach Abschluss fährt der PC herunter, wenn **PC danach herunterfahren** aktiviert ist.

## Unterbrochene Aufnahme

Wenn eine Aufnahme endet, bevor alle Bilder vorhanden sind, bietet das Programm beim nächsten Start das Fertigstellen aus den vorhandenen Daten an. Fertige Bildblöcke können als FFV1-/MP4-Videoteile weiterverarbeitet werden.

## Statusdateien

Jeder Auftrag besitzt einen eigenen Ordner. Dazu gehören unter anderem:

- `status.txt`: Zustand, Bildanzahl und gewählte Methode
- `stop.txt`: Stop-Anforderung
- `log.txt`: Auftragsprotokoll
- `parallel.txt`: aktuelles Parallel-Speicherlimit
- nummerierte Bilder
- `pack/`: verlustfreie Zwischenbilder
- `video/`: erzeugte MP4-Videoteile
