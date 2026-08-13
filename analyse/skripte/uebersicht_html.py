"""Baut die HTML-Übersicht (eine Datei, Schreibtisch) aus den gesammelten Daten."""
import html as H
import json
from pathlib import Path

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
ZIEL = "/Users/bobmarley/Desktop/top-wikifolios-uebersicht.html"
STAND = "09.08.2026"

d = json.load(open(S / "top-wikifolio-firmen.json"))
top5, top10 = d["top_5j"], d["top_10j"]
firmen = d["firmen"]
kpis = {}
for pfad in (S / "kpi-cache").glob("*.json"):
    e = json.load(open(pfad))
    kpis[e["isin"]] = e

KEINE_AKTIE = {"DE000LS9J0L2": "wikifolio-Zertifikat", "DE000VH4CJ33": "Optionsschein",
               "LU0274211480": "ETF", "LU0411078552": "ETF", "DE0005933923": "ETF",
               "DE0005933972": "ETF", "DE000LS9QDK4": "wikifolio-Zertifikat",
               "DE000LS9HCE8": "wikifolio-Zertifikat"}

def de(w, stellen=1, vorzeichen=False):
    if w is None:
        return "—"
    w = round(float(w), stellen)
    if w == int(w):
        w = int(w)
    text = f"{w:+}" if vorzeichen else str(w)
    return text.replace(".", ",")

# Levermann-Ampel: (gut ab, schlecht unter) bzw. fuer kgv/analysten invertiert
def ampel(schluessel, w):
    if w is None:
        return ""
    regeln = {"roe": (20, 10), "ebit_marge": (12, 6), "ek_quote": (25, 15),
              "gewinnrevision": (5, -5), "reaktion_zahlen": (1, -1),
              "kurs_6m": (5, -5), "kurs_12m": (5, -5), "eps_wachstum": (5, -5),
              "momentum": (1, 0), "reversal": (1, 0)}
    if schluessel in ("kgv", "kgv_5j"):
        return "gut" if w < 12 else ("schlecht" if w > 16 else "")
    if schluessel == "analysten":
        return "gut" if w <= 1.5 else ("schlecht" if w >= 3.5 else "")
    if schluessel in regeln:
        gut, schlecht = regeln[schluessel]
        return "gut" if w >= gut else ("schlecht" if w < schlecht else "")
    return ""

SPALTEN = [("roe", "ROE %"), ("ebit_marge", "EBIT-M. %"), ("ek_quote", "EK-Q. %"),
           ("kgv", "KGV"), ("kgv_5j", "KGV Ø5J"), ("analysten", "Analysten Ø"),
           ("reaktion_zahlen", "Reakt. Zahlen %"), ("gewinnrevision", "Gew.-Rev. %"),
           ("kurs_6m", "vs. Index 6M %"), ("kurs_12m", "vs. Index 12M %"),
           ("momentum", "Momentum"), ("reversal", "Reversal"),
           ("eps_wachstum", "EPS-Wachst. %")]

def rangliste_html(liste, wert_schluessel, einheit):
    max_wert = max((w[wert_schluessel] or 0) for w in liste) or 1
    zeilen = []
    for i, w in enumerate(liste, 1):
        wert = (w[wert_schluessel] or 0) * 100
        breite = max(3, wert / (max_wert * 100) * 100)
        zeilen.append(f"""<tr><td class="rang">{i}</td>
<td><b>{H.escape(w['name'])}</b><div class="klein">{H.escape(w['trader'])} · {w['symbol']} · Auflage {w['auflage']}</div></td>
<td class="rechts zahl">{de(wert, 0, True)}&nbsp;{einheit}</td>
<td class="balkenzelle"><div class="balken" style="width:{breite:.0f}%"></div></td></tr>""")
    return "\n".join(zeilen)

# Depots je wikifolio rekonstruieren
depots = {}
for f in firmen:
    for name, listen, anteil in f["haltende"]:
        depots.setdefault(name, []).append((f["name"], f["isin"], anteil))
depot_html = []
for wname in sorted(depots, key=lambda n: -sum(a for _, _, a in depots[n])):
    posten = sorted(depots[wname], key=lambda p: -p[2])
    summe = sum(a for _, _, a in posten)
    zeilen = "".join(
        f'<tr><td>{H.escape(n)}<span class="klein"> {isin}</span>'
        + (f' <span class="marke-grau">{H.escape(KEINE_AKTIE[isin])}</span>' if isin in KEINE_AKTIE else "")
        + f'</td><td class="rechts zahl">{de(a)} %</td>'
          f'<td class="balkenzelle"><div class="balken" style="width:{min(a,100):.0f}%"></div></td></tr>'
        for n, isin, a in posten)
    depot_html.append(f"""<details><summary><b>{H.escape(wname)}</b>
<span class="klein">{len(posten)} Positionen · {de(summe,0)} % in Aktien/Wertpapieren, Rest Liquidität/Sonstiges</span></summary>
<table class="depot"><tbody>{zeilen}</tbody></table></details>""")

# Ueberschneidungen
ueber = [f for f in firmen if len(f["haltende"]) >= 2]
ueber_html = "".join(
    f'<tr><td><b>{H.escape(f["name"])}</b><span class="klein"> {f["isin"]}</span>'
    + (f' <span class="marke-grau">{H.escape(KEINE_AKTIE[f["isin"]])}</span>' if f["isin"] in KEINE_AKTIE else "")
    + f'</td><td class="rechts zahl">{len(f["haltende"])}×</td>'
    f'<td>{H.escape(", ".join(n for n, _, _ in f["haltende"]))}</td></tr>'
    for f in ueber)

# KPI-Tabelle
kpi_zeilen = []
for f in firmen:
    isin = f["isin"]
    if isin in KEINE_AKTIE:
        continue
    e = kpis.get(isin)
    if not e or not e.get("ticker"):
        kpi_zeilen.append(f'<tr><td><b>{H.escape(f["name"])}</b><div class="klein">nicht börsennotiert</div></td>'
                          f'<td class="rechts">{len(f["haltende"])}</td>' + '<td class="rechts">—</td>' * 13 + "</tr>")
        continue
    zellen = ""
    for k, _ in SPALTEN:
        w = e.get(k)
        vz = k in ("reaktion_zahlen", "gewinnrevision", "kurs_6m", "kurs_12m",
                   "momentum", "reversal", "eps_wachstum")
        zellen += (f'<td class="rechts zahl {ampel(k, w)}" data-wert="{w if w is not None else ""}">'
                   f'{de(w, 1, vz)}</td>')
    kpi_zeilen.append(
        f'<tr><td><b>{H.escape(e["name"])}</b><div class="klein">{e["ticker"]} · {e.get("index","")}</div></td>'
        f'<td class="rechts" data-wert="{len(f["haltende"])}">{len(f["haltende"])}</td>{zellen}</tr>')

kopf = ('<th class="sortier" data-spalte="1">In Top-wf</th>'
        + "".join(f'<th class="sortier" data-spalte="{i+2}">{t}</th>' for i, (_, t) in enumerate(SPALTEN)))

seite = f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Top-wikifolios &amp; Aktien-Kennzahlen — Stand {STAND}</title>
<style>
:root{{--gruen:#95C11F;--gruen-d:#5a7d0e;--dunkel:#2c2f33;--grau:#6b7280;--linie:#e5e7eb;
--bg:#f4f5f7;--rot:#b42318;--karte:#fff;--gut:#eef7d9;--schlecht:#fbe9e7}}
@media (prefers-color-scheme: dark){{:root{{--dunkel:#e6e6e6;--grau:#9aa2ad;--linie:#3a3f45;
--bg:#1e2124;--karte:#26292d;--gut:#3a4520;--schlecht:#4c2620;--rot:#f97066;--gruen-d:#b5d94a}}}}
*{{box-sizing:border-box}}
body{{margin:0;font-family:-apple-system,"Helvetica Neue",Arial,sans-serif;background:var(--bg);
color:var(--dunkel);font-size:15px;line-height:1.45}}
header{{background:#2c2f33;color:#fff;padding:18px 24px}}
header h1{{margin:0;font-size:20px}}header h1 span{{color:var(--gruen)}}
header .klein{{color:#c8c8c8}}
main{{max-width:1240px;margin:0 auto;padding:20px}}
.karte{{background:var(--karte);border:1px solid var(--linie);border-radius:10px;margin-bottom:20px;overflow:hidden}}
.karte h2{{margin:0;padding:14px 18px;font-size:16px;border-bottom:1px solid var(--linie)}}
.inhalt{{padding:14px 18px}}
.klein{{font-size:12px;color:var(--grau)}}
.zwei{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}
@media(max-width:900px){{.zwei{{grid-template-columns:1fr}}}}
table{{width:100%;border-collapse:collapse}}
th{{text-align:left;font-size:11px;color:var(--grau);text-transform:uppercase;letter-spacing:.4px;
padding:9px 10px;border-bottom:1px solid var(--linie);white-space:nowrap}}
td{{padding:8px 10px;border-bottom:1px solid var(--linie);vertical-align:middle}}
tbody tr:last-child td{{border-bottom:0}}
.rechts{{text-align:right}}.zahl{{font-variant-numeric:tabular-nums;white-space:nowrap}}
.rang{{color:var(--grau);width:26px}}
.balkenzelle{{width:130px}}.balken{{height:8px;background:var(--gruen);border-radius:4px;min-width:2px}}
.marke-grau{{font-size:11px;background:var(--bg);border:1px solid var(--linie);border-radius:4px;
padding:1px 6px;color:var(--grau);white-space:nowrap}}
details{{border-bottom:1px solid var(--linie)}}details:last-child{{border-bottom:0}}
summary{{padding:11px 18px;cursor:pointer;list-style:none;display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}}
summary::before{{content:"▸";color:var(--grau)}}details[open] summary::before{{content:"▾"}}
.depot{{margin:0 18px 12px}}
.rollen{{overflow-x:auto}}
.kpi td.gut{{background:var(--gut)}}
.kpi td.schlecht{{background:var(--schlecht);}}
.kpi td.schlecht{{color:var(--rot)}}
.kpi th.sortier{{cursor:pointer}}.kpi th.sortier:hover{{color:var(--dunkel)}}
.kpi th.aktiv::after{{content:" ↓"}}
.kpi tbody tr:hover td{{filter:brightness(0.97)}}
.legende{{display:flex;gap:16px;flex-wrap:wrap;padding:10px 18px;border-top:1px solid var(--linie)}}
.punkt{{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}}
</style></head><body>
<header><h1>Top-<span>wikifolios</span> &amp; Aktien-Kennzahlen</h1>
<div class="klein">Stand {STAND} · Quellen: wikifolio.com (Ranglisten, Depots), Yahoo Finance (Kennzahlen) ·
Momentaufnahme, keine Anlageberatung</div></header><main>

<div class="zwei">
<div class="karte"><h2>Top 10 — Ø-Performance pro Jahr, letzte 5 Jahre</h2>
<table><tbody>{rangliste_html(top5, "perf_5j_pa", "%/Jahr")}</tbody></table></div>
<div class="karte"><h2>Top 10 — seit Auflage (nur ≥ 10 Jahre alte wikifolios)</h2>
<table><tbody>{rangliste_html(top10, "perf_ever", "%")}</tbody></table>
<div class="inhalt klein">wikifolio bietet kein echtes 10-Jahres-Ranking — ersatzweise Performance seit
Auflage, beschränkt auf wikifolios mit Auflage bis 08/2016.</div></div>
</div>

<div class="karte"><h2>In mehreren Top-wikifolios gehalten</h2>
<div class="rollen"><table><thead><tr><th>Wertpapier</th><th class="rechts">Anzahl</th><th>Gehalten von</th></tr></thead>
<tbody>{ueber_html}</tbody></table></div></div>

<div class="karte"><h2>Die Depots im Einzelnen <span class="klein">(zum Aufklappen — Gewichte laut wikifolio, ohne Liquidität)</span></h2>
{"".join(depot_html)}</div>

<div class="karte"><h2>Kennzahlen der {len(kpi_zeilen)} Aktien <span class="klein">(Spaltenkopf anklicken zum Sortieren)</span></h2>
<div class="rollen"><table class="kpi"><thead><tr><th>Aktie</th>{kopf}</tr></thead>
<tbody id="kpi-koerper">{"".join(kpi_zeilen)}</tbody></table></div>
<div class="legende klein">
<span><span class="punkt" style="background:var(--gut)"></span>gut nach Levermann-Schwelle (z.&nbsp;B. ROE ≥ 20&nbsp;%, KGV &lt; 12)</span>
<span><span class="punkt" style="background:var(--schlecht)"></span>schwach (z.&nbsp;B. ROE &lt; 10&nbsp;%, KGV &gt; 16)</span>
<span>— = von Yahoo nicht lieferbar (z.&nbsp;B. kein KGV bei Verlust) · Analysten-Skala 1 = Kauf … 5 = Verkauf ·
Reversal nur ab 5&nbsp;Mrd.&nbsp;€ Börsenwert</span></div></div>

<div class="karte"><h2>Methode &amp; ehrliche Lücken</h2><div class="inhalt klein">
Ranglisten: wikifolio-Suche, nur investierbare wikifolios. Depots: Momentaufnahme vom {STAND}; „Fibonacci“ hält
derzeit keine Aktien und fehlt daher bei den Firmen. Kennzahlen: Yahoo Finance; Vergleichsindex je Heimatbörse
(S&amp;P&nbsp;500, DAX, CAC&nbsp;40, TSX, ATX, OMX, KOSPI, FTSE&nbsp;MIB); Ø-KGV&nbsp;5J aus Jahres-EPS × Kurs am
Bilanzstichtag (nur bei ≥ 3 Gewinnjahren); Momentum aus 6M/12M mit ±5-%-Schwelle; Reaktion auf Quartalszahlen =
Tagesrendite minus Index am ersten Handelstag ab Meldung. Bei 7 Aktien fehlt diese Reaktion (Yahoo ohne brauchbare
Termine, u.&nbsp;a. Porsche, Thales, TKMS); SpaceX ist nicht börsennotiert; Wolfspeed liefert wegen
Insolvenzverfahren kaum Daten.</div></div>

</main><script>
document.querySelectorAll(".kpi th.sortier").forEach(function (kopf) {{
  kopf.addEventListener("click", function () {{
    var spalte = +kopf.dataset.spalte;
    var koerper = document.getElementById("kpi-koerper");
    var zeilen = Array.from(koerper.rows);
    zeilen.sort(function (a, b) {{
      var x = a.cells[spalte].dataset.wert, y = b.cells[spalte].dataset.wert;
      if (x === "" || x === undefined) return 1;
      if (y === "" || y === undefined) return -1;
      return (+y) - (+x);
    }});
    zeilen.forEach(function (z) {{ koerper.appendChild(z); }});
    document.querySelectorAll(".kpi th").forEach(function (t) {{ t.classList.remove("aktiv"); }});
    kopf.classList.add("aktiv");
  }});
}});
</script></body></html>"""

Path(ZIEL).write_text(seite, encoding="utf-8")
print("geschrieben:", ZIEL, f"({len(seite)//1024} kB)")
