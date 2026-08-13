"""Prueft, ob die Kekse aus der alten Profil-Kopie noch gelten (1 Testaufruf)."""
import sys, time
from playwright.sync_api import sync_playwright
import requests

PROFIL_KOPIE = sys.argv[1]
WID = "1d3333c2-014f-4e79-ad3b-51e9ac30c343"   # UMBRELLA
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

with sync_playwright() as pw:
    b = pw.chromium.launch_persistent_context(user_data_dir=PROFIL_KOPIE,
                                              headless=True, user_agent=UA)
    kekse = {c["name"]: c["value"] for c in b.cookies("https://www.wikifolio.com")}
    b.close()

s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*"})
for name, wert in kekse.items():
    s.cookies.set(name, wert, domain="www.wikifolio.com")
time.sleep(1.6)
r = s.get(f"https://www.wikifolio.com/api/wikifolio/{WID}/tradehistory",
          params={"country": "de", "language": "de", "page": 0, "pageSize": 1},
          timeout=25, allow_redirects=False)
print("Status:", r.status_code, "->", "GUELTIG" if r.status_code == 200 else "ABGELAUFEN")
