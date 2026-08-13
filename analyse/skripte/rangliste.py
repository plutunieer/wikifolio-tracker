"""Testet, ob die alle-wikifolios-Seite per ?sort=... sortiert und was drinsteht."""
import json, re, sys, time
import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

def liste(url):
    time.sleep(1.6)
    r = requests.get(url, timeout=30, headers={"User-Agent": UA})
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                  r.text, re.S)
    if not m:
        return r.status_code, []
    daten = json.loads(m.group(1))

    gefunden = []
    def suchen(obj, tiefe=0):
        if tiefe > 8 or gefunden:
            return
        if isinstance(obj, dict):
            wfs = obj.get("wikifolios")
            if isinstance(wfs, list) and wfs and isinstance(wfs[0], dict) \
               and wfs[0].get("shortDescription"):
                gefunden.append(wfs)
                return
            for v in obj.values():
                suchen(v, tiefe + 1)
        elif isinstance(obj, list):
            for v in obj:
                suchen(v, tiefe + 1)
    suchen(daten)
    return r.status_code, (gefunden[0] if gefunden else [])

for url in ("https://www.wikifolio.com/de/de/alle-wikifolios",
            "https://www.wikifolio.com/de/de/alle-wikifolios?sort=perfa60m",
            "https://www.wikifolio.com/de/de/alle-wikifolios?sort=perfever"):
    status, wfs = liste(url)
    print(f"\n{url} -> {status}, {len(wfs)} wikifolios")
    for w in wfs[:3]:
        schluessel = [k for k in w.keys() if "perf" in k.lower() or "rank" in k.lower()]
        print("  ", w.get("symbol"), "|", w.get("shortDescription"), "|",
              {k: w.get(k) for k in schluessel})
