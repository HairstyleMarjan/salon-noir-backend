"""
Salon Noir — gedeelde boekingsagenda (prototype)
=================================================
Eén centrale database die zowel de publieke website-boekingsflow als het
interne baliescherm gebruiken. Een boeking (online of aan de balie) bezet een
tijdslot meteen voor iedereen; annuleren maakt het slot meteen weer vrij.
Daarnaast houdt de database per klant een behandelgeschiedenis bij
(allergieën, kleurcodes, tondeuse-standjes, opmerkingen) die de kapper kan
inzien en aanvullen.

Werkt zowel lokaal (SQLite, geen setup nodig) als met een echte gehoste
database (Postgres via Supabase) zodra de environment-variabele DATABASE_URL
gezet is — zie db.py en README.md.

Starten (lokaal, met SQLite):
    pip install -r requirements.txt
    python main.py
Dan naar:
    http://localhost:8000/boeken.html   (klant-boekingsflow)
    http://localhost:8000/balie.html    (intern personeelsscherm)
"""

import os
import datetime
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory, g

import db as dblayer

BASE_DIR = Path(__file__).parent

app = Flask(__name__, static_folder=None)

# ---------------------------------------------------------------------------
# Database helpers (verbinding per request, backend-agnostisch via db.py)
# ---------------------------------------------------------------------------

def get_db():
    if "db" not in g:
        g.db = dblayer.get_connection()
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def seed(conn):
    dblayer.executemany(
        conn,
        "INSERT INTO stylists (id, name, role) VALUES (?, ?, ?)",
        [
            ("sophie", "Sophie van der Berg", "Kleurspecialist"),
            ("daan", "Daan Willemsen", "Barbier & herenspecialist"),
            ("fleur", "Fleur de Groot", "Bruidskapsels & upstyling"),
        ],
    )
    dblayer.executemany(
        conn,
        "INSERT INTO services (id, name, duration, price) VALUES (?, ?, ?, ?)",
        [
            ("knip-dames", "Knippen dames", 45, 45),
            ("knip-heren", "Knippen heren", 30, 30),
            ("kleuren", "Kleuren", 90, 85),
            ("baard", "Baard trimmen", 20, 15),
            ("bruid", "Bruidskapsel", 60, 95),
            ("kids", "Kinderen knippen", 20, 20),
        ],
    )
    # Voorbeeldklant met historie, zodat de balie meteen iets te zien heeft
    client_id = dblayer.insert_returning_id(
        conn,
        "INSERT INTO clients (name, phone, email, allergies) VALUES (?, ?, ?, ?)",
        ("Anna de Vries", "0612345678", "anna@example.com", "Allergisch voor ammoniak-houdende kleurmiddelen"),
    )
    dblayer.execute(
        conn,
        "INSERT INTO treatment_notes (client_id, appointment_id, stylist_id, date, summary, color_code, clipper_size, created_at) "
        "VALUES (?, NULL, ?, ?, ?, ?, ?, ?)",
        (
            client_id,
            "sophie",
            "2026-06-02",
            "Balayage aangebracht, klant wil volgende keer iets warmer blond.",
            "Wella 8/3 + 9/36 (ammoniakvrije lijn i.v.m. allergie)",
            "",
            datetime.datetime.now().isoformat(),
        ),
    )


# ---------------------------------------------------------------------------
# Beschikbaarheid & openingstijden
# ---------------------------------------------------------------------------

OPENING_HOURS = {
    0: None,          # maandag = gesloten
    1: (9, 18),        # dinsdag
    2: (9, 18),        # woensdag
    3: (9, 20),        # donderdag
    4: (9, 20),        # vrijdag
    5: (9, 17),        # zaterdag
    6: None,           # zondag = gesloten
}


def slot_interval_for_duration(duration):
    if duration <= 30:
        return 30
    if duration <= 60:
        return 45
    return 60


def generate_day_slots(date_str, duration):
    date_obj = datetime.date.fromisoformat(date_str)
    hours = OPENING_HOURS.get(date_obj.weekday())
    if hours is None:
        return []
    open_h, close_h = hours
    interval = slot_interval_for_duration(duration)
    slots = []
    h = open_h
    m = 0
    while h < close_h:
        slots.append(f"{h:02d}:{m:02d}")
        m += interval
        while m >= 60:
            m -= 60
            h += 1
    return [s for s in slots if s < f"{close_h:02d}:00"]


def booked_slots(conn, date_str, stylist_id=None):
    q = "SELECT stylist_id, time FROM appointments WHERE date = ? AND status = 'booked'"
    params = [date_str]
    if stylist_id:
        q += " AND stylist_id = ?"
        params.append(stylist_id)
    return dblayer.execute(conn, q, params).fetchall()


def all_stylist_ids(conn):
    return [r["id"] for r in dblayer.execute(conn, "SELECT id FROM stylists").fetchall()]


# ---------------------------------------------------------------------------
# Routes: static frontend
# ---------------------------------------------------------------------------

@app.route("/")
def root():
    return send_from_directory(BASE_DIR, "boeken.html")


@app.route("/boeken.html")
def boeken_page():
    return send_from_directory(BASE_DIR, "boeken.html")


@app.route("/balie.html")
def balie_page():
    return send_from_directory(BASE_DIR, "balie.html")


# ---------------------------------------------------------------------------
# Routes: API
# ---------------------------------------------------------------------------

@app.route("/api/services")
def api_services():
    conn = get_db()
    rows = dblayer.execute(conn, "SELECT * FROM services").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/stylists")
def api_stylists():
    conn = get_db()
    rows = dblayer.execute(conn, "SELECT * FROM stylists").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/availability")
def api_availability():
    """
    Query params: service_id (verplicht), date (YYYY-MM-DD, verplicht),
    stylist_id (optioneel — 'geen' of leeg = eerste beschikbare kapper).
    """
    conn = get_db()
    service_id = request.args.get("service_id")
    date_str = request.args.get("date")
    stylist_id = request.args.get("stylist_id") or None
    if stylist_id == "geen":
        stylist_id = None

    service = dblayer.execute(conn, "SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
    if not service or not date_str:
        return jsonify({"error": "service_id en date zijn verplicht"}), 400

    slots = generate_day_slots(date_str, service["duration"])
    taken = booked_slots(conn, date_str, stylist_id)
    taken_by_time = {}
    for row in taken:
        taken_by_time.setdefault(row["time"], set()).add(row["stylist_id"])

    stylists = all_stylist_ids(conn)
    result = []
    for t in slots:
        occupied = taken_by_time.get(t, set())
        if stylist_id:
            available = stylist_id not in occupied
        else:
            available = len(occupied) < len(stylists)
        result.append({"time": t, "available": available})
    return jsonify({"date": date_str, "service_id": service_id, "slots": result})


@app.route("/api/clients/search")
def api_clients_search():
    conn = get_db()
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify([])
    like = f"%{q}%"
    rows = dblayer.execute(
        conn,
        "SELECT * FROM clients WHERE name LIKE ? OR phone LIKE ? OR email LIKE ? LIMIT 10",
        (like, like, like),
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/clients/<int:client_id>")
def api_client_detail(client_id):
    conn = get_db()
    client = dblayer.execute(conn, "SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
    if not client:
        return jsonify({"error": "niet gevonden"}), 404
    notes = dblayer.execute(
        conn,
        "SELECT tn.*, s.name AS stylist_name FROM treatment_notes tn "
        "LEFT JOIN stylists s ON s.id = tn.stylist_id "
        "WHERE tn.client_id = ? ORDER BY tn.date DESC, tn.id DESC",
        (client_id,),
    ).fetchall()
    appts = dblayer.execute(
        conn,
        "SELECT a.*, sv.name AS service_name, st.name AS stylist_name FROM appointments a "
        "LEFT JOIN services sv ON sv.id = a.service_id "
        "LEFT JOIN stylists st ON st.id = a.stylist_id "
        "WHERE a.client_id = ? ORDER BY a.date DESC, a.time DESC",
        (client_id,),
    ).fetchall()
    return jsonify({
        "client": dict(client),
        "history": [dict(n) for n in notes],
        "appointments": [dict(a) for a in appts],
    })


@app.route("/api/clients/<int:client_id>", methods=["PATCH"])
def api_client_update(client_id):
    conn = get_db()
    data = request.get_json(force=True)
    allergies = data.get("allergies")
    if allergies is not None:
        dblayer.execute(conn, "UPDATE clients SET allergies = ? WHERE id = ?", (allergies, client_id))
        conn.commit()
    row = dblayer.execute(conn, "SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
    return jsonify(dict(row))


@app.route("/api/clients/<int:client_id>/notes", methods=["POST"])
def api_add_note(client_id):
    conn = get_db()
    data = request.get_json(force=True)
    now = datetime.datetime.now().isoformat()
    dblayer.execute(
        conn,
        "INSERT INTO treatment_notes (client_id, appointment_id, stylist_id, date, summary, color_code, clipper_size, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            client_id,
            data.get("appointment_id"),
            data.get("stylist_id"),
            data.get("date", datetime.date.today().isoformat()),
            data.get("summary", ""),
            data.get("color_code", ""),
            data.get("clipper_size", ""),
            now,
        ),
    )
    conn.commit()
    return jsonify({"ok": True})


def find_or_create_client(conn, name, phone, email, allergies=""):
    row = None
    if phone:
        row = dblayer.execute(conn, "SELECT * FROM clients WHERE phone = ?", (phone,)).fetchone()
    if not row and email:
        row = dblayer.execute(conn, "SELECT * FROM clients WHERE email = ?", (email,)).fetchone()
    if row:
        return row["id"]
    return dblayer.insert_returning_id(
        conn,
        "INSERT INTO clients (name, phone, email, allergies) VALUES (?, ?, ?, ?)",
        (name, phone, email, allergies),
    )


@app.route("/api/appointments", methods=["GET"])
def api_appointments_list():
    conn = get_db()
    date_str = request.args.get("date", datetime.date.today().isoformat())
    rows = dblayer.execute(
        conn,
        "SELECT a.*, sv.name AS service_name, sv.duration AS service_duration, "
        "st.name AS stylist_name, c.name AS client_name, c.phone AS client_phone, "
        "c.allergies AS client_allergies "
        "FROM appointments a "
        "LEFT JOIN services sv ON sv.id = a.service_id "
        "LEFT JOIN stylists st ON st.id = a.stylist_id "
        "LEFT JOIN clients c ON c.id = a.client_id "
        "WHERE a.date = ? ORDER BY a.time ASC",
        (date_str,),
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/appointments", methods=["POST"])
def api_appointments_create():
    conn = get_db()
    data = request.get_json(force=True)

    required = ["service_id", "date", "time", "name", "phone", "source"]
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Ontbrekende velden: {', '.join(missing)}"}), 400

    service = dblayer.execute(conn, "SELECT * FROM services WHERE id = ?", (data["service_id"],)).fetchone()
    if not service:
        return jsonify({"error": "Onbekende dienst"}), 400

    stylist_id = data.get("stylist_id") or None
    if stylist_id == "geen":
        stylist_id = None

    taken_rows = dblayer.execute(
        conn,
        "SELECT stylist_id FROM appointments WHERE date = ? AND time = ? AND status = 'booked'",
        (data["date"], data["time"]),
    ).fetchall()
    taken_ids = {r["stylist_id"] for r in taken_rows}

    if stylist_id:
        if stylist_id in taken_ids:
            return jsonify({"error": "Dit tijdslot is net door iemand anders geboekt voor deze kapper."}), 409
        chosen_stylist = stylist_id
    else:
        free = [s for s in all_stylist_ids(conn) if s not in taken_ids]
        if not free:
            return jsonify({"error": "Dit tijdslot is net volledig volgeboekt."}), 409
        chosen_stylist = free[0]

    client_id = find_or_create_client(
        conn, data["name"], data["phone"], data.get("email", ""), data.get("allergies", "")
    )

    now = datetime.datetime.now().isoformat()
    new_id = dblayer.insert_returning_id(
        conn,
        "INSERT INTO appointments (client_id, stylist_id, service_id, date, time, status, source, note, created_at) "
        "VALUES (?, ?, ?, ?, ?, 'booked', ?, ?, ?)",
        (client_id, chosen_stylist, data["service_id"], data["date"], data["time"], data["source"], data.get("note", ""), now),
    )

    stylist_row = dblayer.execute(conn, "SELECT * FROM stylists WHERE id = ?", (chosen_stylist,)).fetchone()
    history = dblayer.execute(
        conn, "SELECT * FROM treatment_notes WHERE client_id = ? ORDER BY date DESC LIMIT 5", (client_id,)
    ).fetchall()

    return jsonify({
        "id": new_id,
        "client_id": client_id,
        "stylist": dict(stylist_row),
        "service": dict(service),
        "date": data["date"],
        "time": data["time"],
        "client_history": [dict(h) for h in history],
    }), 201


@app.route("/api/appointments/<int:appt_id>/cancel", methods=["PATCH"])
def api_appointments_cancel(appt_id):
    conn = get_db()
    data = request.get_json(silent=True) or {}
    reason = data.get("reason", "")
    row = dblayer.execute(conn, "SELECT * FROM appointments WHERE id = ?", (appt_id,)).fetchone()
    if not row:
        return jsonify({"error": "niet gevonden"}), 404
    dblayer.execute(
        conn,
        "UPDATE appointments SET status = 'cancelled', note = ? WHERE id = ?",
        (f"Geannuleerd: {reason}".strip(), appt_id),
    )
    conn.commit()
    return jsonify({"ok": True, "freed_date": row["date"], "freed_time": row["time"]})


@app.route("/health")
def health():
    return jsonify({"ok": True, "backend": "postgres" if dblayer.IS_PG else "sqlite"})


if __name__ == "__main__":
    dblayer.init_db(seed)
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port, debug=False)
else:
    # Wanneer gestart via gunicorn (productie/hosting) wordt dit blok gebruikt
    # in plaats van __main__, dus initialiseren we de database ook hier.
    dblayer.init_db(seed)
