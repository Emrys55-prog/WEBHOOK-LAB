"""Temporary Cloudflare tunnel with a callback-only local listener."""
import asyncio
from contextlib import contextmanager, suppress
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import os

from fastapi import FastAPI, HTTPException, Request
import uvicorn
import httpx

URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.I)


def cloudflared_path() -> str | None:
    local = Path(__file__).resolve().parents[2] / "tools" / "cloudflared.exe"
    return str(local) if local.is_file() else shutil.which("cloudflared")


def callback_app(handler, scope: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/_webhook_lab_tunnel_health")
    async def tunnel_health():
        return {"service": "webhook-lab-callback"}

    @app.post("/hooks/daraja/{environment}/{token}")
    async def receive(environment: str, token: str, request: Request):
        if environment != scope:
            raise HTTPException(404, "Callback endpoint not found.")
        await handler(environment, token, request)
        return {"accepted": True}

    return app


def connection_error_description(exc):
    # Report categories without exposing URLs, tokens or proxy credentials.
    current = exc
    seen = set()
    while current and id(current) not in seen:
        seen.add(id(current))
        message = str(current).lower()
        if isinstance(current, ssl.SSLCertVerificationError) or "certificate_verify_failed" in message:
            return "TLS certificate verification failed"
        if isinstance(current, socket.gaierror) or "getaddrinfo failed" in message or "name or service not known" in message:
            return "DNS lookup failed"
        if isinstance(current, (TimeoutError, httpx.TimeoutException)):
            return "connection timed out"
        if isinstance(current, ConnectionRefusedError):
            return "connection refused"
        current = current.__cause__ or current.__context__
    return type(exc).__name__


async def verify_public_route(base_url: str):
    # A generated URL can appear before Cloudflare can reach the origin.
    last_error = "no response"
    # Use the operating system trust store, including trusted Windows certificates.
    tls_context = ssl.create_default_context()
    async with httpx.AsyncClient(timeout=5, follow_redirects=False, verify=tls_context) as client:
        deadline = asyncio.get_running_loop().time() + 45
        while asyncio.get_running_loop().time() < deadline:
            try:
                response = await client.get(base_url + "/_webhook_lab_tunnel_health")
                if response.status_code == 200 and response.json() == {"service": "webhook-lab-callback"}:
                    return
                last_error = f"HTTP {response.status_code}"
            except (httpx.HTTPError, ValueError) as exc:
                last_error = connection_error_description(exc)
            await asyncio.sleep(2)
    raise RuntimeError(f"Local listener started, but the public tunnel check failed ({last_error}). The app will keep checking while the tunnel stays open.")


class LocalServer(uvicorn.Server):
    @contextmanager
    def capture_signals(self):
        yield

    def install_signal_handlers(self):
        pass


class TunnelManager:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.process = None
        self.server = None
        self.server_task = None
        self.reader_task = None
        self.sock = None
        self.base_url = None
        self.scope = None
        self.listener_port = None
        self.edge_connected = False
        self.verification_task = None
        self.verified = False
        self.verification_error = None

    def status(self):
        running = self.process is not None and self.process.poll() is None and bool(self.base_url)
        active = running and self.verified
        return {"available": cloudflared_path() is not None, "active": active,
                "pending": running and not self.verified,
                "base_url": self.base_url if running else None, "scope": self.scope if running else None,
                "listener_port": self.listener_port if running else None,
                "verification_error": self.verification_error if running else None}

    def base_for(self, scope):
        state = self.status()
        return state["base_url"] if state["active"] and state["scope"] == scope else None

    async def start(self, scope, handler, port=8081):
        async with self.lock:
            if self.status()["active"] or self.status()["pending"]:
                raise RuntimeError("Stop the current tunnel before starting another.")
            await self._stop_unlocked()
            executable = cloudflared_path()
            if not executable:
                raise RuntimeError("Install cloudflared or place cloudflared.exe in the project's tools folder first.")
            self.scope = scope
            try:
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    self.sock.bind(("127.0.0.1", port))
                except OSError as exc:
                    raise RuntimeError(f"Cannot use local callback port {port}. Choose another free port or close the app using it.") from exc
                self.sock.listen(128)
                self.sock.setblocking(False)
                port = self.sock.getsockname()[1]
                self.listener_port = port
                config = uvicorn.Config(callback_app(handler, scope), log_level="warning",
                                        access_log=False, lifespan="off")
                self.server = LocalServer(config)
                self.server_task = asyncio.create_task(self.server.serve(sockets=[self.sock]))
                for _ in range(100):
                    if self.server.started:
                        break
                    if self.server_task.done():
                        raise RuntimeError("The local callback listener could not start.")
                    await asyncio.sleep(0.05)
                else:
                    raise RuntimeError("The local callback listener did not start in time.")
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                # Avoid inheriting unrelated ingress rules from the user's global config.
                config_path = Path(__file__).resolve().parents[2] / "tools" / "cloudflared-quick.yml"
                if not config_path.is_file():
                    raise RuntimeError("The project tunnel configuration file is missing.")
                self.process = subprocess.Popen(
                    [executable, "tunnel", "--config", str(config_path), "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=flags)
                ready = asyncio.get_running_loop().create_future()
                self.reader_task = asyncio.create_task(self._read_output(self.process, ready))
                base_url = await asyncio.wait_for(ready, timeout=45)
                if self.process.poll() is not None:
                    raise RuntimeError("Cloudflare tunnel exited during startup.")
                self.base_url = base_url
                self.verification_task = asyncio.create_task(self._verify_until_ready(base_url))
                return self.status()
            except BaseException:
                await self._stop_unlocked()
                raise

    async def _verify_until_ready(self, base_url):
        # Keep the same hostname alive while DNS and routing become available.
        while self.process and self.process.poll() is None:
            try:
                await verify_public_route(base_url)
                self.verified = True
                self.verification_error = None
                return
            except RuntimeError as exc:
                self.verification_error = str(exc)
                await asyncio.sleep(5)

    async def _read_output(self, process, ready):
        try:
            while line := await asyncio.to_thread(process.stdout.readline):
                message = line.decode("utf-8", errors="replace")
                if "Registered tunnel connection" in message:
                    self.edge_connected = True
                match = URL_PATTERN.search(message)
                if match and not ready.done():
                    ready.set_result(match.group(0))
            await asyncio.to_thread(process.wait)
            if not ready.done():
                ready.set_exception(RuntimeError("Cloudflare tunnel exited before providing a URL."))
        finally:
            if self.server:
                self.server.should_exit = True

    async def stop(self):
        async with self.lock:
            await self._stop_unlocked()
            return self.status()

    async def _stop_unlocked(self):
        if self.verification_task:
            self.verification_task.cancel()
            with suppress(asyncio.CancelledError):
                await self.verification_task
        self.verification_task = None
        self.verified = False
        self.verification_error = None
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(asyncio.to_thread(self.process.wait), 5)
            except asyncio.TimeoutError:
                self.process.kill()
                await asyncio.to_thread(self.process.wait)
        if self.server:
            self.server.should_exit = True
        if self.server_task:
            try:
                await asyncio.wait_for(self.server_task, 5)
            except asyncio.TimeoutError:
                self.server_task.cancel()
        if self.reader_task and not self.reader_task.done():
            self.reader_task.cancel()
        if self.sock:
            self.sock.close()
        self.process = self.server = self.server_task = self.reader_task = self.sock = None
        self.base_url = self.scope = self.listener_port = None
        self.edge_connected = False
