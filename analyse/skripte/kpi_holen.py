"""
Auftrag 4: 13 Levermann-Kennzahlen fuer die Top-wikifolio-Aktien (Yahoo Finance).
Je Aktie ein Zwischenspeicher unter kpi-cache/, damit Abbrueche fortsetzbar sind.
Fehlende Werte bleiben leer — nichts wird geraten.
"""
import json, math, time, traceback
from pathlib import Path
import pandas as pd
import yfinance as yf

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
CACHE = S / "kpi-cache"; CACHE.mkdir(exist_ok=True)

INDEX_JE_SUFFIX = {"": "^GSPC", "DE": "^GDAXI", "PA": "^FCHI", "TO": "^GSPTSE",
                   "VI": "^ATX", "ST": "^OMX", "KS": "^KS11", "MI": "FTSEMIB.MI",
                   "IL": "^GSPC", "AS": "^AEX"}
EURO_KURS = {"USD": 0.86, "EUR": 1.0, "CAD": 0.62, "KRW": 0.00062, "SEK": 0.088, "GBp": 0.0115}
LARGE_CAP_EUR = 5e9

_index_kurse = {}
def index_kurse(sym):
    if sym not in _index_kurse:
        _index_kurse[sym] = yf.Ticker(sym).history(period="14mo")["Close"]
    return _index_kurse[sym]

def rendite(kurse, tage_zurueck):
    """Prozent-Aenderung vom Kurs vor ~N Handelstagen bis heute."""
    if kurse is None or len(kurse) <= tage_zurueck:
        return None
    return (kurse.iloc[-1] / kurse.iloc[-1 - tage_zurueck] - 1) * 100

def monatsrenditen(kurse, n=3):
    """Renditen der letzten n abgeschlossenen Kalendermonate."""
    if kurse is None or kurse.empty:
        return []
    m = kurse.resample("ME").last().pct_change().dropna() * 100
    if len(m) < n + 1:
        return []
    return list(m.iloc[-(n + 1):-1])   # letzter Eintrag = laufender Monat -> weg

def sicher(fn, *a):
    try:
        wert = fn(*a)
        if wert is None:
            return None
        wert = float(wert)
        return wert if math.isfinite(wert) else None
    except Exception:
        return None

def hole(isin, eintrag):
    ticker = eintrag["ticker"]
    t = yf.Ticker(ticker)
    info = t.info or {}
    d = {"isin": isin, "name": eintrag["name"], "ticker": ticker, "notizen": []}

    suffix = ticker.rsplit(".", 1)[1] if "." in ticker else ""
    idx_sym = INDEX_JE_SUFFIX.get(suffix, "^GSPC")
    d["index"] = idx_sym
    idx = index_kurse(idx_sym)

    # 1-4, 6
    d["roe"] = sicher(lambda: info.get("returnOnEquity") * 100)
    d["ebit_marge"] = sicher(lambda: info.get("operatingMargins") * 100)
    try:
        b = t.balance_sheet
        ek = b.loc["Stockholders Equity"].dropna().iloc[0]
        summe = b.loc["Total Assets"].dropna().iloc[0]
        d["ek_quote"] = sicher(lambda: ek / summe * 100)
    except Exception:
        d["ek_quote"] = None
    d["kgv"] = sicher(lambda: info.get("trailingPE"))
    d["analysten"] = sicher(lambda: info.get("recommendationMean"))

    kurse = t.history(period="6y")["Close"]
    kurse_13m = kurse[-300:]

    # 5) Ø-KGV 5 Jahre: Jahres-EPS (Bilanzjahre) x Kurs am Bilanzstichtag + aktuelles KGV
    kgvs = []
    try:
        eps_reihe = t.income_stmt.loc["Diluted EPS"].dropna()
        for stichtag, eps in eps_reihe.items():
            if not eps or eps <= 0:
                continue
            bis = kurse[:stichtag.strftime("%Y-%m-%d")]
            if len(bis):
                kgvs.append(float(bis.iloc[-1]) / float(eps))
    except Exception:
        pass
    if d["kgv"]:
        kgvs.append(d["kgv"])
    d["kgv_5j"] = round(sum(kgvs) / len(kgvs), 1) if len(kgvs) >= 3 else None
    if d["kgv_5j"] is None and kgvs:
        d["notizen"].append("Ø-KGV: zu wenig Jahre mit Gewinn")

    # 7) Reaktion auf letzte Quartalszahlen (Tagesrendite Aktie minus Index)
    d["reaktion_zahlen"] = None
    try:
        termine = t.earnings_dates
        heute = pd.Timestamp.now(tz=termine.index.tz)
        vergangene = termine.index[termine.index < heute]
        if len(vergangene):
            tag = vergangene[0].date()
            for reihe, ziel in ((kurse, "a"), (idx, "i")):
                r = reihe[reihe.index.date >= tag]
                v = reihe[reihe.index.date < tag]
                if len(r) and len(v):
                    wert = (float(r.iloc[0]) / float(v.iloc[-1]) - 1) * 100
                    d["_" + ziel] = wert
            if "_a" in d and "_i" in d:
                d["reaktion_zahlen"] = d.pop("_a") - d.pop("_i")
                d["zahlen_tag"] = str(tag)
    except Exception:
        pass

    # 8) Gewinnrevision: EPS-Schaetzung lfd. Jahr heute vs. vor 30 Tagen
    d["gewinnrevision"] = None
    try:
        tr = t.eps_trend
        z = tr.loc["0y"]
        if z["30daysAgo"]:
            d["gewinnrevision"] = (z["current"] / z["30daysAgo"] - 1) * 100
    except Exception:
        pass

    # 9/10) Kurs vs. Index, 6 und 12 Monate (~126 / ~252 Handelstage)
    for schluessel, tage in (("kurs_6m", 126), ("kurs_12m", 252)):
        a = rendite(kurse_13m, tage)
        i = rendite(idx, tage)
        d[schluessel] = (a - i) if (a is not None and i is not None) else None

    # 11) Momentum nach Levermann-Regel (Schwelle +/-5 auf den vs.-Index-Werten)
    def stufe(w):
        return None if w is None else (1 if w > 5 else -1 if w < -5 else 0)
    s6, s12 = stufe(d["kurs_6m"]), stufe(d["kurs_12m"])
    if s6 is None or s12 is None:
        d["momentum"] = None
    elif s6 == 1 and s12 <= 0:
        d["momentum"] = 1
    elif s6 == -1 and s12 >= 0:
        d["momentum"] = -1
    else:
        d["momentum"] = 0

    # 12) Dreimonatsreversal — nur Large Caps (>= 5 Mrd EUR)
    kap = info.get("marketCap")
    kurs_faktor = EURO_KURS.get(info.get("currency", ""), None)
    d["reversal"] = None
    if kap and kurs_faktor and kap * kurs_faktor >= LARGE_CAP_EUR:
        ma, mi = monatsrenditen(kurse_13m), monatsrenditen(idx)
        if len(ma) == 3 and len(mi) == 3:
            diffs = [a - b for a, b in zip(ma, mi)]
            d["reversal"] = 1 if all(x < 0 for x in diffs) else (-1 if all(x > 0 for x in diffs) else 0)
            d["reversal_monate"] = [round(x, 1) for x in diffs]
    elif kap:
        d["notizen"].append("kein Large Cap — Reversal entfaellt")

    # 13) Erwartetes Gewinnwachstum: EPS-Schaetzung naechstes vs. laufendes Jahr
    d["eps_wachstum"] = None
    try:
        est = t.earnings_estimate
        lfd, njr = est.loc["0y", "avg"], est.loc["+1y", "avg"]
        if lfd and lfd > 0:
            d["eps_wachstum"] = (njr / lfd - 1) * 100
    except Exception:
        pass
    return d

zuordnung = json.load(open(S / "ticker_zuordnung.json"))
fertig, fehler = 0, []
for isin, eintrag in zuordnung.items():
    ziel = CACHE / f"{isin}.json"
    if ziel.exists():
        fertig += 1
        continue
    if not eintrag["ticker"]:
        json.dump({"isin": isin, "name": eintrag["name"], "ticker": "",
                   "notizen": ["nicht boersennotiert"]}, open(ziel, "w"))
        continue
    try:
        d = hole(isin, eintrag)
        json.dump(d, open(ziel, "w"), ensure_ascii=False, default=str)
        luecken = sum(1 for k in ("roe", "ebit_marge", "ek_quote", "kgv", "kgv_5j",
                                  "analysten", "reaktion_zahlen", "gewinnrevision",
                                  "kurs_6m", "kurs_12m", "momentum", "reversal",
                                  "eps_wachstum") if d.get(k) is None)
        print(f"OK {eintrag['name']:<28} ({eintrag['ticker']}) — {13-luecken}/13 Werte", flush=True)
        fertig += 1
    except Exception as e:
        fehler.append(f"{eintrag['name']}: {e}")
        print(f"FEHLER {eintrag['name']}: {e}", flush=True)
    time.sleep(1.0)

print(f"\n{fertig} fertig, {len(fehler)} Fehler")
