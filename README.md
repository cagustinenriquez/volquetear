# Volquetear

## Goal
A web app (PWA) to mark street dumpsters (*volquetes*) on a map, so other people can find them
and rescue materials (wood, metal, furniture) before they get hauled away.

Hypothesis the MVP must validate: **will people actually mark dumpsters?**

## MVP scope

### Mark a dumpster
- On app open, GPS is requested immediately (`watchPosition`) so the position is ready.
- Big **"Dumpster here"** button: saves the current position in one tap.
- Optional: tap the map manually, **only within a 200 m radius** of the user's position.
- If GPS accuracy is worse than ~30 m: show "refining location…" and disable the button.
- After marking: toast "Dumpster marked · hides in 7 days" + **Undo** option.
- The newly marked pin can be dragged to fix its position (within the radius).
- Offline: saved on the phone and sent when the connection comes back.

### View dumpsters
- Map centered on the user (blue dot + 200 m circle).
- Pin color by age:
  - 🟢 0–2 days: almost surely still there
  - 🟡 3–5 days: maybe
  - 🔴 6–7 days: probably gone
- After **7 days** the pin stops showing (filtered out, not deleted).
- Tap a pin: "Marked X days ago", distance, days-left bar and **"Directions"** button (opens Google Maps).

## Business rules
- `expires_at = created_at + 7 days`
- Only dumpsters with `expires_at > now()` are shown.
- 200 m check **on both frontend and backend** (haversine).
- All dates in UTC.

## Data model
```
dumpsters
  id          INTEGER PK
  lat         REAL
  lng         REAL
  created_at  TEXT (ISO 8601, UTC)
  expires_at  TEXT (ISO 8601, UTC)
```

## API
- `POST /api/dumpsters` → `{ lat, lng, user_lat, user_lng }`
  - 201: created · 400: invalid data · 422: outside the 200 m radius
- `GET /api/dumpsters?lat=&lng=&radius=2000` → active dumpsters in the area
  (includes `days` and `status`: green | yellow | red)

## Stack
- Backend: **Flask** (WSGI) + **SQLite**
- Frontend: HTML + JS + **Leaflet** + OpenStreetMap, served by Flask (same domain, no CORS)
- Hosting: **PythonAnywhere** (free plan) → https://volquetear.pythonanywhere.com
  - Renew the web app every month from the dashboard ("Run until 1 month from today")
  - Limits: 1 worker, 100 CPU seconds/day, 512 MB disk

## Structure
```
volquetear/
  domain.py       # pure rules: expiration, radius, color (no Flask, no DB)
  repository.py   # only DB access (SQLite today, Postgres tomorrow)
  app.py          # Flask endpoints: validate and delegate
  static/
    index.html    # PWA: map, GPS, button
```

## Out of MVP scope
- Photos and tags (wood, metal, furniture, rubble)
- Users / login
- "Still there" votes (extend `expires_at`) / "gone" votes
- Moderation and per-device/per-hour marking limits
- Location rounding for privacy
- Marketplace for rescued items

## Possible next steps
- Postgres + PostGIS (only `repository.py` changes)
- Move to FastAPI and another host if it grows