"""
Die lokale Datenbank (Datei tracker.db).

Sie merkt sich alle einmal gesehenen Trades dauerhaft. Das ist der eigentliche Wert
der App: wikifolio zeigt nur die juengste Vergangenheit, hier bleibt alles liegen.
"""
from __future__ import annotations

import hashlib
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DATENHEIM = Path.home() / "Library" / "Application Support" / "wikifolio-tracker"
DATENHEIM.mkdir(parents=True, exist_ok=True)
DATEI = DATENHEIM / "tracker.db"
_sperre = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS wikifolios (
    id           TEXT PRIMARY KEY,
    symbol       TEXT UNIQUE NOT NULL,
    name         TEXT NOT NULL,
    trader       TEXT DEFAULT '',
    hinzugefuegt TEXT NOT NULL,
    erstbefuellt INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS trades (
    fingerabdruck  TEXT PRIMARY KEY,
    wikifolio_id   TEXT NOT NULL,
    zeitpunkt      TEXT,
    richtung       TEXT,
    wertpapier     TEXT,
    isin           TEXT,
    stueck         REAL,
    kurs           REAL,
    anteil_danach  REAL,
    zuerst_gesehen TEXT NOT NULL,
    ist_neu        INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (wikifolio_id) REFERENCES wikifolios(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_trades_zeit ON trades(zeitpunkt DESC);
CREATE INDEX IF NOT EXISTS idx_trades_wf   ON trades(wikifolio_id);

CREATE TABLE IF NOT EXISTS positionen (
    wikifolio_id TEXT NOT NULL,
    nummer       INTEGER NOT NULL,
    name         TEXT NOT NULL,
    isin         TEXT DEFAULT '',
    anteil       REAL,
    stueck       REAL,
    kurs         REAL,
    gewinn       REAL,
    art          TEXT DEFAULT '',
    stand        TEXT NOT NULL,
    PRIMARY KEY (wikifolio_id, nummer),
    FOREIGN KEY (wikifolio_id) REFERENCES wikifolios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS kurse (
    wikifolio_id TEXT PRIMARY KEY,
    geld  REAL, brief REAL, waehrung TEXT, isin TEXT, stand TEXT,
    FOREIGN KEY (wikifolio_id) REFERENCES wikifolios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS einstellungen (
    schluessel TEXT PRIMARY KEY,
    wert       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS laeufe (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    zeitpunkt TEXT NOT NULL,
    erfolg    INTEGER NOT NULL,
    meldung   TEXT DEFAULT '',
    neue      INTEGER DEFAULT 0
);
"""

STANDARD_EINSTELLUNGEN = {"takt_minuten": "15", "nur_handelszeiten": "1"}


def jetzt() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def verbindung() -> sqlite3.Connection:
    v = sqlite3.connect(DATEI, timeout=20)
    v.row_factory = sqlite3.Row
    v.execute("PRAGMA foreign_keys = ON")
    return v


def einrichten() -> None:
    with _sperre, closing(verbindung()) as v, v:
        v.executescript(SCHEMA)
        _nachruesten(v)
        for schluessel, wert in STANDARD_EINSTELLUNGEN.items():
            v.execute("INSERT OR IGNORE INTO einstellungen VALUES (?, ?)", (schluessel, wert))


def _nachruesten(v: sqlite3.Connection) -> None:
    """
    Rüstet Spalten nach, die es in einer aelteren tracker.db noch nicht gibt.
    `CREATE TABLE IF NOT EXISTS` allein aendert bestehende Tabellen NICHT — ohne
    das hier wuerde die App auf einer alten Datenbank keine Trades mehr speichern.
    """
    spalten = {z["name"] for z in v.execute("PRAGMA table_info(wikifolios)").fetchall()}
    if spalten and "erstbefuellt" not in spalten:
        # DEFAULT 0 wie im SCHEMA — sonst gaelte auch jedes KUENFTIG hinzugefuegte
        # wikifolio sofort als befuellt und wuerde seine ganze Historie als "neu"
        # melden. Der vorhandene Altbestand wird einmalig hochgesetzt.
        v.execute("ALTER TABLE wikifolios ADD COLUMN erstbefuellt INTEGER NOT NULL DEFAULT 0")
        v.execute("UPDATE wikifolios SET erstbefuellt = 1")

    spalten = {z["name"] for z in v.execute("PRAGMA table_info(positionen)").fetchall()}
    if spalten and "nummer" not in spalten:
        # Der Schluessel der Tabelle hat sich geaendert; Positionen werden bei
        # jedem Abruf ohnehin komplett neu geschrieben, also einfach neu anlegen.
        v.execute("DROP TABLE positionen")
        v.executescript(SCHEMA)


# ------------------------------------------------------------ Einstellungen

def einstellung(schluessel: str, standard: str = "") -> str:
    with closing(verbindung()) as v:
        zeile = v.execute("SELECT wert FROM einstellungen WHERE schluessel = ?",
                          (schluessel,)).fetchone()
    return zeile["wert"] if zeile else standard


def einstellung_setzen(schluessel: str, wert: str) -> None:
    with _sperre, closing(verbindung()) as v, v:
        v.execute("INSERT INTO einstellungen VALUES (?, ?) "
                  "ON CONFLICT(schluessel) DO UPDATE SET wert = excluded.wert",
                  (schluessel, str(wert)))


# ------------------------------------------------------------ wikifolios

def wikifolios() -> list[dict]:
    with closing(verbindung()) as v:
        return [dict(z) for z in v.execute(
            "SELECT * FROM wikifolios ORDER BY name COLLATE NOCASE").fetchall()]


def wikifolio_merken(wf) -> None:
    with _sperre, closing(verbindung()) as v, v:
        v.execute(
            "INSERT INTO wikifolios (id, symbol, name, trader, hinzugefuegt) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET "
            "symbol = excluded.symbol, name = excluded.name, trader = excluded.trader",
            (wf.id, wf.symbol, wf.name, wf.trader, jetzt()))


def wikifolio_entfernen(wikifolio_id: str) -> None:
    with _sperre, closing(verbindung()) as v, v:
        v.execute("DELETE FROM wikifolios WHERE id = ?", (wikifolio_id,))
        v.execute("DELETE FROM trades WHERE wikifolio_id = ?", (wikifolio_id,))
        v.execute("DELETE FROM positionen WHERE wikifolio_id = ?", (wikifolio_id,))
        v.execute("DELETE FROM kurse WHERE wikifolio_id = ?", (wikifolio_id,))


# ------------------------------------------------------------ Trades

def _fingerabdruck(wikifolio_id: str, t: dict) -> str:
    """
    Eindeutige Kennung eines Trades. Falls wikifolio keine Id mitgibt, wird sie aus
    den Inhalten gebildet — sonst gilt derselbe Trade beim naechsten Abruf als neu.
    """
    kennung = (t.get("kennung") or "").strip()
    if kennung:
        roh = f"{wikifolio_id}|{kennung}"
    else:
        roh = "|".join(str(t.get(f) or "") for f in
                       ("zeitpunkt", "richtung", "wertpapier", "isin", "stueck", "kurs"))
        roh = f"{wikifolio_id}|{roh}"
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:32]


def trades_speichern(wikifolio_id: str, liste: list[dict]) -> int:
    """
    Legt neue Trades ab und meldet, wie viele davon vorher unbekannt waren.

    Beim allerersten erfolgreichen Abruf ist ALLES neu — das waere kein sinnvoller
    Alarm. Deshalb merkt sich die Spalte `erstbefuellt`, dass dieses wikifolio schon
    einmal befuellt wurde. Der Merker wird erst gesetzt, wenn wirklich Trades kamen;
    ein leerer erster Abruf (Netzfehler, Feldumbenennung) zaehlt nicht als Befuellung.
    """
    neu = 0
    if not liste:
        return 0
    with _sperre, closing(verbindung()) as v, v:
        zeile = v.execute("SELECT erstbefuellt FROM wikifolios WHERE id = ?",
                          (wikifolio_id,)).fetchone()
        if zeile is None:
            return 0        # wurde waehrend des Laufs entfernt — nichts einfuegen
        erstbefuellung = not zeile["erstbefuellt"]
        for t in liste:
            fa = _fingerabdruck(wikifolio_id, t)
            treffer = v.execute("SELECT 1 FROM trades WHERE fingerabdruck = ?", (fa,)).fetchone()
            if treffer:
                continue
            v.execute(
                "INSERT INTO trades (fingerabdruck, wikifolio_id, zeitpunkt, richtung, "
                "wertpapier, isin, stueck, kurs, anteil_danach, zuerst_gesehen, ist_neu) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (fa, wikifolio_id, t.get("zeitpunkt"), t.get("richtung"), t.get("wertpapier"),
                 t.get("isin"), t.get("stueck"), t.get("kurs"), t.get("anteil_danach"),
                 jetzt(), 0 if erstbefuellung else 1))
            neu += 1
        v.execute("UPDATE wikifolios SET erstbefuellt = 1 WHERE id = ?", (wikifolio_id,))
    return 0 if erstbefuellung else neu


def trades_lesen(wikifolio_id: str = "", richtung: str = "", suche: str = "",
                 tage: int = 30, grenze: int = 500) -> list[dict]:
    bedingungen, werte = [], []
    if wikifolio_id:
        bedingungen.append("t.wikifolio_id = ?")
        werte.append(wikifolio_id)
    if richtung in ("Kauf", "Verkauf"):
        bedingungen.append("t.richtung = ?")
        werte.append(richtung)
    if suche:
        bedingungen.append("(t.wertpapier LIKE ? OR t.isin LIKE ?)")
        werte += [f"%{suche}%", f"%{suche}%"]
    if tage and tage > 0:
        bedingungen.append(
            "COALESCE(NULLIF(t.zeitpunkt, ''), t.zuerst_gesehen) >= datetime('now', ?)")
        werte.append(f"-{int(tage)} days")
    wo = ("WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
    with closing(verbindung()) as v:
        return [dict(z) for z in v.execute(
            f"SELECT t.*, w.name AS wf_name, w.symbol AS wf_symbol "
            f"FROM trades t JOIN wikifolios w ON w.id = t.wikifolio_id {wo} "
            f"ORDER BY COALESCE(NULLIF(t.zeitpunkt, ''), t.zuerst_gesehen) DESC "
            f"LIMIT ?", (*werte, int(grenze))).fetchall()]


def neue_als_gesehen() -> None:
    with _sperre, closing(verbindung()) as v, v:
        v.execute("UPDATE trades SET ist_neu = 0 WHERE ist_neu = 1")


def zaehler() -> dict:
    with closing(verbindung()) as v:
        return {
            "wikifolios": v.execute("SELECT COUNT(*) n FROM wikifolios").fetchone()["n"],
            "neu": v.execute("SELECT COUNT(*) n FROM trades WHERE ist_neu = 1").fetchone()["n"],
            "woche": v.execute(
                "SELECT COUNT(*) n FROM trades WHERE "
                "COALESCE(NULLIF(zeitpunkt,''), zuerst_gesehen) >= datetime('now','-7 days')"
            ).fetchone()["n"],
            "letzter": v.execute(
                "SELECT COALESCE(NULLIF(zeitpunkt,''), zuerst_gesehen) z FROM trades "
                "ORDER BY z DESC LIMIT 1").fetchone(),
        }


def trades_pro_wikifolio(tage: int = 30) -> dict:
    with closing(verbindung()) as v:
        zeilen = v.execute(
            "SELECT wikifolio_id, COUNT(*) n FROM trades WHERE "
            "COALESCE(NULLIF(zeitpunkt,''), zuerst_gesehen) >= datetime('now', ?) "
            "GROUP BY wikifolio_id", (f"-{int(tage)} days",)).fetchall()
    return {z["wikifolio_id"]: z["n"] for z in zeilen}


# ------------------------------------------------------------ Positionen / Kurse

def positionen_speichern(wikifolio_id: str, liste: list[dict]) -> None:
    # Leere Liste = fast sicher eine Schnittstellen-Aenderung, nicht "alles verkauft"
    # (die Liquiditaet ist immer eine Position). Alten Stand lieber behalten.
    if not liste:
        return
    with _sperre, closing(verbindung()) as v, v:
        v.execute("DELETE FROM positionen WHERE wikifolio_id = ?", (wikifolio_id,))
        for nummer, p in enumerate(liste):
            v.execute(
                "INSERT OR REPLACE INTO positionen "
                "(wikifolio_id, nummer, name, isin, anteil, stueck, kurs, gewinn, art, stand) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (wikifolio_id, nummer, p.get("name") or "—", p.get("isin") or "", p.get("anteil"),
                 p.get("stueck"), p.get("kurs"), p.get("gewinn"), p.get("art") or "", jetzt()))


def positionen_lesen(wikifolio_id: str) -> list[dict]:
    with closing(verbindung()) as v:
        return [dict(z) for z in v.execute(
            "SELECT * FROM positionen WHERE wikifolio_id = ? "
            "ORDER BY anteil DESC NULLS LAST", (wikifolio_id,)).fetchall()]


def kurs_speichern(wikifolio_id: str, k: dict) -> None:
    with _sperre, closing(verbindung()) as v, v:
        v.execute("INSERT OR REPLACE INTO kurse VALUES (?,?,?,?,?,?)",
                  (wikifolio_id, k.get("geld"), k.get("brief"), k.get("waehrung"),
                   k.get("isin"), k.get("stand")))


def kurse_lesen() -> dict:
    with closing(verbindung()) as v:
        return {z["wikifolio_id"]: dict(z) for z in v.execute("SELECT * FROM kurse").fetchall()}


# ------------------------------------------------------------ Laufprotokoll

def lauf_merken(erfolg: bool, meldung: str = "", neue: int = 0) -> None:
    with _sperre, closing(verbindung()) as v, v:
        v.execute("INSERT INTO laeufe (zeitpunkt, erfolg, meldung, neue) VALUES (?,?,?,?)",
                  (jetzt(), 1 if erfolg else 0, meldung[:500], neue))
        v.execute("DELETE FROM laeufe WHERE id NOT IN "
                  "(SELECT id FROM laeufe ORDER BY id DESC LIMIT 200)")


def letzter_lauf() -> dict | None:
    with closing(verbindung()) as v:
        zeile = v.execute("SELECT * FROM laeufe ORDER BY id DESC LIMIT 1").fetchone()
    return dict(zeile) if zeile else None
