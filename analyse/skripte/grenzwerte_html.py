"""
Die hergeleiteten Grenzwerte als Seite zum Anschauen (Auftrag 6 / URS U4).
Liest daten/grenzwerte.json und schreibt Desktop/aktien-grenzwerte.html.
"""
import json
from pathlib import Path

BASIS = Path(__file__).resolve().parent.parent
DATEN = BASIS / "daten"
ZIEL = Path.home() / "Desktop" / "aktien-grenzwerte.html"


def zahl(w):
    if w is None:
        return "—"
    return f"{w:,.1f}".replace(",", " ").replace(".", ",")


def pfeil(richtung):
    return "↑" if richtung == "hoch" else ("↓" if richtung == "niedrig" else "")


def bau():
    d = json.load(open(DATEN / "grenzwerte.json"))
    kn = d["kennzahlen"]

    zeilen = []
    for k in kn:
        zeilen.append(f'<tr><td><b>{k["anzeige"]}</b>'
                      f'<div class="klein grau">{k["kategorie"]} · n={k["n"]}</div></td>'
                      f'<td class="zahl">{pfeil(k["richtung"])} {zahl(k["empfehlung"])} '
                      f'{k["einheit"]}</td>'
                      f'<td class="klein grau">{k["richtung_text"]}</td></tr>')

    t = (KOPF.replace("__STAND__", d["stand"]).replace("__N_AKTIEN__", str(d["n_aktien"]))
        + "".join(zeilen) + FUSS)
    ZIEL.write_text(t, encoding="utf-8")
    print(f"{len(kn)} Kennzahlen -> {ZIEL}")


KOPF = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Empfohlene Werte je Kennzahl</title><style>
:root{--ink:#1f2328;--mut:#6b7280;--line:#e5e7eb;--bg:#f6f7f8;--karte:#fff}
@media (prefers-color-scheme: dark){:root{--ink:#e8e8e8;--mut:#9aa2ad;--line:#3a3f45;
--bg:#1c1e21;--karte:#25282c}}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,"Helvetica Neue",Arial,sans-serif;background:var(--bg);
color:var(--ink);font-size:15px}
header{padding:20px 22px}
header h1{margin:0;font-size:19px}
header p{margin:6px 0 0;color:var(--mut);font-size:13px}
main{max-width:560px;margin:0 auto;padding:0 20px 30px}
table{width:100%;border-collapse:collapse;background:var(--karte);border:1px solid var(--line);
border-radius:10px;overflow:hidden}
th{text-align:right;font-size:11px;color:var(--mut);text-transform:uppercase;
padding:10px 14px;border-bottom:1px solid var(--line)}
th:first-child{text-align:left}
td{padding:10px 14px;border-bottom:1px solid var(--line);vertical-align:top}
tr:last-child td{border-bottom:0}
.zahl{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;font-size:16px}
.klein{font-size:12px}
.grau{color:var(--mut)}
p.info{color:var(--mut);font-size:13px;line-height:1.5;margin:0 0 16px}
</style></head><body>
<header><h1>Empfohlener Wert je Kennzahl</h1>
<p>Median aus __N_AKTIEN__ eigenen wikifolio-Käufen · nur Screening-Hilfe, keine
Anlageberatung</p></header><main>
<p class="info">Zahl = Median-Wert der erfolgreichen wikifolio-Käufe zum Kaufzeitpunkt.
Richtung (höher/niedriger besser) ist etablierte Bilanzlehre, nicht aus den 39
Fällen geraten.</p>
<table><thead><tr><th>Kennzahl</th><th>Empfehlung</th><th>Richtung</th></tr></thead>
<tbody>"""

FUSS = "</tbody></table></main></body></html>"


if __name__ == "__main__":
    bau()
