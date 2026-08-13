"""Ordnet jede ISIN einem Yahoo-Ticker zu (Yahoo-Suche) und speichert die Zuordnung."""
import json, time
import requests

S = "/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad"
KEINE_AKTIE = {"DE000LS9J0L2", "DE000VH4CJ33", "LU0274211480", "LU0411078552",
               "DE0005933923", "DE0005933972", "DE000LS9QDK4", "DE000LS9HCE8"}
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

d = json.load(open(f"{S}/top-wikifolio-firmen.json"))
zuordnung, offen = {}, []
for f in d["firmen"]:
    isin = f["isin"]
    if isin in KEINE_AKTIE:
        continue
    time.sleep(0.8)
    try:
        r = requests.get("https://query2.finance.yahoo.com/v1/finance/search",
                         params={"q": isin, "quotesCount": 5, "newsCount": 0},
                         timeout=20, headers={"User-Agent": UA})
        quotes = [q for q in r.json().get("quotes", []) if q.get("symbol")]
    except Exception as e:
        quotes = []
    if not quotes:
        offen.append((isin, f["name"]))
        print(f"?? {f['name']} ({isin}): kein Treffer")
        continue
    # Aktien bevorzugen, erste Nennung gewinnt (= Yahoo-Hauptlisting)
    aktien = [q for q in quotes if q.get("quoteType") == "EQUITY"] or quotes
    q = aktien[0]
    zuordnung[isin] = {"ticker": q["symbol"], "name": f["name"],
                       "boerse": q.get("exchange", ""),
                       "yahoo_name": q.get("shortname") or q.get("longname") or ""}
    print(f"OK {f['name']:<28} -> {q['symbol']:<10} ({q.get('exchange','')})")

json.dump(zuordnung, open(f"{S}/ticker_zuordnung.json", "w"),
          ensure_ascii=False, indent=1)
print(f"\n{len(zuordnung)} zugeordnet, {len(offen)} offen: {offen}")
