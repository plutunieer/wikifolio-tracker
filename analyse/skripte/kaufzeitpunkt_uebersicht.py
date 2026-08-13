"""
Uebersicht: alle Aktien der Top-wikifolios, ihr Kaufdatum und die Kennzahlen,
die zu diesem Zeitpunkt VEROEFFENTLICHT waren.

Grundsatz "kein Blick in die Zukunft": genommen wird der Jahresabschluss, dessen
Bilanzstichtag mindestens VERZUG_TAGE vor dem Kaufdatum liegt. (Ein Jahresbericht
erscheint 2-3 Monate nach dem Stichtag; Yahoo liefert kein Veroeffentlichungsdatum,
deshalb dieser Aufschlag als Naeherung.)

Kaufdatum = ERSTER Kauf irgendeines der Top-wikifolios (der Einstiegs-Entscheid).
Kurs = Yahoo-Schlusskurs an diesem Tag, gleiche Waehrung wie die Bilanz.

Ergebnis: daten/kaufzeit-cache/<ISIN>.json  +  daten/kaufzeitpunkt.json
Jede fehlende Kennzahl bekommt einen GRUND, damit Luecken nicht als Null gelten.
"""
import datetime as dt
import json, math, time
from collections import defaultdict
from pathlib import Path
import yfinance as yf

BASIS = Path(__file__).resolve().parent.parent
DATEN = BASIS / "daten"
CACHE = DATEN / "kaufzeit-cache"
CACHE.mkdir(exist_ok=True)
VERZUG_TAGE = 75

KENNZAHLEN = ["kgv", "kbv", "kuv", "ev_ebitda", "ebit_marge", "ek_quote",
              "debt_equity", "current_ratio", "zinsdeckung", "roic"]


def z(w):
    try:
        w = float(w)
        return w if math.isfinite(w) else None
    except (TypeError, ValueError):
        return None


def feld(df, spalte, *namen):
    if df is None or spalte is None:
        return None
    for n in namen:
        if n in df.index:
            w = z(df.loc[n, spalte])
            if w is not None:
                return w
    return None


# ---------- Kaufdaten je Aktie zusammenfassen ----------
kauf = json.load(open(DATEN / "kaufdaten.json"))
tick = json.load(open(DATEN / "ticker_zuordnung.json"))
firmen = {f["isin"]: f for f in json.load(open(DATEN / "top-wikifolio-firmen.json"))["firmen"]}

je_isin = defaultdict(list)
for k in kauf:
    je_isin[k["isin"]].append(k)

aktien = []
for isin, eintraege in je_isin.items():
    aktien.append({
        "isin": isin,
        "name": (tick.get(isin) or firmen.get(isin, {})).get("name") or isin,
        "ticker": (tick.get(isin) or {}).get("ticker"),
        "erster_kauf": min(e["aeltester"] for e in eintraege),
        "letzter_kauf": max(e["juengster"] for e in eintraege),
        "kaeufe": sum(e["kaeufe"] for e in eintraege),
        "wikifolios": sorted({e["wikifolio"] for e in eintraege}),
    })
aktien.sort(key=lambda a: a["erster_kauf"])
print(f"{len(aktien)} Aktien mit Kaufdatum aus {len(kauf)} Kauf-Kombinationen")


# ---------- Kennzahlen zum Kaufzeitpunkt ----------
for a in aktien:
    ziel = CACHE / f"{a['isin']}.json"
    if ziel.exists():
        continue
    d = dict(a)
    d["luecken"] = {}
    if not a["ticker"]:
        d["luecken"]["alle"] = "kein Yahoo-Kuerzel (nicht boersennotiert oder Zertifikat)"
        json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
        print(f"-- {a['name']}: kein Ticker")
        continue
    try:
        t = yf.Ticker(a["ticker"])
        kaufdatum = dt.date.fromisoformat(a["erster_kauf"])

        roh = t.history(period="max", auto_adjust=False)["Close"]
        ber = t.history(period="max", auto_adjust=True)["Close"]
        bis = roh[roh.index.date <= kaufdatum]
        bis_b = ber[ber.index.date <= kaufdatum]
        if not len(bis):
            raise ValueError("keine Kurshistorie bis zum Kaufdatum")
        kurs_kauf = float(bis.iloc[-1])
        d["kurs_kauf"] = kurs_kauf
        d["kurs_heute"] = float(roh.iloc[-1])
        d["rendite_seit_kauf"] = (float(ber.iloc[-1]) / float(bis_b.iloc[-1]) - 1) * 100
        d["haltedauer_jahre"] = (dt.date.today() - kaufdatum).days / 365.25
        d["rendite_pa"] = (((1 + d["rendite_seit_kauf"] / 100) ** (1 / d["haltedauer_jahre"]) - 1) * 100
                           if d["haltedauer_jahre"] > 0.4 else None)

        ist, bil = t.income_stmt, t.balance_sheet
        stichtage = [s for s in (ist.columns if ist is not None else [])
                     if (kaufdatum - s.date()).days >= VERZUG_TAGE]
        if not stichtage:
            for k in KENNZAHLEN:
                d[k] = None
            aeltester = min(ist.columns).date() if (ist is not None and len(ist.columns)) else None
            d["luecken"]["alle"] = ("Yahoo reicht nur bis %s zurueck - zum Kaufdatum %s "
                                    "war noch kein dort vorhandener Abschluss veroeffentlicht"
                                    % (aeltester, kaufdatum))
            json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
            print(f"-- {a['name']}: kein Abschluss alt genug")
            time.sleep(1.0)
            continue

        sp = max(stichtage)
        d["bilanzjahr"] = str(sp.date())
        d["bilanz_alter_tage"] = (kaufdatum - sp.date()).days
        spb = sp if (bil is not None and sp in bil.columns) else None

        umsatz = feld(ist, sp, "Total Revenue", "Operating Revenue")
        eps = feld(ist, sp, "Diluted EPS", "Basic EPS")
        gewinn = feld(ist, sp, "Net Income", "Net Income Common Stockholders")
        ebit = feld(ist, sp, "EBIT", "Operating Income")
        ebitda = feld(ist, sp, "EBITDA", "Normalized EBITDA")
        zins = feld(ist, sp, "Interest Expense")
        steuern = feld(ist, sp, "Tax Provision")
        vor = feld(ist, sp, "Pretax Income")
        ek = feld(bil, spb, "Stockholders Equity", "Total Equity Gross Minority Interest")
        aktiva = feld(bil, spb, "Total Assets")
        stueck = feld(bil, spb, "Ordinary Shares Number", "Share Issued")
        schulden = feld(bil, spb, "Total Debt")
        kasse = feld(bil, spb, "Cash And Cash Equivalents",
                     "Cash Cash Equivalents And Short Term Investments")
        uml = feld(bil, spb, "Current Assets")
        kurz = feld(bil, spb, "Current Liabilities")

        # Ersatzweg fuer den Gewinn je Aktie, wenn Yahoo ihn nicht ausweist
        if eps is None and gewinn is not None and stueck:
            eps = gewinn / stueck

        def setz(name, wert, grund):
            d[name] = wert
            if wert is None:
                d["luecken"][name] = grund

        setz("kgv", (kurs_kauf / eps) if (eps and eps > 0) else None,
             "Verlust oder kein Gewinn je Aktie ausgewiesen" if (eps is None or eps <= 0)
             else "kein Wert")
        setz("kbv", (kurs_kauf * stueck / ek) if (stueck and ek and ek > 0) else None,
             "Eigenkapital oder Stueckzahl fehlt/negativ")
        setz("kuv", (kurs_kauf * stueck / umsatz) if (stueck and umsatz and umsatz > 0) else None,
             "Umsatz oder Stueckzahl fehlt")
        setz("ev_ebitda",
             ((kurs_kauf * stueck + (schulden or 0) - (kasse or 0)) / ebitda)
             if (stueck and ebitda and ebitda > 0) else None,
             "EBITDA negativ oder nicht ausgewiesen")
        setz("ebit_marge", (ebit / umsatz * 100) if (ebit is not None and umsatz) else None,
             "EBIT oder Umsatz fehlt")
        setz("ek_quote", (ek / aktiva * 100) if (ek and aktiva) else None,
             "Eigenkapital oder Bilanzsumme fehlt")
        setz("debt_equity", (schulden / ek * 100) if (schulden and ek and ek > 0) else None,
             "Verschuldung nicht ausgewiesen oder Eigenkapital negativ")
        setz("current_ratio", (uml / kurz) if (uml and kurz and kurz > 0) else None,
             "Umlaufvermoegen/kurzfristige Schulden fehlen (bei Banken nicht ausgewiesen)")
        setz("zinsdeckung", abs(ebit / zins) if (ebit is not None and zins) else None,
             "Zinsaufwand nicht ausgewiesen")
        quote = min(max(steuern / vor, 0), 0.5) if (steuern and vor and vor > 0) else 0.25
        kapital = (ek or 0) + (schulden or 0) - (kasse or 0)
        setz("roic", (ebit * (1 - quote) / kapital * 100)
             if (ebit is not None and kapital > 0) else None,
             "EBIT oder investiertes Kapital fehlt")

        json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
        fehlt = len(d["luecken"])
        print(f"OK {d['name'][:28]:<30} Kauf {d['erster_kauf']}  Bilanz {d['bilanzjahr']}  "
              f"KGV {round(d['kgv'], 1) if d['kgv'] else '-':>6}  "
              f"Rendite {round(d['rendite_seit_kauf']):>6} %  Luecken {fehlt}", flush=True)
    except Exception as e:
        d["luecken"]["alle"] = f"Fehler beim Abruf: {e}"
        json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
        print(f"-- {d['name']}: {e}", flush=True)
    time.sleep(1.0)

alle = [json.load(open(f)) for f in sorted(CACHE.glob("*.json"))]
alle.sort(key=lambda x: x["erster_kauf"])
json.dump(alle, open(DATEN / "kaufzeitpunkt.json", "w"), ensure_ascii=False, indent=1, default=str)
print(f"\nfertig: {len(alle)} Aktien in daten/kaufzeitpunkt.json")
