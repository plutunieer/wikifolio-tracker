"""
Die Website des wikifolio-Trackers — http://localhost:8793

Startet zusaetzlich einen Hintergrund-Wecker, der im eingestellten Takt bei
wikifolio nachschaut. Laeuft nur auf 127.0.0.1, also nicht im WLAN sichtbar.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for

import db
import wikifolio as wf

PORT = 8793
app = Flask(__name__)
log = logging.getLogger("tracker")

# Strang B (Aktien-Analyse) liest hier nur mit - siehe /analyse weiter unten.
ANALYSE_DATEN = Path(__file__).resolve().parent / "analyse" / "daten"

# Nur diese Adressen duerfen die App ansprechen. Schuetzt gegen "DNS-Rebinding":
# eine fremde Webseite koennte sonst per Umweg localhost:8793 auslesen.
ERLAUBTE_ADRESSEN = {f"127.0.0.1:{PORT}", f"localhost:{PORT}", f"[::1]:{PORT}"}
BERLIN = ZoneInfo("Europe/Berlin")

# Anmeldestatus kurz zwischenspeichern — sonst wuerde jeder Seitenaufruf eine
# Anfrage an wikifolio ausloesen (und fremde Seiten koennten das missbrauchen).
STATUS_GUELTIG_SEK = 60
_status_zwischenspeicher = {"stand": 0.0, "wert": (False, "Noch nicht geprüft.")}


@app.before_request
def _nur_von_hier():
    """Fremde Herkunft abweisen — schuetzt vor CSRF und DNS-Rebinding."""
    if request.host not in ERLAUBTE_ADRESSEN:
        abort(403)
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    # Bei Schreib-Zugriffen muss der Aufruf von der eigenen Seite kommen.
    herkunft = request.headers.get("Origin")
    ziel = request.headers.get("Sec-Fetch-Site")
    if ziel and ziel != "same-origin":
        abort(403)
    if herkunft and herkunft.split("//")[-1] not in ERLAUBTE_ADRESSEN:
        abort(403)
    if not ziel and not herkunft:          # alte Browser ohne beide Angaben
        verweis = request.headers.get("Referer", "")
        if verweis and verweis.split("//")[-1].split("/")[0] not in ERLAUBTE_ADRESSEN:
            abort(403)
    return None

# Ein Abruf zur Zeit — verhindert, dass Wecker und "Jetzt pruefen" sich ueberholen.
_abruf_sperre = threading.Lock()
_login_laeuft = threading.Event()


# ------------------------------------------------------------------ Abruf

def _handelszeit() -> bool:
    """Mo-Fr, 8-22 Uhr deutscher Zeit. Ausserhalb wird nicht abgefragt."""
    jetzt = datetime.now(BERLIN)
    return jetzt.weekday() < 5 and 8 <= jetzt.hour < 22


def _pruef_id() -> str:
    """Ein eingetragenes wikifolio fuer den Anmelde-Test (sonst nimmt wikifolio.py seins)."""
    liste = db.wikifolios()
    return liste[0]["id"] if liste else ""


def alles_abrufen() -> tuple[bool, str, int]:
    """
    Holt fuer alle beobachteten wikifolios Kurs, Portfolio und Trades.
    Rueckgabe: (erfolg, Meldung im Klartext, Anzahl neuer Trades).
    """
    if not _abruf_sperre.acquire(blocking=False):
        return False, "Ein Abruf laeuft bereits.", 0
    try:
        liste = db.wikifolios()
        if not liste:
            db.lauf_merken(True, "Keine wikifolios eingetragen.", 0)
            return True, "Keine wikifolios eingetragen.", 0

        neue_gesamt, probleme, angemeldet = 0, [], True
        for eintrag in liste:
            wid, name = eintrag["id"], eintrag["name"]

            # Kurs geht auch ohne Anmeldung — deshalb zuerst und einzeln abgesichert.
            try:
                db.kurs_speichern(wid, wf.kurs(wid))
            except wf.WikifolioFehler as f:
                probleme.append(f"{name}: Kurs — {f}")

            if not angemeldet:
                continue
            try:
                neue_gesamt += db.trades_speichern(wid, wf.trades(wid))
                # Der Portfolio-Endpunkt will das Symbol, nicht die Id.
                db.positionen_speichern(wid, wf.portfolio(eintrag["symbol"]))
            except wf.NichtAngemeldet as f:
                angemeldet = False
                probleme.append(str(f))
            except wf.WikifolioFehler as f:
                probleme.append(f"{name}: {f}")

        if not angemeldet:
            meldung = "Nicht angemeldet — Trades konnten nicht geholt werden."
            db.lauf_merken(False, meldung, neue_gesamt)
            return False, meldung, neue_gesamt

        meldung = (f"{neue_gesamt} neue Trades." if not probleme
                   else f"{neue_gesamt} neue Trades, aber: " + " | ".join(probleme[:3]))
        db.lauf_merken(not probleme, meldung, neue_gesamt)
        return not probleme, meldung, neue_gesamt
    except Exception as f:                       # nie den Wecker sterben lassen
        log.exception("Abruf fehlgeschlagen")
        db.lauf_merken(False, f"Unerwarteter Fehler: {f}", 0)
        return False, f"Unerwarteter Fehler: {f}", 0
    finally:
        _abruf_sperre.release()


def _wecker() -> None:
    """
    Schaut im eingestellten Takt nach. Laeuft als Hintergrund-Faden.
    Der ganze Schleifenkoerper ist abgesichert — ein einzelner Fehler (z.B. eine
    kurz gesperrte Datenbank) darf den Wecker nicht fuer immer beenden.
    """
    time.sleep(20)                               # dem Server Zeit zum Hochkommen geben
    while True:
        takt = 15
        try:
            try:
                takt = max(5, int(db.einstellung("takt_minuten", "15") or 15))
            except ValueError:
                takt = 15
            if takt >= 9000:                     # 9999 = "nur von Hand"
                time.sleep(60)
                continue
            # Waehrend das Anmeldefenster offen ist, nichts abrufen: sonst wollen
            # zwei Chromium-Instanzen dasselbe Profil benutzen.
            if _login_laeuft.is_set():
                time.sleep(15)
                continue
            nur_handel = db.einstellung("nur_handelszeiten", "1") == "1"
            if (not nur_handel or _handelszeit()) and db.wikifolios():
                alles_abrufen()
        except Exception:
            log.exception("Wecker-Durchlauf fehlgeschlagen")
        time.sleep(takt * 60)


# ------------------------------------------------------------------ Seiten

@app.route("/")
def start():
    return redirect(url_for("seite_trades"))


@app.route("/trades")
def seite_trades():
    wid = request.args.get("wikifolio", "")
    richtung = request.args.get("richtung", "")
    suche = request.args.get("suche", "").strip()
    try:
        tage = int(request.args.get("tage", "30"))
    except ValueError:
        tage = 30

    return render_template(
        "trades.html",
        seite="trades",
        trades=db.trades_lesen(wid, richtung, suche, tage),
        wikifolios=db.wikifolios(),
        zaehler=db.zaehler(),
        filter={"wikifolio": wid, "richtung": richtung, "suche": suche, "tage": tage},
        kopf=_kopfdaten(),
    )


@app.route("/portfolios")
def seite_portfolios():
    liste = db.wikifolios()
    kurse = db.kurse_lesen()
    anzahl = db.trades_pro_wikifolio(30)
    gewaehlt = request.args.get("wikifolio", "") or (liste[0]["id"] if liste else "")
    return render_template(
        "portfolios.html",
        seite="portfolios",
        wikifolios=liste,
        kurse=kurse,
        trades_anzahl=anzahl,
        gewaehlt=gewaehlt,
        positionen=db.positionen_lesen(gewaehlt) if gewaehlt else [],
        kopf=_kopfdaten(),
    )


# Kennzahl, Kurzname, Nachkommastellen - Reihenfolge wie im Kennzahlen-Katalog.
# Werte selbst kommen aus Strang B (analyse/), diese Route liest nur mit.
KENNZAHLEN_ANALYSE = [
    ("kgv", "KGV", 1), ("kbv", "KBV", 2), ("kuv", "KUV", 2), ("kcv", "KCV", 1),
    ("ev_ebitda", "EV/EBITDA", 1), ("div_rendite", "Div.-Rendite %", 1),
    ("roic", "ROIC %", 1), ("ebit_marge", "EBIT-Marge %", 1),
    ("umsatz_wachstum", "Umsatzwachstum %", 1), ("gewinn_wachstum", "Gewinnwachstum %", 1),
    ("ek_quote", "EK-Quote %", 1), ("debt_equity", "Schulden/EK %", 0),
    ("zinsdeckung", "Zinsdeckung", 1), ("current_ratio", "Liquidität", 2),
    ("ausschuettung", "Ausschüttung %", 1), ("div_wachstum", "Div.-Wachstum %", 1),
]


@app.route("/analyse")
def seite_analyse():
    """
    Strang B (Aktien-Analyse) angezeigt: Kennzahlen zum Kaufzeitpunkt aller
    analysierten Aktien, darunter die daraus empfohlenen Werte je Kennzahl.
    Nur-Lese-Ansicht auf analyse/daten/*.json - kein Knopf loest hier etwas aus.
    """
    def laden(datei):
        p = ANALYSE_DATEN / datei
        if not p.exists():
            return None
        try:
            return json.load(open(p, encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # Strang B laeuft unabhaengig als eigene Skript-Pipeline - eine kaputte
            # oder halb geschriebene Datei darf die ganze Tracker-App nicht mit
            # 500 abschiessen, nur diese eine Seite leer/mit Hinweis zeigen.
            log.exception("Analyse-Datei nicht lesbar: %s", p)
            return None

    kz = laden("kaufzeitpunkt.json")
    gw = laden("grenzwerte.json")
    aktien = [a for a in (kz or {}).get("aktien", []) if a.get("bilanzjahr")]
    aktien.sort(key=lambda a: a.get("name") or "")

    return render_template(
        "analyse.html",
        seite="analyse",
        kopf=_kopfdaten(),
        aktien=aktien,
        kennzahlen=KENNZAHLEN_ANALYSE,
        stand_kaufzeitpunkt=(kz or {}).get("stand"),
        empfehlungen=(gw or {}).get("kennzahlen", []),
        stand_grenzwerte=(gw or {}).get("stand"),
        kz_fehlt=kz is None,
        gw_fehlt=gw is None,
    )


@app.route("/einstellungen")
def seite_einstellungen():
    return render_template(
        "einstellungen.html",
        seite="einstellungen",
        wikifolios=db.wikifolios(),
        takt=db.einstellung("takt_minuten", "15"),
        nur_handelszeiten=db.einstellung("nur_handelszeiten", "1") == "1",
        kopf=_kopfdaten(),
    )


def _kopfdaten() -> dict:
    lauf = db.letzter_lauf()
    return {
        "letzter_lauf": lauf,
        "login_laeuft": _login_laeuft.is_set(),
    }


# ------------------------------------------------------------------ Aktionen

@app.post("/aktion/hinzufuegen")
def aktion_hinzufuegen():
    eingabe = request.form.get("eingabe", "").strip()
    try:
        gefunden = wf.wikifolio_finden(eingabe)
        db.wikifolio_merken(gefunden)
        meldung = f'„{gefunden.name}“ hinzugefuegt.'
        erfolg = True
    except wf.WikifolioFehler as f:
        meldung, erfolg = str(f), False
    return redirect(url_for("seite_einstellungen", meldung=meldung, ok=int(erfolg)))


@app.post("/aktion/entfernen")
def aktion_entfernen():
    db.wikifolio_entfernen(request.form.get("id", ""))
    return redirect(url_for("seite_einstellungen", meldung="Entfernt.", ok=1))


@app.post("/aktion/einstellungen")
def aktion_einstellungen():
    takt = request.form.get("takt_minuten", "15")
    if takt in ("5", "15", "30", "60", "9999"):
        db.einstellung_setzen("takt_minuten", takt)
    db.einstellung_setzen("nur_handelszeiten",
                          "1" if request.form.get("nur_handelszeiten") else "0")
    return redirect(url_for("seite_einstellungen", meldung="Gespeichert.", ok=1))


@app.post("/aktion/pruefen")
def aktion_pruefen():
    # Nicht abrufen, solange das Anmeldefenster offen ist: der Abruf wuerde auf
    # den Browser warten und bis zu 10 Minuten haengen bleiben.
    if _login_laeuft.is_set():
        return jsonify({"ok": False,
                        "meldung": "Das Anmeldefenster ist offen — bitte erst dort anmelden."})
    erfolg, meldung, _ = alles_abrufen()
    return jsonify({"ok": erfolg, "meldung": meldung})


@app.post("/aktion/gesehen")
def aktion_gesehen():
    db.neue_als_gesehen()
    return jsonify({"ok": True})


# POST, damit die Herkunftspruefung greift: der Aufruf loest eine echte
# Anfrage an wikifolio aus und darf nicht von fremden Seiten kommen.
@app.post("/aktion/anmeldestatus")
def aktion_anmeldestatus():
    if _login_laeuft.is_set():
        return jsonify({"angemeldet": False, "meldung": "Anmeldefenster ist offen…",
                        "laeuft": True})
    jetzt = time.monotonic()
    if jetzt - _status_zwischenspeicher["stand"] > STATUS_GUELTIG_SEK:
        _status_zwischenspeicher["wert"] = wf.angemeldet(_pruef_id())
        _status_zwischenspeicher["stand"] = jetzt
    ja, grund = _status_zwischenspeicher["wert"]
    return jsonify({"angemeldet": ja, "meldung": grund, "laeuft": False})


@app.post("/aktion/anmelden")
def aktion_anmelden():
    """
    Oeffnet das Browserfenster zur Anmeldung. Der Nutzer tippt selbst —
    hier werden weder E-Mail noch Passwort verarbeitet oder gespeichert.
    """
    if _login_laeuft.is_set():
        return jsonify({"ok": False, "meldung": "Das Anmeldefenster ist schon offen."})

    def arbeit():
        try:
            geschafft = wf.login_fenster_oeffnen(pruef_id=_pruef_id())
            _status_zwischenspeicher["stand"] = 0.0     # Status neu bewerten lassen
            if geschafft:
                _login_laeuft.clear()                   # erst freigeben, dann abrufen
                alles_abrufen()
        except Exception:
            log.exception("Anmeldung fehlgeschlagen")
        finally:
            _login_laeuft.clear()

    _login_laeuft.set()          # vor dem Start setzen, sonst zwei Fenster moeglich
    threading.Thread(target=arbeit, daemon=True).start()
    return jsonify({"ok": True, "meldung": "Fenster wird geoeffnet — bitte dort anmelden."})


@app.get("/gesundheit")
def gesundheit():
    return jsonify({"ok": True, "wikifolios": len(db.wikifolios())})


# ------------------------------------------------------------------ Format

@app.template_filter("zeit")
def _zeit(wert) -> str:
    if not wert:
        return "—"
    text = str(wert).replace("Z", "+00:00")
    try:
        zeitpunkt = datetime.fromisoformat(text)
    except ValueError:
        return str(wert)[:16].replace("T", " ")
    if zeitpunkt.tzinfo is None:
        zeitpunkt = zeitpunkt.replace(tzinfo=timezone.utc)
    return zeitpunkt.astimezone().strftime("%d.%m. %H:%M")


@app.template_filter("zahl")
def _zahl(wert, stellen: int = 2) -> str:
    if wert is None or wert == "":
        return "—"
    try:
        text = f"{float(wert):,.{stellen}f}"
    except (TypeError, ValueError):
        return str(wert)
    return text.replace(",", "#").replace(".", ",").replace("#", ".")


@app.template_filter("prozent")
def _prozent(wert) -> str:
    return "—" if wert is None else f"{_zahl(wert, 1)} %"


def start_server() -> None:
    db.einrichten()
    threading.Thread(target=_wecker, daemon=True).start()
    print(f"wikifolio-Tracker laeuft:  http://localhost:{PORT}")
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)


if __name__ == "__main__":
    start_server()
