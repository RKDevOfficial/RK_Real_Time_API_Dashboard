# RK Real-Time API Dashboard

A local, single-operator API observability workspace built with FastAPI, asyncio, HTTPX, SQLite and vanilla HTML/CSS/JavaScript.

## Features
- Add up to 30 HTTP(S) GET endpoints, pause/resume or remove them.
- Concurrent monitoring (five requests maximum), 8-second overall request deadline, 15-second delay between completed cycles.
- WebSocket snapshots every two seconds; automatic browser reconnect.
- HTTP status, time to response headers, recent availability (last 100 checks per endpoint), mean successful latency and 30-check charts.
- Local demo endpoints (healthy, slow, unavailable), CSV export, themes, responsive layout and OpenAPI docs.
- SQLite retains up to 2,000 checks per endpoint. Deleting an endpoint also deletes its history.

## Windows setup
Requires Python 3.11+ and PowerShell. From the project root:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5017. Select **Add demo endpoints**, then **Run checks now**. API documentation: http://127.0.0.1:5017/docs.

## Tests
```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

## Design and limitations
This is a local tool, not a public monitoring service. The server binds to loopback, checks Host and browser mutation origins, and does not follow HTTP redirects. The operator can configure URLs reachable by the computer, including private network services; do not expose this app publicly or to untrusted operators. Only monitor services you own or have permission to check. No authentication, custom headers, secret storage or external notifications. URLs and results are stored locally in `data/monitor.sqlite3`; never put API tokens in URLs. GET must be safe and idempotent on monitored endpoints. Only HTTP 2xx counts as healthy. Availability is a recent sample estimate, not a guaranteed SLA. Header latency excludes response body transfer. Scheduled checks require the app to keep running. There is no production multi-worker coordination.

Developed for the RK professional project series — Project 17.
