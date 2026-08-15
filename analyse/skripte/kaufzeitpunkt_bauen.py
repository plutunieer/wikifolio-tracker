"""
Baut die Uebersicht: Aktie -> erstes Kaufdatum -> Kennzahlen zu diesem Zeitpunkt.

Zwei Quellen, klar getrennt und im Ergebnis benannt:
  A) SEC EDGAR  - Bilanzzahl mit ECHTEM Einreichungsdatum (exakt, bis ~2009 zurueck)
  B) Yahoo      - Jahresabschluss + 75 Tage Berichtsverzug als Naeherung (nur ~4 Jahre)
Kurse kommen immer von Yahoo.

Ergebnis: daten/kaufzeitpunkt.json + Desktop/aktien-kaufzeitpunkt.html
"""
import datetime as dt
import json, math, sys, time
from collections import defaultdict
from pathlib import Path
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kennzahlen import z, rechne

BASIS = Path(__file__).resolve().parent.parent
DATEN = BASIS / "daten"
KURS_CACHE = DATEN / "kurs-cache"
KURS_CACHE.mkdir(exist_ok=True)
YCACHE = DATEN / "yahoo-bilanz-cache"
YCACHE.mkdir(exist_ok=True)
ZIEL_HTML = Path.home() / "Desktop" / "aktien-kaufzeitpunkt.html"
VERZUG_TAGE = 75

# Firmen, die in Dollar bilanzieren, deren wikifolio-Kurs aber von einer Boerse
# in anderer Waehrung stammt. Fuer diese wird der US-Kurs derselben Stammaktie
# genommen (kein ADR, Verhaeltnis 1:1) - sonst waeren KGV/KBV/KUV/EV um den
# Wechselkurs daneben.
US_NOTIERUNG = {
    "CA06849F1080": "B",      # Barrick Mining, NYSE
    "CA4969024047": "KGC",    # Kinross Gold, NYSE
    "CA6979001089": "PAAS",   # Pan American Silver, Nasdaq
    "NL0000226223": "STM",    # STMicroelectronics, NYSE
}

KPI = [
    ("kgv", "KGV", "Kurs geteilt durch Gewinn je Aktie"),
    ("kbv", "KBV", "Kurs geteilt durch Buchwert je Aktie"),
    ("kuv", "KUV", "Boersenwert geteilt durch Umsatz"),
    ("ev_ebitda", "EV/EBITDA", "Unternehmenswert je Betriebsgewinn vor Abschreibungen"),
    ("ebit_marge", "EBIT-Marge %", "Betriebsgewinn in Prozent vom Umsatz"),
    ("ek_quote", "EK-Quote %", "Eigenkapital in Prozent der Bilanzsumme"),
    ("debt_equity", "Schulden/EK %", "Verschuldung im Verhaeltnis zum Eigenkapital"),
    ("current_ratio", "Liquiditaet", "Umlaufvermoegen je kurzfristiger Schuld"),
    ("zinsdeckung", "Zinsdeckung", "Betriebsgewinn je Euro Zinsaufwand"),
    ("roic", "ROIC %", "Verzinsung des eingesetzten Kapitals"),
    ("kcv", "KCV", "Kurs geteilt durch operativen Cashflow je Aktie"),
    ("umsatz_wachstum", "Umsatzwachstum %", "Umsatz gegenueber dem Vorjahr"),
    ("gewinn_wachstum", "Gewinnwachstum %", "Gewinn gegenueber dem Vorjahr"),
    ("ausschuettung", "Ausschuettungsquote %", "Dividende je Aktie in Prozent vom Gewinn je Aktie"),
    ("div_wachstum", "Dividendenwachstum %", "Dividende je Aktie gegenueber dem Vorjahr"),
    ("div_rendite", "Dividendenrendite %", "Dividende je Aktie in Prozent vom Kurs am Kauftag"),
]


def kurse(ticker):
    """Kurshistorie einmal holen und auf Platte legen."""
    p = KURS_CACHE / f"{ticker.replace('/', '_')}.json"
    if p.exists():
        return json.load(open(p))
    t = yf.Ticker(ticker)
    roh = t.history(period="max", auto_adjust=False)["Close"]
    ber = t.history(period="max", auto_adjust=True)["Close"]
    d = {"roh": {str(i.date()): float(v) for i, v in roh.items() if math.isfinite(v)},
         "ber": {str(i.date()): float(v) for i, v in ber.items() if math.isfinite(v)}}
    json.dump(d, open(p, "w"))
    time.sleep(0.8)
    return d


def splits(ticker):
    """Alle Aktiensplits als {Datum: Verhaeltnis}. Einmal holen, dann von Platte."""
    p = KURS_CACHE / f"{ticker.replace('/', '_')}__splits.json"
    if p.exists():
        return json.load(open(p))
    s = yf.Ticker(ticker).splits
    d = {str(i.date()): float(v) for i, v in s.items() if v and math.isfinite(v)}
    json.dump(d, open(p, "w"))
    time.sleep(0.8)
    return d


def split_faktor(spl, datum):
    """
    Wie oft wurde die Aktie seit 'datum' geteilt?
    Yahoo-Kurse sind immer auf den HEUTIGEN Stand umgerechnet, von der Firma
    gemeldete Groessen je Aktie stehen im Stand ihres Berichtstags. Ohne diesen
    Faktor waere z. B. Nvidias KGV um das 40-fache zu niedrig.
    """
    f = 1.0
    for tag, verh in spl.items():
        if tag > datum:
            f *= verh
    return f


def kurswaehrung(ticker):
    """Waehrung der Notierung. Einmal holen, dann von Platte."""
    p = KURS_CACHE / f"{ticker.replace('/', '_')}__waehrung.json"
    if p.exists():
        return json.load(open(p))
    try:
        w = yf.Ticker(ticker).fast_info.get("currency")
    except Exception:
        w = None
    json.dump(w, open(p, "w"))
    time.sleep(0.5)
    return w


def kurs_am(reihe, datum):
    passend = [k for k in reihe if k <= datum]
    return (reihe[max(passend)], max(passend)) if passend else (None, None)


def yahoo_bilanz(ticker, kaufdatum):
    """Rohgroessen aus dem letzten Jahresabschluss, der VERZUG_TAGE vor dem Kauf endete."""
    p = YCACHE / f"{ticker.replace('/', '_')}.json"
    if p.exists():
        roh = json.load(open(p))
    else:
        t = yf.Ticker(ticker)
        ist, bil = t.income_stmt, t.balance_sheet
        roh = {}
        for df, art in ((ist, "ist"), (bil, "bil")):
            if df is None:
                continue
            for sp in df.columns:
                s = str(sp.date())
                roh.setdefault(s, {})
                for zeile in df.index:
                    w = z(df.loc[zeile, sp])
                    if w is not None:
                        roh[s][zeile] = w
        json.dump(roh, open(p, "w"), ensure_ascii=False)
        time.sleep(0.8)

    # Yahoos aeltester Jahrgang ist regelmaessig nur ein Rumpf mit wenigen Zeilen.
    # Nur Jahrgaenge zaehlen, die wenigstens Bilanzsumme oder Umsatz enthalten.
    brauchbar = [s for s, q in roh.items()
                 if "Total Assets" in q or "Total Revenue" in q]
    kd = dt.date.fromisoformat(kaufdatum)
    moeglich = [s for s in brauchbar
                if (kd - dt.date.fromisoformat(s)).days >= VERZUG_TAGE]
    if not moeglich:
        aeltest = min(brauchbar) if brauchbar else None
        return None, None, (("Yahoo liefert vollstaendige Abschluesse erst ab %s - zum Kauf "
                             "am %s war davon keiner veroeffentlicht" % (aeltest, kaufdatum))
                            if aeltest else
                            "Yahoo hat fuer diesen Wert gar keinen Jahresabschluss")
    sp = max(moeglich)
    q = roh[sp]

    def f(*namen):
        for n in namen:
            if n in q:
                return q[n]
        return None

    r = {
        "umsatz": f("Total Revenue", "Operating Revenue"),
        "eps": f("Diluted EPS", "Basic EPS"),
        "gewinn": f("Net Income", "Net Income Common Stockholders"),
        "ebit": f("EBIT", "Operating Income"),
        "ebitda": f("EBITDA", "Normalized EBITDA"),
        "zins": f("Interest Expense"),
        "steuern": f("Tax Provision"),
        "vorsteuer": f("Pretax Income"),
        "ek": f("Stockholders Equity", "Total Equity Gross Minority Interest"),
        "aktiva": f("Total Assets"),
        "stueck": f("Ordinary Shares Number", "Share Issued"),
        "schulden": f("Total Debt"),
        "kasse": f("Cash And Cash Equivalents",
                   "Cash Cash Equivalents And Short Term Investments"),
        "uml": f("Current Assets"),
        "kurz": f("Current Liabilities"),
    }
    return r, sp, None


# ---------------------------------------------------------------- Zusammenbau
tick = json.load(open(DATEN / "ticker_zuordnung.json"))
firmen = {f["isin"]: f for f in json.load(open(DATEN / "top-wikifolio-firmen.json"))["firmen"]}
kauf = json.load(open(DATEN / "kaufdaten.json"))

je_isin = defaultdict(list)
for k in kauf:
    je_isin[k["isin"]].append(k)

heute = dt.date.today().isoformat()
zeilen = []
for isin, f in firmen.items():
    e = tick.get(isin) or {}
    ticker = e.get("ticker")
    kaeufe = je_isin.get(isin, [])
    d = {
        "isin": isin, "name": f["name"], "ticker": ticker,
        "halter": [h[0] for h in f["haltende"]],
        "kaufdatum": min(k["aeltester"] for k in kaeufe) if kaeufe else None,
        "letzter_kauf": max(k["juengster"] for k in kaeufe) if kaeufe else None,
        "kaeufe": sum(k["kaeufe"] for k in kaeufe),
        "kauf_wikifolios": sorted({k["wikifolio"] for k in kaeufe}),
        "quelle": None, "luecken": {}, "bilanzjahr": None, "eingereicht": None,
    }
    for k, _, _ in KPI:
        d[k] = None

    if not ticker:
        d["luecken"]["alle"] = "keine Aktie (ETF, Zertifikat, Optionsschein) oder nicht boersennotiert"
        zeilen.append(d)
        continue
    if not d["kaufdatum"]:
        d["luecken"]["alle"] = ("kein Kauf in der wikifolio-Handelshistorie - die reicht nur "
                                "bis Januar 2022 zurueck, der Wert wurde vorher gekauft")
        zeilen.append(d)
        continue

    try:
        k = kurse(ticker)
        kurs_kauf, kurstag = kurs_am(k["roh"], d["kaufdatum"])
        ber_kauf, _ = kurs_am(k["ber"], d["kaufdatum"])
        d["kurs_kauf"] = kurs_kauf
        d["kurstag"] = kurstag
        if k["roh"]:
            d["kurs_heute"] = k["roh"][max(k["roh"])]
        if ber_kauf and k["ber"]:
            d["rendite_seit_kauf"] = (k["ber"][max(k["ber"])] / ber_kauf - 1) * 100
            jahre = (dt.date.today() - dt.date.fromisoformat(d["kaufdatum"])).days / 365.25
            d["haltedauer_jahre"] = jahre
            d["rendite_pa"] = (((1 + d["rendite_seit_kauf"] / 100) ** (1 / jahre) - 1) * 100
                               if jahre > 0.4 else None)
    except Exception as ex:
        d["luecken"]["kurs"] = f"Kurs nicht abrufbar: {ex}"
        kurs_kauf = None

    ed = DATEN / "edgar-cache" / f"{isin}.json"
    e2 = json.load(open(ed)) if ed.exists() else None
    # Der EDGAR-Abzug gilt nur fuer genau EIN Kaufdatum. Kommt spaeter ein
    # frueherer Kauf dazu, waeren die Zahlen von damals noch nicht veroeffentlicht
    # gewesen - dann ist der Abzug ungueltig.
    if e2 and e2.get("kaufdatum") != d["kaufdatum"]:
        d["luecken"]["alle"] = ("EDGAR-Abzug gehoert zu einem anderen Kaufdatum "
                                f"({e2.get('kaufdatum')}) - bitte edgar_kennzahlen.py neu laufen lassen")
        zeilen.append(d)
        continue
    if e2 and kurs_kauf:
        roh = {k2: v["wert"] for k2, v in e2["roh"].items()}
        # Groessen je Aktie auf den heutigen Split-Stand bringen, damit sie zum
        # Yahoo-Kurs passen: EPS teilen, Stueckzahl mal nehmen.
        try:
            spl = splits(ticker)
        except Exception:
            spl = {}
        if spl:
            # Bezugstag ist in beiden Faellen das EINREICHUNGSdatum: bis dahin
            # erfolgte Splits sind im Bericht schon eingerechnet, spaetere nicht.
            e_eps = e2["roh"]["eps"]
            if roh.get("eps") is not None and e_eps.get("eingereicht"):
                fa = split_faktor(spl, e_eps["eingereicht"])
                roh["eps"] = roh["eps"] / fa
                d["split_faktor_eps"] = fa
            e_st = e2["roh"]["stueck"]
            if roh.get("stueck") is not None and e_st.get("eingereicht"):
                fa = split_faktor(spl, e_st["eingereicht"])
                roh["stueck"] = roh["stueck"] * fa
                d["split_faktor_stueck"] = fa
            # Dividende je Aktie ist wie EPS eine Je-Aktie-Groesse aus dem
            # Original-Bericht - ohne dieselbe Umrechnung waere die Ausschuettungsquote
            # verzerrt, weil nur der Gewinn je Aktie (EPS) geteilt wuerde.
            for feld in ("dividende_je_aktie", "dividende_je_aktie_vj"):
                e_div = e2["roh"].get(feld)
                if e_div and roh.get(feld) is not None and e_div.get("eingereicht"):
                    fa = split_faktor(spl, e_div["eingereicht"])
                    roh[feld] = roh[feld] / fa
        stichtage = [v["bilanzstichtag"] for k2, v in e2["roh"].items()
                     if v["bilanzstichtag"] and k2 in ("umsatz", "aktiva", "ek", "gewinn")]
        eing = [v["eingereicht"] for k2, v in e2["roh"].items()
                if v["eingereicht"] and k2 in ("umsatz", "aktiva", "ek", "gewinn")]
        # Kurs und Bilanz muessen dieselbe Waehrung haben. STMicroelectronics
        # notiert z. B. in Paris in Euro, bilanziert bei der SEC aber in Dollar.
        bil_w = e2.get("waehrung")
        kurs_w = kurswaehrung(ticker)
        if isinstance(bil_w, str) and kurs_w and bil_w != kurs_w:
            # Diese Firmen sind zusaetzlich in den USA notiert - dort passt die
            # Waehrung zur Bilanz. Stammaktie 1:1, kein ADR-Verhaeltnis.
            us = US_NOTIERUNG.get(isin)
            if us:
                try:
                    k2q = kurse(us)
                    neu, tag = kurs_am(k2q["roh"], d["kaufdatum"])
                    if neu and kurswaehrung(us) == bil_w:
                        kurs_kauf = neu
                        d["kurs_kauf"], d["kurstag"] = neu, tag
                        d["kurs_quelle"] = f"{us} (US-Notierung, {bil_w})"
                        kurs_w = bil_w
                except Exception:
                    pass
        if isinstance(bil_w, str) and kurs_w and bil_w != kurs_w:
            for k2 in ("kgv", "kbv", "kuv", "ev_ebitda"):
                d["luecken"][k2] = (f"Kurs steht in {kurs_w}, die Bilanz in {bil_w} - "
                                    "ein Vergleich waere um den Wechselkurs falsch")
            d["waehrung_passt_nicht"] = f"{kurs_w} / {bil_w}"
        d["quelle"] = "SEC EDGAR (echtes Einreichungsdatum)"
        d["bilanzjahr"] = max(stichtage) if stichtage else None
        d["eingereicht"] = max(eing) if eing else None
        if d["bilanzjahr"]:
            d.update(rechne(kurs_kauf, roh, d["luecken"]))
            if d.get("waehrung_passt_nicht"):
                for k2 in ("kgv", "kbv", "kuv", "ev_ebitda"):
                    d[k2] = None
        else:
            d["luecken"]["alle"] = "bei der SEC noch kein Jahresbericht vor dem Kaufdatum"
    elif kurs_kauf:
        try:
            roh, sp, fehler = yahoo_bilanz(ticker, d["kaufdatum"])
            if fehler:
                d["quelle"] = "Yahoo"
                d["luecken"]["alle"] = fehler
            else:
                d["quelle"] = "Yahoo (Berichtsverzug 75 Tage geschaetzt)"
                d["bilanzjahr"] = sp
                d.update(rechne(kurs_kauf, roh, d["luecken"]))
        except Exception as ex:
            d["luecken"]["alle"] = f"Yahoo-Abruf fehlgeschlagen: {ex}"
    zeilen.append(d)

zeilen.sort(key=lambda x: (x["kaufdatum"] is None, x["kaufdatum"] or "", x["name"]))
json.dump({"stand": heute, "aktien": zeilen}, open(DATEN / "kaufzeitpunkt.json", "w"),
          ensure_ascii=False, indent=1)

voll = [x for x in zeilen if x["bilanzjahr"]]
print(f"{len(zeilen)} Positionen, davon {len(voll)} mit Kennzahlen zum Kaufzeitpunkt")
for x in zeilen:
    if x["bilanzjahr"]:
        fehlt = sum(1 for k, _, _ in KPI if x[k] is None)
        print(f"  {x['name'][:26]:<28} Kauf {x['kaufdatum']}  Bilanz {x['bilanzjahr']}  "
              f"fehlen {fehlt}/{len(KPI)}  [{x['quelle'].split(' ')[0]}]")
    else:
        print(f"  {x['name'][:26]:<28} -- {list(x['luecken'].values())[0][:60]}")
