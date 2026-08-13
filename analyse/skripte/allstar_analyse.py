"""Holt die komplette Handelshistorie von AllstarTeam und rechnet je Wertpapier:
Handelszeitraum, Zahl der Käufe/Verkäufe, gewichtete Ø-Kurse und Kurs-Rendite.
Ohne Stückzahlen (liefert wikifolio nicht) — Gewichtung über das Depot-Gewicht je Trade."""
import json, time
from collections import defaultdict
from playwright.sync_api import sync_playwright
import requests

S = "/private/tmp/claude-501/-Users-bobmarley/23960bc7-f95f-4490-944e-2e5478353206/scratchpad"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
WID = "c13a0afd-5919-4b22-877e-e1e6cdbccd3b"

with sync_playwright() as pw:
    b = pw.chromium.launch_persistent_context(user_data_dir=f"{S}/profil-kopie3",
                                              headless=True, user_agent=UA)
    kekse = {c["name"]: c["value"] for c in b.cookies("https://www.wikifolio.com")}
    b.close()
s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept": "application/json"})
for n, w in kekse.items():
    s.cookies.set(n, w, domain="www.wikifolio.com")

alle = []
seite = 0
while True:
    time.sleep(1.6)
    r = s.get(f"https://www.wikifolio.com/api/wikifolio/{WID}/tradehistory",
              params={"country": "de", "language": "de", "page": seite, "pageSize": 20},
              timeout=25, allow_redirects=False)
    r.raise_for_status()
    th = r.json()["tradeHistory"]
    orders = th["orders"]
    alle.extend(orders)
    if seite >= th["pageCount"] - 1 or not orders:
        break
    seite += 1
print(f"{len(alle)} Trades geholt ({seite+1} Seiten)", flush=True)
json.dump(alle, open(f"{S}/allstar_trades.json", "w"), ensure_ascii=False)

def richtung(o):
    t = (o.get("orderType") or "").lower()
    if "buy" in t:
        return "kauf"
    if "sell" in t or "stoploss" in t or "takeprofit" in t:
        return "verkauf"
    return "?"

papiere = defaultdict(lambda: {"kauf_gp": 0.0, "kauf_g": 0.0, "verk_gp": 0.0,
                               "verk_g": 0.0, "kaeufe": 0, "verkaeufe": 0,
                               "von": "9999", "bis": "0000", "isin": ""})
for o in alle:
    name = o.get("name") or "?"
    p = papiere[name]
    p["isin"] = o.get("isin") or p["isin"]
    datum = (o.get("executionDate") or "")[:10]
    if datum:
        p["von"], p["bis"] = min(p["von"], datum), max(p["bis"], datum)
    kurs, gewicht = o.get("executionPrice"), o.get("weightage") or 0
    r = richtung(o)
    if kurs is None or r == "?":
        continue
    if r == "kauf":
        p["kaeufe"] += 1
        p["kauf_gp"] += kurs * gewicht
        p["kauf_g"] += gewicht
    else:
        p["verkaeufe"] += 1
        p["verk_gp"] += kurs * gewicht
        p["verk_g"] += gewicht

zeilen = []
for name, p in papiere.items():
    kauf = p["kauf_gp"] / p["kauf_g"] if p["kauf_g"] else None
    verk = p["verk_gp"] / p["verk_g"] if p["verk_g"] else None
    rendite = (verk / kauf - 1) * 100 if (kauf and verk) else None
    zeilen.append({"name": name, "isin": p["isin"], "von": p["von"], "bis": p["bis"],
                   "kaeufe": p["kaeufe"], "verkaeufe": p["verkaeufe"],
                   "umschlag": p["kauf_g"], "kauf": kauf, "verkauf": verk,
                   "rendite": rendite})
zeilen.sort(key=lambda z: -z["umschlag"])
json.dump(zeilen, open(f"{S}/allstar_auswertung.json", "w"), ensure_ascii=False, indent=1)

print(f"\n{'Wertpapier':<42} {'Zeitraum':<20} {'K/V':>7} {'Umschlag':>9} {'Ø-Kauf':>10} {'Ø-Verk.':>10} {'Rendite':>8}")
for z in zeilen[:20]:
    r = f"{z['rendite']:+.0f} %" if z["rendite"] is not None else "offen"
    print(f"{z['name'][:41]:<42} {z['von']}–{z['bis'][2:]:<9} {z['kaeufe']:>3}/{z['verkaeufe']:<3} "
          f"{z['umschlag']:>8.1f} {z['kauf'] or 0:>10.2f} {z['verkauf'] or 0:>10.2f} {r:>8}")
