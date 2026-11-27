# Daraja Webhook Lab

A local-first callback inspector for learning and testing Daraja-style webhook integrations. It captures JSON requests, stores a searchable inbox in SQLite, generates synthetic STK success/failure examples, and can replay a captured sample to an explicitly configured local receiver.

**No payment initiation. No transaction verification. No public replay targets.** Callback contents are untrusted test data.

## What is included

- FastAPI receiver at `POST /hooks/daraja` and manual capture at `POST /api/callbacks`
- Dark developer dashboard with history, JSON inspection, sample creation, copy, clear, and replay
- SQLite persistence with timestamps and request metadata
- Payload and JSON content-type limits; request headers are allowlisted
- Local-only replay guard with exact environment allowlist, no redirects, no proxy inheritance, short timeout
- Success and failure STK callback examples
- Pytest suite and OpenAPI docs at `/api/docs`

## Requirements

Windows with Git Bash, Python 3.11+, Git, and `uv`. Open the project folder in VS Code after setup.

## Start in Git Bash

From this project folder:

```bash
uv sync --extra dev
test -f .env || cp .env.example .env
uv run uvicorn webhook_lab.main:app --app-dir src --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. The interactive API reference is at <http://127.0.0.1:8000/api/docs>.

To test replay, run a separate local receiver in a second Git Bash terminal:

```bash
uv run uvicorn tests.receiver:app --host 127.0.0.1 --port 9000
```

Then select a callback and choose **Replay** in the dashboard. The replay destination must match `REPLAY_TARGETS` exactly and point to loopback. Add more local receiver URLs to `.env` as a comma-separated list, then restart the app.

## Send a callback with curl

```bash
curl -i http://127.0.0.1:8000/hooks/daraja \
  -H 'Content-Type: application/json' \
  --data-binary @sample_payloads/stk_success.json
```

Create sample callbacks from the dashboard using **Send sample**. Those examples use fabricated test identifiers and values.

## Improve the project

```bash
code .                         # open the current folder in VS Code
uv add package-name            # add an application dependency
uv add --dev package-name      # add a development dependency
uv sync --extra dev            # install the locked environment
uv run pytest                  # run the automated checks
uv run uvicorn webhook_lab.main:app --app-dir src --reload --host 127.0.0.1 --port 8000
git status                     # review your changes
git add README.md src tests    # stage chosen files
git commit -m "Describe the improvement"
```

`uv` creates and uses `.venv` automatically. You do not need to activate it manually.

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Local health check |
| `POST` | `/hooks/daraja` | Capture incoming callback JSON |
| `GET` | `/api/callbacks` | List recent captures |
| `GET` | `/api/callbacks/{id}` | Inspect one capture |
| `POST` | `/api/samples` | Save a synthetic `success` or `failure` sample |
| `POST` | `/api/callbacks/{id}/replay` | Send a stored payload to a configured local test receiver |
| `DELETE` | `/api/callbacks` | Clear local history |

## Project layout

```text
src/webhook_lab/       FastAPI application and SQLite store
src/webhook_lab/static Dashboard HTML, CSS, and JavaScript
sample_payloads/       Synthetic callback JSON fixtures
tests/                 Automated API and security-boundary tests
docs/                  Security notes and research decisions
```

See [Security notes](docs/SECURITY.md) before connecting a callback tunnel. Do not expose this learning tool as a public production webhook receiver.
