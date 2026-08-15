"""
Punktesystem auf die Kaufzeitpunkt-Tabelle angewandt (daten/kaufzeitpunkt.json).

Grenzwerte sind NICHT aus der Verteilung dieser Aktien abgeleitet (das waere bei
39 Faellen aus lauter Kaeufen der erfolgreichsten wikifolios eine Ueberlebenden-
Verzerrung - siehe CLAUDE.md, Auftrag 6). Es gelten die FESTEN Richtwerte aus
Aktien_Kennzahlen-3(Kennzahlen-Katalog).csv, Spalte "Richtwert / Faustregel",
mit dem Nutzer am 13.08.2026 abgestimmt (nicht die Levermann-Spalte - die haette
fast jeder Wachstumsaktie -1 gegeben).

Zwei Kennzahlen aus dem Katalog haben KEINE Punkteregel bekommen und werden nur
angezeigt: Liquiditaet/Current Ratio und Dividendenwachstum (zu wenig Historie fuer
ein sinnvolles CAGR aus nur zwei Jahren).

Blockgewichte stellt der Nutzer im HTML per Schieberegler ein (Startwert: alle
Bloecke gleich stark, 20 %) - Ergebnis: aktien-kaufzeitpunkt-punkte.html.
"""
import json
from pathlib import Path

BASIS = Path(__file__).resolve().parent.parent
DATEN = BASIS / "daten"
ZIEL = Path.home() / "Desktop" / "aktien-kaufzeitpunkt-punkte.html"

# (Kennzahl, Block, Kurzname, Nachkommastellen)
KENNZAHLEN = [
    ("kgv", "Bewertung", "KGV", 1),
    ("kbv", "Bewertung", "KBV", 2),
    ("kuv", "Bewertung", "KUV", 2),
    ("kcv", "Bewertung", "KCV", 1),
    ("ev_ebitda", "Bewertung", "EV/EBITDA", 1),
    ("div_rendite", "Bewertung", "Dividendenrendite %", 1),
    ("roic", "Rentabilität", "ROIC %", 1),
    ("ebit_marge", "Rentabilität", "EBIT-Marge %", 1),
    ("umsatz_wachstum", "Wachstum", "Umsatzwachstum %", 1),
    ("gewinn_wachstum", "Wachstum", "Gewinnwachstum %", 1),
    ("debt_equity", "Stabilität", "Schulden/EK %", 0),
    ("ek_quote", "Stabilität", "EK-Quote %", 1),
    ("zinsdeckung", "Stabilität", "Zinsdeckung", 1),
    ("ausschuettung", "Dividende", "Ausschüttung %", 1),
]
# Nur angezeigt, keine Punkteregel (Grund steht oben im Docstring).
NUR_ANZEIGE = [
    ("current_ratio", "Stabilität", "Liquidität", 2),
    ("div_wachstum", "Dividende", "Dividendenwachstum %", 1),
]
BLOECKE = ["Bewertung", "Rentabilität", "Wachstum", "Stabilität", "Dividende"]
STANDARD = {b: 20 for b in BLOECKE}


def punkt(k, w):
    """Feste Richtwerte aus dem Kennzahlen-Katalog, -1/0/+1. None = keine Regel/kein Wert."""
    if w is None:
        return None
    if k == "kgv":
        return 1 if 0 <= w < 10 else (-1 if (w > 25 or w < 0) else 0)
    if k == "kbv":
        return 1 if w < 1 else (-1 if w > 3 else 0)
    if k == "kuv":
        return 1 if w < 1 else (-1 if w > 4 else 0)
    if k == "kcv":
        return 1 if w < 8 else (-1 if w > 15 else 0)
    if k == "ev_ebitda":
        return 1 if w < 6 else (-1 if w > 12 else 0)
    if k == "roic":
        return 1 if w > 10 else (-1 if w < 0 else 0)
    if k == "ebit_marge":
        return 1 if w > 20 else (-1 if w < 10 else 0)
    if k in ("umsatz_wachstum", "gewinn_wachstum"):
        return 1 if w > 15 else (-1 if w < 5 else 0)
    if k == "debt_equity":
        q = w / 100
        return 1 if q < 1 else (-1 if q > 2 else 0)
    if k == "ek_quote":
        return 1 if w > 50 else (-1 if w < 30 else 0)
    if k == "zinsdeckung":
        return 1 if w > 3 else (-1 if w < 1.5 else 0)
    if k == "ausschuettung":
        return 1 if 30 <= w <= 60 else (-1 if w > 80 else 0)
    if k == "div_rendite":
        return 1 if 2 <= w <= 5 else (-1 if w > 7 else 0)
    return None


def hergeleitete_regeln():
    """
    Die aus echten Daten hergeleiteten Werte (grenzwerte_herleiten.py, U4): je
    Kennzahl der Median-Wert der 39 eigenen wikifolio-Kaeufe, kombiniert mit der
    etablierten Richtung (hoeher/niedriger ist besser - feststehende Bilanzlehre,
    NICHT aus den 39 Faellen geraten). Zwei Kennzahlen (Dividendenrendite,
    Ausschuettungsquote) haben einen idealen Mittelbereich statt einer Richtung
    und bekommen deshalb keine Regel.
    Ergebnis: {kennzahl: (empfehlung, richtung)}
    """
    p = DATEN / "grenzwerte.json"
    if not p.exists():
        return {}
    raus = {}
    for k in json.load(open(p))["kennzahlen"]:
        if k.get("empfehlung") is None or not k.get("richtung"):
            continue
        raus[k["name"]] = (k["empfehlung"], k["richtung"])
    return raus


def punkt_hergeleitet(regeln, k, w):
    if w is None or k not in regeln:
        return None
    empfehlung, richtung = regeln[k]
    if richtung == "hoch":
        return 1 if w >= empfehlung else -1
    return 1 if w <= empfehlung else -1


def bau():
    roh = json.load(open(DATEN / "kaufzeitpunkt.json"))
    mit = [a for a in roh["aktien"] if a.get("bilanzjahr")]
    ohne = [a for a in roh["aktien"] if not a.get("bilanzjahr")]

    regeln = hergeleitete_regeln()

    def bloecke_rechnen(punkte, felder):
        raus = {}
        for b in BLOECKE:
            pk = [punkte[k] for k, blk, _, _ in felder if blk == b and punkte.get(k) is not None]
            raus[b] = (sum((p + 1) / 2 * 100 for p in pk) / len(pk)) if pk else None
        return raus

    aktien = []
    for a in mit:
        werte, punkte, punkte_h = {}, {}, {}
        for k, _, _, _ in KENNZAHLEN:
            werte[k] = a.get(k)
            punkte[k] = punkt(k, a.get(k))
            punkte_h[k] = punkt_hergeleitet(regeln, k, a.get(k))
        for k, _, _, _ in NUR_ANZEIGE:
            werte[k] = a.get(k)
            # Fuer diese beiden gibt es im Katalog keine Regel - vielleicht aber
            # eine hergeleitete.
            punkte_h[k] = punkt_hergeleitet(regeln, k, a.get(k))
        luecken = sum(1 for k, _, _, _ in KENNZAHLEN if werte[k] is None)
        aktien.append({
            "name": a["name"], "isin": a["isin"], "ticker": a.get("ticker"),
            "halter": a.get("halter", []), "kaufdatum": a.get("kaufdatum"),
            "quelle": a.get("quelle"), "rendite_seit_kauf": a.get("rendite_seit_kauf"),
            "werte": werte, "punkte": punkte, "punkte_h": punkte_h,
            "bloecke": bloecke_rechnen(punkte, KENNZAHLEN),
            "bloecke_h": bloecke_rechnen(punkte_h, KENNZAHLEN + NUR_ANZEIGE),
            "luecken": luecken,
        })

    # Die empfohlenen Werte selbst (nicht nur ob es eine Regel gibt) - fuer die
    # Kopfzeile der Tabelle, damit man sieht WAS empfohlen wird, nicht nur gruen/rot.
    hergeleitet_werte = {}
    gp = DATEN / "grenzwerte.json"
    if gp.exists():
        for k in json.load(open(gp))["kennzahlen"]:
            if k["name"] in regeln:
                hergeleitet_werte[k["name"]] = {
                    "empfehlung": k["empfehlung"], "einheit": k["einheit"],
                    "richtung_text": k["richtung_text"],
                }

    daten = {
        "aktien": aktien, "bloecke": BLOECKE, "standard": STANDARD,
        "kennzahlen": [{"k": k, "kurz": kurz, "s": s} for k, _, kurz, s in KENNZAHLEN],
        "anzeige": [{"k": k, "kurz": kurz, "s": s} for k, _, kurz, s in NUR_ANZEIGE],
        "stand": roh["stand"], "ohne_anzahl": len(ohne),
        # Fuer den Umschalter: welche Kennzahlen haben ueberhaupt eine hergeleitete Regel?
        "hergeleitet_fuer": sorted(regeln),
        "hergeleitet_werte": hergeleitet_werte,
    }

    # "<" maskieren, damit ein Firmenname wie "</script>" die Seite nicht zerreisst -
    # die Namen kommen von der SEC (entityName) und sind nicht garantiert harmlos.
    payload = json.dumps(daten, ensure_ascii=False).replace("<", "\\u003c")
    ZIEL.write_text(SEITE.replace("__DATEN__", payload), encoding="utf-8")
    print(f"{len(aktien)} Aktien im Punktesystem, {len(ohne)} ohne Kennzahlen zum Kaufzeitpunkt")
    print("geschrieben:", ZIEL)


SEITE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Punktesystem — Kennzahlen zum Kaufzeitpunkt</title>
<style>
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
main{max-width:1500px;margin:0 auto;padding:20px}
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
.rang{color:var(--grau);width:28px;text-align:right}
.gesamt{font-weight:700}
.leiste{height:8px;background:var(--linie);border-radius:4px;overflow:hidden;min-width:60px}
.leiste i{display:block;height:100%;background:var(--gruen);border-radius:4px}
button.btn{font:inherit;cursor:pointer;border:1px solid var(--linie);background:var(--karte);
color:var(--dunkel);border-radius:6px;padding:7px 13px}
button.btn:hover{background:var(--bg)}
button.btn.an{background:var(--gruen);border-color:var(--gruen);color:#1d2b00;font-weight:600}
.hinweis{border-left:4px solid var(--gruen)}
.hinweis p{margin:0 0 10px}.hinweis p:last-child{margin-bottom:0}
</style></head><body>
<header><h1>Punktesystem — Kennzahlen zum <span>Kaufzeitpunkt</span></h1>
<div class="klein">Nur Aktien mit Kennzahlen zum ersten Kaufdatum eines Top-wikifolios ·
Grenzwerte aus dem Kennzahlen-Katalog (fest, nicht aus der Verteilung) · Screening-Hilfe,
keine Anlageberatung</div></header><main>

<div class="karte hinweis"><h2>Zuerst lesen</h2><div class="inhalt">
<p>Die Grenzwerte sind <b>fest</b> (Richtwert/Faustregel-Spalte aus dem Kennzahlen-Katalog),
nicht aus der Verteilung dieser Aktien abgeleitet. Diese Auswertung darf <b>nicht</b> als
Quelle für allgemeine Grenzwerte dienen: zu wenige Fälle, ausschließlich Käufe der
erfolgreichsten wikifolios (Überlebenden-Verzerrung). Details dazu stehen in
<code>analyse/STAND.md</code>, Auftrag 6.</p>
<p><b>Liquidität</b> und <b>Dividendenwachstum</b> werden angezeigt, haben aber keine
Punkteregel im Katalog und zählen nicht in die Blöcke.</p>
</div></div>

<div class="karte"><h2>Grenzwerte</h2><div class="inhalt">
<button class="btn an" id="w-fest">Faustregel (Kennzahlen-Katalog)</button>
<button class="btn" id="w-herg">aus Daten hergeleitet</button>
<div class="klein" id="regel-text" style="margin-top:8px"></div>
</div></div>

<div class="karte"><h2>Blockgewichte einstellen <span class="klein">— die Rangliste rechnet sofort neu</span></h2>
<div class="inhalt"><div class="regler" id="regler"></div>
<div style="margin-top:14px"><button class="btn" id="zuruecksetzen">Auf Standard zurücksetzen</button>
<span class="klein" id="standard-text"></span></div>
</div></div>

<div class="karte"><h2>Rangliste</h2><div class="rollen"><table>
<thead><tr id="kopf"></tr></thead><tbody id="rangliste"></tbody>
</table></div></div>

</main><script>const DATEN = __DATEN__;
const D = DATEN;
const gewichte = Object.assign({}, D.standard);
let regelsatz = "fest";   // "fest" = Faustregel-Katalog, "herg" = aus Daten hergeleitet

function punkteVon(a) { return regelsatz === "fest" ? a.punkte : a.punkte_h; }
function bloeckeVon(a) { return regelsatz === "fest" ? a.bloecke : a.bloecke_h; }

function fmt(w, stellen, vz) {
  if (w === null || w === undefined) return "—";
  let x = Math.round(w * Math.pow(10, stellen)) / Math.pow(10, stellen);
  let t = (vz && x > 0 ? "+" : "") + x;
  return t.replace(".", ",");
}

function gesamtpunkte(a) {
  let summe = 0, gewicht = 0;
  const bl = bloeckeVon(a);
  D.bloecke.forEach(function (b) {
    const w = bl[b];
    if (w === null || w === undefined) return;
    summe += w * gewichte[b];
    gewicht += gewichte[b];
  });
  return gewicht ? summe / gewicht : null;
}

function farbe(p) { return p === 1 ? "gut" : (p === 0 ? "mittel" : (p === -1 ? "schwach" : "")); }

// Firmennamen/Ticker/Halter kommen aus SEC-/wikifolio-Rohdaten, nicht garantiert
// harmlos. Das "<"-Maskieren beim Einbetten der DATEN schuetzt nur die JSON-Nutzlast
// selbst - hier vor dem Einsetzen per innerHTML nochmal escapen, sonst koennte ein
// Firmenname wie "<img onerror=...>" echten HTML-Code ausfuehren.
function esc(s) {
  return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function kennzahlKopf(k) {
  const empf = regelsatz === "herg" ? D.hergeleitet_werte[k.k] : null;
  if (!empf) return "<th class=\\"zahl\\">" + k.kurz + "</th>";
  return "<th class=\\"zahl\\">" + k.kurz + '<div class="klein" style="font-weight:400">' +
    fmt(empf.empfehlung, k.s, false) + " " + (empf.einheit || "") + "<br>" +
    empf.richtung_text + "</div></th>";
}

function kopfBauen() {
  let h = '<th class="rang">#</th><th>Aktie</th><th class="l">gehalten von</th><th class="l">erster Kauf</th>' +
    '<th class="zahl">Gesamt</th><th></th>';
  D.bloecke.forEach(function (b) { h += "<th class=\\"zahl\\">" + b + "</th>"; });
  D.kennzahlen.forEach(function (k) { h += kennzahlKopf(k); });
  D.anzeige.forEach(function (k) { h += kennzahlKopf(k); });
  h += '<th class="zahl">Rendite seit Kauf</th>';
  document.getElementById("kopf").innerHTML = h;
}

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
    const bl = bloeckeVon(a);
    const bloecke = D.bloecke.map(function (b) {
      const w = bl[b];
      return '<td class="zahl">' + (w === null || w === undefined ? "—" : Math.round(w)) + "</td>";
    }).join("");
    const zellen = D.kennzahlen.map(function (k) {
      const w = a.werte[k.k], p = punkteVon(a)[k.k];
      return '<td class="zahl ' + farbe(p) + '">' + fmt(w, k.s, false) + "</td>";
    }).join("");
    const anzeige = D.anzeige.map(function (k) {
      const p = punkteVon(a)[k.k];
      return '<td class="zahl klein ' + farbe(p) + '">' + fmt(a.werte[k.k], k.s, false) + "</td>";
    }).join("");
    const breite = e.punkte === null ? 0 : Math.max(2, e.punkte);
    const r = a.rendite_seit_kauf;
    const renditeZelle = r === null || r === undefined ? '<td class="zahl klein">—</td>' :
      '<td class="zahl klein">' + (r >= 0 ? "+" : "−") + Math.round(Math.abs(r)) + " %</td>";
    return '<tr><td class="rang">' + (i + 1) + "</td>" +
      "<td><b>" + esc(a.name) + '</b><div class="klein">' + esc(a.ticker || "") + "</div></td>" +
      '<td class="l klein">' + esc(a.halter.join(", ")) + "</td>" +
      '<td class="l klein">' + esc(a.kaufdatum || "—") + "</td>" +
      '<td class="zahl gesamt">' + (e.punkte === null ? "—" : Math.round(e.punkte)) + "</td>" +
      '<td><div class="leiste"><i style="width:' + breite + '%"></i></div></td>' +
      bloecke + zellen + anzeige + renditeZelle + "</tr>";
  }).join("");
}

function alles() { tabelleBauen(); }

document.getElementById("regler").innerHTML = D.bloecke.map(function (b) {
  return '<div><label>' + b + ' <span class="wert" id="w-' + b + '">' + D.standard[b] +
    ' %</span></label><input type="range" min="0" max="50" step="5" value="' + D.standard[b] +
    '" data-block="' + b + '"></div>';
}).join("");
document.getElementById("standard-text").textContent =
  " Standard: " + D.bloecke.map(function (b) { return b + " " + D.standard[b]; }).join(" · ");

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
function regelTextSetzen() {
  const t = document.getElementById("regel-text");
  if (regelsatz === "fest") {
    t.innerHTML = "Feste Richtwerte aus dem Kennzahlen-Katalog. Gelten f\u00fcr alle 14 " +
      "Kennzahlen, sind aber nicht an Kursdaten gepr\u00fcft.";
  } else if (D.hergeleitet_fuer.length) {
    t.innerHTML = "Empfohlener Wert = Median der eigenen wikifolio-K\u00e4ufe (siehe " +
      "<b>aktien-grenzwerte.html</b>) \u2014 Achtung, nur 39 F\u00e4lle, ausschlie\u00dflich " +
      "Gewinner-Aktien, keine unabh\u00e4ngige Pr\u00fcfung. Richtung (h\u00f6her/niedriger " +
      "besser) ist feststehende Bilanzlehre, nicht geraten. Gilt f\u00fcr " +
      D.hergeleitet_fuer.length + " Kennzahlen: <b>" + D.hergeleitet_fuer.join(", ") +
      "</b>.";
  } else {
    t.innerHTML = "F\u00fcr keine Kennzahl blieb ein unauff\u00e4lliger, hergeleiteter Wert \u00fcbrig \u2014 es gibt " +
      "daher keine hergeleiteten Grenzwerte. Details in <b>aktien-grenzwerte.html</b>.";
  }
}

function umschalten(neu) {
  regelsatz = neu;
  document.getElementById("w-fest").classList.toggle("an", neu === "fest");
  document.getElementById("w-herg").classList.toggle("an", neu === "herg");
  regelTextSetzen();
  kopfBauen();
  alles();
}
document.getElementById("w-fest").addEventListener("click", function () { umschalten("fest"); });
document.getElementById("w-herg").addEventListener("click", function () { umschalten("herg"); });

kopfBauen();
regelTextSetzen();
alles();
</script></body></html>"""


if __name__ == "__main__":
    bau()
