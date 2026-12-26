# Daraja Webhook Lab

Webhook Lab is a local dashboard for developers who need to see and debug Daraja callbacks. It receives JSON, saves it in SQLite, and shows the payload and request details in the browser.

## The problem

An STK request can be accepted before its final result arrives. Safaricom sends the result later to the callback URL supplied by the integration. A developer running an app on `localhost` cannot normally receive requests from the public internet. Missing callbacks and unfamiliar payloads make debugging difficult.

## The solution

The lab provides a callback receiver, an inbox, sample events, local replay and an optional Cloudflare Quick Tunnel. The tunnel gives the callback listener a temporary public HTTPS address. The dashboard stays on your computer.

| Feature | Benefit |
| --- | --- |
| Callback inbox | Inspect result codes, IDs and metadata |
| SQLite history | Review earlier messages after restarting |
| Sample callbacks | Explore the dashboard without contacting Safaricom |
| Local replay | Test a configured local receiver with a saved payload |
| Sandbox STK form | Submit a sandbox request using your own Daraja settings |
| Separate callback routes | Keep sandbox and live captures labeled separately |

The lab does not initiate live payments or verify that a payment is genuine. Callback tokens protect the URL but do not authenticate Safaricom. Never use an unverified callback as proof of payment.

## Get the app on another Windows PC

1. On the computer that has the project, build a clean ZIP from Git Bash in the project folder.

   ```bash
   uv run --no-sync python scripts/package.py
   ```

2. Share `dist/Daraja-Webhook-Lab.zip` through a trusted channel. The ZIP excludes your private `.env`, database, virtual environment and Cloudflare executable. Review project files before sharing.
3. On the other PC, extract the ZIP to a folder such as `C:\Daraja-Webhook-Lab`. Do not run it from inside the ZIP.
4. Install uv in PowerShell or Windows Terminal.

   ```powershell
   winget install --id astral-sh.uv --exact
   ```

5. For public callbacks, install Cloudflare's tool as well.

   ```powershell
   winget install --id Cloudflare.cloudflared --exact
   ```

6. Reopen the terminal after installation. Double-click `start.cmd` in the extracted folder. The first run downloads Python and dependencies through uv, so internet access is needed.
7. Open <http://127.0.0.1:8080> in your browser. Enter your own Daraja sandbox credentials in **Daraja settings**. Use the settings key printed in the terminal and save.

The recipient needs their own authorized Daraja credentials. Do not send consumer secrets, passkeys, callback tokens or payment logs with the ZIP. The app creates a private `.env` on first start and stores local settings there.

Official setup references

- [uv installation](https://docs.astral.sh/uv/getting-started/installation/)
- [Cloudflare downloads](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)
- [Safaricom Daraja portal](https://developer.safaricom.co.ke/)

## Start with Git Bash

From the extracted project folder run

```bash
bash start.sh
```

Or run the steps individually

```bash
uv sync --locked --extra dev
test -f .env || cp .env.example .env
uv run --no-sync uvicorn webhook_lab.main:app --app-dir src --host 127.0.0.1 --port 8080 --no-access-log
```

Keep the terminal open. Stop the app with `Ctrl+C`. The dashboard is at <http://127.0.0.1:8080> and API docs are at <http://127.0.0.1:8080/api/docs>.

## Receive a sandbox callback

1. Save your sandbox credentials and generate a sandbox callback token in **Daraja settings**.
2. Under **Public callback tunnel**, select **Sandbox** and a free local callback port such as `8081`.
3. Click **Start tunnel**, confirm the public connection and enter the settings key from the terminal.
4. Wait for **Active**. The app checks that the public HTTPS address reaches the callback listener.
5. Use the sandbox STK form when you are ready to test. While the sandbox tunnel is active, the app uses its address for the request. Check **Recent callbacks** for the later result.
6. Stop the tunnel when finished. Its address changes after restarting it.

The dashboard uses port `8080`. The callback listener uses the separate port you select. Port `8081` stays on loopback and Cloudflare forwards traffic to it. Only the selected callback route and a health check are exposed.

## Why a tunnel can take time

Cloudflare can issue a hostname before DNS resolvers and routing can reach it. The app keeps the same tunnel open and retries its public check. Different networks can resolve a new hostname at different times. [Cloudflare explains DNS caching here](https://developers.cloudflare.com/dns/troubleshooting/dns-issues/).

- **Waiting for public DNS and routing** means the app is still checking. Give it time and keep the app running.
- **DNS lookup failed** can also mean your network cannot resolve the hostname. Check your internet connection and try `nslookup YOUR-TUNNEL-HOST` using only the hostname shown in the dashboard. If it persists, contact your network administrator.
- **Cannot use local callback port** means the selected port is busy or unavailable. Choose another free port such as `8082`.
- **Cloudflared is missing** means the tool needs to be installed or available on PATH. Reopen the terminal after installation.
- If the public check remains unsuccessful, check network or firewall restrictions with your administrator. Cloudflare documents outbound connectivity requirements in its [troubleshooting guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/troubleshoot-tunnels/connectivity-prechecks/).

Avoid repeatedly restarting while DNS is catching up. Each restart creates a new hostname. Quick Tunnels are intended for development and have no uptime guarantee. For production, use a properly secured, stable hosted endpoint or managed tunnel.

## Try the dashboard without a tunnel

Click **Send sample** to create a synthetic success or failure callback. Select an event to inspect its JSON. To test a local receiver, open a second Git Bash terminal in the project folder and run

```bash
uv run --no-sync uvicorn tests.receiver:app --host 127.0.0.1 --port 9000
```

Choose **Replay** on a stored event. Replay is limited to explicitly configured loopback targets in `REPLAY_TARGETS`. It sends the stored payload to the local receiver without initiating a payment.

You can also send a sample manually

```bash
curl -i http://127.0.0.1:8080/hooks/daraja \
  -H 'Content-Type: application/json' \
  --data-binary @sample_payloads/stk_success.json
```

## Callback routes and privacy

Manual local capture uses `POST /hooks/daraja`. Provider callbacks use `POST /hooks/daraja/{sandbox|live}/{token}` with separate random tokens. The **Copy callback URL** button provides the active tunnel URL and token. Keep that URL private.

Sandbox and live captures are labeled separately. Live capture is for inspection only. An authorized production integration must independently reconcile transaction status before acting on a payment. Never publish the dashboard or its settings API. See [Security notes](docs/SECURITY.md).

Safaricom's [Daraja FAQ](https://developer.safaricom.co.ke/faqs) describes automatic reversal of STK test funds at 6 a.m. the next day. Check your own confirmation and balance if funds were deducted.

## Develop and test

```bash
code .
uv run pytest
git status
```

The application lives in `src/webhook_lab`, dashboard assets in `src/webhook_lab/static`, tests in `tests`, and sample JSON in `sample_payloads`. The private SQLite database is created under `data` by default. Edit source in VS Code and restart the launcher after changes. For automatic reload during development

```bash
uv run --no-sync uvicorn webhook_lab.main:app --app-dir src --reload --host 127.0.0.1 --port 8080 --no-access-log
```

Build a fresh shareable ZIP after changes with `uv run --no-sync python scripts/package.py`. The package contains selected project files only. Review the ZIP before sharing any custom source or samples.

## Replay says the local receiver could not be reached

The default replay target is `http://127.0.0.1:9000/hooks/test`. It needs its own running application. Open a second Git Bash terminal in the project folder and run

```bash
uv run --no-sync uvicorn tests.receiver:app --host 127.0.0.1 --port 9000
```

Leave that terminal open, return to the dashboard and choose **Replay** again. The receiver prints the keys it received in the second terminal. This sends a copy to your local test receiver and does not initiate another payment. If you configured a different target, start the receiver at that exact address instead.

## Connect your own local app for replay

### Apps that benefit from callbacks

| App | What it can do |
| --- | --- |
| Online shop | Update an order after payment verification |
| School fees system | Record verified fee payments |
| Booking system | Track deposits |
| Billing app | Update invoice status |
| Accounting app | Record transactions |
| Notification service | Send payment updates |

To test one of these apps locally

1. Give your app an HTTP POST route that accepts JSON. For example, run your test app on `127.0.0.1:9100` with a route at `/webhooks/daraja`.
2. In Webhook Lab, open **Daraja settings**. Set **Local replay target(s)** to `http://127.0.0.1:9100/webhooks/daraja`. Separate multiple local URLs with commas.
3. Save using the settings key from the app terminal. The replay selector lists the saved URLs.
4. Keep your test app running. Select a captured or synthetic callback, choose its target and click **Replay**.
5. Check your app's response and logs. Webhook Lab shows the HTTP status it received.

Replay is manual and sends a copy of the stored JSON to the selected local endpoint. It does not initiate a payment or automatically forward new callbacks. Use a test route that cannot trigger real fulfillment or financial changes. Public replay targets are blocked.
