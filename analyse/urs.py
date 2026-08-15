# -*- coding: utf-8 -*-
"""URS — Anforderungen an Strang B (Aktien-Analyse), gegen die geprueft wird.

Ergaenzt CLAUDE.md, ersetzt sie NICHT: CLAUDE.md sagt, WIE gearbeitet wird.
Hier steht, WAS die Auswertung leisten muss und wie weit sie ist.

Jede Anforderung hat:
  id       U1, U2 ...
  text     was gefordert ist - aus Nutzersicht, ein Satz
  abnahme  woran man es PRUEFT. Muss belegbar sein, kein "sollte gehen".
  status   "erfuellt" | "teilweise" | "offen"
  beleg    was die Erfuellung nachweist (Datei, Zahl, Testlauf) - leer bei offen
  hinweis  optional: was genau noch fehlt

Status wird HIER gepflegt, danach `python3 urs.py` - daraus entsteht URS.html.
Nie die HTML von Hand aendern. Strang A (Tracker-App) ist eigenstaendig und
NICHT Teil dieser URS - siehe CLAUDE.md.
"""
from pathlib import Path

ZWECK = (
    "Aus den Depots der erfolgreichsten wikifolios (Top 10 nach 5 und nach 10 Jahren "
    "Rendite) eine Liste aller gehaltenen Aktien bauen. Fuer jede Aktie die Kennzahlen "
    "zu ihrem ERSTEN Kaufzeitpunkt bestimmen - dort, wo eine Quelle das hergibt, sonst "
    "steht im Datensatz selbst, welches Feld fehlt und warum. Aus diesen Kennzahlen am "
    "Ende Grenzwerte ableiten, die fuer die Zusammenstellung eines eigenen "
    "Langfrist-ETFs empfohlen werden koennen."
)

ANFORDERUNGEN = [
    dict(id="U1",
         text="Alle Aktien der erfolgreichsten wikifolios auflisten - wer haelt was, "
              "mit welchem Gewicht.",
         abnahme="Eine Liste aller Positionen der 16 Top-wikifolios (Top 10 nach "
                 "5-Jahres- und Top 10 nach 10-Jahres-Rendite) mit ISIN und Haltern.",
         status="erfuellt",
         beleg="daten/top-wikifolio-firmen.json (skripte/top_firmen.py): 63 Positionen "
               "aus 16 wikifolios."),

    dict(id="U2",
         text="Fuer jede dieser Aktien alle 16 Kennzahlen aus dem Kennzahlen-Katalog zu "
              "ihrem ERSTEN Kaufzeitpunkt bestimmen. Wo das nicht geht, steht im "
              "Datensatz, welches Feld fehlt und warum.",
         abnahme="daten/kaufzeitpunkt.json enthaelt je Aktie entweder einen Wert je "
                 "Kennzahl oder einen Eintrag in 'luecken' mit dem Grund. Kein Feld "
                 "bleibt kommentarlos leer.",
         status="teilweise",
         beleg="63 Positionen, 39 mit allen 16 Kennzahlen (34 aus SEC EDGAR, 5 aus "
               "Yahoo/75-Tage-Schaetzung).",
         hinweis="24 Positionen ohne Kennzahlen - Grund je Aktie in kaufzeitpunkt.json. "
                 "Kurz: 7 deutsche Aktien vor 2023 (EDGAR kennt sie nicht, Yahoo reicht "
                 "nicht zurueck - Abhilfe: Bundesanzeiger oder IR-Geschaeftsberichte, "
                 "Handarbeit), 7 ohne Kaufdatum (wikifolio-Historie endet 01/2022, keine "
                 "Quelle bekannt), 9 keine Einzelaktien (ETF/Zertifikat/Optionsschein/"
                 "SpaceX, bleiben aussen vor), 1 zu jung fuer einen SEC-Jahresbericht "
                 "(CoreWeave, Boersenpropekt waere die Abhilfe)."),

    dict(id="U3",
         text="Die Kennzahlen nach festen Richtwerten aus dem Kennzahlen-Katalog "
              "in Punkte umrechnen und zu einer Rangliste zusammenfassen, mit "
              "einstellbarer Gewichtung der Kategorien.",
         abnahme="Eine Seite zeigt alle Aktien mit Kennzahlen zum Kaufzeitpunkt sortiert "
                 "nach Gesamtpunkten; Schieberegler je Kategorie aendern die Rangliste "
                 "sofort sichtbar.",
         status="erfuellt",
         beleg="Desktop/aktien-kaufzeitpunkt-punkte.html (skripte/kaufzeitpunkt_punkte.py). "
               "Mit Node gegen die echten Daten geprueft: Bewertung hochgewichtet "
               "verdraengt Nvidia (KGV 158) aus den Top 5, Wachstum hochgewichtet "
               "holt es zurueck."),

    dict(id="U4",
         text="Aus den tatsaechlichen Daten - nicht geraten - ableiten, welche "
              "Kennzahlen-Grenzwerte fuer kuenftige Kaufentscheidungen empfohlen "
              "werden koennen.",
         abnahme="NUTZER-VORGABE 15.08.2026: Quelle sind die 39 eigenen wikifolio-Kaeufe "
                 "(kein externes Firmen-Universum), fuer ALLE 16 Kennzahlen genau EIN "
                 "empfohlener Wert.",
         status="erfuellt",
         beleg="daten/grenzwerte.json + Desktop/aktien-grenzwerte.html. Empfehlung = "
               "Median-Wert dieser Kennzahl ueber alle 39 Kaeufe. Richtung (hoeher/"
               "niedriger besser) ist feststehende Bilanzlehre, nicht aus den 39 "
               "Faellen geraten - 14 der 16 Kennzahlen zaehlen im Punkte-Umschalter "
               "mit, 2 (Dividendenrendite, Ausschuettungsquote) haben einen idealen "
               "Mittelbereich statt einer Richtung.",
         hinweis="Ueberlebenden-Verzerrung bleibt bestehen: nur Kaeufe erfolgreicher "
                 "wikifolios, keine Vergleichsgruppe nicht gekaufter Firmen."),
]

STATUS_TEXT = {"erfuellt": "erfüllt", "teilweise": "teilweise", "offen": "offen"}
STATUS_FARBE = {"erfuellt": "m-ok", "teilweise": "m-warn", "offen": "m-rot"}


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bau():
    n = len(ANFORDERUNGEN)
    erf = sum(1 for a in ANFORDERUNGEN if a["status"] == "erfuellt")
    teil = sum(1 for a in ANFORDERUNGEN if a["status"] == "teilweise")
    off = sum(1 for a in ANFORDERUNGEN if a["status"] == "offen")

    def pct(x):
        return x / n * 100 if n else 0.0

    t = ['<!doctype html><html lang="de"><head><meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">',
         "<title>URS — Aktien-Analyse (Strang B)</title><style>",
         """
:root{--ink:#0f172a;--mut:#64748b;--line:#e2e8f0;--ok:#16a34a;--okbg:#dcfce7;
--warn:#b45309;--warnbg:#fef3c7;--rot:#dc2626;--rotbg:#fee2e2;--blau:#2563eb}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,"Segoe UI",Arial,sans-serif;background:#f1f5f9;
color:var(--ink);font-size:14px;line-height:1.55}
header{background:#0f172a;color:#fff;padding:22px}
header h1{margin:0;font-size:21px}
header p{margin:6px 0 0;color:#94a3b8;font-size:13.5px}
.wrap{max-width:960px;margin:0 auto;padding:18px}
.summe{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px 20px;
margin:16px 0}
.balken{height:14px;background:#f1f5f9;border-radius:7px;overflow:hidden;margin:10px 0;display:flex}
.balken i{display:block;height:100%}
.b-ok{background:var(--ok)}.b-teil{background:#f59e0b}.b-off{background:var(--rot)}
.leg{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--mut)}
.a{background:#fff;border:1px solid var(--line);border-radius:10px;margin-bottom:12px;
overflow:hidden}
.a.offen{border-color:#fca5a5}
.ah{padding:12px 15px;display:flex;gap:10px;align-items:flex-start;
border-bottom:1px solid var(--line)}
.aid{font-weight:800;color:var(--blau);min-width:34px}
.at{font-weight:650;flex:1}
.z{display:grid;grid-template-columns:110px 1fr;gap:10px;padding:9px 15px;
border-bottom:1px solid #f8fafc}
.z:last-child{border-bottom:0}
.lbl{color:var(--mut);font-size:12px;font-weight:600;text-transform:uppercase;
letter-spacing:.03em}
.hin{color:var(--warn)}
.q{border-left:3px solid var(--line);padding:0 0 0 10px;margin:0 0 10px}
.q:last-child{margin-bottom:0}
.ql{font-weight:650}
.qw{color:var(--mut);margin-top:2px}
.merk{font-size:11px;padding:2px 9px;border-radius:20px;font-weight:700;white-space:nowrap}
.m-ok{background:var(--okbg);color:var(--ok)}
.m-warn{background:var(--warnbg);color:var(--warn)}
.m-rot{background:var(--rotbg);color:var(--rot)}
""",
         "</style></head><body>",
         "<header><h1>URS — Aktien-Analyse (Strang B)</h1>",
         "<p>Erzeugt aus <code>urs.py</code> — diese Datei nicht von Hand ändern.</p>",
         "</header><div class='wrap'>",
         "<div class='summe'>",
         f"<p><b>Zweck:</b> {esc(ZWECK)}</p>",
         f"<p><b>{n} Anforderungen</b> — {erf} erfüllt, {teil} teilweise, {off} offen.</p>",
         '<div class="balken">',
         f'<i class="b-ok" style="width:{pct(erf):.1f}%"></i>',
         f'<i class="b-teil" style="width:{pct(teil):.1f}%"></i>',
         f'<i class="b-off" style="width:{pct(off):.1f}%"></i></div>',
         '<div class="leg"><span><b>erfüllt</b> — mit Beleg</span>'
         '<span><b>teilweise</b> — läuft, ein Teil fehlt</span>'
         '<span><b>offen</b> — nicht gebaut</span></div>',
         "</div>"]

    for a in ANFORDERUNGEN:
        t.append(f'<div class="a {"offen" if a["status"]=="offen" else ""}">')
        t.append(f'<div class="ah"><span class="aid">{a["id"]}</span>'
                  f'<span class="at">{esc(a["text"])}</span>'
                  f'<span class="merk {STATUS_FARBE[a["status"]]}">'
                  f'{STATUS_TEXT[a["status"]]}</span></div>')
        t.append(f'<div class="z"><div class="lbl">Abnahme</div><div>{esc(a["abnahme"])}</div></div>')
        if a.get("beleg"):
            t.append(f'<div class="z"><div class="lbl">Beleg</div><div>{esc(a["beleg"])}</div></div>')
        if a.get("hinweis"):
            t.append(f'<div class="z"><div class="lbl">Fehlt noch</div>'
                      f'<div class="hin">{esc(a["hinweis"])}</div></div>')
        if a.get("quellen"):
            t.append('<div class="z"><div class="lbl">Quelle</div><div>')
            for luecke, woher in a["quellen"]:
                t.append(f'<div class="q"><div class="ql">{esc(luecke)}</div>'
                          f'<div class="qw">{esc(woher)}</div></div>')
            t.append("</div></div>")
        t.append("</div>")

    t.append("</div></body></html>")
    ziel = Path(__file__).resolve().parent / "URS.html"
    ziel.write_text("".join(t), encoding="utf-8")
    print("geschrieben:", ziel)
    print(f"{n} Anforderungen: {erf} erfuellt, {teil} teilweise, {off} offen")


if __name__ == "__main__":
    bau()
