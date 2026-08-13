"""Baut die End-CSV: 13 Levermann-Kennzahlen je Aktie, deutsche Zahlenschreibweise."""
import csv, json
from pathlib import Path

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
ZIEL = "/Users/bobmarley/Desktop/top-wikifolio-aktien-kpis.csv"

KEINE_AKTIE = {"DE000LS9J0L2": "wikifolio-Zertifikat", "DE000VH4CJ33": "Optionsschein",
               "LU0274211480": "ETF", "LU0411078552": "ETF", "DE0005933923": "ETF",
               "DE0005933972": "ETF", "DE000LS9QDK4": "wikifolio-Zertifikat",
               "DE000LS9HCE8": "wikifolio-Zertifikat"}

SPALTEN = [
    ("roe", "ROE %"), ("ebit_marge", "EBIT-Marge %"), ("ek_quote", "EK-Quote %"),
    ("kgv", "KGV aktuell"), ("kgv_5j", "KGV Ø 5J"), ("analysten", "Analysten Ø (1=Kauf…5=Verkauf)"),
    ("reaktion_zahlen", "Reaktion Quartalszahlen vs. Index %"),
    ("gewinnrevision", "Gewinnrevision EPS 4 Wo. %"),
    ("kurs_6m", "Kurs vs. Index 6M %"), ("kurs_12m", "Kurs vs. Index 12M %"),
    ("momentum", "Momentum (-1/0/+1)"), ("reversal", "Reversal (-1/0/+1, nur Large Cap)"),
    ("eps_wachstum", "Erw. EPS-Wachstum n.J. %"),
]

def de(wert, stellen=1):
    if wert is None or wert == "":
        return ""
    if isinstance(wert, float):
        wert = round(wert, stellen)
        if wert == int(wert):
            wert = int(wert)
    return str(wert).replace(".", ",")

firmen = json.load(open(S / "top-wikifolio-firmen.json"))["firmen"]
reihenfolge = [f["isin"] for f in firmen]
anzahl = {f["isin"]: len(f["haltende"]) for f in firmen}
namen = {f["isin"]: f["name"] for f in firmen}

with open(ZIEL, "w", encoding="utf-8-sig", newline="") as h:
    w = csv.writer(h, delimiter=";")
    w.writerow(["Firma", "ISIN", "Ticker", "Vergleichsindex", "In Top-wikifolios"]
               + [s[1] for s in SPALTEN] + ["Termin Quartalszahlen", "Anmerkung"])
    for isin in reihenfolge:
        if isin in KEINE_AKTIE:
            w.writerow([namen[isin], isin, "", "", anzahl[isin]] + [""] * 13
                       + ["", f"keine Aktie ({KEINE_AKTIE[isin]}) — ohne Kennzahlen"])
            continue
        d = json.load(open(S / "kpi-cache" / f"{isin}.json"))
        notiz = "; ".join(d.get("notizen", []))
        w.writerow([d["name"], isin, d.get("ticker", ""), d.get("index", ""), anzahl[isin]]
                   + [de(d.get(k)) for k, _ in SPALTEN]
                   + [d.get("zahlen_tag", ""), notiz])
print("geschrieben:", ZIEL)
