"""
Database-laag die zowel lokaal SQLite (voor snel testen, geen setup nodig)
als een gehoste Postgres-database (bv. Supabase, voor een echte live versie)
ondersteunt — zonder dat de rest van de applicatie hoeft te weten welke van de
twee actief is.

Hoe het kiest:
- Is de environment-variabele DATABASE_URL gezet (een Postgres-connectiestring,
  zoals Supabase die geeft)? -> gebruik Postgres.
- Zo niet -> gebruik een lokaal bestand `salon.db` (SQLite). Dit is de situatie
  wanneer je het gewoon lokaal start met `python3 main.py` zonder verdere
  configuratie.
"""

import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).parent
SQLITE_PATH = BASE_DIR / "salon.db"

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
IS_PG = bool(DATABASE_URL)

if IS_PG:
    import psycopg2
    import psycopg2.extras


def get_connection():
    """Open een nieuwe databaseverbinding (SQLite-bestand of Postgres)."""
    if IS_PG:
        conn = psycopg2.connect(DATABASE_URL, sslmode="require",
                                 cursor_factory=psycopg2.extras.RealDictCursor)
        return conn
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _translate(sql):
    """SQLite gebruikt '?' als placeholder, Postgres gebruikt '%s'."""
    return sql.replace("?", "%s") if IS_PG else sql


def execute(conn, sql, params=()):
    cur = conn.cursor()
    cur.execute(_translate(sql), params)
    return cur


def executemany(conn, sql, seq_of_params):
    cur = conn.cursor()
    cur.executemany(_translate(sql), seq_of_params)
    return cur


def insert_returning_id(conn, sql, params=()):
    """Voer een INSERT uit en geef het nieuwe id terug, ongeacht backend."""
    if IS_PG:
        if "returning" not in sql.lower():
            sql = sql.rstrip().rstrip(";") + " RETURNING id"
        cur = execute(conn, sql, params)
        row = cur.fetchone()
        conn.commit()
        return row["id"]
    cur = execute(conn, sql, params)
    conn.commit()
    return cur.lastrowid


# ---------------------------------------------------------------------------
# Schema (twee varianten: SQLite en Postgres — syntax verschilt licht)
# ---------------------------------------------------------------------------

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS stylists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS services (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    duration INTEGER NOT NULL,
    price REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    allergies TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    stylist_id TEXT NOT NULL REFERENCES stylists(id),
    service_id TEXT NOT NULL REFERENCES services(id),
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'booked',
    source TEXT NOT NULL,
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS treatment_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    appointment_id INTEGER REFERENCES appointments(id),
    stylist_id TEXT REFERENCES stylists(id),
    date TEXT NOT NULL,
    summary TEXT DEFAULT '',
    color_code TEXT DEFAULT '',
    clipper_size TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
"""

SCHEMA_PG = """
CREATE TABLE IF NOT EXISTS stylists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS services (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    duration INTEGER NOT NULL,
    price REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS clients (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    allergies TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS appointments (
    id SERIAL PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    stylist_id TEXT NOT NULL REFERENCES stylists(id),
    service_id TEXT NOT NULL REFERENCES services(id),
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'booked',
    source TEXT NOT NULL,
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS treatment_notes (
    id SERIAL PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    appointment_id INTEGER REFERENCES appointments(id),
    stylist_id TEXT REFERENCES stylists(id),
    date TEXT NOT NULL,
    summary TEXT DEFAULT '',
    color_code TEXT DEFAULT '',
    clipper_size TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def _tables_exist(conn):
    if IS_PG:
        cur = execute(conn, "SELECT to_regclass('public.stylists') AS t")
        row = cur.fetchone()
        return row["t"] is not None
    cur = execute(conn, "SELECT name FROM sqlite_master WHERE type='table' AND name='stylists'")
    return cur.fetchone() is not None


def init_db(seed_fn):
    """Maakt tabellen aan als ze nog niet bestaan, en vult de database met
    voorbeelddata bij de allereerste keer starten (lege database)."""
    was_fresh = not IS_PG and not SQLITE_PATH.exists()
    conn = get_connection()
    already_had_tables = _tables_exist(conn)
    conn.executescript(SCHEMA_SQLITE) if not IS_PG else _run_multi(conn, SCHEMA_PG)
    conn.commit()
    if not already_had_tables:
        seed_fn(conn)
        conn.commit()
    conn.close()


def _run_multi(conn, sql_block):
    cur = conn.cursor()
    for statement in sql_block.split(";"):
        statement = statement.strip()
        if statement:
            cur.execute(statement)
