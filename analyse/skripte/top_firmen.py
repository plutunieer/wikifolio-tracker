"""
Auftrag 3: Firmen der Top-10-wikifolios.
1. Top 10 nach Ø-Performance pro Jahr über 5 Jahre (Sortierung perfa60m).
2. Top 10 nach Performance seit Auflage (perfever), nur wikifolios, die
   mindestens 10 Jahre alt sind (Auflage bis 2016-08-09) — wikifolio bietet
   kein echtes 10-Jahres-Ranking an.
3. Zu jedem wikifolio das aktuelle Depot (braucht Anmeldung).
4. Alle Firmen zusammenführen, Überschneidungen zählen, CSV auf den Schreibtisch.
"""
import csv, json, sys, time
from playwright.sync_api import sync_playwright
import requests

PROFIL_KOPIE = sys.argv[1]
CSV_PFAD = "/Users/bobmarley/Desktop/top-wikifolio-firmen.csv"
STICHTAG_10J = "2016-08-09"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

GUID_PERF_5J = "302f1450-f244-4b38-b708-8cbd5e78997f"      # perfa60m
GUID_PERF_EVER = "a545c93a-4778-424d-906d-84425cd29e22"    # Perf. seit Beginn (Kennzahl)

import re
r = requests.get("https://www.wikifolio.com/de/de/alle-wikifolios",
                 timeout=30, headers={"User-Agent": UA})
paare = re.findall(r'\{"id":"([0-9a-f-]{36})","urlIdentifier":"([a-z0-9]+)"\}', r.text)
guids = {u: g for g, u in paare}

def zahl(text):
    try:
        return float(str(text).replace(".", "").replace(",", "."))
    except (TypeError, ValueError):
        return None

def rangliste(sortier_id, n):
    time.sleep(1.6)
    r = requests.post(
        "https://www.wikifolio.com/api/extendedsearch?country=de&language=de",
        timeout=30,
        headers={"User-Agent": UA, "Content-Type": "application/json",
                 "Origin": "https://www.wikifolio.com",
                 "Referer": "https://www.wikifolio.com/de/de/alle-wikifolios"},
        json={"query": "", "keyFigures": [], "tagsIds": [], "brokersIds": [],
              "isInvestable": True, "isAtInvestable": False, "isChInvestable": False,
              "leverageProductsIndication": 0, "sortDirection": 1,
              "sortByRankingId": sortier_id, "excludeNoMarketing": True,
              "selectedFigures": [], "limit": n, "country": "de"})
    r.raise_for_status()
    eintraege = []
    for w in r.json().get("results", []):
        fig = {f.get("id"): f for f in w.get("figures", []) if isinstance(f, dict)}
        auflage = (fig.get(GUID_PERF_EVER) or {}).get("creationDate", "")[:10]
        eintraege.append({
            "symbol": (w.get("symbol") or "").lower(),
            "name": w.get("wikifolioShortDescription") or "?",
            "trader": (w.get("trader") or {}).get("nickName") or "",
            "perf_5j_pa": zahl((fig.get(GUID_PERF_5J) or {}).get("value")),
            "perf_ever": zahl((fig.get(GUID_PERF_EVER) or {}).get("value")),
            "auflage": auflage,
        })
    return eintraege

top_5j = rangliste(guids["perfa60m"], 10)
alle_ever = rangliste(guids["perfever"], 60)
top_10j = [w for w in alle_ever if w["auflage"] and w["auflage"] <= STICHTAG_10J][:10]

print("TOP 10 — 5 Jahre (Ø pro Jahr):")
for i, w in enumerate(top_5j, 1):
    print(f" {i:2}. {w['name']} ({w['symbol']}, {w['trader']}) "
          f"{(w['perf_5j_pa'] or 0)*100:+.0f} %/Jahr, Auflage {w['auflage']}")
print("\nTOP 10 — seit Auflage, mind. 10 Jahre alt:")
for i, w in enumerate(top_10j, 1):
    print(f" {i:2}. {w['name']} ({w['symbol']}, {w['trader']}) "
          f"{(w['perf_ever'] or 0)*100:+.0f} % gesamt, Auflage {w['auflage']}")

# ---- Anmeldekekse aus der Profil-Kopie
with sync_playwright() as pw:
    b = pw.chromium.launch_persistent_context(user_data_dir=PROFIL_KOPIE,
                                              headless=True, user_agent=UA)
    kekse = {c["name"]: c["value"] for c in b.cookies("https://www.wikifolio.com")}
    b.close()
s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*"})
for name, wert in kekse.items():
    s.cookies.set(name, wert, domain="www.wikifolio.com")

def depot(symbol):
    time.sleep(1.6)
    r = s.get(f"https://www.wikifolio.com/api/wikifolio/{symbol}/portfolio",
              params={"country": "de", "language": "de"},
              timeout=25, allow_redirects=False)
    if r.status_code != 200:
        return None
    posten = []
    for g in (r.json().get("groups") or []):
        for p in (g.get("items") or []):
            if not isinstance(p, dict) or not p.get("isin"):
                continue    # Positionen ohne ISIN = Liquiditaet
            posten.append({"name": p.get("name") or "?", "isin": p["isin"],
                           "anteil": (p.get("percentage") or 0) * 100})
    return posten

beide = {}
for liste, herkunft in ((top_5j, "5J"), (top_10j, "10J")):
    for w in liste:
        beide.setdefault(w["symbol"], {**w, "herkunft": set()})["herkunft"].add(herkunft)

fehler = []
for sym, w in beide.items():
    posten = depot(sym)
    if posten is None:
        fehler.append(f"{w['name']} ({sym}): Depot nicht abrufbar")
        w["posten"] = []
    else:
        w["posten"] = posten
    print(f"  Depot {w['name']}: {len(w['posten'])} Positionen", flush=True)

# ---- Zusammenfuehren nach ISIN
firmen = {}
for w in beide.values():
    for p in w["posten"]:
        f = firmen.setdefault(p["isin"], {"name": p["name"], "isin": p["isin"],
                                          "haltende": []})
        f["haltende"].append((w["name"], w["herkunft"], p["anteil"]))

zeilen = sorted(firmen.values(),
                key=lambda f: (-len(f["haltende"]), f["name"].lower()))

with open(CSV_PFAD, "w", encoding="utf-8-sig", newline="") as h:
    sch = csv.writer(h, delimiter=";")
    sch.writerow(["Firma", "ISIN", "In wie vielen Top-wikifolios",
                  "Gehalten von (wikifolio | Liste | Gewicht %)"])
    for f in zeilen:
        halter = " / ".join(f"{n} | {'+'.join(sorted(h))} | {a:.1f}%"
                            for n, h, a in f["haltende"])
        sch.writerow([f["name"], f["isin"], len(f["haltende"]), halter])

json.dump({"top_5j": top_5j, "top_10j": top_10j,
           "firmen": [{**f, "haltende": [(n, sorted(h), a) for n, h, a in f["haltende"]]}
                      for f in zeilen]},
          open(CSV_PFAD.replace(".csv", ".json").replace(
              "/Users/bobmarley/Desktop/", sys.argv[2] + "/"), "w"),
          ensure_ascii=False, indent=1)

print(f"\n{len(zeilen)} Firmen gesamt -> {CSV_PFAD}")
if fehler:
    print("PROBLEME:", " | ".join(fehler))
print("\nIn mehreren Top-wikifolios:")
for f in zeilen:
    if len(f["haltende"]) >= 2:
        print(f"  {len(f['haltende'])}x {f['name']} ({f['isin']}): "
              + ", ".join(n for n, _, _ in f["haltende"]))
