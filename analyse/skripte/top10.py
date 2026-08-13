"""Holt die Top-10-wikifolios nach 5-Jahres-Performance (perfa60m) und seit
Auflage (perfever) ueber die extendedsearch-API der Website. Ohne Login."""
import json, re, time
import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

# 1) GUID-Zuordnung der Sortierungen aus der Seite lesen
r = requests.get("https://www.wikifolio.com/de/de/alle-wikifolios",
                 timeout=30, headers={"User-Agent": UA})
paare = re.findall(r'\{"id":"([0-9a-f-]{36})","urlIdentifier":"([a-z0-9]+)"\}', r.text)
guids = {u: g for g, u in paare}
print("Sortierungen:", sorted(guids.keys()))

def top(sortier_id, n=10):
    time.sleep(1.6)
    antwort = requests.post(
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
    print("HTTP", antwort.status_code)
    return antwort.json()

d = top(guids["perfa60m"], 3)
print(json.dumps(d, ensure_ascii=False, indent=1)[:2500])
