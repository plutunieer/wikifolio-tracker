"""
Auftrag 5, Phase B: Handelshistorien der 16 Top-wikifolios bis zurueck 01/2022.
Ergebnis je Aktie und wikifolio: gewichteter Oe-Kaufzeitpunkt und Oe-Kaufkurs der
Kaeufe seit 2022. Cache je wikifolio unter trades-cache/.
"""
import json, time
from collections import defaultdict
from pathlib import Path
from playwright.sync_api import sync_playwright
import requests

S = Path("/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad")
CACHE = S / "trades-cache"; CACHE.mkdir(exist_ok=True)
GRENZE = "2022-01-01"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

d = json.load(open(S / "top-wikifolio-firmen.json"))
wikis = {}
for w in d["top_5j"] + d["top_10j"]:
    wikis[w["symbol"]] = w["name"]

with sync_playwright() as pw:
    b = pw.chromium.launch_persistent_context(user_data_dir=str(S / "profil-kopie3"),
                                              headless=True, user_agent=UA)
    kekse = {c["name"]: c["value"] for c in b.cookies("https://www.wikifolio.com")}
    b.close()
s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept": "application/json"})
for n, w in kekse.items():
    s.cookies.set(n, w, domain="www.wikifolio.com")

def guid(symbol):
    time.sleep(1.6)
    r = s.post("https://search-api.wikifolio.com/api/v1/search/autocomplete",
               json={"fullText": symbol, "country": "de", "language": "de",
                     "wikifoliosCount": 5},
               headers={"Origin": "https://www.wikifolio.com"}, timeout=25)
    for t in r.json().get("wikifolios") or []:
        if (t.get("resourceIdentifier") or "").lower() == symbol.lower():
            return t["id"]
    return None

for symbol, name in wikis.items():
    ziel = CACHE / f"{symbol}.json"
    if ziel.exists():
        continue
    wid = guid(symbol)
    if not wid:
        print(f"?? {name}: keine Id gefunden", flush=True)
        continue
    orders, seite, seiten_gesamt, abgeschnitten = [], 0, None, False
    while True:
        time.sleep(1.6)
        r = s.get(f"https://www.wikifolio.com/api/wikifolio/{wid}/tradehistory",
                  params={"country": "de", "language": "de", "page": seite, "pageSize": 20},
                  timeout=25, allow_redirects=False)
        if r.status_code != 200:
            print(f"!! {name}: HTTP {r.status_code} auf Seite {seite}", flush=True)
            break
        th = r.json()["tradeHistory"]
        seiten_gesamt = th["pageCount"]
        orders.extend(th["orders"])
        aelteste = min((o.get("executionDate") or "9999")[:10] for o in th["orders"]) \
            if th["orders"] else "0000"
        if seite >= seiten_gesamt - 1:
            break
        if aelteste < GRENZE:
            abgeschnitten = True
            break
        seite += 1
    json.dump({"wikifolio": name, "symbol": symbol, "id": wid, "orders": orders,
               "seiten_geholt": seite + 1, "seiten_gesamt": seiten_gesamt,
               "abgeschnitten_bei": GRENZE if abgeschnitten else None},
              open(ziel, "w"), ensure_ascii=False)
    print(f"OK {name}: {len(orders)} Trades, {seite+1}/{seiten_gesamt} Seiten"
          + (" (bei 2022 gestoppt)" if abgeschnitten else " (komplett)"), flush=True)

# ---- Kaeufe seit 2022 je (wikifolio, ISIN) verdichten
kaeufe = defaultdict(lambda: {"gewicht": 0.0, "preis_g": 0.0, "zeit_g": 0.0, "n": 0,
                              "aeltester": "9999", "juengster": "0000"})
import datetime as dt
for pfad in CACHE.glob("*.json"):
    w = json.load(open(pfad))
    for o in w["orders"]:
        art = (o.get("orderType") or "").lower()
        datum = (o.get("executionDate") or "")[:10]
        if "buy" not in art or not datum or datum < GRENZE:
            continue
        isin = o.get("isin") or ""
        kurs, gewicht = o.get("executionPrice"), o.get("weightage") or 0
        if not isin or kurs is None or gewicht <= 0:
            continue
        k = kaeufe[(w["wikifolio"], isin)]
        stempel = dt.date.fromisoformat(datum).toordinal()
        k["n"] += 1
        k["gewicht"] += gewicht
        k["preis_g"] += kurs * gewicht
        k["zeit_g"] += stempel * gewicht
        k["aeltester"] = min(k["aeltester"], datum)
        k["juengster"] = max(k["juengster"], datum)

ergebnis = []
for (wname, isin), k in kaeufe.items():
    ergebnis.append({
        "wikifolio": wname, "isin": isin, "kaeufe": k["n"],
        "oe_kaufkurs": k["preis_g"] / k["gewicht"],
        "oe_kaufdatum": dt.date.fromordinal(round(k["zeit_g"] / k["gewicht"])).isoformat(),
        "aeltester": k["aeltester"], "juengster": k["juengster"]})
json.dump(ergebnis, open(S / "kaufdaten.json", "w"), ensure_ascii=False, indent=1)
print(f"\n{len(ergebnis)} (wikifolio, Aktie)-Paare mit Kaeufen seit {GRENZE}")
