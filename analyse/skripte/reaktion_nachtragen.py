"""Traegt nur die fehlende Kennzahl 'Reaktion auf Quartalszahlen' in den Cache nach."""
import json, time
from pathlib import Path
import pandas as pd
import yfinance as yf

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
_idx = {}
def index_kurse(sym):
    if sym not in _idx:
        _idx[sym] = yf.Ticker(sym).history(period="14mo")["Close"]
    return _idx[sym]

fertig = offen = 0
for pfad in sorted((S / "kpi-cache").glob("*.json")):
    d = json.load(open(pfad))
    if not d.get("ticker") or d.get("reaktion_zahlen") is not None:
        continue
    try:
        t = yf.Ticker(d["ticker"])
        termine = t.earnings_dates
        heute = pd.Timestamp.now(tz=termine.index.tz)
        vergangene = termine.index[termine.index < heute]
        if not len(vergangene):
            raise ValueError("keine vergangenen Termine")
        tag = vergangene[0].date()
        kurse = t.history(period="14mo")["Close"]
        idx = index_kurse(d.get("index", "^GSPC"))
        werte = {}
        for name, reihe in (("a", kurse), ("i", idx)):
            nach = reihe[reihe.index.date >= tag]
            vor = reihe[reihe.index.date < tag]
            if len(nach) and len(vor):
                werte[name] = (float(nach.iloc[0]) / float(vor.iloc[-1]) - 1) * 100
        if "a" in werte and "i" in werte:
            d["reaktion_zahlen"] = werte["a"] - werte["i"]
            d["zahlen_tag"] = str(tag)
            json.dump(d, open(pfad, "w"), ensure_ascii=False, default=str)
            fertig += 1
            print(f"OK {d['name']:<28} {tag}: {d['reaktion_zahlen']:+.1f} %", flush=True)
        else:
            raise ValueError("Kursdaten um den Termin fehlen")
    except Exception as e:
        offen += 1
        print(f"-- {d['name']}: {e}", flush=True)
    time.sleep(1.0)
print(f"\n{fertig} nachgetragen, {offen} bleiben leer")
