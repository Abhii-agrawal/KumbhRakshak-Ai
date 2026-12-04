# 🔱 KumbhRakshak AI: Crowd Safety, Public Health & Emergency Command Center

[![CI](https://github.com/Abhii-agrawal/KumbhRakshak-Ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhii-agrawal/KumbhRakshak-Ai/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Initiative**: Viksit Bharat Young Leaders Dialogue (VBYLD), *Hack for Social Cause* · Registration `HSC|UP|00330`
> **Theme**: Disaster Mitigation, Kumbh Mela & Health Service Delivery · **Venue**: Prayagraj Maha Kumbh (Triveni Sangam)

KumbhRakshak AI is a command-center dashboard for the Maha Kumbh Mela. It shows live
crowd density, fever and dehydration cases and Ganga water quality (BOD) for each
sector of the Mela grounds. It flags sectors that are close to a crush, and it
computes **green-corridor ambulance routes** that avoid congested sectors.

## What it does

| Capability | How |
| --- | --- |
| **Live sector telemetry** | Every sector's latest reading is stored and shown on a Leaflet map with KPI cards. Alert levels: `RED_ALERT` (>85% full) → `PURPLE_BIO_ALERT` (>25 fever cases) → `AMBER_WARNING` (>65% full) → `GREEN_SAFE`. |
| **Green-corridor dispatch** | Dijkstra over the sector road network. Roads touching a red sector cost +80 min and amber ones +12 min, so ambulances route around choke points. Every dispatch is logged. |
| **Incidents** | Operators raise, acknowledge and resolve incidents per sector. |
| **Lost & Found registry** | Missing-person reports are filed, searched and marked located or reunited. |
| **Public-address console** | Emergency announcements in 6 Indian languages, read aloud by the browser's speech engine. |
| **Operator accounts** | JWT sign-in with `viewer`, `operator` and `admin` roles. Viewers can read data but cannot dispatch or file reports. |

### What is simulated

Field hardware is not connected yet. Until it is, these parts are stand-ins:

- **Sector readings** come from a built-in simulator (`KR_SIMULATION_ENABLED=true`). Real sensors
  can replace it by posting to `POST /api/sector-readings`, which goes through the same code path.
  Then set `KR_SIMULATION_ENABLED=false`.
- **CCTV feeds**, the **"simulate injury"** toggle, the **facility directory** and the
  **Resources** tab are front-end demonstrations with fixed data. No video analysis runs.
- The **thermal gate scanner** card shows "feed not connected" until a scanner integration exists.

## Architecture

```
 Field sensors ──POST /api/sector-readings──┐
 (or built-in simulator, same code path)    │
                                            ▼
┌──────────────────────── FastAPI (backend/) ─────────────────────────┐
│ api/        auth · telemetry · dispatch · incidents · missing-persons│
│ services/   risk rules · Dijkstra routing · ingestion · simulator    │
│ models.py   SQLAlchemy 2 models  ──►  SQLite (default) / PostgreSQL   │
│ migrations/ Alembic, run automatically at startup                     │
│ main.py     security headers · request IDs · JSON logs · /health /ready│
│             serves the built dashboard from frontend/dist            │
└──────────────────────────────────────────────────────────────────────┘
                                            ▲ same origin, Bearer JWT
┌──────────────── React 18 + Vite + Tailwind + Leaflet (frontend/) ────┐
│ LoginScreen → CommandCenter: GIS map · KPIs · SOS/dispatch · Lost &   │
│ Found · announcements · health, analytics and resources tabs          │
└──────────────────────────────────────────────────────────────────────┘
```

## Quick start (local development)

Requirements: **Python 3.11+** and **Node 20+**.

```bash
# Backend
python -m venv venv
venv\Scripts\activate            # Windows  (Linux/macOS: source venv/bin/activate)
pip install -r requirements-dev.txt
uvicorn backend.main:app --reload --port 8000
```

```bash
# Frontend (second terminal) - hot reload on http://localhost:5173, API proxied to :8000
cd frontend
npm install
npm run dev
```

On Windows, `start_kumbhrakshak.bat` sets everything up and serves the built dashboard at
http://localhost:8000.

### First sign-in

When the database has no users, the server creates an admin account:

- username: `KR_ADMIN_USERNAME` (default `admin`)
- password: `KR_ADMIN_PASSWORD`. In **development only**, if this is unset, the password is
  `kumbh-dev-admin` and a warning is logged.

Create more accounts with `POST /api/users` (admin only), e.g. from the Swagger UI at `/docs`.

## Configuration

All settings are environment variables with the `KR_` prefix (or a `.env` file). See
[`.env.example`](.env.example).

| Variable | Default | Notes |
| --- | --- | --- |
| `KR_ENVIRONMENT` | `development` | `production` enforces a strong secret, hides `/docs`, sends HSTS |
| `KR_DATABASE_URL` | `sqlite:///data/kumbhrakshak.db` | e.g. `postgresql+psycopg://user:pass@host/db` |
| `KR_JWT_SECRET` | dev placeholder | **Required in production**, ≥32 chars |
| `KR_ADMIN_USERNAME` / `KR_ADMIN_PASSWORD` | `admin` / – | First admin, created only if no users exist |
| `KR_ACCESS_TOKEN_EXPIRE_MINUTES` | `480` | One shift |
| `KR_CORS_ORIGINS` | empty | Only needed if the dashboard is hosted on another origin |
| `KR_SIMULATION_ENABLED` | `true` | Turn off when real sensors are connected |
| `KR_READING_RETENTION_HOURS` | `24` | Older readings are pruned |
| `KR_LOGIN_RATE_LIMIT_PER_MINUTE` | `10` | Per client IP |
| `KR_LOG_JSON` | `false` | `true` in the Docker image |

## Deployment

The app ships as **one Docker image**: the React build is served by FastAPI.

```bash
cp .env.example .env      # set KR_JWT_SECRET and KR_ADMIN_PASSWORD
docker compose up --build -d
# → http://localhost:8000
```

- **Data** lives on the `app-data` volume (`/app/data`). Back it up, or use PostgreSQL:
  `docker compose --profile postgres up` (see the comments in `docker-compose.yml`).
- **Health checks**: `/health` (process up) and `/ready` (database reachable).
- **Render**: `render.yaml` deploys the Dockerfile with a persistent disk and a generated
  `KR_JWT_SECRET`. Set `KR_ADMIN_PASSWORD` in the dashboard. Persistent disks need a paid plan.
- Put the container behind **HTTPS** (a reverse proxy or the platform's TLS).
- Run **one instance** with one worker. The simulator and the login rate limiter live in the
  process, so scaling out needs real sensors (simulator off) and a shared rate limiter at the proxy.

## API overview

Interactive docs at `/docs` (development). Every route except login and the health checks
needs `Authorization: Bearer <token>`.

| Method & path | Role | Purpose |
| --- | --- | --- |
| `POST /api/auth/login` | – | `{username, password}` → access token |
| `GET /api/auth/me` | viewer | Current user |
| `GET/POST /api/users` | admin | List / create operator accounts |
| `GET /api/kumbh-live-telemetry` | viewer | All sectors + venue summary |
| `GET /api/sectors/{id}/readings?minutes=60` | viewer | Sector history |
| `POST /api/sector-readings` | operator | Ingest sensor readings (batch of up to 500) |
| `POST /api/dispatch-ambulance` | operator | `{incident_sector_id, incident_id?}` → green corridor |
| `GET /api/dispatches` | viewer | Dispatch log |
| `GET/POST /api/incidents`, `PATCH /api/incidents/{id}` | viewer / operator | Incident tracking |
| `GET/POST /api/missing-persons`, `PATCH /api/missing-persons/{id}` | viewer / operator | Lost & Found |
| `GET /health`, `GET /ready` | – | Liveness / readiness |

## Development

```bash
pytest                       # backend tests
ruff check backend tests     # lint (ruff format to auto-format)
cd frontend && npm test && npm run lint && npm run build
```

Schema changes: edit `backend/models.py`, then generate a migration:

```bash
python -c "from alembic import command; from backend.migrate import alembic_config; command.revision(alembic_config(), message='describe change', autogenerate=True)"
```

CI (`.github/workflows/ci.yml`) runs the backend and frontend checks, builds the Docker image
and smoke-tests it.

## Team ASTITVA (GLA University, Mathura)

| Name | Role |
| :--- | :--- |
| **Abhishek Kumar Agrawal** | Team Leader / Full-Stack & Systems Architect |
| **Adarsh Singh** | AI / Computer Vision Engineer |
| **Siddharth Singh** | Backend Systems & Graph Algorithms |

Licensed under the [MIT License](LICENSE).
