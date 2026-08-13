"""
Auftrag 5, Phase D: Punktesystem + HTML-Auswertung.

Grenzwerte werden aus der VERTEILUNG der 54 Aktien abgeleitet (Terzile):
  "hoeher ist besser": oberstes Drittel = 2 P., mittleres = 1 P., unterstes = 0 P.
  "niedriger ist besser": umgekehrt.
Fehlt ein Wert, zaehlt die Kennzahl fuer diese Aktie GAR NICHT mit (statt 0 Punkte) —
sonst wuerden Aktien mit Datenluecken doppelt bestraft. Die Zahl der Luecken steht dabei.
Die Blockgewichte stellt der Nutzer im HTML per Schieberegler ein.
"""
import html as H
import json
from pathlib import Path

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
ZIEL = "/Users/bobmarley/Desktop/aktien-punktesystem.html"
STAND = "09.08.2026"

# (Schluessel, Anzeige, Block, hoeher_ist_besser, Einheit, Nachkommastellen)
KENNZAHLEN = [
    ("kgv",           "KGV",                 "Bewertung",    False, "",   1),
    ("kbv",           "KBV",                 "Bewertung",    False, "",   1),
    ("kuv",           "KUV",                 "Bewertung",    False, "",   1),
    ("kcv",           "KCV",                 "Bewertung",    False, "",   1),
    ("ev_ebitda",     "EV/EBITDA",           "Bewertung",    False, "",   1),
    ("div_rendite",   "Div.-Rendite",        "Bewertung",    True,  "%",  2),
    ("roic",          "ROIC",                "Rentabilität", True,  "%",  1),
    ("ebit_marge",    "EBIT-Marge",          "Rentabilität", True,  "%",  1),
    ("umsatz_cagr",   "Umsatz-CAGR",         "Wachstum",     True,  "%",  1),
    ("eps_cagr",      "EPS-CAGR",            "Wachstum",     True,  "%",  1),
    ("debt_equity",   "Debt/Equity",         "Stabilität",   False, "%",  0),
    ("ek_quote",      "EK-Quote",            "Stabilität",   True,  "%",  1),
    ("zinsdeckung",   "Zinsdeckung",         "Stabilität",   True,  "×",  1),
    ("current_ratio", "Current Ratio",       "Stabilität",   True,  "",   2),
    ("payout",        "Ausschüttungsquote",  "Dividende",    False, "%",  1),
    ("div_cagr",      "Div.-Wachstum CAGR",  "Dividende",    True,  "%",  1),
    ("analysten",     "Analysten Ø",         "Analysten",    False, "",   2),
]
BLOECKE = ["Bewertung", "Rentabilität", "Wachstum", "Stabilität", "Dividende", "Analysten"]
STANDARD_GEWICHT = {"Bewertung": 30, "Rentabilität": 20, "Wachstum": 20,
                    "Stabilität": 20, "Dividende": 10, "Analysten": 10}

def terzil(werte, anteil):
    """Wert an der Stelle `anteil` (0..1) der sortierten Liste."""
    w = sorted(werte)
    if not w:
        return None
    pos = anteil * (len(w) - 1)
    unten, oben = int(pos), min(int(pos) + 1, len(w) - 1)
    return w[unten] + (w[oben] - w[unten]) * (pos - unten)

# ---- Daten laden
aktien = []
for pfad in sorted((S / "kpi2-cache").glob("*.json")):
    aktien.append(json.load(open(pfad)))
if not aktien:
    raise SystemExit("Keine Daten in kpi2-cache — erst kpi2_holen.py laufen lassen.")

firmen = json.load(open(S / "top-wikifolio-firmen.json"))["firmen"]
halter = {f["isin"]: [n for n, _, _ in f["haltende"]] for f in firmen}

kaufdaten = {}
pfad_kauf = S / "kaufdaten.json"
if pfad_kauf.exists():
    for k in json.load(open(pfad_kauf)):
        kaufdaten.setdefault(k["isin"], []).append(k)

# ---- Grenzwerte je Kennzahl aus der Verteilung
grenzen = {}
for schluessel, anzeige, block, hoch_gut, einheit, stellen in KENNZAHLEN:
    werte = [a[schluessel] for a in aktien
             if a.get(schluessel) is not None and a[schluessel] == a[schluessel]]
    # Unsinnige Ausreisser fuer die Grenzwertbildung kappen (bleiben in der Anzeige)
    werte = [w for w in werte if abs(w) < 1e6]
    grenzen[schluessel] = {
        "unten": terzil(werte, 1/3), "oben": terzil(werte, 2/3),
        "n": len(werte), "hoch_gut": hoch_gut, "anzeige": anzeige,
        "block": block, "einheit": einheit, "stellen": stellen,
        "min": min(werte) if werte else None, "max": max(werte) if werte else None,
        "median": terzil(werte, 0.5),
    }

def punkte(schluessel, wert):
    g = grenzen[schluessel]
    if wert is None or g["unten"] is None:
        return None
    if g["hoch_gut"]:
        return 2 if wert >= g["oben"] else (1 if wert >= g["unten"] else 0)
    return 2 if wert <= g["unten"] else (1 if wert <= g["oben"] else 0)

# ---- Punkte je Aktie und Block
ausgabe = []
for a in aktien:
    eintrag = {"name": a["name"], "isin": a["isin"], "ticker": a.get("ticker", ""),
               "rendite_5j": a.get("rendite_5j"), "rendite_10j": a.get("rendite_10j"),
               "branche": a.get("branche", "—"), "mrd_eur": a.get("mrd_eur"),
               "wikifolios": halter.get(a["isin"], []),
               "werte": {}, "punkte": {}, "bloecke": {}, "luecken": 0}
    for schluessel, *_ in KENNZAHLEN:
        wert = a.get(schluessel)
        eintrag["werte"][schluessel] = wert
        p = punkte(schluessel, wert)
        eintrag["punkte"][schluessel] = p
        if p is None:
            eintrag["luecken"] += 1
    for block in BLOECKE:
        ps = [eintrag["punkte"][k] for k, _, b, *_ in KENNZAHLEN
              if b == block and eintrag["punkte"][k] is not None]
        eintrag["bloecke"][block] = (sum(ps) / (2 * len(ps)) * 100) if ps else None
    kd = kaufdaten.get(a["isin"], [])
    if kd:
        eintrag["kauf"] = sorted(kd, key=lambda k: k["oe_kaufdatum"])
    ausgabe.append(eintrag)

json.dump({"aktien": ausgabe, "grenzen": grenzen}, open(S / "punkte.json", "w"),
          ensure_ascii=False, indent=1, default=str)

# ---- HTML
def de(wert, stellen=1, vz=False):
    if wert is None:
        return "—"
    wert = round(float(wert), stellen)
    if wert == int(wert):
        wert = int(wert)
    return (f"{wert:+}" if vz else str(wert)).replace(".", ",")

grenz_zeilen = ""
for schluessel, anzeige, block, hoch_gut, einheit, stellen in KENNZAHLEN:
    g = grenzen[schluessel]
    pfeil = "höher = besser" if hoch_gut else "niedriger = besser"
    if hoch_gut:
        zwei, eins, null = f"≥ {de(g['oben'], stellen)}", \
            f"{de(g['unten'], stellen)} – {de(g['oben'], stellen)}", f"< {de(g['unten'], stellen)}"
    else:
        zwei, eins, null = f"≤ {de(g['unten'], stellen)}", \
            f"{de(g['unten'], stellen)} – {de(g['oben'], stellen)}", f"> {de(g['oben'], stellen)}"
    grenz_zeilen += (f'<tr><td><b>{anzeige}</b> <span class="klein">{einheit}</span></td>'
                     f'<td class="klein">{block}</td><td class="klein">{pfeil}</td>'
                     f'<td class="zahl gut">{zwei}</td><td class="zahl mittel">{eins}</td>'
                     f'<td class="zahl schwach">{null}</td>'
                     f'<td class="zahl klein">{de(g["median"], stellen)}</td>'
                     f'<td class="zahl klein">{g["n"]}</td></tr>')

# ---- Phase C: Kennzahlen zum Kaufzeitpunkt + Rendite seit Kauf
import statistics
rueck = []
if (S / "rueck-cache").exists():
    rueck = [json.load(open(p)) for p in sorted((S / "rueck-cache").glob("*.json"))]
rueck.sort(key=lambda r: -(r.get("rendite_pa") if r.get("rendite_pa") is not None else -999))

def rangkorrelation(paare):
    n = len(paare)
    if n < 8:
        return None
    def raenge(werte):
        s = sorted(range(n), key=lambda i: werte[i])
        r = [0] * n
        for platz, i in enumerate(s):
            r[i] = platz + 1
        return r
    rx, ry = raenge([p[0] for p in paare]), raenge([p[1] for p in paare])
    mx, my = statistics.mean(rx), statistics.mean(ry)
    oben = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    unten = (sum((rx[i] - mx) ** 2 for i in range(n))
             * sum((ry[i] - my) ** 2 for i in range(n))) ** 0.5
    return oben / unten if unten else None

lang = [r for r in rueck if (r.get("haltedauer_jahre") or 0) >= 1.0
        and r.get("rendite_pa") is not None]
KORR = [("kgv", "KGV"), ("kbv", "KBV"), ("kuv", "KUV"), ("ev_ebitda", "EV/EBITDA"),
        ("roic", "ROIC"), ("ebit_marge", "EBIT-Marge"), ("ek_quote", "EK-Quote"),
        ("debt_equity", "Debt/Equity"), ("current_ratio", "Current Ratio"),
        ("zinsdeckung", "Zinsdeckung")]
korr_zeilen = ""
for schluessel, anzeige in KORR:
    paare = sorted((r[schluessel], r["rendite_pa"]) for r in lang if r.get(schluessel) is not None)
    if len(paare) < 8:
        continue
    drittel = len(paare) // 3
    u = statistics.median([p[1] for p in paare[:drittel]])
    o = statistics.median([p[1] for p in paare[-drittel:]])
    rho = rangkorrelation(paare)
    richtung = ("höhere Werte = bessere Rendite" if (rho or 0) > 0.3
                else ("niedrigere Werte = bessere Rendite" if (rho or 0) < -0.3
                      else "kein erkennbarer Zusammenhang"))
    klasse = "gut" if abs(rho or 0) > 0.3 else "mittel"
    korr_zeilen += (f'<tr><td><b>{anzeige}</b></td><td class="zahl">{len(paare)}</td>'
                    f'<td class="zahl {klasse}">{de(rho, 2)}</td>'
                    f'<td class="zahl">{de(u, 0)} %</td><td class="zahl">{de(o, 0)} %</td>'
                    f'<td class="klein">{richtung}</td></tr>')

rueck_zeilen = ""
for r in rueck:
    if r.get("hinweis") and not r.get("kurs_kauf"):
        continue
    dauer = r.get("haltedauer_jahre") or 0
    pa = r.get("rendite_pa")
    ges = r.get("rendite_seit_kauf")
    klasse = "" if ges is None else ("gut" if ges > 20 else ("schwach" if ges < 0 else "mittel"))
    rueck_zeilen += (
        f'<tr><td><b>{H.escape(r["name"])}</b><div class="klein">'
        f'{H.escape(", ".join(r.get("wikifolios", []))[:70])}</div></td>'
        f'<td class="zahl">{r["kaufdatum"]}</td>'
        f'<td class="zahl klein">{de(dauer, 1)} J</td>'
        f'<td class="zahl">{de(r.get("kgv"), 1)}</td><td class="zahl">{de(r.get("kbv"), 1)}</td>'
        f'<td class="zahl">{de(r.get("kuv"), 1)}</td><td class="zahl">{de(r.get("ev_ebitda"), 1)}</td>'
        f'<td class="zahl">{de(r.get("roic"), 1)}</td><td class="zahl">{de(r.get("ebit_marge"), 1)}</td>'
        f'<td class="zahl">{de(r.get("ek_quote"), 1)}</td>'
        f'<td class="zahl {klasse}">{de(ges, 0, True)}</td>'
        f'<td class="zahl">{de(pa, 0, True) if dauer >= 0.4 else "—"}</td>'
        f'<td class="klein">{H.escape(r.get("bilanzjahr", "") or r.get("hinweis", "")[:40])}</td></tr>')

daten_js = json.dumps({"aktien": ausgabe,
                       "kennzahlen": [{"k": k, "a": a, "b": b, "h": h, "e": e, "s": s}
                                      for k, a, b, h, e, s in KENNZAHLEN],
                       "bloecke": BLOECKE, "standard": STANDARD_GEWICHT},
                      ensure_ascii=False, default=str)

CSS = """
:root{--gruen:#95C11F;--gruen-d:#4d6b0c;--dunkel:#2c2f33;--grau:#6b7280;--linie:#e5e7eb;
--bg:#f4f5f7;--karte:#fff;--gut:#e3f0c8;--mittel:#f3f4f6;--schwach:#fbe3e0;--rot:#b42318}
@media (prefers-color-scheme: dark){:root{--dunkel:#e6e6e6;--grau:#9aa2ad;--linie:#3a3f45;
--bg:#1e2124;--karte:#26292d;--gut:#3c4a1c;--mittel:#31353a;--schwach:#4c2620;--rot:#f97066;
--gruen-d:#b5d94a}}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,"Helvetica Neue",Arial,sans-serif;background:var(--bg);
color:var(--dunkel);font-size:15px;line-height:1.45}
header{background:#2c2f33;color:#fff;padding:18px 24px}
header h1{margin:0;font-size:20px}header h1 span{color:var(--gruen)}
header .klein{color:#c8c8c8}
main{max-width:1400px;margin:0 auto;padding:20px}
.karte{background:var(--karte);border:1px solid var(--linie);border-radius:10px;
margin-bottom:20px;overflow:hidden}
.karte h2{margin:0;padding:14px 18px;font-size:16px;border-bottom:1px solid var(--linie)}
.inhalt{padding:14px 18px}
.klein{font-size:12px;color:var(--grau)}
table{width:100%;border-collapse:collapse}
th{text-align:left;font-size:11px;color:var(--grau);text-transform:uppercase;letter-spacing:.4px;
padding:9px 8px;border-bottom:1px solid var(--linie);white-space:nowrap}
td{padding:7px 8px;border-bottom:1px solid var(--linie);vertical-align:middle}
tbody tr:last-child td{border-bottom:0}
.zahl{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.gut{background:var(--gut)}.mittel{background:var(--mittel)}.schwach{background:var(--schwach);color:var(--rot)}
.rollen{overflow-x:auto}
.regler{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}
.regler label{display:block;font-size:13px;font-weight:600;margin-bottom:4px}
.regler input{width:100%}
.regler .wert{float:right;color:var(--grau);font-weight:400}
.zwei{display:grid;grid-template-columns:1fr 1fr;gap:20px}
@media(max-width:980px){.zwei{grid-template-columns:1fr}}
.rang{color:var(--grau);width:28px;text-align:right}
.gesamt{font-weight:700}
.leiste{height:8px;background:var(--linie);border-radius:4px;overflow:hidden;min-width:60px}
.leiste i{display:block;height:100%;background:var(--gruen);border-radius:4px}
button.btn{font:inherit;cursor:pointer;border:1px solid var(--linie);background:var(--karte);
color:var(--dunkel);border-radius:6px;padding:7px 13px}
button.btn:hover{background:var(--bg)}
.marke{font-size:11px;border:1px solid var(--linie);border-radius:4px;padding:1px 5px;color:var(--grau)}
.hinweis{border-left:4px solid var(--gruen)}
.hinweis p{margin:0 0 10px}.hinweis p:last-child{margin-bottom:0}
.warnung{border-left:4px solid #d97706}
.warnung p{margin:0 0 10px}.warnung ul{margin:0 0 10px;padding-left:20px}
.warnung li{margin-bottom:6px}
"""

JS = """
const D = DATEN;
const gewichte = Object.assign({}, D.standard);

function fmt(w, stellen, vz) {
  if (w === null || w === undefined) return "—";
  let x = Math.round(w * Math.pow(10, stellen)) / Math.pow(10, stellen);
  let t = (vz && x > 0 ? "+" : "") + x;
  return t.replace(".", ",");
}

function gesamtpunkte(a) {
  let summe = 0, gewicht = 0;
  D.bloecke.forEach(function (b) {
    const w = a.bloecke[b];
    if (w === null || w === undefined) return;
    summe += w * gewichte[b];
    gewicht += gewichte[b];
  });
  return gewicht ? summe / gewicht : null;
}

function farbe(p) { return p === 2 ? "gut" : (p === 1 ? "mittel" : (p === 0 ? "schwach" : "")); }

function tabelleBauen() {
  const liste = D.aktien.map(function (a) {
    return { a: a, punkte: gesamtpunkte(a) };
  }).sort(function (x, y) {
    if (x.punkte === null) return 1;
    if (y.punkte === null) return -1;
    return y.punkte - x.punkte;
  });

  const koerper = document.getElementById("rangliste");
  koerper.innerHTML = liste.map(function (e, i) {
    const a = e.a;
    const bloecke = D.bloecke.map(function (b) {
      const w = a.bloecke[b];
      return '<td class="zahl">' + (w === null ? "—" : Math.round(w)) + "</td>";
    }).join("");
    const zellen = D.kennzahlen.map(function (k) {
      const w = a.werte[k.k], p = a.punkte[k.k];
      return '<td class="zahl ' + farbe(p) + '">' + fmt(w, k.s, false) + "</td>";
    }).join("");
    const breite = e.punkte === null ? 0 : Math.max(2, e.punkte);
    return '<tr><td class="rang">' + (i + 1) + "</td>" +
      "<td><b>" + a.name + '</b><div class="klein">' + a.ticker +
      (a.wikifolios.length ? " · " + a.wikifolios.length + "× in Top-wikifolios" : "") +
      "</div></td>" +
      "<td>" + (a.branche || "—") + "</td>" +
      '<td class="zahl">' + (a.mrd_eur === null ? "—" : fmt(a.mrd_eur, 1, false)) + "</td>" +
      '<td class="zahl gesamt">' + (e.punkte === null ? "—" : Math.round(e.punkte)) + "</td>" +
      '<td><div class="leiste"><i style="width:' + breite + '%"></i></div></td>' +
      '<td class="zahl">' + fmt(a.rendite_5j, 0, true) + "</td>" +
      '<td class="zahl">' + fmt(a.rendite_10j, 0, true) + "</td>" +
      bloecke + zellen +
      '<td class="zahl klein">' + (a.luecken || "") + "</td></tr>";
  }).join("");
}

function renditeListen() {
  [["rendite_5j", "top5j"], ["rendite_10j", "top10j"]].forEach(function (paar) {
    const feld = paar[0], ziel = paar[1];
    const liste = D.aktien.filter(function (a) { return a[feld] !== null && a[feld] !== undefined; })
      .sort(function (x, y) { return y[feld] - x[feld]; }).slice(0, 10);
    const max = liste.length ? liste[0][feld] : 1;
    document.getElementById(ziel).innerHTML = liste.map(function (a, i) {
      const p = gesamtpunkte(a);
      return '<tr><td class="rang">' + (i + 1) + "</td><td><b>" + a.name +
        '</b><div class="klein">' + a.ticker + " · " + (a.branche || "—") + "</div></td>" +
        '<td class="zahl">' + fmt(a[feld], 0, true) + " %</td>" +
        '<td><div class="leiste"><i style="width:' + Math.max(2, a[feld] / max * 100) + '%"></i></div></td>' +
        '<td class="zahl gesamt">' + (p === null ? "—" : Math.round(p)) + "</td></tr>";
    }).join("");
  });
}

function alles() { tabelleBauen(); renditeListen(); }

document.querySelectorAll(".regler input").forEach(function (r) {
  r.addEventListener("input", function () {
    gewichte[r.dataset.block] = +r.value;
    document.getElementById("w-" + r.dataset.block).textContent = r.value + " %";
    alles();
  });
});
document.getElementById("zuruecksetzen").addEventListener("click", function () {
  document.querySelectorAll(".regler input").forEach(function (r) {
    r.value = D.standard[r.dataset.block];
    gewichte[r.dataset.block] = D.standard[r.dataset.block];
    document.getElementById("w-" + r.dataset.block).textContent = r.value + " %";
  });
  alles();
});
alles();
"""

regler_html = "".join(
    f'<div><label>{b} <span class="wert" id="w-{b}">{STANDARD_GEWICHT[b]} %</span></label>'
    f'<input type="range" min="0" max="50" step="5" value="{STANDARD_GEWICHT[b]}" data-block="{b}"></div>'
    for b in BLOECKE)

kopf_bloecke = "".join(f'<th>{b[:6]}.</th>' for b in BLOECKE)
kopf_kennzahlen = "".join(f'<th>{a}</th>' for _, a, *_ in KENNZAHLEN)

seite = f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Aktien-Punktesystem — Stand {STAND}</title>
<style>{CSS}</style></head><body>
<header><h1>Aktien-<span>Punktesystem</span> für den Langfrist-ETF</h1>
<div class="klein">{len(ausgabe)} Aktien aus den Top-wikifolios · Stand {STAND} ·
Quelle Yahoo Finance · Screening-Hilfe, keine Anlageberatung</div></header><main>

<div class="karte hinweis"><h2>Zuerst lesen: der Zielkonflikt in diesem Punktesystem</h2>
<div class="inhalt">
<p><b>Bewertung und Wachstum ziehen gegeneinander.</b> Die Aktien mit der besten Rendite der letzten
5–10 Jahre sind heute fast alle <i>teuer</i> (hohes KGV/KBV/KUV) — der Bewertungs-Block straft genau
sie ab. Beispiel: Nvidia führt die 10-Jahres-Rendite mit +16.161&nbsp;% an, landet aber nur auf
Punkte-Rang&nbsp;7, weil KBV&nbsp;27,8 und KUV&nbsp;21,4 volle Minuspunkte geben.</p>
<p><b>Mit dem Standardgewicht (Bewertung 30&nbsp;%) gewinnen die Goldminen</b> — Kinross, Agnico,
Barrick und Pan American belegen 4 der ersten 5 Plätze. Sie sind gerade billig, hochprofitabel und
schuldenfrei, weil der Goldpreis läuft. Ein „Wachstums-ETF“ aus diesen Werten wäre in Wahrheit eine
Rohstoff-Wette. Wenn du echte Wachstumsfirmen willst: <b>Bewertung runter auf 10–15&nbsp;%, Wachstum
und Rentabilität hoch</b> — dann wandern Microsoft, Nvidia, Alphabet nach oben.</p>
<p class="klein">Das ist genau der Grund, warum die Gewichte einstellbar sind statt fest verdrahtet.</p>
</div></div>

<div class="karte"><h2>1. Blockgewichte einstellen <span class="klein">— die Rangliste rechnet sofort neu</span></h2>
<div class="inhalt"><div class="regler">{regler_html}</div>
<div class="knopfzeile" style="margin-top:14px"><button class="btn" id="zuruecksetzen">Auf Standard zurücksetzen</button>
<span class="klein"> Standard: Bewertung 30 · Rentabilität 20 · Wachstum 20 · Stabilität 20 · Dividende 10 · Analysten 10</span></div>
</div></div>

<div class="zwei">
<div class="karte"><h2>Top 10 nach 5-Jahres-Rendite</h2>
<div class="rollen"><table><thead><tr><th></th><th>Aktie</th><th class="zahl">5J</th><th></th><th class="zahl">Punkte</th></tr></thead>
<tbody id="top5j"></tbody></table></div></div>
<div class="karte"><h2>Top 10 nach 10-Jahres-Rendite</h2>
<div class="rollen"><table><thead><tr><th></th><th>Aktie</th><th class="zahl">10J</th><th></th><th class="zahl">Punkte</th></tr></thead>
<tbody id="top10j"></tbody></table></div></div>
</div>

<div class="karte"><h2>2. Die Grenzwerte <span class="klein">— aus der Verteilung dieser {len(ausgabe)} Aktien (Drittel-Grenzen)</span></h2>
<div class="rollen"><table><thead><tr><th>Kennzahl</th><th>Block</th><th>Richtung</th>
<th class="zahl">2 Punkte</th><th class="zahl">1 Punkt</th><th class="zahl">0 Punkte</th>
<th class="zahl">Median</th><th class="zahl">Aktien mit Wert</th></tr></thead>
<tbody>{grenz_zeilen}</tbody></table></div>
<div class="inhalt klein">Fehlt ein Wert (z.&nbsp;B. kein KGV bei Verlust), zählt die Kennzahl für diese Aktie
gar nicht mit — sie wird nicht mit 0 bestraft. Die Spalte „Lücken“ ganz rechts in der Rangliste zeigt, wie viele
der 17 Kennzahlen fehlen; ab etwa 5 Lücken ist die Gesamtpunktzahl mit Vorsicht zu lesen.</div></div>

<div class="karte"><h2>3. Gesamt-Rangliste <span class="klein">— 0–100 Punkte je Block, gewichtet nach deinen Reglern</span></h2>
<div class="rollen"><table><thead><tr><th></th><th>Aktie</th><th>Branche</th><th class="zahl">Mrd €</th>
<th class="zahl">Punkte</th><th></th>
<th class="zahl">5J %</th><th class="zahl">10J %</th>{kopf_bloecke}{kopf_kennzahlen}<th class="zahl">Lücken</th></tr></thead>
<tbody id="rangliste"></tbody></table></div>
<div class="inhalt klein"><span class="marke">grün</span> = oberstes Drittel (2 P.) ·
<span class="marke">grau</span> = Mittelfeld (1 P.) · <span class="marke">rot</span> = unterstes Drittel (0 P.)</div></div>

<div class="karte warnung"><h2>4. Kennzahlen zum Kaufzeitpunkt — und warum du daraus KEINE Grenzwerte ableiten darfst</h2>
<div class="inhalt">
<p>Naheliegender Gedanke: schauen, welche Kennzahlwerte <i>beim Kauf</i> zu guter Rendite geführt haben,
und daraus die Grenzwerte bauen. Ich habe es gerechnet — <b>und rate dringend davon ab.</b> Das Ergebnis:</p>
<div class="rollen"><table><thead><tr><th>Kennzahl beim Kauf</th><th class="zahl">Aktien</th>
<th class="zahl">Rangkorrelation</th><th class="zahl">unteres Drittel</th><th class="zahl">oberes Drittel</th>
<th>Lesart</th></tr></thead><tbody>{korr_zeilen}</tbody></table></div>
<p style="margin-top:12px">Wörtlich genommen sagt diese Tabelle: <b>kauf teuer</b> (hohes KGV) und
<b>kauf schwach verdienende Firmen</b> (niedriger ROIC, niedrige EBIT-Marge) — genau das Gegenteil
jeder soliden Qualitätsstrategie. Das ist kein Naturgesetz, sondern ein Artefakt:</p>
<ul>
<li><b>Zu kleine Stichprobe.</b> Nur {len(lang)} Aktien haben mindestens ein Jahr Haltedauer, beim KGV
sind es sogar nur 15. Damit lässt sich nichts belegen.</li>
<li><b>Nur Gewinner im Datensatz.</b> Es sind ausschließlich Käufe der <i>erfolgreichsten</i> wikifolios —
die Fehlgriffe anderer Depots fehlen komplett. Jede Auswertung daraus sieht besser aus als die Wirklichkeit.</li>
<li><b>Der Effekt ist ein Zyklus-Effekt.</b> Hohes KGV plus niedrige Marge heißt meist: Firma steckt gerade
im Gewinntief. Micron (+1013&nbsp;%), Intel (+404&nbsp;%), Commerzbank (+270&nbsp;%) und Infineon
(+158&nbsp;%) wurden im Tief gekauft und erholten sich. Das ist ein <i>Timing</i>-Signal für Zykliker,
kein Qualitätsmerkmal für ein Langfrist-Depot.</li>
<li><b>Nur ein Marktumfeld.</b> Alle Käufe fallen in den Boom 2023–2026 (KI, Rüstung, Gold). In einem
anderen Umfeld dreht sich das Bild.</li>
</ul>
<p><b>Fazit:</b> Nimm für die Grenzwerte die Verteilungs-Methode aus Abschnitt&nbsp;2 und deine eigene
Anlagelogik. Die Tabelle unten ist als <i>Beobachtung</i> interessant — als Regel taugt sie nicht.</p>
</div></div>

<div class="karte"><h2>5. Die Käufe im Detail <span class="klein">— Kennzahlen zum Ø-Kaufzeitpunkt, Rendite bis heute</span></h2>
<div class="rollen"><table><thead><tr><th>Aktie</th><th class="zahl">Ø-Kauf</th><th class="zahl">Dauer</th>
<th class="zahl">KGV</th><th class="zahl">KBV</th><th class="zahl">KUV</th><th class="zahl">EV/EBITDA</th>
<th class="zahl">ROIC</th><th class="zahl">EBIT-M.</th><th class="zahl">EK-Q.</th>
<th class="zahl">Rendite</th><th class="zahl">%/Jahr</th><th>Bilanzjahr</th></tr></thead>
<tbody>{rueck_zeilen}</tbody></table></div>
<div class="inhalt klein">Kennzahlen auf Basis des Jahresabschlusses, der zum Kaufzeitpunkt zuletzt
veröffentlicht war (Bilanzstichtag + 75 Tage Verzug), und des Yahoo-Schlusskurses am Kauftag — nicht des
wikifolio-Kaufkurses, der in Euro notiert. Ø-Kauf = über alle Käufe seit 2022 gewichteter Zeitpunkt;
ältere Käufe fehlen, weil kostenlose Jahresabschlüsse nur ~4 Jahre zurückreichen. Rendite inkl. Dividenden.</div></div>

<div class="karte"><h2>Methode &amp; ehrliche Lücken</h2><div class="inhalt klein">
Kennzahlen aus Yahoo Finance (Stand {STAND}); KCV = Börsenwert ÷ operativer Cashflow; ROIC = EBIT nach Steuern ÷
(Eigenkapital + Finanzschulden − Kasse) — eine Näherung, nicht bilanzfein; Zinsdeckung = EBIT ÷ Zinsaufwand;
CAGR aus den verfügbaren Jahresabschlüssen (meist 4 Jahre, nicht 5); Renditen inkl. Dividenden.
Die Grenzwerte sind <b>relativ zu dieser Auswahl</b> — es sind ohnehin schon überdurchschnittliche Wachstumswerte,
„0 Punkte“ heißt also „schwächstes Drittel dieser Gruppe“, nicht „schlechte Firma“.
Bewertungs-Kennzahlen fehlen bei Verlustfirmen systematisch; die Dividenden-Kennzahlen fehlen bei allen
Firmen ohne Ausschüttung — beides ist keine Wertung.</div></div>

</main><script>const DATEN = {daten_js};
{JS}</script></body></html>"""

Path(ZIEL).write_text(seite, encoding="utf-8")
print(f"geschrieben: {ZIEL} ({len(seite)//1024} kB, {len(ausgabe)} Aktien)")
