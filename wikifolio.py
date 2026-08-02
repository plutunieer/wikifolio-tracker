"""
Der Draht zu wikifolio.com — holt Kurse, Portfolio und Trades.

Weg B (vom Nutzer freigegeben): Es wird KEIN Passwort gespeichert.
Stattdessen meldet sich der Nutzer EINMAL selbst in einem echten Browserfenster an
(login_fenster_oeffnen). Playwright legt die Sitzung in einem Profilordner ab.
Danach werden die Sitzungs-Kekse (Cookies) einmalig aus dem Profil geholt und
zwischengespeichert; die Abrufe laufen dann ohne Browser ueber die JSON-Schnittstelle,
die auch die Website benutzt.

Was ohne Anmeldung geht (geprueft 2026-07-24): Kurs + Kurschart.
Was eine Anmeldung braucht: Portfolio + Trades ("Authorization has been denied").

Der Profilordner liegt bewusst NICHT im Projektordner, sondern unter
~/Library/Application Support/wikifolio-tracker — sonst wuerde die gueltige
Sitzung bei aktivem iCloud-Sync von ~/Documents in die Cloud wandern.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import requests

HIER = Path(__file__).resolve().parent
DATENHEIM = Path.home() / "Library" / "Application Support" / "wikifolio-tracker"
PROFIL = DATENHEIM / "profile"      # Browser-Profil mit der gespeicherten Anmeldung
ROHDATEN = DATENHEIM / "rohdaten"   # letzte Antworten als .json, nur zur Fehlersuche

BASIS = "https://www.wikifolio.com"
SUCHE_API = "https://search-api.wikifolio.com/api/v1/search/autocomplete"
LAND, SPRACHE = "de", "de"
BROWSER_KENNUNG = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# Referenz-wikifolio nur fuer den Anmelde-Test, falls noch keines eingetragen ist.
# Das ist "wfcapitala" — ein oeffentlich erreichbares wikifolio.
PRUEF_WIKIFOLIO_ID = "93c1bfa2-5f58-4d4f-bab9-27973bcec3f8"

PAUSE_SEK = 1.5            # Sicherheitsabstand zwischen zwei Anfragen (Sperr-Risiko)
KEKSE_GUELTIG_SEK = 600    # so lange werden die Cookies aus dem Profil wiederverwendet

_letzte_anfrage = 0.0
_takt_sperre = threading.Lock()
_sitzung_sperre = threading.Lock()

# EINE Sperre fuer jeden Playwright-Start. Chromium sperrt das Profilverzeichnis —
# zwei gleichzeitige Starts auf demselben Profil zerstoeren die Anmeldung.
browser_sperre = threading.Lock()

_kekse: dict | None = None
_kekse_stand = 0.0


class WikifolioFehler(Exception):
    """wikifolio hat anders geantwortet als erwartet."""


class NichtAngemeldet(WikifolioFehler):
    """Sitzung fehlt oder ist abgelaufen — der Nutzer muss sich neu anmelden."""


@dataclass
class Wikifolio:
    id: str
    symbol: str
    name: str
    trader: str


# ---------------------------------------------------------------- Hilfsmittel

def _takt_halten() -> None:
    """Sorgt dafuer, dass zwischen zwei Anfragen mindestens PAUSE_SEK liegen."""
    global _letzte_anfrage
    with _takt_sperre:
        wartezeit = PAUSE_SEK - (time.monotonic() - _letzte_anfrage)
        if wartezeit > 0:
            time.sleep(wartezeit)
        _letzte_anfrage = time.monotonic()


def _rohdaten_sichern(name: str, daten) -> None:
    """Legt die letzte Antwort als Datei ab. Hilft, wenn wikifolio Felder umbenennt."""
    try:
        ROHDATEN.mkdir(parents=True, exist_ok=True)
        pfad = ROHDATEN / f"{re.sub(r'[^a-zA-Z0-9_.-]', '_', name)}.json"
        pfad.write_text(json.dumps(daten, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass  # Fehlersuche-Hilfe darf den Betrieb nie stoeren


def _feld(quelle: dict, *namen, standard=None):
    """
    Holt den ersten vorhandenen Schluessel aus quelle — egal ob wikifolio ihn
    'buySell', 'orderType' oder 'type' nennt. Vergleich ohne Gross-/Kleinschreibung.
    """
    if not isinstance(quelle, dict):
        return standard
    klein = {str(k).lower(): v for k, v in quelle.items()}
    for n in namen:
        wert = klein.get(n.lower())
        if wert is not None:
            return wert
    return standard


def _erste_liste(daten, *namen) -> list:
    """
    Findet die eigentliche Liste in der Antwort (mal 'tradings', mal 'items', mal direkt).
    Wird nichts Passendes gefunden, gibt es eine leere Liste — bewusst KEIN Raten,
    sonst landen bei einer Schnittstellen-Aenderung Unsinnszeilen dauerhaft in der DB.
    """
    if isinstance(daten, list):
        return daten
    if isinstance(daten, dict):
        for n in namen:
            wert = _feld(daten, n)
            if isinstance(wert, list):
                return wert
    return []


def _als_zahl(wert):
    """Wandelt '1.234,56 €' oder 1234.56 in eine Zahl. Bei Unsinn: None."""
    if wert is None or isinstance(wert, bool):
        return None
    if isinstance(wert, (int, float)):
        return float(wert)
    text = str(wert).strip().replace(" ", "").replace("€", "").replace("%", "").strip()
    if not text:
        return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


# ---------------------------------------------------------------- Anmeldung

def _kekse_aus_profil() -> dict:
    """Holt die Cookies per Playwright aus dem Profil (headless, kein Fenster)."""
    from playwright.sync_api import sync_playwright

    if not PROFIL.exists():
        raise NichtAngemeldet("Noch nie angemeldet — bitte einmal anmelden.")
    with browser_sperre:
        with sync_playwright() as pw:
            browser = pw.chromium.launch_persistent_context(
                user_data_dir=str(PROFIL), headless=True, user_agent=BROWSER_KENNUNG)
            try:
                kekse = {c["name"]: c["value"] for c in browser.cookies(BASIS)}
            finally:
                browser.close()
    if not kekse:
        raise NichtAngemeldet("Keine Sitzung im Profil — bitte einmal anmelden.")
    return kekse


def _sitzung_bauen(kekse: dict) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": BROWSER_KENNUNG,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "de-DE,de;q=0.9",
        "Referer": f"{BASIS}/{SPRACHE}/{LAND}/home",
    })
    for name, wert in kekse.items():
        s.cookies.set(name, wert, domain="www.wikifolio.com")
    return s


def sitzung(neu_laden: bool = False) -> requests.Session:
    """
    Liefert eine Sitzung mit den Anmelde-Keksen. Die Kekse werden bis zu
    KEKSE_GUELTIG_SEK wiederverwendet, damit nicht bei jedem Aufruf ein
    kompletter Browser hochfaehrt.
    """
    global _kekse, _kekse_stand
    with _sitzung_sperre:
        veraltet = (time.monotonic() - _kekse_stand) > KEKSE_GUELTIG_SEK
        if neu_laden or _kekse is None or veraltet:
            _kekse = _kekse_aus_profil()
            _kekse_stand = time.monotonic()
        kekse = dict(_kekse)
    return _sitzung_bauen(kekse)


def kekse_uebernehmen(kekse: dict) -> None:
    """Uebernimmt frische Kekse (nach erfolgreicher Anmeldung), ohne Browser-Neustart."""
    global _kekse, _kekse_stand
    with _sitzung_sperre:
        _kekse = dict(kekse)
        _kekse_stand = time.monotonic()


def _anmeldung_testen(kekse: dict, pruef_id: str = "") -> bool:
    """
    Echter Test: Ein geschuetzter Endpunkt wird abgefragt. Nur 200 zaehlt.
    Nicht an Cookie-NAMEN erkennen — wikifolio setzt Sitzungs-Kekse schon vor
    dem Login, das Fenster wuerde sonst zugehen, waehrend der Nutzer noch tippt.
    """
    wid = pruef_id or PRUEF_WIKIFOLIO_ID
    try:
        _takt_halten()
        antwort = _sitzung_bauen(kekse).get(
            f"{BASIS}/api/wikifolio/{wid}/tradehistory",
            params={"country": LAND, "language": SPRACHE, "page": 0, "pageSize": 1},
            timeout=20, allow_redirects=False)
    except requests.RequestException:
        return False
    return antwort.status_code == 200


# Schlichte Anmeldeseite von wikifolio. Bewusst NICHT die Startseite: dort liegt
# ein Cookie-Banner und ein Werbe-Fenster ueber dem Login, das Anmeldeformular ist
# gar nicht sichtbar (geprueft 2026-07-25). Diese Seite zeigt es direkt.
LOGIN_SEITE = f"{BASIS}/dynamic/{SPRACHE}/{LAND}/login/login"

# Der Hinweis, der oben in das Anmeldefenster gesetzt wird, damit klar ist, wozu
# das Fenster da ist. Die Seite bringt kein eigenes Aussehen mit. Wird als
# Start-Skript hinterlegt, damit er auch nach einem Tippfehler und dem erneuten
# Laden der Seite noch da ist — nur auf der Anmeldeseite, nicht danach.
LOGIN_HINWEIS = """
(() => {
  const einbauen = () => {
    if (!location.pathname.includes('/login')) return;
    if (document.getElementById('tracker-hinweis')) return;
    if (!document.body) return;
  const stil = document.createElement('style');
  stil.textContent = `
    body { font-family: -apple-system, "Helvetica Neue", Arial, sans-serif;
           max-width: 460px; margin: 0 auto; padding: 24px; color: #333; }
    h2 { font-size: 22px; margin: 8px 0 16px; }
    input[type=email], input[type=password], input[type=text] {
      width: 100%; padding: 11px 12px; margin-bottom: 10px; font-size: 15px;
      border: 1px solid #d8dade; border-radius: 6px; box-sizing: border-box; }
    button, input[type=submit] {
      background: #95C11F; color: #fff; border: 0; border-radius: 6px;
      padding: 11px 20px; font-size: 15px; font-weight: 600; cursor: pointer; }
    a { color: #7ea31a; }
    hr { border: 0; border-top: 1px solid #eceef0; margin: 22px 0; }
    #tracker-hinweis {
      background: #f6fbe9; border: 1px solid #cfe8a0; border-radius: 8px;
      padding: 14px 16px; margin-bottom: 20px; font-size: 14px; line-height: 1.5; }
    #tracker-hinweis b { display: block; font-size: 15px; margin-bottom: 4px; }`;
  document.head.appendChild(stil);
  const kasten = document.createElement('div');
  kasten.id = 'tracker-hinweis';
  kasten.innerHTML = '<b>Anmeldefenster des wikifolio-Trackers</b>' +
    'Melde dich hier mit deinem wikifolio-Konto an. Das Fenster schließt sich ' +
    'danach von selbst und die Trades werden geholt. Dein Passwort wird nicht gespeichert.';
    document.body.insertBefore(kasten, document.body.firstChild);
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', einbauen);
  } else {
    einbauen();
  }
})();
"""


def login_fenster_oeffnen(zeitlimit_sek: int = 600, pruef_id: str = "") -> bool:
    """
    Oeffnet ein echtes Browserfenster auf der wikifolio-Anmeldeseite.
    Der NUTZER tippt seine Daten selbst — hier wird nichts ausgefuellt.
    Kehrt zurueck, sobald die Anmeldung wirklich geprueft wurde oder das Fenster zugeht.
    """
    from playwright.sync_api import sync_playwright

    PROFIL.mkdir(parents=True, exist_ok=True)
    with browser_sperre:
        with sync_playwright() as pw:
            browser = pw.chromium.launch_persistent_context(
                user_data_dir=str(PROFIL), headless=False, user_agent=BROWSER_KENNUNG,
                viewport={"width": 1280, "height": 900})
            # Start-Skript: laeuft bei JEDEM Seitenaufbau im Fenster, also auch
            # nach einem Tippfehler und erneutem Laden.
            try:
                browser.add_init_script(LOGIN_HINWEIS)
            except Exception:
                pass

            seite = browser.pages[0] if browser.pages else browser.new_page()
            try:
                antwort = seite.goto(LOGIN_SEITE, timeout=60_000)
                # Ist der alte Endpunkt weg (404), wenigstens auf die Startseite
                # ausweichen — sonst starrt der Nutzer 10 Minuten auf eine Fehlerseite.
                if antwort is None or antwort.status >= 400:
                    seite.goto(f"{BASIS}/{SPRACHE}/{LAND}/home#login", timeout=60_000)
            except Exception:
                try:
                    browser.close()
                except Exception:
                    pass
                return False        # ohne geladene Seite hat das Warten keinen Sinn

            try:
                seite.evaluate(LOGIN_HINWEIS)      # fuer die bereits geladene Seite
            except Exception:
                pass

            angemeldet_ja, frische_kekse = False, {}
            letzte_kekse = None
            ende = time.monotonic() + zeitlimit_sek
            while time.monotonic() < ende:
                if not browser.pages:            # Nutzer hat das Fenster geschlossen
                    break
                try:
                    kekse = {c["name"]: c["value"] for c in browser.cookies(BASIS)}
                except Exception:
                    break
                # Nur nachfragen, wenn sich die Kekse geaendert haben. Sonst waeren
                # es bis zu 200 Anfragen pro Anmeldung — unnoetiges Sperr-Risiko.
                if kekse and kekse != letzte_kekse:
                    letzte_kekse = kekse
                    if _anmeldung_testen(kekse, pruef_id):
                        angemeldet_ja, frische_kekse = True, kekse
                        break
                time.sleep(3)

            try:
                browser.close()
            except Exception:
                pass

    if angemeldet_ja:
        kekse_uebernehmen(frische_kekse)
    return angemeldet_ja


def angemeldet(pruef_id: str = "") -> tuple[bool, str]:
    """Prueft mit einem echten Aufruf, ob die Sitzung noch gilt."""
    try:
        kekse = dict(_kekse) if _kekse else None
        if kekse is None:
            kekse = _kekse_aus_profil()
            kekse_uebernehmen(kekse)
    except NichtAngemeldet as f:
        return False, str(f)
    except Exception as f:
        return False, f"Sitzung nicht lesbar: {f}"

    if _anmeldung_testen(kekse, pruef_id):
        return True, "Angemeldet."
    return False, "Nicht angemeldet — bitte einmal bei wikifolio anmelden."


# ---------------------------------------------------------------- Abrufe

def _hole(pfad: str, *, mit_anmeldung: bool, params: dict | None = None, merken: str = ""):
    """Eine Anfrage an wikifolio, mit Takt-Bremse und klaren Fehlern."""
    p = {"country": LAND, "language": SPRACHE}
    p.update(params or {})
    _takt_halten()
    try:
        if mit_anmeldung:
            antwort = sitzung().get(f"{BASIS}{pfad}", params=p, timeout=25,
                                    allow_redirects=False)
        else:
            antwort = requests.get(f"{BASIS}{pfad}", params=p, timeout=25,
                                   allow_redirects=False,
                                   headers={"User-Agent": BROWSER_KENNUNG,
                                            "Accept": "application/json"})
    except requests.RequestException as f:
        raise WikifolioFehler(f"Keine Verbindung zu wikifolio: {f}") from f

    if antwort.status_code in (301, 302, 303, 307, 308):
        # Umleitung auf die Anmeldeseite = Sitzung weg.
        raise NichtAngemeldet("Sitzung abgelaufen — bitte neu anmelden.")
    if antwort.status_code in (401, 403):
        raise NichtAngemeldet("Sitzung abgelaufen — bitte neu anmelden.")
    if antwort.status_code == 404:
        raise WikifolioFehler("Bei wikifolio nicht gefunden.")
    if antwort.status_code == 429:
        raise WikifolioFehler("wikifolio bremst uns aus (zu viele Anfragen).")
    if not antwort.ok:
        raise WikifolioFehler(f"wikifolio antwortete mit {antwort.status_code}.")
    try:
        daten = antwort.json()
    except ValueError as f:
        raise WikifolioFehler("wikifolio hat keine Daten geliefert (evtl. abgemeldet).") from f
    if merken:
        _rohdaten_sichern(merken, daten)
    return daten


def _symbol_suchen(text: str) -> str:
    """
    Fragt die oeffentliche Such-API von wikifolio (dieselbe wie das Suchfeld der
    Website) und liefert das Symbol des besten Treffers. So funktionieren auch
    ISINs (z.B. DE000LS9EQQ9) und Namen — die gehoeren zum Zertifikat und stehen
    nie in der wikifolio-Adresse.
    """
    _takt_halten()
    try:
        antwort = requests.post(
            SUCHE_API, timeout=25,
            json={"fullText": text, "country": LAND, "language": SPRACHE,
                  "wikifoliosCount": 1},
            headers={"User-Agent": BROWSER_KENNUNG, "Origin": BASIS})
        daten = antwort.json() if antwort.ok else {}
    except (requests.RequestException, ValueError):
        daten = {}
    treffer = daten.get("wikifolios") if isinstance(daten, dict) else None
    if not (isinstance(treffer, list) and treffer and isinstance(treffer[0], dict)):
        return ""
    kennung = str(treffer[0].get("resourceIdentifier") or "")
    return kennung.strip().lower()


def wikifolio_finden(eingabe: str, schon_gesucht: bool = False) -> Wikifolio:
    """
    Macht aus einem Symbol, einem Link, einer ISIN oder einem Namen ein wikifolio
    mit Id und Namen. Liest dazu die oeffentliche Detailseite (kein Login noetig).
    `schon_gesucht` verhindert, dass die Such-Ausweichung sich im Kreis dreht.
    """
    text = (eingabe or "").strip()
    treffer = re.search(r"/w/([a-zA-Z0-9]+)", text)
    symbol = (treffer.group(1) if treffer else text).strip().lower()

    # ISINs (2 Buchstaben + 10 Zeichen) direkt ueber die Suche aufloesen — der
    # /w/-Aufruf unten wuerde damit immer 404 liefern.
    if not schon_gesucht and re.fullmatch(r"[a-z]{2}[a-z0-9]{9}[0-9]", symbol):
        gefunden = _symbol_suchen(symbol)
        if not gefunden:
            raise WikifolioFehler(
                f"Zu '{symbol.upper()}' hat die wikifolio-Suche nichts gefunden.")
        symbol, schon_gesucht = gefunden, True
    if not re.fullmatch(r"[a-z0-9]{3,20}", symbol):
        raise WikifolioFehler("Das sieht nicht nach einem wikifolio-Symbol aus.")

    _takt_halten()
    try:
        antwort = requests.get(f"{BASIS}/{SPRACHE}/{LAND}/w/{symbol}", timeout=25,
                               headers={"User-Agent": BROWSER_KENNUNG})
    except requests.RequestException as f:
        raise WikifolioFehler(f"Keine Verbindung zu wikifolio: {f}") from f
    if antwort.status_code == 404:
        # Kein Symbol? Vielleicht ein Name — EINMAL ueber die Suche probieren.
        if not schon_gesucht:
            gefunden = _symbol_suchen(symbol)
            if gefunden and gefunden != symbol:
                return wikifolio_finden(gefunden, schon_gesucht=True)
        raise WikifolioFehler(f"Es gibt kein wikifolio mit dem Symbol '{symbol}'.")
    if not antwort.ok:
        raise WikifolioFehler(f"wikifolio antwortete mit {antwort.status_code}.")

    treffer = re.search(
        r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
        antwort.text, re.S)
    if not treffer:
        raise WikifolioFehler("Die Seite von wikifolio sieht anders aus als erwartet.")
    try:
        daten = json.loads(treffer.group(1))["props"]["pageProps"]["data"]
    except (ValueError, KeyError) as f:
        raise WikifolioFehler("Die Daten von wikifolio konnten nicht gelesen werden.") from f

    w = daten.get("wikifolio") or {}
    t = daten.get("trader") or {}
    if not w.get("id"):
        raise WikifolioFehler("Kein wikifolio auf dieser Seite gefunden.")
    trader = (t.get("nickName") or t.get("companyName")
              or " ".join(x for x in (t.get("firstName"), t.get("lastName")) if x) or "")
    # Beide Werte landen spaeter in API-Pfaden — nur Erwartetes durchlassen.
    kennung = str(w["id"])
    if not re.fullmatch(r"[a-zA-Z0-9-]{8,40}", kennung):
        raise WikifolioFehler("Die Kennung von wikifolio sieht anders aus als erwartet.")
    seiten_symbol = str(w.get("symbol") or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9]{3,20}", seiten_symbol):
        seiten_symbol = symbol
    return Wikifolio(
        id=kennung,
        symbol=seiten_symbol,
        name=w.get("shortDescription") or w.get("fullName") or symbol,
        trader=trader.strip(),
    )


def kurs(wikifolio_id: str) -> dict:
    """Aktueller Kurs. Geht OHNE Anmeldung."""
    daten = _hole(f"/api/wikifolio/{wikifolio_id}/price", mit_anmeldung=False)
    return {
        "geld": _als_zahl(_feld(daten, "bid")),
        "brief": _als_zahl(_feld(daten, "ask")),
        "waehrung": _feld(daten, "currency", standard="EUR"),
        "stand": _feld(daten, "calculationDate", "validUntilDate"),
        "isin": _feld(daten, "isin"),
    }


def kursverlauf(wikifolio_id: str, zeitraum: str = "1m") -> dict:
    """Kurschart-Punkte. Geht OHNE Anmeldung."""
    daten = _hole(f"/api/chart/{wikifolio_id}/wikifolioindex", mit_anmeldung=False,
                  params={"timeRange": zeitraum})
    return {
        "zeiten": _feld(daten, "timestamps", standard=[]) or [],
        "werte": _feld(daten, "values", "prices", "quotations", standard=[]) or [],
    }


def _anteil_prozent(wert):
    """
    wikifolio liefert Anteile als Bruch (0.165 = 16,5 %) — die App rechnet in
    Prozent. Werte ueber 1 gelten als bereits umgerechnet und bleiben stehen.
    """
    zahl = _als_zahl(wert)
    if zahl is None:
        return None
    return zahl * 100 if abs(zahl) <= 1 else zahl


def portfolio(symbol: str) -> list[dict]:
    """
    Aktuelle Positionen. BRAUCHT Anmeldung.
    Achtung: dieser Endpunkt will das SYMBOL (z.B. 'wfumbrella') — mit der Id
    antwortet wikifolio 404 (live geprueft 2026-08-02).
    Antwort: {"groups": [{"type": ..., "items": [Positionen...]}]}.
    """
    daten = _hole(f"/api/wikifolio/{symbol}/portfolio", mit_anmeldung=True,
                  merken=f"portfolio_{symbol}")
    positionen = []
    for gruppe in _erste_liste(daten, "groups"):
        if not isinstance(gruppe, dict):
            continue
        for p in _erste_liste(gruppe, "items", "underlyings", "positions"):
            if not isinstance(p, dict):
                continue
            kauf = _als_zahl(_feld(p, "averagePurchasePrice"))
            kurs = _als_zahl(_feld(p, "mid", "close", "price", "currentPrice"))
            # Gewinn liefert wikifolio nicht mit — aus Kaufkurs und Kurs rechnen.
            gewinn = (kurs / kauf - 1) * 100 if kauf and kurs else None
            positionen.append({
                "name": _feld(p, "name", "securityName", "title", standard="—"),
                "isin": _feld(p, "isin", "securityIsin", standard="") or "",
                "anteil": _anteil_prozent(_feld(p, "percentage")),
                "stueck": _als_zahl(_feld(p, "quantity", "amount", "pieces")),
                "kurs": kurs,
                "gewinn": gewinn,
                "art": str(_feld(p, "underlyingType", "assetClass", standard="") or ""),
            })
    return positionen


def trades(wikifolio_id: str, seite: int = 0, pro_seite: int = 20) -> list[dict]:
    """
    Trades (Kaeufe/Verkaeufe) eines wikifolios. BRAUCHT Anmeldung.
    wikifolio zeigt Trades verzoegert — nicht in Echtzeit.
    Mehr als 20 pro Seite lehnt wikifolio mit 400 ab (live geprueft 2026-08-02).
    Antwort: {"tradeHistory": {"orders": [Trades...]}}; eine Stueckzahl gibt es
    dort nicht.
    """
    daten = _hole(f"/api/wikifolio/{wikifolio_id}/tradehistory", mit_anmeldung=True,
                  params={"page": seite, "pageSize": max(1, min(pro_seite, 20))},
                  merken=f"trades_{wikifolio_id}")
    kern = _feld(daten, "tradeHistory")
    if not isinstance(kern, dict):
        kern = daten
    ergebnis = []
    for t in _erste_liste(kern, "orders", "tradings", "trades", "items", "results"):
        if not isinstance(t, dict):
            continue
        ergebnis.append({
            "kennung": str(_feld(t, "id", "orderId", "tradeId", "guid", standard="") or ""),
            "zeitpunkt": _feld(t, "executionDate", "date", "tradeDate",
                               "executionTime", "orderDate", standard="") or "",
            "richtung": _richtung(t),
            "wertpapier": _feld(t, "name", "securityName", "underlyingName",
                                "title", standard="—"),
            "isin": _feld(t, "isin", "securityIsin", standard="") or "",
            "stueck": _als_zahl(_feld(t, "quantity", "amount", "pieces")),
            "kurs": _als_zahl(_feld(t, "executionPrice", "price", "rate")),
            "anteil_danach": _anteil_prozent(_feld(t, "weightage")),
        })
    return ergebnis


def _richtung(t: dict) -> str:
    """Macht aus den vielen moeglichen Feldern ein klares 'Kauf' oder 'Verkauf'."""
    wert = _feld(t, "orderType", "buySell", "type", "direction", "tradeType", "side")
    if isinstance(wert, bool):
        return "Kauf" if wert else "Verkauf"
    if isinstance(wert, (int, float)):
        return "Kauf" if int(wert) == 0 else "Verkauf"
    text = str(wert or "").strip().lower()
    if not text:
        return "?"
    # StopLoss/TakeProfit sind ausgeloeste Verkaeufe, enthalten aber weder buy noch sell.
    if any(x in text for x in ("sell", "verkauf", "short", "stoploss", "takeprofit")):
        return "Verkauf"
    if any(x in text for x in ("buy", "kauf", "long")) or text == "b":
        return "Kauf"
    return "?"
