"""
Kennzahlen zum Kaufzeitpunkt - Quelle SEC EDGAR (companyfacts).

Warum EDGAR: jede Zahl traegt dort ihr ECHTES Einreichungsdatum ("filed").
Damit laesst sich exakt bestimmen, was am Kauftag veroeffentlicht war -
ohne die 75-Tage-Schaetzung, die man bei Yahoo braucht. Reicht bis ~2009 zurueck.

Grenze: nur Firmen, die bei der US-Boersenaufsicht einreichen (10-K/20-F/40-F).
Deutsche/franzoesische/oesterreichische Werte sind NICHT dabei -> yahoo-Weg.

Ergebnis: daten/edgar-cache/<ISIN>.json
"""
import datetime as dt
import json, time
from pathlib import Path
import requests

BASIS = Path(__file__).resolve().parent.parent
DATEN = BASIS / "daten"
CACHE = DATEN / "edgar-cache"
CACHE.mkdir(exist_ok=True)
KOPF = {"User-Agent": "wikifolio-analyse itenadele@gmail.com"}

# Zusaetzliche US-Kuerzel fuer Firmen, deren Yahoo-Kuerzel eine andere Boerse meint.
# NUR eingetragen, wo die Firma nachweislich selbst bei der SEC einreicht.
US_KUERZEL = {
    "CA06849F1080": "B",      # Barrick Mining
    "CA4969024047": "KGC",    # Kinross Gold
    "CA6979001089": "PAAS",   # Pan American Silver
    "NL0000226223": "STM",    # STMicroelectronics
    "DE0005664809": "EVO",    # Evotec (ADR, 20-F)
}

# Kennzahl -> XBRL-Begriffe, in der Reihenfolge des Vorrangs.
# "us-gaap" fuer US-Bilanzierung, "ifrs-full" fuer internationale.
BEGRIFFE = {
    "umsatz": ["us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
               "us-gaap:Revenues",
               "us-gaap:RevenueFromContractWithCustomerIncludingAssessedTax",
               "us-gaap:SalesRevenueNet",
               "ifrs-full:Revenue",
               "ifrs-full:RevenueFromContractsWithCustomers"],
    "eps": ["us-gaap:EarningsPerShareDiluted",
            "us-gaap:EarningsPerShareBasicAndDiluted",
            "ifrs-full:DilutedEarningsLossPerShare",
            "ifrs-full:BasicEarningsLossPerShare"],
    "gewinn": ["us-gaap:NetIncomeLoss", "ifrs-full:ProfitLoss"],
    "ebit": ["us-gaap:OperatingIncomeLoss",
             "ifrs-full:ProfitLossFromOperatingActivities"],
    "abschreibung": ["us-gaap:DepreciationDepletionAndAmortization",
                     "us-gaap:DepreciationAmortizationAndAccretionNet",
                     "us-gaap:DepreciationAndAmortization",
                     "ifrs-full:DepreciationAndAmortisationExpense"],
    # Viele Firmen (Microsoft, Alphabet, Abbvie) melden keine Sammelgroesse,
    # sondern Abschreibung und Amortisation getrennt - dann addieren.
    "abschr_sach": ["us-gaap:Depreciation", "ifrs-full:DepreciationPropertyPlantAndEquipment"],
    "abschr_immat": ["us-gaap:AmortizationOfIntangibleAssets",
                     "ifrs-full:AmortisationIntangibleAssetsOtherThanGoodwill"],
    # Nur reine Aufwandsbegriffe. "InterestIncomeExpenseNet" waere ein SALDO und
    # kann ein Ertrag sein - beim Zurueckrechnen des EBIT wuerde er falsch addiert.
    "zins": ["us-gaap:InterestExpense", "us-gaap:InterestExpenseNonoperating",
             "us-gaap:InterestExpenseDebt", "ifrs-full:FinanceCosts"],
    "steuern": ["us-gaap:IncomeTaxExpenseBenefit",
                "ifrs-full:IncomeTaxExpenseContinuingOperations"],
    "vorsteuer": ["us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                  "us-gaap:IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
                  "ifrs-full:ProfitLossBeforeTax"],
    "ek": ["us-gaap:StockholdersEquity",
           "us-gaap:StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
           "ifrs-full:EquityAttributableToOwnersOfParent", "ifrs-full:Equity"],
    "aktiva": ["us-gaap:Assets", "ifrs-full:Assets"],
    "uml": ["us-gaap:AssetsCurrent", "ifrs-full:CurrentAssets"],
    "kurz": ["us-gaap:LiabilitiesCurrent", "ifrs-full:CurrentLiabilities"],
    "kasse": ["us-gaap:CashAndCashEquivalentsAtCarryingValue",
              "us-gaap:CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
              "ifrs-full:CashAndCashEquivalents"],
    "schulden_lang": ["us-gaap:LongTermDebtNoncurrent",
                      "us-gaap:LongTermDebtAndCapitalLeaseObligations",
                      "us-gaap:LongTermDebt",
                      "us-gaap:DebtAndCapitalLeaseObligations",
                      "ifrs-full:NoncurrentPortionOfNoncurrentBorrowings",
                      "ifrs-full:LongtermBorrowings"],
    "schulden_kurz": ["us-gaap:LongTermDebtCurrent", "us-gaap:DebtCurrent",
                      "us-gaap:ShortTermBorrowings",
                      "ifrs-full:ShorttermBorrowings",
                      "ifrs-full:CurrentPortionOfLongtermBorrowings"],
    "stueck": ["dei:EntityCommonStockSharesOutstanding",
               "us-gaap:CommonStockSharesOutstanding",
               "us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding",
               "ifrs-full:NumberOfSharesOutstanding"],
    "cfo": ["us-gaap:NetCashProvidedByUsedInOperatingActivities",
            "us-gaap:NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
            "ifrs-full:CashFlowsFromUsedInOperatingActivities"],
    "dividende_je_aktie": ["us-gaap:CommonStockDividendsPerShareDeclared",
                           "us-gaap:CommonStockDividendsPerShareCashPaid",
                           "ifrs-full:DividendsPaidPerOrdinaryShare",
                           "ifrs-full:DividendsPaidPerShare"],
}
# Fuer diese drei Kennzahlen wird zusaetzlich der Vorjahreswert gesucht, um daraus
# ein Wachstum zu rechnen (Umsatz-/Gewinn-/Dividendenwachstum in kaufzeitpunkt_bauen.py).
WACHSTUM_BASIS = ("umsatz", "gewinn", "dividende_je_aktie")

JAHRESFORM = ("10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A")


def fakten_laden(cik):
    r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
                     headers=KOPF, timeout=90)
    r.raise_for_status()
    return r.json()


def eintraege(fakten, begriff):
    """Alle gemeldeten Werte eines Begriffs, flach, mit Datum und Einreichung."""
    raum, name = begriff.split(":")
    knoten = fakten.get("facts", {}).get(raum, {}).get(name)
    if not knoten:
        return []
    raus = []
    for einheit, werte in knoten.get("units", {}).items():
        for w in werte:
            if not w.get("filed") or w.get("val") is None:
                continue
            raus.append({
                "end": w["end"], "filed": w["filed"], "val": w["val"],
                "form": w.get("form", ""), "start": w.get("start"),
                "einheit": einheit,
            })
    return raus


def kandidaten(fakten, kennzahl, stichtag, zeitraum):
    """Alle vor dem Kauftag eingereichten Jahreswerte einer Kennzahl, je Begriff."""
    raus = []
    for begriff in BEGRIFFE[kennzahl]:
        for e in eintraege(fakten, begriff):
            if e["filed"] > stichtag:
                continue
            if not begriff.startswith("dei:") and e["form"] not in JAHRESFORM:
                continue
            if zeitraum:
                if not e["start"]:
                    continue
                tage = (dt.date.fromisoformat(e["end"]) - dt.date.fromisoformat(e["start"])).days
                if not 330 <= tage <= 400:
                    continue
            raus.append(dict(e, begriff=begriff, rang=BEGRIFFE[kennzahl].index(begriff)))
    return raus


def naechst(liste, anker, spanne=12):
    """
    Der Wert, dessen Bilanzstichtag zum Anker-Geschaeftsjahr passt.
    Ohne diese Klammer zieht die Auswahl je Kennzahl den zuletzt ueberhaupt
    gemeldeten Wert - bei Broadcom war das ein Eigenkapital von 2019, weil die
    Firma den Begriff spaeter nicht mehr benutzt hat.
    """
    def abstand(e):
        return abs((dt.date.fromisoformat(e["end"]) - dt.date.fromisoformat(anker)).days)

    nah = [e for e in liste if abstand(e) <= spanne]
    if not nah:
        return None
    # Datumsnaehe zuerst (53-Wochen-Jahre!), dann bevorzugter Begriff,
    # dann die spaeteste Einreichung.
    return min(nah, key=lambda e: (abstand(e), e["rang"],
                                   -dt.date.fromisoformat(e["filed"]).toordinal()))


def hole(isin, name, cik, kaufdatum):
    fakten = fakten_laden(cik)
    d = {"isin": isin, "name": name, "cik": cik, "quelle": "SEC EDGAR",
         "firma_laut_sec": fakten.get("entityName"),
         "kaufdatum": kaufdatum, "roh": {}, "luecken": {}}
    zeitraum_kennzahlen = {"umsatz", "eps", "gewinn", "ebit", "abschreibung",
                           "abschr_sach", "abschr_immat", "zins", "steuern", "vorsteuer",
                           "cfo", "dividende_je_aktie"}
    alle = {k: kandidaten(fakten, k, kaufdatum, k in zeitraum_kennzahlen) for k in BEGRIFFE}

    # Anker = das juengste Geschaeftsjahr, das am Kauftag veroeffentlicht war.
    # Umsatz/Bilanzsumme/Gewinn melden praktisch alle Firmen, deshalb diese drei.
    anker_kandidaten = [e["end"] for k in ("umsatz", "aktiva", "gewinn") for e in alle[k]]
    d["bilanzjahr"] = max(anker_kandidaten) if anker_kandidaten else None
    if not d["bilanzjahr"]:
        d["luecken"]["alle"] = "bei der SEC kein Jahresbericht vor dem Kaufdatum"
        return d

    for k in BEGRIFFE:
        # Die Stueckzahl kommt vom Deckblatt und darf juenger sein als der Abschluss -
        # sie ist dann sogar aktueller und passt besser zum Kurs am Kauftag.
        if k == "stueck" and alle[k]:
            # Deckblattzahl (dei) hat Vorrang - sie ist die tatsaechlich ausstehende
            # Stueckzahl. Erst wenn es keine gibt, die Bilanzangaben.
            vorrang = min(e["rang"] for e in alle[k])
            best = max([e for e in alle[k] if e["rang"] == vorrang],
                       key=lambda e: (e["end"], e["filed"]))
        else:
            best = naechst(alle[k], d["bilanzjahr"])
        d["roh"][k] = {"wert": best["val"] if best else None,
                       "bilanzstichtag": best["end"] if best else None,
                       "eingereicht": best["filed"] if best else None,
                       "einheit": best["einheit"] if best else None,
                       "begriff": best["begriff"] if best else None}
        if not best:
            d["luecken"][k] = (f"im Abschluss zum {d['bilanzjahr']} nicht unter einem "
                               f"der bekannten Begriffe gemeldet")

    # Vorjahreswert fuer die Wachstumsrechnung: derselbe Begriff, aber ein Jahr
    # (365 Tage, +-20 wegen 53-Wochen-Geschaeftsjahren) vor dem Bilanzjahr.
    anker_vj = (dt.date.fromisoformat(d["bilanzjahr"]) - dt.timedelta(days=365)).isoformat()
    for basis in WACHSTUM_BASIS:
        vj = naechst(alle[basis], anker_vj, spanne=20)
        if vj and vj["end"] == d["bilanzjahr"]:
            vj = None
        d["roh"][f"{basis}_vj"] = {"wert": vj["val"] if vj else None,
                                   "bilanzstichtag": vj["end"] if vj else None,
                                   "eingereicht": vj["filed"] if vj else None}
        if not vj:
            d["luecken"][f"{basis}_vj"] = "kein Vorjahreswert fuer die Wachstumsrechnung gefunden"

    eing = [v["eingereicht"] for k, v in d["roh"].items()
            if v["eingereicht"] and k in ("umsatz", "aktiva", "gewinn")]
    d["zuletzt_eingereicht"] = max(eing) if eing else None
    # Bilanzwaehrung festhalten - der Kurs kommt aus einer anderen Quelle und muss
    # dieselbe Waehrung haben, sonst sind KGV/KBV/KUV um den Wechselkurs daneben.
    waehrungen = {v["einheit"] for k, v in d["roh"].items()
                  if k in ("umsatz", "aktiva", "ek", "gewinn") and v.get("einheit")}
    d["waehrung"] = sorted(waehrungen)[0] if len(waehrungen) == 1 else (
        sorted(waehrungen) if waehrungen else None)
    return d


if __name__ == "__main__":
    tick = json.load(open(DATEN / "ticker_zuordnung.json"))
    firmen = {f["isin"]: f for f in json.load(open(DATEN / "top-wikifolio-firmen.json"))["firmen"]}
    sec = json.load(open(DATEN / "sec_ticker_cik.json"))
    kauf = json.load(open(DATEN / "kaufdaten.json"))

    erster = {}
    for k in kauf:
        d = k["aeltester"]
        if k["isin"] not in erster or d < erster[k["isin"]]:
            erster[k["isin"]] = d

    treffer = fehlt = 0
    for isin, f in firmen.items():
        if isin not in erster:
            continue
        kuerzel = (US_KUERZEL.get(isin) or (tick.get(isin) or {}).get("ticker") or "").upper()
        cik = sec.get(kuerzel)
        if not cik:
            fehlt += 1
            continue
        ziel = CACHE / f"{isin}.json"
        if ziel.exists():
            treffer += 1
            continue
        try:
            d = hole(isin, f["name"], cik, erster[isin])
            json.dump(d, open(ziel, "w"), ensure_ascii=False, indent=1)
            treffer += 1
            print(f"OK {f['name'][:26]:<28} Kauf {erster[isin]}  Bilanz {d['bilanzjahr']}  "
                  f"eingereicht {d['zuletzt_eingereicht']}  Luecken {len(d['luecken'])}",
                  flush=True)
        except Exception as e:
            print(f"-- {f['name']}: {e}", flush=True)
        time.sleep(0.3)
    print(f"\nEDGAR: {treffer} Aktien geladen, {fehlt} nicht bei der SEC")
