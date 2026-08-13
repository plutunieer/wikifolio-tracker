# wikifolio-tracker — Projektregeln und Stand

Es gelten zusätzlich die Grundregeln aus `~/.claude/CLAUDE.md`. Diese Datei ist
strenger, schaltet aber nichts davon ab.

Das Projekt hat **zwei getrennte Stränge**, die nichts miteinander zu tun haben:

| Strang | Was | Wo |
|---|---|---|
| **A — Tracker-App** | beobachtet fremde wikifolio-Musterdepots und speichert deren Trades | `server.py`, `db.py`, `wikifolio.py`, `templates/`, `static/` |
| **B — Aktien-Analyse** | wertet die Depots der besten wikifolios aus, um ein Punktesystem für einen eigenen Langfrist-ETF zu bauen | `analyse/` |

Änderungen an einem Strang fassen den anderen nicht an.

---

## STAND 13.08.2026 — hier weitermachen

### Strang B, aktueller Arbeitsstand

**Fertig und auf dem Schreibtisch:**
- `aktien-kaufzeitpunkt.html` / `.csv` — alle 63 Positionen, je Aktie das erste
  Kaufdatum und jetzt **15 Kennzahlen** zu diesem Zeitpunkt (39 Aktien mit Daten).
- `aktien-kaufzeitpunkt-punkte.html` — **neu, das Punktesystem.** Feste Grenzwerte
  aus dem Kennzahlen-Katalog (Tabelle unten), fünf Blöcke (Bewertung, Rentabilität,
  Wachstum, Stabilität, Dividende), Gewichte per Schieberegler (Start: alle 20 %),
  Rangliste rechnet live neu. Getestet mit Node (Slider-Logik 1:1 aus der Seite
  gegen die echten Daten laufen lassen): Bewertung hoch gewichtet drängt Nvidia
  (KGV 158) aus den Top 5, Wachstum hoch gewichtet holt es rein — Blöcke wirken
  wie gedacht.

**Fünf Kennzahlen nachgerechnet** (Nutzer-Entscheidung 13.08.2026: ja + Schieberegler):
KCV, Umsatzwachstum, Gewinnwachstum, Ausschüttungsquote, Dividendenwachstum — alle
aus SEC EDGAR, inkl. Vorjahreswert für die Wachstumsrechnung. Dabei einen Fehler
gefunden und behoben: die Dividende je Aktie aus der SEC-Meldung braucht **dieselbe
Split-Umrechnung wie EPS** — ohne sie kam bei Nvidia eine Ausschüttungsquote von
371 % statt der korrekten 9,3 %.

**Skripte** (`analyse/skripte/`, in dieser Reihenfolge laufen lassen):

| Skript | Was es tut |
|---|---|
| `edgar_kennzahlen.py` | Bilanzzahlen aus SEC EDGAR companyfacts mit echtem Einreichungsdatum, inkl. Cashflow/Dividende/Vorjahreswerte → `daten/edgar-cache/` |
| `kaufzeitpunkt_bauen.py` | Kurse, Splits, Währungsprüfung, Rechnen aller 15 Kennzahlen → `daten/kaufzeitpunkt.json` |
| `kaufzeitpunkt_html.py` | Übersichtsseite + CSV auf den Schreibtisch |
| `kaufzeitpunkt_punkte.py` | **Punktesystem-Seite** mit Schiebereglern auf den Schreibtisch |

Umgebung: `analyse/.venv-analyse/bin/python` (yfinance, lxml, requests).
Die alte `kpi_rueckwirkend.py` samt `daten/rueck-cache/` ist ersetzt.

**Grenzwerte des Punktesystems** (Spalte „Richtwert / Faustregel" aus dem
Kennzahlen-Katalog, nicht die Levermann-Spalte — Levermann gibt fast jeder
Wachstumsaktie −1, Nvidia hatte beim Kauf ein KGV von 158):

| Kennzahl | +1 | 0 | −1 |
|---|---|---|---|
| KGV | <10 | 10–25 | >25 oder negativ |
| KBV | <1 | 1–3 | >3 |
| KUV | <1 | 1–4 | >4 |
| KCV | <8 | 8–15 | >15 |
| EV/EBITDA | <6 | 6–12 | >12 |
| ROIC | >10 % | 0–10 % | <0 |
| EBIT-Marge | >20 % | 10–20 % | <10 % |
| Debt/Equity | <1 | 1–2 | >2 |
| EK-Quote | >50 % | 30–50 % | <30 % |
| Zinsdeckung | >3 | 1,5–3 | <1,5 |
| Umsatz-/Gewinnwachstum | >15 % | 5–15 % | <5 % |
| Ausschüttungsquote | 30–60 % | <30 % (auch 60–80 %) | >80 % |

**Nur angezeigt, keine Punkteregel im Katalog:** Liquidität (current ratio) und
Dividendenwachstum (zu wenig Historie für ein CAGR aus nur zwei Jahren).
**Analystenmeinungen** bleiben ganz leer — historische Analystenschätzungen
verkaufen nur Refinitiv/FactSet, stockanalysis.com/Handelsblatt zeigen nur heute.

**NICHT committet.** Nächster Schritt: `/commit`.

### Offen — hier geht es weiter

Auftrag 6 (Grenzwerte sauber aus einem breiten Universum herleiten, nicht aus
dieser Überlebenden-verzerrten 39er-Tabelle) — siehe unten.

---

## Wo die Zahlen herkommen

**SEC EDGAR** (`data.sec.gov/api/xbrl/companyfacts/CIK##########.json`) ist die
Hauptquelle für Kennzahlen der Vergangenheit. Jede Zahl trägt dort ihr echtes
Einreichungsdatum (`filed`) — damit steht fest, was am Kauftag öffentlich war.
Kostenlos, ohne Anmeldung, bis etwa 2009 zurück. Ein User-Agent-Kopf mit
Mailadresse ist Pflicht. Deckt 35 der 54 Aktien ab, inklusive kanadischer
(Barrick, Kinross, Pan American) und europäischer mit US-Notierung (STMicro, Evotec).

**Yahoo Finance** liefert immer die Kurse und ersatzweise Bilanzen. Grenzen: kein
Veröffentlichungsdatum (deshalb Bilanzstichtag + 75 Tage als Näherung), nur rund
vier vollständige Jahre, und der jeweils älteste Jahrgang ist ein fast leerer Rumpf,
den man aussortieren muss.

**Drei Lücken, die bleiben:**
- Deutsche und europäische Aktien vor 2023 (Bayer, Rheinmetall, Infineon,
  Commerzbank, Lufthansa, Porsche): EDGAR kennt sie nicht, Yahoo reicht nicht zurück.
  Bräuchte SimFin, EODHD oder Finage (kostenpflichtig) oder die Geschäftsberichte
  von den IR-Seiten der Firmen — Handarbeit je Firma.
- Sieben Aktien ohne jedes Kaufdatum (Texas Instruments, Evotec, AT&S, MBB, Samsung,
  Siemens Energy, WashTec): wikifolio gibt Trades nur bis Januar 2022 heraus.
- Acht Positionen sind gar keine Aktien (ETFs, Zertifikate, ein Optionsschein) oder
  nicht börsennotiert (SpaceX).

---

## Fünf Fehler, die schon einmal zugeschlagen haben — nicht wieder einbauen

1. **Aktiensplits.** Yahoo-Kurse sind auf den heutigen Stand umgerechnet, von der
   Firma gemeldete Größen je Aktie stehen im Stand ihres Berichtstags. Ohne
   Umrechnung kam Nvidias KGV 40-fach zu niedrig heraus (3,9 statt 158). Bezugstag
   ist für Gewinn je Aktie **und** Stückzahl das **Einreichungsdatum**, nicht der
   Bilanzstichtag.
2. **Veraltete Einzelwerte.** Nimmt man je Begriff einfach den zuletzt gemeldeten
   Wert, zieht das bei Broadcom ein Eigenkapital von 2019. Es braucht ein
   Anker-Geschäftsjahr (aus Umsatz, Bilanzsumme, Gewinn) und eine Klammer von
   ±12 Tagen — die 12 Tage wegen der 53-Wochen-Geschäftsjahre bei Apple und Broadcom.
3. **Währungs-Mischung.** Barrick, Kinross und Pan American notieren in Toronto in
   kanadischen Dollar, STMicro in Paris in Euro — bilanzieren aber alle in US-Dollar.
   Für diese vier wird der **US-Kurs derselben Stammaktie** genommen (Tabelle
   `US_NOTIERUNG`). Passt die Währung trotzdem nicht, bleiben KGV, KBV, KUV und
   EV/EBITDA **leer statt falsch**.
4. **ROIC-Explosion.** Kapital = Eigenkapital + Schulden − Kasse geht bei
   schuldenfreien, kassenreichen Firmen gegen null; Palantir bekam so −86.596 %.
   Die Kasse wird nicht mehr abgezogen.
5. **Halbe EBITDA.** Bei Broadcom lag nur die Sachabschreibung vor (0,6 Mrd.), nicht
   die Firmenwert-Abschreibung (11 Mrd.). Abschreibungsteile werden nur addiert,
   wenn **beide** vorliegen — sonst gilt EBITDA als unbekannt.

Ebenso beachten: der Zinsdeckungsgrad muss bei Verlust **negativ** bleiben (nur der
Nenner wird positiv gemacht), fehlende Finanzschulden dürfen nicht still als 0
durchgehen, und `us-gaap:InterestIncomeExpenseNet` ist ein **Saldo** und darf nicht
als Zinsaufwand verwendet werden.

---

## Strang A — Tracker-App

Flask auf **localhost:8793**, im Tool-Hub :8800 als `wikifolio`.

Daten liegen bewusst **nicht** im Projektordner, sondern in
`~/Library/Application Support/wikifolio-tracker/` (tracker.db, profile/, rohdaten/)
— sonst wandert die gültige wikifolio-Sitzung per iCloud-Sync aus `~/Documents`
in die Cloud.

**Zugang:** Trades und Portfolio gibt es nur mit Anmeldung (401 ohne). Der Nutzer
meldet sich einmal selbst in einem Playwright-Fenster an, die Cookies werden aus dem
Profil geholt. Fallen:
- Anmeldung **nie** an Cookie-Namen erkennen — wikifolio setzt „session"/„auth"-Kekse
  schon vor dem Login. Immer echter Testaufruf gegen `tradehistory`, nur 200 zählt.
- Nur **ein** Playwright-Start auf dem Profil gleichzeitig, sonst zerstören zwei
  Chromium-Instanzen die Anmeldung. Für Analysen immer mit einer **Kopie** des
  Profils arbeiten.

**API-Erkenntnisse (live geprüft, nicht neu recherchieren):**
- Rangliste: `POST /api/extendedsearch?country=de&language=de` mit `sortByRankingId`
  (GUID) und `sortDirection: 1`. Die GUID-Zuordnung steht im HTML von
  `/de/de/alle-wikifolios`.
- Suche/ISIN: `POST https://search-api.wikifolio.com/api/v1/search/autocomplete`.
- Portfolio braucht das **Symbol**, Trades die **GUID**. `pageSize` maximal 20.

**Risiko:** Automatisches Abrufen ist bei wikifolio nicht vorgesehen, ein Sperr-Risiko
fürs Konto bleibt. Deshalb 1,5 s Pause zwischen Anfragen und nur werktags 8–22 Uhr.

**Offen (vorgelegt, nie freigegeben):** „Auftrag 1 — lückenloses Trade-Tracking":
Der Abruf soll rückwärts blättern, bis ein bekannter Trade auftaucht, statt nur die
20 neuesten je Lauf zu holen.

---

## Später — Auftrag 6: Grenzwerte sauber herleiten

Das eigentliche Fernziel. **Wichtig:** Aus der Kaufzeitpunkt-Tabelle dürfen **keine
Grenzwerte** abgeleitet werden. Zu wenige Fälle, ausschließlich Käufe der
erfolgreichsten wikifolios (Überlebenden-Verzerrung), und es fehlt der Vergleich zu
den Firmen, die *nicht* gekauft wurden. Die alte Auswertung behauptete deshalb
wörtlich „kauf teuer und schwach verdienend".

Methode stattdessen: Quartale 2010–2021 aus EDGAR → Kennzahlen zum Stichtag →
Forward-Rendite 3 und 5 Jahre → Zehntel-Gruppen → Grenzwerte auf 2010–2016
herleiten und auf 2017–2021 gegenprüfen. Belegt machbar: EDGAR liefert ~6.770 Firmen
je Quartal und enthält auch später pleitegegangene Firmen (Sears, Rite Aid
nachgewiesen). Ungelöst: Kurse untergegangener Firmen gibt es gratis nicht.
Offene Frage: volles US-Universum oder erst ein S&P-500-Durchstich (~700 Firmen,
1–2 Stunden)? Empfehlung: erst der Durchstich.
