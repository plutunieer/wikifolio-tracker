"""
Auftrag 5, Phase C: Kennzahlen zum KAUFZEITPUNKT + Rendite seit Kauf.

Je Aktie wird der ueber alle Kaeufe gewichtete Oe-Kaufzeitpunkt gebildet. Dazu wird
der Jahresabschluss genommen, der zu diesem Zeitpunkt zuletzt VEROEFFENTLICHT war
(Bilanzstichtag + 75 Tage Berichtsverzug). Kurs = Yahoo-Schlusskurs am Kauftag,
also dieselbe Waehrung wie die Bilanz (wikifolio rechnet in EUR — deshalb wird der
wikifolio-Kaufkurs hier bewusst NICHT verwendet).

Rendite seit Kauf = bereinigter Kurs heute vs. bereinigter Kurs am Kauftag (inkl. Dividenden).
"""
import datetime as dt
import json, math, time
from collections import defaultdict
from pathlib import Path
import yfinance as yf

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
CACHE = S / "rueck-cache"; CACHE.mkdir(exist_ok=True)
VERZUG_TAGE = 75

def z(w):
    try:
        w = float(w)
        return w if math.isfinite(w) else None
    except (TypeError, ValueError):
        return None

def feld(df, spalte, *namen):
    for n in namen:
        if df is not None and n in df.index:
            w = z(df.loc[n, spalte])
            if w is not None:
                return w
    return None

# ---- Oe-Kaufzeitpunkt je Aktie (ueber alle wikifolios gewichtet)
kauf = json.load(open(S / "kaufdaten.json"))
tick = json.load(open(S / "ticker_zuordnung.json"))
je_isin = defaultdict(list)
for k in kauf:
    if k["isin"] in tick:
        je_isin[k["isin"]].append(k)

kaufzeit = {}
for isin, eintraege in je_isin.items():
    tage = [dt.date.fromisoformat(e["oe_kaufdatum"]).toordinal() for e in eintraege]
    kaufzeit[isin] = {
        "datum": dt.date.fromordinal(round(sum(tage) / len(tage))).isoformat(),
        "wikifolios": sorted({e["wikifolio"] for e in eintraege}),
        "kaeufe": sum(e["kaeufe"] for e in eintraege),
        "frueheste": min(e["aeltester"] for e in eintraege),
        "spaeteste": max(e["juengster"] for e in eintraege),
    }

for isin, kz in sorted(kaufzeit.items(), key=lambda x: x[1]["datum"]):
    ziel = CACHE / f"{isin}.json"
    if ziel.exists():
        continue
    eintrag = tick[isin]
    if not eintrag["ticker"]:
        continue
    d = {"isin": isin, "name": eintrag["name"], "ticker": eintrag["ticker"],
         "kaufdatum": kz["datum"], "wikifolios": kz["wikifolios"],
         "kaeufe": kz["kaeufe"], "zeitraum": [kz["frueheste"], kz["spaeteste"]],
         "hinweis": ""}
    try:
        t = yf.Ticker(eintrag["ticker"])
        kaufdatum = dt.date.fromisoformat(kz["datum"])

        roh = t.history(period="max", auto_adjust=False)["Close"]
        ber = t.history(period="max", auto_adjust=True)["Close"]
        if roh is None or not len(roh):
            raise ValueError("keine Kurshistorie")
        bis_kauf = roh[roh.index.date <= kaufdatum]
        bis_kauf_b = ber[ber.index.date <= kaufdatum]
        if not len(bis_kauf):
            raise ValueError("kein Kurs am Kaufdatum")
        kurs_kauf = float(bis_kauf.iloc[-1])
        d["kurs_kauf"] = kurs_kauf
        d["kurs_heute"] = float(roh.iloc[-1])
        d["rendite_seit_kauf"] = (float(ber.iloc[-1]) / float(bis_kauf_b.iloc[-1]) - 1) * 100
        d["haltedauer_jahre"] = (dt.date.today() - kaufdatum).days / 365.25
        if d["haltedauer_jahre"] > 0.4:
            d["rendite_pa"] = ((1 + d["rendite_seit_kauf"] / 100)
                               ** (1 / d["haltedauer_jahre"]) - 1) * 100
        else:
            d["rendite_pa"] = None

        ist, bil = t.income_stmt, t.balance_sheet
        stichtage = [s for s in (ist.columns if ist is not None else [])
                     if (kaufdatum - s.date()).days >= VERZUG_TAGE]
        if not stichtage:
            d["hinweis"] = "kein Jahresabschluss alt genug (Yahoo reicht nur ~4 Jahre zurück)"
        else:
            sp = max(stichtage)
            d["bilanzjahr"] = str(sp.date())
            umsatz = feld(ist, sp, "Total Revenue")
            eps = feld(ist, sp, "Diluted EPS")
            ebit = feld(ist, sp, "EBIT", "Operating Income")
            ebitda = feld(ist, sp, "EBITDA", "Normalized EBITDA")
            zins = feld(ist, sp, "Interest Expense")
            steuern, vor = feld(ist, sp, "Tax Provision"), feld(ist, sp, "Pretax Income")
            spb = sp if (bil is not None and sp in bil.columns) else None
            ek = feld(bil, spb, "Stockholders Equity") if spb is not None else None
            aktiva = feld(bil, spb, "Total Assets") if spb is not None else None
            stueck = feld(bil, spb, "Ordinary Shares Number", "Share Issued") if spb is not None else None
            schulden = feld(bil, spb, "Total Debt") if spb is not None else None
            kasse = (feld(bil, spb, "Cash And Cash Equivalents",
                          "Cash Cash Equivalents And Short Term Investments")
                     if spb is not None else None)
            uml = feld(bil, spb, "Current Assets") if spb is not None else None
            kurz = feld(bil, spb, "Current Liabilities") if spb is not None else None

            d["kgv"] = kurs_kauf / eps if (eps and eps > 0) else None
            d["kbv"] = (kurs_kauf * stueck / ek) if (stueck and ek and ek > 0) else None
            d["kuv"] = (kurs_kauf * stueck / umsatz) if (stueck and umsatz and umsatz > 0) else None
            if stueck and ebitda and ebitda > 0:
                ev = kurs_kauf * stueck + (schulden or 0) - (kasse or 0)
                d["ev_ebitda"] = ev / ebitda
            else:
                d["ev_ebitda"] = None
            d["ebit_marge"] = (ebit / umsatz * 100) if (ebit is not None and umsatz) else None
            d["ek_quote"] = (ek / aktiva * 100) if (ek and aktiva) else None
            d["debt_equity"] = (schulden / ek * 100) if (schulden and ek and ek > 0) else None
            d["current_ratio"] = (uml / kurz) if (uml and kurz and kurz > 0) else None
            d["zinsdeckung"] = abs(ebit / zins) if (ebit is not None and zins) else None
            quote = min(max(steuern / vor, 0), 0.5) if (steuern and vor and vor > 0) else 0.25
            kapital = (ek or 0) + (schulden or 0) - (kasse or 0)
            d["roic"] = (ebit * (1 - quote) / kapital * 100) if (ebit is not None and kapital > 0) else None
        json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
        r = d.get("rendite_seit_kauf")
        print(f"OK {d['name'][:28]:<30} Kauf {d['kaufdatum']} "
              f"KGV {round(d.get('kgv') or 0, 1):>6} → Rendite {round(r) if r is not None else '?':>6} %",
              flush=True)
    except Exception as e:
        d["hinweis"] = f"Fehler: {e}"
        json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
        print(f"-- {d['name']}: {e}", flush=True)
    time.sleep(1.0)
print("Phase C fertig")
