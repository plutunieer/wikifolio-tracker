# Stand der Aktien-Analyse — 13.08.2026

## NEU 13.08.2026, Teil 2: Punktesystem auf die Kaufzeitpunkt-Tabelle angewandt

`skripte/kaufzeitpunkt_punkte.py` → `~/Desktop/aktien-kaufzeitpunkt-punkte.html`.
Feste Grenzwerte aus dem Kennzahlen-Katalog, Kategorie-Gewichte per Schieberegler
(Start 20 % je Block). Details, Grenzwert-Tabelle und der dabei gefundene
Dividenden-Split-Fehler stehen im Projekt-`CLAUDE.md`, Abschnitt „STAND 13.08.2026".

Dafür fünf Kennzahlen in `edgar_kennzahlen.py` / `kaufzeitpunkt_bauen.py`
nachgerechnet: KCV, Umsatzwachstum, Gewinnwachstum, Ausschüttungsquote,
Dividendenwachstum (inkl. Vorjahreswert aus EDGAR).

## NEU 13.08.2026, Teil 1: Kennzahlen zum Kaufzeitpunkt, sauber aus Originalquellen

Die alte Kaufzeitpunkt-Auswertung (`kpi_rueckwirkend.py`, `daten/rueck-cache/`) ist
**ersetzt**. Sie hing allein an Yahoo und hatte Split-Fehler. Neu:

| Skript | Was es tut |
|---|---|
| `edgar_kennzahlen.py` | Bilanzzahlen aus **SEC EDGAR companyfacts** mit echtem Einreichungsdatum (`filed`) → `daten/edgar-cache/` |
| `kaufzeitpunkt_bauen.py` | Kurse + Splits + Rechnen der 10 Kennzahlen → `daten/kaufzeitpunkt.json` |
| `kaufzeitpunkt_html.py` | Seite + CSV auf den Schreibtisch (`aktien-kaufzeitpunkt.html/.csv`) |

Ergebnis: 63 Positionen, davon **39 mit Kennzahlen** (35 aus EDGAR, 4 aus Yahoo),
85 % der 390 Kennzahl-Felder gefüllt. Kaufdatum = **erster** Kauf eines Top-wikifolios.

**Fünf Fehler, die dabei gefunden und behoben wurden — nicht wieder einbauen:**
1. **Aktiensplits.** Yahoo-Kurse sind auf heute umgerechnet, EDGAR-Werte je Aktie
   stehen im Stand ihres Berichtstags. Ohne Umrechnung war Nvidias KGV 40-fach zu
   niedrig (3,9 statt 158). Bezugstag ist in beiden Fällen das **Einreichungsdatum**.
2. **Veraltete Einzelwerte.** `max(end)` je Begriff zog bei Broadcom ein Eigenkapital
   von 2019. Jetzt Anker-Geschäftsjahr aus Umsatz/Bilanzsumme/Gewinn, ±12 Tage.
3. **Währungs-Mischung.** Barrick/Kinross/Pan American notieren in Toronto in CAD,
   STMicro in Paris in EUR — bilanzieren aber in USD. Jetzt wird für diese vier der
   **US-Kurs** derselben Stammaktie genommen (`US_NOTIERUNG` in `kaufzeitpunkt_bauen.py`).
4. **ROIC-Explosion.** Kapital = EK + Schulden − Kasse ging bei Palantir gegen null
   (−86.596 %). Die Kasse wird nicht mehr abgezogen.
5. **Halbe EBITDA.** Bei Broadcom lag nur die Sachabschreibung vor (0,6 Mrd.), nicht
   die Firmenwert-Abschreibung (11 Mrd.). Teile werden nur addiert, wenn **beide** da sind.

**Drei Lücken, die bleiben** (stehen auch in der HTML-Seite):
- Deutsche/europäische Werte vor 2023 (Bayer, Rheinmetall, Infineon, Commerzbank,
  Lufthansa, Porsche): EDGAR kennt sie nicht, Yahoo reicht nur ~4 Jahre. Bräuchte
  SimFin/EODHD/Finage oder Geschäftsberichte von den IR-Seiten.
- Sieben Aktien ohne jedes Kaufdatum (Texas Instruments, Evotec, AT&S, MBB, Samsung,
  Siemens Energy, WashTec) — wikifolio gibt Trades nur bis Januar 2022 heraus.
- Acht Positionen sind keine Aktien (ETFs, Zertifikate, Optionsschein, SpaceX).

**Nicht committet.** Nächster Schritt bleibt Auftrag 6 (siehe unten).

---

# Alter Stand — 10.08.2026

Ausgewertet werden die **Top-10-wikifolios nach 5-Jahres- und 10-Jahres-Rendite**,
deren Depots, die enthaltenen Aktien und deren Kennzahlen. Ziel des Nutzers:
ein **Punktesystem mit Grenzwerten**, um daraus einen ETF aus ~50 wachstumsstarken
Firmen für Langfrist-Anlage zusammenzustellen.

Alles hier ist **Auswertung, kein Teil der Tracker-App**. Die App (server.py, db.py,
wikifolio.py) ist davon unberührt.

---

## Fertige Ergebnisse (liegen auf dem Schreibtisch)

| Datei | Inhalt |
|---|---|
| `top-wikifolios-uebersicht.html` | Beide Top-10-Ranglisten, alle 16 Depots aufklappbar, Überschneidungen, 13 Levermann-Kennzahlen |
| `aktien-punktesystem.html` | **Das Hauptergebnis.** 17 Kennzahlen × 54 Aktien, Grenzwerte aus der Verteilung, Blockgewichte als Schieberegler, Kennzahlen zum Kaufzeitpunkt |
| `top-wikifolio-firmen.csv` | 63 Positionen mit ISIN und wer sie mit welchem Gewicht hält |
| `top-wikifolio-aktien-kpis.csv` | Die 13 Levermann-Kennzahlen als Tabelle |

## Was erledigt ist

1. **Top-10-Ranglisten** (5 Jahre = Ø-Performance p. a., 10 Jahre = seit Auflage bei
   wikifolios ab Auflage ≤ 08/2016 — ein echtes 10-Jahres-Ranking bietet wikifolio nicht).
2. **Depots aller 16 wikifolios** → 63 Positionen, davon 54 echte Aktien
   (8 sind ETFs/Zertifikate/Optionsschein, SpaceX ist nicht börsennotiert).
3. **13 Levermann-Kennzahlen** für alle 54 Aktien.
4. **17 Qualitäts-Kennzahlen** (Bewertung/Rentabilität/Wachstum/Stabilität/Dividende/
   Analysten) + Branche + Börsenwert + 5J/10J-Rendite.
5. **Punktesystem**: Grenzwerte aus der Verteilung dieser 54 Aktien (Drittel-Grenzen),
   0–2 Punkte je Kennzahl, Blockgewichte im HTML einstellbar.
6. **Handelshistorien** der 16 wikifolios zurück bis 01/2022 → 20.329 Trades,
   666 Kauf-Kombinationen, 48 unserer Aktien mit Kaufzeitpunkt.
7. **Kennzahlen zum Kaufzeitpunkt** für 47 Aktien + Rendite seit Kauf.
8. **AllstarTeam-Sonderanalyse** (718 Trades, komplett).

## Die drei wichtigsten Erkenntnisse

1. **AllstarTeam (+18.840 %) hält keine einzige Firma.** Es ist ein Dach-wikifolio,
   das ausschließlich andere wikifolio-Zertifikate handelt — überwiegend die eigenen
   des Traders MegaTrendfolger (v. a. „MegaTrendfolgeTurbo+", gehebelt). Die Rendite
   entstand aus dutzenden Kauf-Verkauf-Runden, nicht aus Einzelwerten.

2. **Bewertung und Wachstum ziehen im Punktesystem gegeneinander.** Mit
   Bewertungsgewicht 30 % gewinnen die **Goldminen** (Kinross, Agnico, Barrick,
   Pan American = 4 der ersten 5) — ein „Wachstums-ETF" daraus wäre eine Rohstoff-Wette.
   Bei Bewertung 10 % / Wachstum 40 % führen Nvidia, Palantir, Microsoft.

3. **Die Kaufzeitpunkt-Auswertung darf NICHT als Grenzwert-Quelle dienen.**
   Sie sagt wörtlich: hohes KGV (+0,63) und niedriger ROIC/niedrige EBIT-Marge
   (−0,44/−0,51) bringen bessere Rendite. Das ist ein Artefakt: nur 24 Aktien mit
   ≥ 1 Jahr Haltedauer, ausschließlich Käufe der *erfolgreichsten* wikifolios
   (Überlebenden-Verzerrung), und es ist ein Zyklus-Effekt — Micron (+1013 %),
   Intel (+404 %), Commerzbank (+270 %) wurden im Gewinntief gekauft.
   Details stehen als Warnkasten in `aktien-punktesystem.html`, Abschnitt 4.

## Offen — hier geht es weiter

**Auftrag 6: Grenzwerte sauber aus der Vergangenheit ableiten** (vorgelegt, noch nicht freigegeben).

Vorrecherche ist erledigt und **belegt machbar**:
- SEC EDGAR liefert kostenlos alle Bilanzzahlen **mit Einreichungsdatum** (`filed`) →
  echte Zeitpunkt-Daten, kein Blick in die Zukunft. Ein `frames`-Abruf gibt ~6.770
  Firmen pro Quartal. Beispiel-Aufruf:
  `https://data.sec.gov/api/xbrl/frames/us-gaap/StockholdersEquity/USD/CY2015Q4I.json`
  (User-Agent-Header mit Mailadresse ist Pflicht.)
- **Später pleitegegangene Firmen sind enthalten** (Sears Holdings, Rite Aid in
  CY2015Q4 nachgewiesen) → Überlebenden-Verzerrung bei den Bilanzdaten lösbar.
- **Ungelöst bleibt:** Kurse untergegangener Firmen. Yahoo liefert für SHLDQ, BBBYQ,
  SIVBQ, RADCQ nichts; Stooq blockt. Vorschlag: Ausfälle über EDGAR erkennen und mit
  offengelegter Annahme bewerten, Ergebnis mit und ohne zeigen.
- Methode: Quartale 2010–2021 → Kennzahlen zum Stichtag → Forward-Rendite 3 und 5 Jahre
  → Zehntel-Gruppen → **Grenzwerte auf 2010–2016 herleiten, auf 2017–2021 gegenprüfen**.
- **Offene Frage an den Nutzer:** volles US-Universum (~6.700 Firmen/Quartal, gründlich,
  Stunden) oder erst S&P-500-Durchstich (~700 Firmen, 1–2 Stunden)? Empfehlung:
  erst der Durchstich.

**Ebenfalls offen:** die Blockgewichte im Punktesystem will der Nutzer zum Schluss
selbst festlegen (Schieberegler im HTML sind dafür da).

**Getrennt davon offen (App, nicht Analyse):**
Auftrag 1 „lückenloses Trade-Tracking" — Abruf soll rückwärts blättern, bis ein
bekannter Trade auftaucht (heute nur 20 neueste je Lauf). Vorgelegt, nie freigegeben.

---

## Technisches

**Skripte** in `skripte/`, in dieser Reihenfolge gelaufen:

| Datei | Was sie tut |
|---|---|
| `top_firmen.py` | Top-10-Ranglisten + Depots → `daten/top-wikifolio-firmen.json` + CSV |
| `isin_zu_ticker.py` | ISIN → Yahoo-Kürzel → `daten/ticker_zuordnung.json` |
| `kpi_holen.py` / `reaktion_nachtragen.py` | 13 Levermann-Kennzahlen → `daten/kpi-cache/` |
| `kpi2_holen.py` / `branche_nachtragen.py` | 17 Qualitäts-Kennzahlen + Branche → `daten/kpi2-cache/` |
| `kaufdaten_holen.py` | Handelshistorien bis 2022 → `daten/trades-cache/`, `daten/kaufdaten.json` |
| `kpi_rueckwirkend.py` | Kennzahlen zum Kaufzeitpunkt → `daten/rueck-cache/` |
| `punkte_auswertung.py` | **Baut `aktien-punktesystem.html`** (alles zusammen) |
| `uebersicht_html.py` | Baut `top-wikifolios-uebersicht.html` |
| `allstar_analyse.py` | Sonderanalyse AllstarTeam |

**Umgebung:** Die Skripte brauchen `yfinance` + `lxml` (Yahoo-Abruf) bzw. `playwright`
+ `requests` (wikifolio). Die Yahoo-Skripte liefen in einer eigenen venv im
Sitzungsordner — **die ist weg**, muss neu angelegt werden:
`python3 -m venv .venv-analyse && .venv-analyse/bin/pip install yfinance lxml`
Die wikifolio-Skripte liefen mit der venv der App (`../.venv/bin/python`).

**Pfade:** In den Skripten stehen noch absolute Pfade auf den alten Sitzungsordner
(`/private/tmp/claude-501/.../scratchpad`). Vor dem nächsten Lauf auf diesen Ordner
umbiegen — die Konstante heißt in allen Skripten `S`.

**Anmeldung:** Die wikifolio-Abrufe brauchen eine gültige Sitzung. Sie wurde über eine
**Kopie** des Browser-Profils aus `~/Library/Application Support/wikifolio-tracker/profile`
gelesen (nie das Original benutzen — zwei Chromium auf einem Profil zerstören die
Anmeldung). Die Kopien lagen im Sitzungsordner und sind bewusst **nicht** hier
gesichert, weil `~/Documents` per iCloud synchronisiert wird.

**Wichtige API-Erkenntnisse (live geprüft, nicht neu recherchieren):**
- Rangliste: `POST /api/extendedsearch?country=de&language=de` mit
  `sortByRankingId` (GUID) und `sortDirection: 1` für absteigend. Die GUID-Zuordnung
  (`perfa60m`, `perfever`, …) steht im HTML von `/de/de/alle-wikifolios`.
- Suche/ISIN: `POST https://search-api.wikifolio.com/api/v1/search/autocomplete`
  mit `{"fullText": …, "wikifoliosCount": n}`.
- Portfolio braucht das **Symbol**, Trades die **GUID**. `pageSize` max. 20.
