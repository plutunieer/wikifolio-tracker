"""
Auftrag 5, Phase A: 17 Qualitaets-Kennzahlen + 5J/10J-Rendite fuer alle 54 Aktien.
Cache je Aktie unter kpi2-cache/ (fortsetzbar). Fehlendes bleibt leer.
Formeln:
  KCV            = Boersenwert / operativer Cashflow (ttm)
  ROIC           = EBIT x (1 - Steuerquote) / (Eigenkapital + Finanzschulden - Kasse)
  Zinsdeckung    = EBIT / Zinsaufwand
  Umsatz-CAGR    = (juengster Umsatz / aeltester)^(1/Jahre) - 1   (>=3 Jahre)
  EPS-CAGR       = analog mit verwaessertem EPS (nur wenn beide > 0)
  Dividenden-CAGR= Jahressummen der Dividenden, juengstes volles Jahr vs. 5 davor
  Rendite 5J/10J = bereinigter Kurs (inkl. Dividenden) heute vs. vor 5/10 Jahren
"""
import json, math, time
from pathlib import Path
import yfinance as yf

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
CACHE = S / "kpi2-cache"; CACHE.mkdir(exist_ok=True)

def z(wert):
    try:
        wert = float(wert)
        return wert if math.isfinite(wert) else None
    except (TypeError, ValueError):
        return None

def zeile(df, *namen):
    for n in namen:
        if n in df.index:
            reihe = df.loc[n].dropna()
            if len(reihe):
                return reihe
    return None

def cagr(alt, neu, jahre):
    if not alt or not neu or alt <= 0 or neu <= 0 or jahre <= 0:
        return None
    return ((neu / alt) ** (1 / jahre) - 1) * 100

def hole(eintrag):
    t = yf.Ticker(eintrag["ticker"])
    info = t.info or {}
    d = {"name": eintrag["name"], "ticker": eintrag["ticker"]}

    d["kgv"] = z(info.get("trailingPE"))
    d["kbv"] = z(info.get("priceToBook"))
    d["kuv"] = z(info.get("priceToSalesTrailing12Months"))
    ocf = z(info.get("operatingCashflow")); mk = z(info.get("marketCap"))
    d["kcv"] = mk / ocf if (mk and ocf and ocf > 0) else None
    d["ev_ebitda"] = z(info.get("enterpriseToEbitda"))
    dy = z(info.get("dividendYield"))
    d["div_rendite"] = dy if dy is not None else 0.0     # keine Dividende = 0 %
    if d["div_rendite"] and d["div_rendite"] < 0.5 and info.get("dividendRate"):
        pass  # Yahoo liefert dividendYield bereits in Prozent (seit 2025)
    d["ebit_marge"] = z(info.get("operatingMargins"))
    d["ebit_marge"] = d["ebit_marge"] * 100 if d["ebit_marge"] is not None else None
    d["debt_equity"] = z(info.get("debtToEquity"))       # in Prozent (150 = 1,5x)
    d["current_ratio"] = z(info.get("currentRatio"))
    pq = z(info.get("payoutRatio"))
    d["payout"] = pq * 100 if pq is not None else None
    d["analysten"] = z(info.get("recommendationMean"))

    ist = t.income_stmt
    bilanz = t.balance_sheet
    # EK-Quote
    try:
        d["ek_quote"] = float(bilanz.loc["Stockholders Equity"].dropna().iloc[0]
                              / bilanz.loc["Total Assets"].dropna().iloc[0] * 100)
    except Exception:
        d["ek_quote"] = None
    # Zinsdeckung + ROIC
    d["zinsdeckung"] = d["roic"] = None
    try:
        ebit = zeile(ist, "EBIT", "Operating Income")
        zins = zeile(ist, "Interest Expense")
        if ebit is not None and zins is not None and float(zins.iloc[0]):
            d["zinsdeckung"] = abs(float(ebit.iloc[0]) / float(zins.iloc[0]))
        steuern = zeile(ist, "Tax Provision"); vor = zeile(ist, "Pretax Income")
        quote = (float(steuern.iloc[0]) / float(vor.iloc[0])
                 if steuern is not None and vor is not None and float(vor.iloc[0]) > 0 else 0.25)
        quote = min(max(quote, 0), 0.5)
        ek = float(bilanz.loc["Stockholders Equity"].dropna().iloc[0])
        schulden = zeile(bilanz, "Total Debt")
        kasse = zeile(bilanz, "Cash And Cash Equivalents",
                      "Cash Cash Equivalents And Short Term Investments")
        kapital = ek + (float(schulden.iloc[0]) if schulden is not None else 0) \
                  - (float(kasse.iloc[0]) if kasse is not None else 0)
        if ebit is not None and kapital > 0:
            d["roic"] = float(ebit.iloc[0]) * (1 - quote) / kapital * 100
    except Exception:
        pass
    # Wachstum
    d["umsatz_cagr"] = d["eps_cagr"] = None
    try:
        u = zeile(ist, "Total Revenue")
        if u is not None and len(u) >= 3:
            d["umsatz_cagr"] = cagr(float(u.iloc[-1]), float(u.iloc[0]), len(u) - 1)
        e = zeile(ist, "Diluted EPS")
        if e is not None and len(e) >= 3:
            d["eps_cagr"] = cagr(float(e.iloc[-1]), float(e.iloc[0]), len(e) - 1)
    except Exception:
        pass
    # Dividenden-CAGR (letztes volles Jahr vs. 5 Jahre davor)
    d["div_cagr"] = None
    try:
        div = t.dividends
        if div is not None and len(div):
            js = div.groupby(div.index.year).sum()
            voll = js[js.index < js.index.max() + 1][:-1] if len(js) > 1 else js
            if len(voll) >= 6 and voll.iloc[-6] > 0:
                d["div_cagr"] = cagr(float(voll.iloc[-6]), float(voll.iloc[-1]), 5)
    except Exception:
        pass
    # Renditen (bereinigte Kurse inkl. Dividenden)
    d["rendite_5j"] = d["rendite_10j"] = None
    try:
        k = t.history(period="11y", auto_adjust=True)["Close"]
        if len(k):
            for name, jahre in (("rendite_5j", 5), ("rendite_10j", 10)):
                tage = jahre * 252
                if len(k) > tage:
                    d[name] = (float(k.iloc[-1]) / float(k.iloc[-1 - tage]) - 1) * 100
    except Exception:
        pass
    return d

zuordnung = json.load(open(S / "ticker_zuordnung.json"))
FELDER = ("kgv", "kbv", "kuv", "kcv", "ev_ebitda", "div_rendite", "roic", "ebit_marge",
          "umsatz_cagr", "eps_cagr", "debt_equity", "ek_quote", "zinsdeckung",
          "current_ratio", "payout", "div_cagr", "analysten", "rendite_5j", "rendite_10j")
for isin, eintrag in zuordnung.items():
    ziel = CACHE / f"{isin}.json"
    if ziel.exists() or not eintrag["ticker"]:
        continue
    try:
        d = hole(eintrag)
        d["isin"] = isin
        json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
        voll = sum(1 for f in FELDER if d.get(f) is not None)
        print(f"OK {d['name']:<28} {voll}/{len(FELDER)} Werte", flush=True)
    except Exception as e:
        print(f"FEHLER {eintrag['name']}: {e}", flush=True)
    time.sleep(1.0)
print("Phase A Abruf fertig")
