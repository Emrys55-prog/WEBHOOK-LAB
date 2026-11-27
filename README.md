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
uv run uvicorn webhook_lab.main:app --app-dir src --reload --host 127.0.0.1 --port 8000 --no-access-log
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
uv run uvicorn webhook_lab.main:app --app-dir src --reload --host 127.0.0.1 --port 8000 --no-access-log
git status                     # review your changes
git add README.md src tests    # stage chosen files
git commit -m "Describe the improvement"
```

`uv` creates and uses `.venv` automatically. You do not need to activate it manually.

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Local health check |
| `POST` | `/hooks/daraja` | Capture manual/local callback JSON |
| `POST` | `/hooks/daraja/{sandbox|live}/{token}` | Capture callbacks using separate configured environment tokens |
| `GET` | `/api/daraja/sandbox/status` | Check whether sandbox STK settings are present |
| `POST` | `/api/daraja/sandbox/stk-push` | Send a sandbox-only STK Push request |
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

## Receiving callbacks from Daraja

The local route `POST /hooks/daraja` is for manual inspection. For callbacks sent by Safaricom, use the environment-specific routes below and set long, separate random tokens in `.env`:

- Sandbox: `https://YOUR-HTTPS-HOST/hooks/daraja/sandbox/YOUR_SANDBOX_TOKEN`
- Live: `https://YOUR-HTTPS-HOST/hooks/daraja/live/YOUR_LIVE_TOKEN`

Configure the matching URL in the Daraja API request or callback URL registration flow. Safaricom must be able to reach the HTTPS host; `127.0.0.1` is not publicly reachable. The dashboard labels these records `daraja:sandbox` or `daraja:live`.

**Important:** This captures and stores callback payloads; it does not prove that a payment is genuine. Treat live callback results as unverified unless your authorized integration checks transaction status independently. Do not expose the dashboard or `/api` controls publicly. The token is part of the callback URL, so disable request path logging at the public reverse proxy/server and keep the URL private. No live payment requests are sent by this callback receiver.
## Start a sandbox STK Push

Get sandbox credentials and test instructions from the [Safaricom Daraja portal](https://developer.safaricom.co.ke/). Set `SANDBOX_CONSUMER_KEY`, `SANDBOX_CONSUMER_SECRET`, `SANDBOX_SHORTCODE`, and `SANDBOX_PASSKEY` in your private `.env`. Set `SANDBOX_CALLBACK_BASE_URL` to a public HTTPS tunnel or hosted domain, and set `SANDBOX_CALLBACK_TOKEN` to a random token at least 32 characters long. The dashboard sends requests only to the fixed Daraja sandbox host and limits test amounts to KES 5,000.

The browser form does not have access to credentials. Sandbox callback URL: `https://YOUR-HTTPS-HOST/hooks/daraja/sandbox/YOUR_SANDBOX_TOKEN`. For local testing, start Uvicorn without access logging so the secret callback path is not written to request logs:

```bash
uv run uvicorn webhook_lab.main:app --app-dir src --reload --host 127.0.0.1 --port 8000 --no-access-log --no-access-log
```

This starter deliberately does not send live STK Push requests. It can receive live callback payloads at the separate live route, but those are unverified and must not be used as payment confirmation without reconciliation through an authorized production integration.

## Configure from the dashboard

Open the **Daraja settings** section and enter your sandbox credentials, callback tokens, HTTPS callback base URL, and local replay target. The app saves these values in the private `.env` file inside this project; secret values are not returned to the browser. On startup, copy the one-time settings key printed in the app terminal into the settings form. Live payment initiation remains disabled; the live token only enables receiving live callback payloads.
