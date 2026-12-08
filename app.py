"""Flask app: validate input, apply domain rules, delegate to the repository."""

import os

from flask import Flask, jsonify, request, send_from_directory

import domain
import repository

# Absolute paths: PythonAnywhere runs the app from a different working dir.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DB_PATH = os.environ.get("VOLQUETEAR_DB", os.path.join(BASE_DIR, "volquetear.db"))

DEFAULT_SEARCH_RADIUS_M = 2000
MAX_SEARCH_RADIUS_M = 10_000  # keeps queries cheap (free plan CPU limit)

app = Flask(__name__, static_folder=STATIC_DIR)
app.config["MAX_CONTENT_LENGTH"] = 1024  # requests are tiny; reject big bodies

repository.init_db(DB_PATH)  # safe to run on every start


def _error(status, message):
    return jsonify({"error": message}), status


def _serialize(row, now):
    """DB row -> API JSON, adding computed age and color."""
    created_at = domain.from_iso(row["created_at"])
    days = domain.age_in_days(created_at, now)
    return {
        "id": row["id"],
        "lat": row["lat"],
        "lng": row["lng"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "days": days,
        "status": domain.status_for_age(days),
    }


# --- Pages ------------------------------------------------------------------

@app.get("/")
def index():
    response = send_from_directory(STATIC_DIR, "index.html")
    response.headers["Cache-Control"] = "no-cache"  # always revalidate
    return response


@app.get("/sw.js")
def service_worker():
    # Served from the root so the service worker controls the whole site.
    response = send_from_directory(STATIC_DIR, "sw.js", mimetype="application/javascript")
    response.headers["Cache-Control"] = "no-cache"  # browser picks up new versions
    return response


# --- API --------------------------------------------------------------------

@app.post("/api/dumpsters")
def create_dumpster():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _error(400, "body must be a JSON object")

    try:
        lat = domain.parse_coordinate(data.get("lat"), "lat")
        lng = domain.parse_coordinate(data.get("lng"), "lng")
        user_lat = domain.parse_coordinate(data.get("user_lat"), "lat")
        user_lng = domain.parse_coordinate(data.get("user_lng"), "lng")
    except ValueError as exc:
        return _error(400, str(exc))

    # Same 200 m rule as the frontend: never trust the client alone.
    if not domain.is_within_radius(lat, lng, user_lat, user_lng):
        return _error(422, f"dumpster must be within {domain.MAX_MARK_DISTANCE_M} m of you")

    now = domain.utc_now()
    created_at = domain.to_iso(now)
    expires_at = domain.to_iso(domain.compute_expires_at(now))
    new_id = repository.save_dumpster(DB_PATH, lat, lng, created_at, expires_at)

    row = {"id": new_id, "lat": lat, "lng": lng,
           "created_at": created_at, "expires_at": expires_at}
    return jsonify(_serialize(row, now)), 201


@app.get("/api/dumpsters")
def list_dumpsters():
    try:
        lat = domain.parse_coordinate(request.args.get("lat"), "lat")
        lng = domain.parse_coordinate(request.args.get("lng"), "lng")
        radius = float(request.args.get("radius", DEFAULT_SEARCH_RADIUS_M))
    except ValueError as exc:
        return _error(400, str(exc))
    if not radius > 0:  # also rejects NaN
        return _error(400, "radius must be a positive number")
    radius = min(radius, MAX_SEARCH_RADIUS_M)

    now = domain.utc_now()
    min_lat, max_lat, min_lng, max_lng = domain.bounding_box(lat, lng, radius)
    rows = repository.list_active_in_bbox(
        DB_PATH, min_lat, max_lat, min_lng, max_lng, domain.to_iso(now)
    )
    # The box has corners; keep only what is really inside the circle.
    result = [
        _serialize(row, now)
        for row in rows
        if domain.is_within_radius(row["lat"], row["lng"], lat, lng, radius)
    ]
    return jsonify(result)


# WSGI servers (PythonAnywhere) look for a variable called "application".
application = app

if __name__ == "__main__":
    app.run(debug=True)
