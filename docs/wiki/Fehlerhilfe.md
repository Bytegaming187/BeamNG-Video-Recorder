# Fehlerhilfe

## Aufnahme startet nicht

1. Prüfe, ob BeamNG.drive läuft.
2. Beende alte BeamNG-Sitzungen.
3. Starte das Programm neu und danach BeamNG.
4. Lade das Replay erneut.
5. Prüfe den aktuellen Eintrag in `status.txt` oder `log.txt` des Auftragsordners.

## Replay oder Karte wird nicht geladen

- Verwende den aktuellen BeamNG-Benutzerordner.
- Stelle sicher, dass das Replay noch vorhanden ist.
- Bei einer Warteschlange muss die Replay-Datei ladbar sein.
- Prüfe Großbuchstaben, Leerzeichen und Pfadgrenzen.

## Grafikeinstellungen wurden nicht zurückgesetzt

Startet nach einem Absturz die nächste BeamNG-Sitzung, kann die Mod die gespeicherten Einstellungen aus `restore.txt` wiederherstellen. Falls Werte weiterhin falsch sind, setze sie im Spiel manuell zurück und sende bei Bedarf das Job-Log.

## Speicherplatz wird knapp

- Verwende JPG für kleinere Zwischendaten, wenn kleine Kompressionsverluste akzeptabel sind.
- Wähle eine niedrigere Auflösung.
- Verwende lokalen Speicher statt NAS für Bilder und Encoding.
- Lösche keine laufenden Jobordner manuell.

## Video wird nicht vollständig

- Prüfe, ob das Ergebnis aus fertigen Videoteilen wiederholt werden kann.
- Verwende die Funktion zum Fertigstellen unterbrochener Aufnahmen.
- Lösche fertige Teildateien nicht.
- Prüfe `ffmpeg`-Fehler im Job-Log.

## Windows-Schutz meldet eine Warnung

Das Projekt nutzt kein digital bezahltes Zertifikat. Die Meldung ist keine automatische Virenprüfung. Wenn der konkrete Release-Installer heruntergeladen wurde, kann **Weitere Informationen → Trotzdem ausführen** verwendet werden.
