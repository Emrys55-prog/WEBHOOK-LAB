import asyncio
import threading

import httpx
from fastapi.testclient import TestClient

from webhook_lab import main, tunnel


def test_ingress_only_accepts_selected_callback_scope():
    calls = []

    async def handler(environment, token, request):
        calls.append((environment, token))

    client = TestClient(tunnel.callback_app(handler, "sandbox"))
    assert client.get("/_webhook_lab_tunnel_health").json() == {"service": "webhook-lab-callback"}
    assert client.get("/").status_code == 404
    assert client.get("/api/callbacks").status_code == 404
    assert client.post("/hooks/daraja/live/token").status_code == 404
    assert client.post("/hooks/daraja/sandbox/token").status_code == 200
    assert calls == [("sandbox", "token")]


def test_tunnel_start_requires_settings_key():
    client = TestClient(main.app)
    assert client.post("/api/tunnel/start", json={"scope": "sandbox"}).status_code == 401
    assert client.post("/api/tunnel/stop").status_code == 401


def test_tunnel_lifecycle_with_fake_cloudflared(monkeypatch):
    ended = threading.Event()

    class FakePipe:
        first = True

        def readline(self):
            if self.first:
                self.first = False
                return b"https://example-test.trycloudflare.com\n"
            ended.wait(5)
            return b""

    class FakeProcess:
        stdout = FakePipe()

        def poll(self):
            return 0 if ended.is_set() else None

        def terminate(self):
            ended.set()

        def kill(self):
            ended.set()

        def wait(self):
            ended.wait(5)
            return 0

    monkeypatch.setattr(tunnel, "cloudflared_path", lambda: "fake-cloudflared")
    commands = []

    def start_process(args, **kwargs):
        commands.append(args)
        return FakeProcess()

    async def verify_fake_route(base_url):
        assert base_url == "https://example-test.trycloudflare.com"

    monkeypatch.setattr(tunnel.subprocess, "Popen", start_process)
    monkeypatch.setattr(tunnel, "verify_public_route", verify_fake_route)

    async def handler(environment, token, request):
        return {"accepted": True}

    async def exercise():
        manager = tunnel.TunnelManager()
        try:
            await manager.start("sandbox", handler, port=0)
            await manager.verification_task
            state = manager.status()
            assert state["active"] and state["base_url"] == "https://example-test.trycloudflare.com"
            assert "--config" in commands[0]
            assert commands[0][commands[0].index("--config") + 1].endswith("cloudflared-quick.yml")
            assert manager.base_for("live") is None
            port = manager.sock.getsockname()[1]
            assert state["listener_port"] == port
            async with httpx.AsyncClient(trust_env=False) as client:
                assert (await client.get(f"http://127.0.0.1:{port}/api/config")).status_code == 404
                assert (await client.post(f"http://127.0.0.1:{port}/hooks/daraja/sandbox/token")).status_code == 200
        finally:
            await manager.stop()
        assert not manager.status()["active"]

    asyncio.run(exercise())


def test_connection_error_descriptions_do_not_expose_secrets():
    import socket
    import ssl

    dns_error = httpx.ConnectError("secret proxy address")
    dns_error.__cause__ = socket.gaierror("getaddrinfo failed")
    assert tunnel.connection_error_description(dns_error) == "DNS lookup failed"
    assert tunnel.connection_error_description(ssl.SSLCertVerificationError("secret")) == "TLS certificate verification failed"
    assert tunnel.connection_error_description(httpx.ConnectError("secret")) == "ConnectError"
