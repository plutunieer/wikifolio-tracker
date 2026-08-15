"""
Die Kennzahlen-Rechnung - EINE Stelle fuer beide Wege.

Genutzt von kaufzeitpunkt_bauen.py (Kennzahlen zum Kaufzeitpunkt, Strang U2) und
von grenzwerte_herleiten.py (Auftrag 6/U4, breites Universum). Beide muessen
zwingend dieselbe Formel rechnen, sonst sind hergeleitete Grenzwerte und die
Werte in der Rangliste nicht vergleichbar.

Herausgeloest aus kaufzeitpunkt_bauen.py am 14.08.2026, Inhalt unveraendert.
"""
import math

def z(w):
    try:
        w = float(w)
        return w if math.isfinite(w) else None
    except (TypeError, ValueError):
        return None


def rechne(kurs_kauf, r, luecken):
    """Aus den Rohgroessen die zehn Kennzahlen. r = dict der Rohwerte."""
    def g(n):
        return z(r.get(n))
    umsatz, eps, gewinn = g("umsatz"), g("eps"), g("gewinn")
    ebit, abschr, zins = g("ebit"), g("abschreibung"), g("zins")
    if abschr is None:
        # Nur addieren, wenn BEIDE Teile vorliegen. Sonst faehrt man z. B. bei
        # Broadcom mit 0,6 Mrd. Sachabschreibung los und uebersieht 11 Mrd.
        # Firmenwert-Abschreibung - das EBITDA waere dann grob zu niedrig.
        sach, immat = g("abschr_sach"), g("abschr_immat")
        abschr = (sach + immat) if (sach is not None and immat is not None) else None
    steuern, vor = g("steuern"), g("vorsteuer")
    ek, aktiva, stueck = g("ek"), g("aktiva"), g("stueck")
    kasse, uml, kurz = g("kasse"), g("uml"), g("kurz")
    schulden = g("schulden")
    if schulden is None:
        teile = [g("schulden_lang"), g("schulden_kurz")]
        # "if any(teile)" wuerde eine WIRKLICH schuldenfreie Firma (beide Teile 0)
        # faelschlich als "keine Angabe" behandeln - Schulden muss dann echte 0 sein,
        # nicht None.
        schulden = (sum(t for t in teile if t is not None)
                   if any(t is not None for t in teile) else None)
    # Manche Firmen (Johnson & Johnson, Eli Lilly, Barrick) weisen gar kein
    # Betriebsergebnis aus, sondern nur das Ergebnis vor Steuern. Dann zurueckrechnen:
    # Betriebsgewinn = Vorsteuerergebnis + Zinsaufwand.
    if ebit is None and vor is not None:
        ebit = vor + abs(zins or 0)
    ebitda = g("ebitda")
    if ebitda is None and ebit is not None and abschr is not None:
        ebitda = ebit + abs(abschr)
    if eps is None and gewinn is not None and stueck:
        eps = gewinn / stueck

    d, gruende = {}, {}

    def setz(name, wert, grund):
        d[name] = wert
        if wert is None:
            gruende[name] = grund

    setz("kgv", (kurs_kauf / eps) if (eps and eps > 0) else None,
         "Verlustjahr - ein KGV gibt es dann nicht" if (eps is not None and eps <= 0)
         else "Gewinn je Aktie nicht gemeldet")
    setz("kbv", (kurs_kauf * stueck / ek) if (stueck and ek and ek > 0) else None,
         "Eigenkapital negativ oder Stueckzahl fehlt")
    setz("kuv", (kurs_kauf * stueck / umsatz) if (stueck and umsatz and umsatz > 0) else None,
         "Umsatz oder Stueckzahl fehlt")
    # Ohne bekannte Finanzschulden waere der Unternehmenswert stillschweigend zu
    # niedrig - dann lieber gar keine Zahl als eine geschoente.
    setz("ev_ebitda",
         ((kurs_kauf * stueck + schulden - (kasse or 0)) / ebitda)
         if (stueck and ebitda and ebitda > 0 and schulden is not None) else None,
         "Finanzschulden nicht ausgewiesen" if schulden is None
         else "EBITDA negativ oder nicht ableitbar")
    setz("ebit_marge", (ebit / umsatz * 100) if (ebit is not None and umsatz) else None,
         "EBIT oder Umsatz fehlt")
    setz("ek_quote", (ek / aktiva * 100) if (ek and aktiva) else None,
         "Eigenkapital oder Bilanzsumme fehlt")
    setz("debt_equity", (schulden / ek * 100) if (schulden and ek and ek > 0) else None,
         "Finanzschulden nicht getrennt ausgewiesen")
    setz("current_ratio", (uml / kurz) if (uml and kurz and kurz > 0) else None,
         "Banken/Versicherer gliedern die Bilanz nicht in kurz- und langfristig")
    # Nur der Nenner wird positiv gemacht. Ein Verlust muss eine NEGATIVE
    # Zinsdeckung ergeben, sonst sieht eine Firma im Minus solide aus.
    setz("zinsdeckung", (ebit / abs(zins)) if (ebit is not None and zins) else None,
         "Zinsaufwand nicht gesondert gemeldet")
    quote = min(max(steuern / vor, 0), 0.5) if (steuern and vor and vor > 0) else 0.25
    # Eingesetztes Kapital = Eigenkapital + Finanzschulden. Die sonst uebliche
    # Kuerzung um die Kasse wird hier NICHT gemacht: bei schuldenfreien, kassenreichen
    # Firmen (Palantir 2021) geht der Nenner sonst gegen null und der ROIC ins Absurde.
    kapital = (ek or 0) + (schulden or 0)
    setz("roic", (ebit * (1 - quote) / kapital * 100)
         if (ebit is not None and kapital > 0 and schulden is not None) else None,
         "Finanzschulden nicht ausgewiesen" if schulden is None
         else "EBIT oder Eigenkapital fehlt")

    cfo, div = g("cfo"), g("dividende_je_aktie")
    umsatz_vj, gewinn_vj, div_vj = g("umsatz_vj"), g("gewinn_vj"), g("dividende_je_aktie_vj")
    def wachstum(aktuell, vj, name_aktuell, name_vj):
        if aktuell is not None and vj and vj > 0:
            return (aktuell / vj - 1) * 100, None
        if aktuell is None:
            return None, f"{name_aktuell} fehlt"
        return None, f"{name_vj} fehlt oder war 0/negativ"

    setz("kcv", (kurs_kauf * stueck / cfo) if (stueck and cfo and cfo > 0) else None,
         "operativer Cashflow nicht gemeldet oder negativ")
    w, grund = wachstum(umsatz, umsatz_vj, "Umsatz", "Vorjahresumsatz")
    setz("umsatz_wachstum", w, grund)
    w, grund = wachstum(gewinn, gewinn_vj, "Gewinn", "Vorjahresgewinn")
    setz("gewinn_wachstum", w, grund)
    setz("ausschuettung", (div / eps * 100) if (div is not None and eps and eps > 0) else None,
         "Dividende je Aktie oder Gewinn je Aktie fehlt")
    w, grund = wachstum(div, div_vj, "Dividende je Aktie", "Vorjahresdividende")
    setz("div_wachstum", w, grund)
    setz("div_rendite", (div / kurs_kauf * 100) if (div is not None and kurs_kauf) else None,
         "Dividende je Aktie fehlt")

    for k, v in gruende.items():
        luecken.setdefault(k, v)
    return d
