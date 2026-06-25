# CollabBoard — real-time collaborative kanban

A horizontally-scalable real-time collaboration platform: multiple users edit the
same kanban board simultaneously and see each other's cards, moves and **live
cursors** with sub-100ms latency. Built to demonstrate WebSocket fan-out across
workers via Redis pub/sub.

**Live demo (simulated multi-user):** https://alphcoder.github.io/realtime-collab/

![CollabBoard](docs/preview.png)

## Why it's interesting

The hard part of real-time collaboration isn't the UI — it's making it work when
you run **more than one backend process**. A naive in-memory WebSocket server
breaks the moment a load balancer puts two users on different workers: their
edits never reach each other.

CollabBoard solves this with a **Redis pub/sub bus**. Every mutation is:

1. persisted to the board's state (authoritative `version` counter),
2. published to a per-board Redis channel,
3. rebroadcast by *every* worker to its locally-connected clients.

Add more `uvicorn` workers behind a load balancer and collaboration keeps working
— the bus is the synchronization backbone.

## Architecture

```
                 ┌─────────── Redis ───────────┐
                 │  board:{id}:events (pub/sub) │
                 │  board:{id}      (state)     │
                 └───▲────────────────────┬─────┘
         publish     │                    │  subscribe + state
                 ┌───┴──────┐        ┌────▼─────┐
   WS clients ──▶│ worker A │        │ worker B │◀── WS clients
                 └──────────┘        └──────────┘
```

- **FastAPI** — REST (`/api/boards`) + WebSocket (`/ws/{board_id}`)
- **Redis** — pub/sub fan-out across workers + board persistence
- **ConnectionManager** — per-board WebSocket registry + presence
- **React + Vite** — board UI, drag-and-drop, live cursors, auto-reconnect

If Redis is absent the app falls back to in-process broadcasting, so a single
worker runs with zero dependencies for local development.

## Realtime protocol

| Direction | Event | Payload |
|-----------|-------|---------|
| C→S | `card_create` | `{column_id, title, description}` |
| C→S | `card_move` | `{id, column_id, rank}` |
| C→S | `card_update` / `card_delete` | `{id, ...}` |
| C→S | `column_create` | `{title}` |
| C→S | `cursor` | `{x, y}` (ephemeral) |
| C→S | `ping` | — (presence heartbeat) |
| S→C | `sync` | full board snapshot + your identity |
| S→C | `presence` | roster of online users |
| S→C | `card_*` / `column_*` / `cursor` | rebroadcast mutations |

Cards use **fractional ranks** so a card can be inserted between two others
without renumbering the whole column.

## Run locally

### Everything via Docker
```bash
docker compose up --build
# frontend → http://localhost:8080   backend → http://localhost:8000
```

Open the app in two browser tabs (or share the URL) — edits and cursors sync live.

### Backend only (no Redis needed)
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload      # http://localhost:8000/health
pytest                             # run the store test suite
```

### Frontend dev server
```bash
cd frontend
npm install
npm run dev                        # http://localhost:5173  (proxies to :8000)
```

## Tech

`Python` · `FastAPI` · `WebSockets` · `Redis (pub/sub)` · `React` · `Vite` ·
`Docker Compose` · `pytest`

## Project layout

```
backend/
  app/
    main.py        # app wiring, Redis bootstrap, bus handler
    bus.py         # Redis pub/sub fan-out (the scaling backbone)
    manager.py     # WebSocket registry + presence
    store.py       # board persistence + mutations
    models.py      # Board / Column / Card / Event
    routers/       # REST (boards) + WebSocket (ws)
  tests/           # store mutation tests
frontend/
  src/
    ws.js          # useCollab hook: connection, reconcile, reconnect
    App.jsx        # board UI, drag-and-drop, cursors
docker-compose.yml
```
