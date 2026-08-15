"""
Auftrag 6 / URS U4: je Kennzahl EIN empfohlener Wert aus den eigenen wikifolio-
Käufen - NUTZER-VORGABE 15.08.2026: alle 16 Kennzahlen bekommen eine Zahl.

Methode (NUTZER-VORGABE, 2. Vereinfachung 15.08.2026): der empfohlene Wert ist
der MEDIAN dieser Kennzahl ueber ALLE Aktien, bei denen sie vorliegt - also der
typische Wert, den die erfolgreichen wikifolio-Kaeufe beim Kauf hatten. Keine
Aufteilung nach Rendite, keine Richtung, keine Ausreisser-Bereinigung.

Quelle ist AUSSCHLIESSLICH die Kaufzeitpunkt-Tabelle (daten/kaufzeitpunkt.json,
39 Aktien mit Kennzahlen) - kein externes Firmen-Universum (vom Nutzer verworfen).

Ergebnis: daten/grenzwerte.json + Desktop/aktien-grenzwerte.html
"""
import json, statistics
from pathlib import Path

BASIS = Path(__file__).resolve().parent.parent
DATEN = BASIS / "daten"

# Ob ein hoeherer oder niedrigerer Wert besser ist, kommt NICHT aus den 39 Faellen
# (das kippte bei einzelnen Kennzahlen ins Absurde, z. B. "KGV moeglichst hoch" durch
# ein paar teure Wachstumsaktien) - das ist etablierte Bilanzlehre, feststehend. Nur
# der ZAHLENWERT (der Median) kommt aus den Daten. Dividendenrendite/Ausschuettung
# haben einen idealen Mittelbereich statt einer Richtung, deshalb keine hier.
RICHTUNG = {
    "kgv": "niedrig", "kbv": "niedrig", "kuv": "niedrig", "kcv": "niedrig",
    "ev_ebitda": "niedrig", "roic": "hoch", "ebit_marge": "hoch",
    "umsatz_wachstum": "hoch", "gewinn_wachstum": "hoch", "ek_quote": "hoch",
    "debt_equity": "niedrig", "zinsdeckung": "hoch", "current_ratio": "hoch",
    "div_wachstum": "hoch",
}

# (Kennzahl, Anzeigename, Einheit, Kategorie) - dieselben 16 wie in kaufzeitpunkt_punkte.py
KENNZAHLEN = [
    ("kgv", "KGV", "", "Bewertung"),
    ("kbv", "KBV", "", "Bewertung"),
    ("kuv", "KUV", "", "Bewertung"),
    ("kcv", "KCV", "", "Bewertung"),
    ("ev_ebitda", "EV/EBITDA", "", "Bewertung"),
    ("div_rendite", "Dividendenrendite", "%", "Bewertung"),
    ("roic", "ROIC", "%", "Rentabilität"),
    ("ebit_marge", "EBIT-Marge", "%", "Rentabilität"),
    ("umsatz_wachstum", "Umsatzwachstum", "%", "Wachstum"),
    ("gewinn_wachstum", "Gewinnwachstum", "%", "Wachstum"),
    ("ek_quote", "EK-Quote", "%", "Stabilität"),
    ("debt_equity", "Schulden/EK", "%", "Stabilität"),
    ("zinsdeckung", "Zinsdeckung", "", "Stabilität"),
    ("current_ratio", "Liquidität", "", "Stabilität"),
    ("ausschuettung", "Ausschüttungsquote", "%", "Dividende"),
    ("div_wachstum", "Dividendenwachstum", "%", "Dividende"),
]


def herleiten(aktien):
    ergebnis = []
    for name, anzeige, einheit, kategorie in KENNZAHLEN:
        werte = [a[name] for a in aktien if a.get(name) is not None]
        n = len(werte)
        empfehlung = statistics.median(werte) if n else None
        richtung = RICHTUNG.get(name)
        ergebnis.append({"name": name, "anzeige": anzeige, "einheit": einheit,
                         "kategorie": kategorie, "n": n, "empfehlung": empfehlung,
                         "richtung": richtung,
                         "richtung_symbol": ("<" if richtung == "niedrig"
                                             else ">" if richtung == "hoch" else "≈"),
                         "richtung_text": ("kleiner als" if richtung == "niedrig"
                                           else "größer als" if richtung == "hoch"
                                           else "nahe dran an")})
    return ergebnis


if __name__ == "__main__":
    roh = json.load(open(DATEN / "kaufzeitpunkt.json"))
    aktien = [a for a in roh["aktien"] if a.get("bilanzjahr")]
    print(f"{len(aktien)} Aktien mit Kennzahlen zum Kaufzeitpunkt")

    erg = herleiten(aktien)

    json.dump({"stand": roh["stand"], "quelle": "wikifolio-Kaufzeitpunkt-Tabelle (39 Aktien)",
               "n_aktien": len(aktien), "kennzahlen": erg},
              open(DATEN / "grenzwerte.json", "w"), ensure_ascii=False, indent=1)

    print(f"\n{'Kennzahl':<20}{'Fälle':>7}  {'Empfehlung':>12}")
    for k in erg:
        e = f"{k['empfehlung']:.1f}" if k.get("empfehlung") is not None else "—"
        print(f"  {k['anzeige']:<18}{k.get('n', 0):>7}  {e:>12}")
