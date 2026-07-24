# wikifolio-Tracker

Beobachtet fremde wikifolio-Musterdepots und merkt sich alle Trades dauerhaft.

## Starten

Doppelklick auf **Start-Tracker.command** — dann im Browser:
http://localhost:8793 (oder über den Tool-Hub: http://localhost:8800)

## Erster Start: einmal anmelden

wikifolio zeigt Trades und Portfolio nur angemeldeten Nutzern. Ein kostenloses
Konto genügt, Geld einzahlen ist nicht nötig.

Oben erscheint ein roter Hinweis mit dem Knopf **„Jetzt bei wikifolio anmelden"**.
Es öffnet sich ein Browserfenster — du tippst dort selbst.
**Die App speichert kein Passwort.** Gespeichert wird nur die Sitzung.
Läuft sie ab, meldest du dich einmal neu an; das Dashboard sagt dir Bescheid.

## Dateien

| Datei | Was sie bewirkt |
|---|---|
| `server.py` | die Website auf Port 8793 + der Wecker, der im Takt nachschaut |
| `wikifolio.py` | der Draht zu wikifolio.com (Anmeldung, Kurse, Portfolio, Trades) |
| `db.py` | die Datenbank — merkt sich alle Trades dauerhaft |
| `templates/`, `static/` | das Aussehen |
| `mockup.html` | der Entwurf von vor dem Bau, nur zum Nachschauen |

## Wo die Daten liegen

Nicht im Projektordner, sondern in
`~/Library/Application Support/wikifolio-tracker/` —
sonst würde die gültige wikifolio-Sitzung bei aktivem iCloud-Sync von
`~/Documents` in die Cloud wandern.

* `tracker.db` — alle Trades, Positionen, Einstellungen
* `profile/` — die gespeicherte Anmeldung
* `rohdaten/` — die letzten Antworten von wikifolio, nur zur Fehlersuche

## Zwei Dinge, die man wissen muss

* **wikifolio zeigt Trades verzögert**, je nach wikifolio erst nach Handelsschluss.
  Zum Nachhandeln in Echtzeit taugt das nicht.
* **Automatisches Abrufen ist bei wikifolio nicht ausdrücklich vorgesehen.**
  Deshalb: Sicherheitsabstand von 1,5 Sekunden zwischen Anfragen, standardmäßig
  nur werktags 8–22 Uhr. Theoretisch bleibt ein Sperr-Risiko fürs Konto.
