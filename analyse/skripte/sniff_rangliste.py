"""Oeffnet die alle-wikifolios-Seite (sortiert nach 5-Jahres-Performance) headless
und protokolliert die Suchanfragen samt POST-Body. Frisches Wegwerf-Profil, KEIN Login."""
import json, re
from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

anfragen = []
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    seite = browser.new_page(user_agent=UA, viewport={"width": 1280, "height": 900})

    def merken(req):
        if "search" in req.url and req.method == "POST":
            anfragen.append({"url": req.url, "body": req.post_data})

    seite.on("request", merken)
    seite.goto("https://www.wikifolio.com/de/de/alle-wikifolios?sort=perfa60m",
               timeout=60_000)
    seite.wait_for_timeout(6000)
    seite.evaluate("window.scrollTo(0, 1200)")
    seite.wait_for_timeout(4000)
    browser.close()

for a in anfragen:
    print(a["url"])
    print(" BODY:", (a["body"] or "")[:600])
    print()
