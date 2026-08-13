"""Traegt Branche und Boersenwert (in Mrd. EUR) je Aktie nach."""
import json, time
from pathlib import Path
import yfinance as yf
S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
KURS = {"USD":0.86,"EUR":1.0,"CAD":0.62,"KRW":0.00062,"SEK":0.088,"GBp":0.0115,"CHF":1.07}
UEBERSETZT = {"Technology":"Technologie","Basic Materials":"Rohstoffe","Healthcare":"Gesundheit",
  "Financial Services":"Finanzen","Industrials":"Industrie","Consumer Cyclical":"Konsum zyklisch",
  "Consumer Defensive":"Konsum defensiv","Energy":"Energie","Utilities":"Versorger",
  "Communication Services":"Kommunikation","Real Estate":"Immobilien"}
for pfad in sorted((S/"kpi2-cache").glob("*.json")):
    d = json.load(open(pfad))
    if d.get("branche") or not d.get("ticker"):
        continue
    try:
        info = yf.Ticker(d["ticker"]).info or {}
        b = info.get("sector") or ""
        d["branche"] = UEBERSETZT.get(b, b or "—")
        d["industrie"] = info.get("industry") or ""
        mk, w = info.get("marketCap"), KURS.get(info.get("currency",""), None)
        d["mrd_eur"] = round(mk*w/1e9, 1) if (mk and w) else None
        json.dump(d, open(pfad,"w"), ensure_ascii=False, default=str)
        print(f"OK {d['name']:<28} {d['branche']:<18} {d['mrd_eur']} Mrd €", flush=True)
    except Exception as e:
        print(f"-- {d['name']}: {e}", flush=True)
    time.sleep(0.8)
