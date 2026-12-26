import asyncio
import hmac
import ipaddress
import json
import secrets
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import get_settings
from .daraja import DarajaConfigurationError, initiate_sandbox_stk
from .tunnel import TunnelManager
from . import store

settings = get_settings()
tunnel_manager = TunnelManager()
CONFIG_ADMIN_KEY = secrets.token_urlsafe(32)
print(f"Webhook Lab settings key (enter in dashboard): {CONFIG_ADMIN_KEY}")
app = FastAPI(title=settings.app_name, version="0.1.0", docs_url="/api/docs", redoc_url=None)
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class SampleRequest(BaseModel):
    kind: str = Field(pattern="^(success|failure)$")


class ReplayRequest(BaseModel):
    target: str


class ConfigUpdate(BaseModel):
    sandbox_consumer_key: str | None = None
    sandbox_consumer_secret: str | None = None
    sandbox_shortcode: str | None = None
    sandbox_passkey: str | None = None
    sandbox_callback_base_url: str | None = None
    sandbox_callback_token: str | None = None
    live_callback_token: str | None = None
    replay_targets: str | None = None


@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse(STATIC / "index.html")


def config_status():
    return {
        "sandbox_credentials_configured": all((settings.sandbox_consumer_key, settings.sandbox_consumer_secret,
            settings.sandbox_shortcode, settings.sandbox_passkey)),
        "sandbox_callback_configured": bool(settings.sandbox_callback_base_url and settings.sandbox_callback_token),
        "live_callback_configured": bool(settings.live_callback_token),
        "replay_targets": settings.replay_targets,
    }


@app.get("/api/config")
async def read_config():
    return config_status()


@app.put("/api/config")
async def save_config(body: ConfigUpdate, request: Request):
    provided_key = request.headers.get("x-webhook-lab-settings-key", "")
    if not hmac.compare_digest(provided_key, CONFIG_ADMIN_KEY):
        raise HTTPException(401, "Settings key is incorrect. Copy the key printed in the app terminal.")
    updates = {key: value.strip() for key, value in body.model_dump(exclude_none=True).items() if value.strip()}
    for field in ("sandbox_callback_token", "live_callback_token"):
        if field in updates and len(updates[field]) < 32:
            raise HTTPException(422, f"{field} must be at least 32 characters.")
    if "sandbox_callback_base_url" in updates:
        parsed = urlsplit(updates["sandbox_callback_base_url"])
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise HTTPException(422, "Callback base URL must be HTTPS and contain no credentials or query string.")
    if "replay_targets" in updates:
        targets = [item.strip().rstrip("/") for item in updates["replay_targets"].split(",") if item.strip()]
        for target in targets:
            parsed = urlsplit(target)
            try:
                loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
            except ValueError:
                loopback = (parsed.hostname or "").lower() == "localhost"
            if parsed.scheme != "http" or not loopback or parsed.username or parsed.password:
                raise HTTPException(422, "Replay targets must be local HTTP loopback addresses.")
        updates["replay_targets"] = ",".join(targets)
    env_path = Path(".env")
    existing = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    env_names = {key.upper(): key for key in updates}
    written = set()
    output = []
    for line in existing:
        name = line.split("=", 1)[0].strip() if "=" in line else ""
        if name in env_names:
            field = env_names[name]
            output.append(f"{name}={json.dumps(updates[field])}")
            written.add(name)
        else:
            output.append(line)
    for name, field in env_names.items():
        if name not in written:
            output.append(f"{name}={json.dumps(updates[field])}")
    env_path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")
    global settings
    settings = settings.model_copy(update=updates)
    return {"saved": True, **config_status()}


class TunnelRequest(BaseModel):
    scope: str = Field(pattern="^(sandbox|live)$")
    port: int = Field(default=8081, ge=1024, le=65535)


def require_settings_key(request: Request):
    if not hmac.compare_digest(request.headers.get("x-webhook-lab-settings-key", ""), CONFIG_ADMIN_KEY):
        raise HTTPException(401, "Enter the settings key printed in the app terminal.")


@app.get("/api/tunnel/status")
async def tunnel_status():
    return tunnel_manager.status()


@app.post("/api/tunnel/start")
async def start_tunnel(body: TunnelRequest, request: Request):
    require_settings_key(request)
    token = settings.sandbox_callback_token if body.scope == "sandbox" else settings.live_callback_token
    if len(token) < 32 or not all(c.isalnum() or c in "-_" for c in token):
        raise HTTPException(422, "Configure a URL-safe callback token of at least 32 characters first.")
    try:
        return await tunnel_manager.start(body.scope, capture_provider_callback, body.port)
    except (RuntimeError, OSError, asyncio.TimeoutError) as exc:
        raise HTTPException(503, str(exc) or "Tunnel startup timed out.")


@app.post("/api/tunnel/stop")
async def stop_tunnel(request: Request):
    require_settings_key(request)
    return await tunnel_manager.stop()


@app.post("/api/tunnel/callback-url")
async def tunnel_callback_url(body: TunnelRequest, request: Request):
    require_settings_key(request)
    base = tunnel_manager.base_for(body.scope)
    if not base:
        raise HTTPException(409, "No active tunnel for that environment.")
    token = settings.sandbox_callback_token if body.scope == "sandbox" else settings.live_callback_token
    return {"url": f"{base}/hooks/daraja/{body.scope}/{token}"}


@app.on_event("shutdown")
async def stop_tunnel_on_shutdown():
    await tunnel_manager.stop()


def effective_sandbox_settings():
    base = tunnel_manager.base_for("sandbox")
    return settings.model_copy(update={"sandbox_callback_base_url": base}) if base else settings


@app.get("/api/health")
async def health():
    return {"status": "ok", "app": settings.app_name, "environment": settings.app_env}


@app.post("/hooks/daraja", status_code=201)
async def capture_daraja(request: Request):
    return await _capture(request, "daraja")


@app.post("/hooks/daraja/{environment}/{token}", status_code=201)
async def capture_provider_callback(environment: str, token: str, request: Request):
    if environment not in {"sandbox", "live"}:
        raise HTTPException(404, "Unknown Daraja environment.")
    expected = settings.sandbox_callback_token if environment == "sandbox" else settings.live_callback_token
    if len(expected) < 32 or not hmac.compare_digest(token, expected):
        raise HTTPException(404, "Callback endpoint not found.")
    return await _capture(request, f"daraja:{environment}")


class SandboxStkPushRequest(BaseModel):
    phone_number: str = Field(pattern=r"^(?:\+?254|0)(?:1|7)\d{8}$")
    amount: int = Field(ge=1, le=5000)
    account_reference: str = Field(min_length=1, max_length=12, pattern=r"^[A-Za-z0-9_-]+$")
    transaction_desc: str = Field(default="Webhook Lab test", min_length=1, max_length=20)


@app.get("/api/daraja/sandbox/status")
async def sandbox_status():
    configured = all((settings.sandbox_consumer_key, settings.sandbox_consumer_secret,
                      settings.sandbox_shortcode, settings.sandbox_passkey,
                      effective_sandbox_settings().sandbox_callback_base_url, settings.sandbox_callback_token))
    return {"environment": "sandbox", "configured": configured,
            "live_stk_push": False, "max_test_amount_kes": 5000}


@app.post("/api/daraja/sandbox/stk-push")
async def sandbox_stk_push(body: SandboxStkPushRequest):
    try:
        result = await initiate_sandbox_stk(effective_sandbox_settings(), phone_number=body.phone_number,
            amount=body.amount, account_reference=body.account_reference,
            transaction_desc=body.transaction_desc)
    except DarajaConfigurationError as exc:
        raise HTTPException(503, str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502, f"Daraja sandbox returned HTTP {exc.response.status_code}.")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach the Daraja sandbox. Check the connection and try again.")
    return {"environment": "sandbox", "result": result,
            "note": "Sandbox request only. A callback will appear after Daraja delivers it to the configured HTTPS URL."}


@app.post("/api/callbacks", status_code=201)
async def capture_manual(request: Request):
    return await _capture(request, "manual")


async def _capture(request: Request, source: str):
    content_type = request.headers.get("content-type", "")
    if "application/json" not in content_type.lower():
        raise HTTPException(415, "Send a JSON request body.")
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > settings.max_body_bytes:
        raise HTTPException(413, "Request body is too large.")
    chunks: list[bytes] = []
    body_size = 0
    async for chunk in request.stream():
        body_size += len(chunk)
        if body_size > settings.max_body_bytes:
            raise HTTPException(413, "Request body is too large.")
        chunks.append(chunk)
    body = b"".join(chunks)
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(400, "Request body must be valid JSON.")
    if not isinstance(payload, (dict, list)):
        raise HTTPException(400, "JSON body must be an object or array.")
    safe_headers = {key.lower(): value for key, value in request.headers.items()
                    if key.lower() in {"content-type", "user-agent", "x-request-id", "x-correlation-id"}}
    item = store.save_callback(settings.database_file, source=source, method=request.method,
        content_type=content_type, remote_addr=request.client.host if request.client else None,
        headers=safe_headers, payload=payload, payload_bytes=len(body))
    return {"accepted": True, "callback": item}


@app.get("/api/callbacks")
async def callbacks(limit: int = 100):
    return store.list_callbacks(settings.database_file, max(1, min(limit, 200)))


@app.get("/api/callbacks/{callback_id}")
async def callback_detail(callback_id: int):
    item = store.get_callback(settings.database_file, callback_id)
    if not item:
        raise HTTPException(404, "Callback not found.")
    return item


@app.delete("/api/callbacks")
async def clear_history():
    return {"deleted": store.clear_callbacks(settings.database_file)}


@app.post("/api/samples")
async def create_sample(body: SampleRequest):
    payload = sample_payload(body.kind)
    item = store.save_callback(settings.database_file, source=f"sample:{body.kind}", method="POST",
        content_type="application/json", remote_addr="127.0.0.1", headers={"content-type": "application/json"},
        payload=payload, payload_bytes=len(json.dumps(payload).encode()))
    return item


@app.post("/api/callbacks/{callback_id}/replay")
async def replay(callback_id: int, body: ReplayRequest):
    target = body.target.rstrip("/")
    if target not in settings.allowed_replay_targets:
        raise HTTPException(403, "Target is not in REPLAY_TARGETS.")
    parsed = urlsplit(target)
    try:
        loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
    except ValueError:
        loopback = (parsed.hostname or "").lower() == "localhost"
    if parsed.scheme != "http" or not loopback or parsed.username or parsed.password:
        raise HTTPException(403, "Replay is limited to explicitly configured local HTTP test receivers.")
    item = store.get_callback(settings.database_file, callback_id)
    if not item:
        raise HTTPException(404, "Callback not found.")
    try:
        async with httpx.AsyncClient(timeout=4.0, follow_redirects=False, trust_env=False) as client:
            response = await client.post(target, json=item["payload"], headers={"X-Webhook-Lab-Replay": "true"})
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Local test receiver could not be reached ({type(exc).__name__}).")
    store.mark_replayed(settings.database_file, callback_id)
    return {"sent": True, "target": target, "status_code": response.status_code,
            "response_preview": response.text[:500], "redirect_followed": False}


def sample_payload(kind: str) -> dict:
    callback = {"MerchantRequestID": "29115-34620561-1", "CheckoutRequestID": "ws_CO_TEST_20261127183000",
                "ResultCode": 0 if kind == "success" else 1032,
                "ResultDesc": "The service request is processed successfully." if kind == "success" else "Request cancelled by test customer."}
    if kind == "success":
        callback["CallbackMetadata"] = {"Item": [
            {"Name": "Amount", "Value": 10}, {"Name": "MpesaReceiptNumber", "Value": "TEST123ABC"},
            {"Name": "TransactionDate", "Value": 20261127183000}, {"Name": "PhoneNumber", "Value": 254700000001}]}
    return {"Body": {"stkCallback": callback}}
