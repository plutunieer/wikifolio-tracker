"""
Baut aus daten/kaufzeitpunkt.json die Uebersichtsseite auf dem Schreibtisch
und eine CSV daneben. Reine Darstellung, keine neuen Zahlen.
"""
import csv, html, json
from pathlib import Path

BASIS = Path(__file__).resolve().parent.parent
DATEN = BASIS / "daten"
SCHREIBTISCH = Path.home() / "Desktop"

KPI = [
    ("kgv", "KGV", "Kurs geteilt durch Gewinn je Aktie. Niedrig = billig bewertet."),
    ("kbv", "KBV", "Kurs geteilt durch Buchwert je Aktie."),
    ("kuv", "KUV", "Börsenwert geteilt durch Jahresumsatz."),
    ("ev_ebitda", "EV/EBITDA", "Unternehmenswert je Betriebsgewinn vor Abschreibungen."),
    ("ebit_marge", "EBIT-Marge", "Betriebsgewinn in Prozent vom Umsatz. Hoch = profitabel."),
    ("ek_quote", "EK-Quote", "Eigenkapital in Prozent der Bilanzsumme. Hoch = solide."),
    ("debt_equity", "Schulden/EK", "Finanzschulden im Verhältnis zum Eigenkapital."),
    ("current_ratio", "Liquidität", "Umlaufvermögen je Euro kurzfristiger Schulden."),
    ("zinsdeckung", "Zinsdeckung", "Betriebsgewinn je Euro Zinsaufwand."),
    ("roic", "ROIC", "Verzinsung des eingesetzten Kapitals in Prozent."),
]
PROZENT = {"ebit_marge", "ek_quote", "debt_equity", "roic"}


def deutsch(v, stellen=1):
    """1234.5 -> '1.234,5' (Tausenderpunkt, Dezimalkomma)."""
    s = f"{v:,.{stellen}f}"
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def zahl(k, v):
    if v is None:
        return None
    return deutsch(v) + (" %" if k in PROZENT else "")


def bau():
    d = json.load(open(DATEN / "kaufzeitpunkt.json"))
    aktien = d["aktien"]
    mit = [a for a in aktien if a.get("bilanzjahr")]
    ohne = [a for a in aktien if not a.get("bilanzjahr")]
    sec = sum(1 for a in mit if (a.get("quelle") or "").startswith("SEC"))

    t = []
    t.append(f"""<!doctype html><html lang="de"><meta charset="utf-8">
<title>Aktien der Top-wikifolios – Kennzahlen zum Kaufzeitpunkt</title>
<style>
 body{{font:15px/1.5 -apple-system,Segoe UI,Helvetica,sans-serif;margin:0;
      background:#f6f7f9;color:#1c2024}}
 .rand{{max-width:1500px;margin:0 auto;padding:28px 20px 60px}}
 h1{{font-size:26px;margin:0 0 4px}} h2{{font-size:19px;margin:34px 0 10px}}
 .unter{{color:#63696f;margin:0 0 18px}}
 .karten{{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0 8px}}
 .karte{{background:#fff;border:1px solid #e3e6ea;border-radius:10px;padding:12px 16px;min-width:150px}}
 .karte b{{display:block;font-size:24px}} .karte span{{color:#63696f;font-size:13px}}
 .box{{background:#fff;border:1px solid #e3e6ea;border-radius:10px;padding:16px 18px;margin:14px 0}}
 .warn{{background:#fff8e6;border-color:#f0d68a}}
 table{{border-collapse:collapse;width:100%;background:#fff;font-size:13.5px}}
 th,td{{border-bottom:1px solid #eceef1;padding:7px 8px;text-align:right;white-space:nowrap}}
 th{{background:#f0f2f5;position:sticky;top:0;text-align:right;font-weight:600}}
 td.l,th.l{{text-align:left}}
 tr:hover td{{background:#fafbfc}}
 .leer{{color:#b9bec4}} .q{{font-size:11px;padding:2px 6px;border-radius:20px}}
 .qs{{background:#e4f1e6;color:#245c30}} .qy{{background:#eceef1;color:#4b5157}}
 .scroll{{overflow-x:auto;border:1px solid #e3e6ea;border-radius:10px}}
 .plus{{color:#177245;font-weight:600}} .minus{{color:#a32626;font-weight:600}}
 ul{{margin:6px 0 0 18px;padding:0}} li{{margin:4px 0}}
 code{{background:#eceef1;padding:1px 5px;border-radius:4px;font-size:12.5px}}
</style>
<div class="rand">
<h1>Aktien der Top-wikifolios – Kennzahlen zum Kaufzeitpunkt</h1>
<p class="unter">Alle Positionen der 16 wachstumsstärksten wikifolios (Top 10 nach
5 Jahren + Top 10 nach 10 Jahren). Je Aktie das <b>erste Kaufdatum</b> eines dieser
wikifolios und die Bilanzzahlen, die an diesem Tag <b>bereits veröffentlicht</b> waren.
Stand {d['stand']}.</p>
<div class="karten">
 <div class="karte"><b>{len(aktien)}</b><span>Positionen gesamt</span></div>
 <div class="karte"><b>{len(mit)}</b><span>mit Kennzahlen zum Kauf</span></div>
 <div class="karte"><b>{sec}</b><span>davon aus SEC-Originalberichten</span></div>
 <div class="karte"><b>{len(ohne)}</b><span>ohne – Grund je Zeile unten</span></div>
</div>""")

    t.append('<h2>Kennzahlen zum Kaufzeitpunkt</h2><div class="scroll"><table><tr>'
             '<th class="l">Aktie</th><th class="l">gehalten von</th>'
             '<th class="l">erster Kauf</th><th>Käufe</th>'
             '<th class="l">Bilanzstichtag</th><th class="l">Quelle</th>')
    for _, kurz, hilfe in KPI:
        t.append(f'<th title="{html.escape(hilfe)}">{kurz}</th>')
    t.append('<th>Rendite seit Kauf</th></tr>')

    for a in mit:
        q = a.get("quelle") or ""
        marke = ('<span class="q qs" title="Bilanzzahl mit echtem Einreichungsdatum">SEC</span>'
                 if q.startswith("SEC") else
                 '<span class="q qy" title="Yahoo-Jahresabschluss, Veröffentlichung mit '
                 '75 Tagen Verzug geschätzt">Yahoo</span>')
        t.append(f'<tr><td class="l"><b>{html.escape(a["name"])}</b><br>'
                 f'<span class="leer">{a["isin"]}</span></td>'
                 f'<td class="l">{len(a["halter"])} wikifolio(s)<br>'
                 f'<span class="leer">{html.escape(", ".join(a["halter"])[:46])}</span></td>'
                 f'<td class="l">{a["kaufdatum"]}</td><td>{a["kaeufe"]}</td>'
                 f'<td class="l">{a["bilanzjahr"]}'
                 + (f'<br><span class="leer">eingereicht {a["eingereicht"]}</span>'
                    if a.get("eingereicht") else '')
                 + f'</td><td class="l">{marke}</td>')
        for k, _, _ in KPI:
            s = zahl(k, a.get(k))
            if s is None:
                grund = a["luecken"].get(k, "nicht ermittelbar")
                t.append(f'<td class="leer" title="{html.escape(grund)}">–</td>')
            else:
                t.append(f"<td>{s}</td>")
        r = a.get("rendite_seit_kauf")
        if r is None:
            t.append('<td class="leer">–</td></tr>')
        else:
            t.append(f'<td class="{"plus" if r >= 0 else "minus"}">'
                     f'{"+" if r >= 0 else "−"}{deutsch(abs(r), 0)} %</td></tr>')
    t.append("</table></div>")
    t.append('<p class="unter">Ein <b>–</b> heißt nie „null". Mit der Maus darüber steht, '
             'warum der Wert fehlt (z. B. Verlustjahr → es gibt kein KGV).</p>')

    t.append('<h2>Ohne Kennzahlen – und warum</h2><div class="scroll"><table>'
             '<tr><th class="l">Position</th><th class="l">ISIN</th>'
             '<th class="l">Grund</th></tr>')
    for a in ohne:
        grund = list(a["luecken"].values())[0] if a["luecken"] else "unbekannt"
        t.append(f'<tr><td class="l">{html.escape(a["name"])}</td>'
                 f'<td class="l leer">{a["isin"]}</td>'
                 f'<td class="l">{html.escape(grund)}</td></tr>')
    t.append("</table></div>")

    t.append("""
<h2>Woher die Zahlen kommen</h2>
<div class="box">
<p><b>SEC EDGAR</b> (grüne Marke) – die Datenbank der US-Börsenaufsicht. Jede Zahl trägt
dort ihr <b>echtes Einreichungsdatum</b>. Damit steht fest, was am Kauftag wirklich
öffentlich war – kein Blick in die Zukunft. Reicht bis etwa 2009 zurück, kostenlos,
ohne Anmeldung. Gilt für alle Firmen, die in den USA einreichen – auch für
kanadische (Barrick, Kinross, Pan American) und europäische mit US-Notierung
(STMicroelectronics).</p>
<p><b>Yahoo Finance</b> (graue Marke) – Notlösung für die übrigen Werte. Yahoo nennt
kein Veröffentlichungsdatum, deshalb wird der Bilanzstichtag plus 75 Tage angesetzt.
Yahoo liefert außerdem nur rund vier vollständige Jahre – für Käufe von 2022 reicht
das oft nicht mehr.</p>
<p>Die <b>Kurse</b> am Kauftag kommen immer von Yahoo. Sie sind auf den heutigen
Aktien-Stand umgerechnet (Splits eingerechnet, Dividenden nicht) – die von der Firma
gemeldeten Werte je Aktie werden vor der Berechnung auf denselben Stand gebracht.
Stimmt die Währung der Notierung nicht mit der Bilanzwährung überein, bleiben KGV,
KBV, KUV und EV/EBITDA leer statt falsch. Die Rendite seit Kauf ist
dividendenbereinigt.</p>
</div>

<h2>Was für lückenlose Zahlen nötig wäre</h2>
<div class="box warn">
<p>Drei verschiedene Lücken, drei verschiedene Lösungen:</p>
<ul>
<li><b>Deutsche und europäische Aktien vor 2023</b> (Bayer, Rheinmetall, Infineon,
Commerzbank, Lufthansa, Porsche …). EDGAR kennt sie nicht, Yahoo reicht nicht weit
genug zurück. Lösungen: <code>SimFin</code> (kostenlos, mit Veröffentlichungsdatum,
Europa allerdings dünn), <code>EODHD</code> oder <code>Finage</code> (kostenpflichtig,
70+ Börsen, 30 Jahre Historie), oder die Geschäftsberichte direkt von den
Investor-Relations-Seiten der Firmen einlesen – kostenlos, aber Handarbeit je Firma.</li>
<li><b>Sieben Aktien ohne jedes Kaufdatum</b> (Texas Instruments, Evotec, AT&amp;S,
MBB, Samsung, Siemens Energy, WashTec). Die wikifolio-Handelshistorie ist nur bis
Januar 2022 abrufbar; diese Werte wurden vorher gekauft. Dagegen hilft keine
Kennzahl-Quelle – nur ältere wikifolio-Trades, und die gibt wikifolio nicht heraus.</li>
<li><b>Acht Positionen sind keine Aktien</b> (ETFs, Zertifikate, ein Optionsschein)
oder nicht börsennotiert (SpaceX). Für die gibt es keine Firmenkennzahlen.</li>
</ul>
<p><b>Wichtig für den nächsten Schritt:</b> Aus diesen Zahlen sollten <u>keine
Grenzwerte</u> abgeleitet werden. Es sind zu wenige Fälle, sie stammen ausschließlich
aus den erfolgreichsten wikifolios (Überlebenden-Verzerrung), und es fehlt der
Vergleich zu den Firmen, die <i>nicht</i> gekauft wurden. Grenzwerte brauchen ein
breites Universum über viele Jahre – dafür ist EDGAR die passende Quelle.</p>
</div>
</div></html>""")

    ziel = SCHREIBTISCH / "aktien-kaufzeitpunkt.html"
    ziel.write_text("".join(t), encoding="utf-8")

    csv_ziel = SCHREIBTISCH / "aktien-kaufzeitpunkt.csv"
    with open(csv_ziel, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Aktie", "ISIN", "Halter", "erster Kauf", "Kaeufe", "Bilanzstichtag",
                    "eingereicht", "Quelle"] + [k[1] for k in KPI]
                   + ["Kurs am Kauftag", "Rendite seit Kauf %", "Grund wenn leer"])
        for a in aktien:
            w.writerow([a["name"], a["isin"], "|".join(a["halter"]), a.get("kaufdatum") or "",
                        a.get("kaeufe") or "", a.get("bilanzjahr") or "",
                        a.get("eingereicht") or "", a.get("quelle") or ""]
                       + [("" if a.get(k) is None else round(a[k], 2)) for k, _, _ in KPI]
                       + [a.get("kurs_kauf") or "",
                          "" if a.get("rendite_seit_kauf") is None
                          else round(a["rendite_seit_kauf"], 1),
                          " / ".join(f"{k}: {v}" for k, v in a["luecken"].items())])
    print("geschrieben:", ziel)
    print("geschrieben:", csv_ziel)


if __name__ == "__main__":
    bau()
