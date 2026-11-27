import json

from fastapi.testclient import TestClient

from webhook_lab import main
from webhook_lab.config import Settings


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", Settings(_env_file=None,
        database_path=str(tmp_path / "test.sqlite3"), replay_targets="http://127.0.0.1:9000/hooks/test"))
    return TestClient(main.app)


def test_health_and_sample_capture(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    assert client.get("/api/health").json()["status"] == "ok"
    created = client.post("/api/samples", json={"kind": "success"})
    assert created.status_code == 200
    payload = created.json()["payload"]
    assert payload["Body"]["stkCallback"]["ResultCode"] == 0
    assert len(client.get("/api/callbacks").json()) == 1


def test_capture_rejects_invalid_and_oversized_json(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    monkeypatch.setattr(main, "settings", Settings(_env_file=None,
        database_path=str(tmp_path / "test.sqlite3"), max_body_bytes=24,
        replay_targets="http://127.0.0.1:9000/hooks/test"))
    assert client.post("/hooks/daraja", content="no", headers={"content-type": "application/json"}).status_code == 400
    assert client.post("/hooks/daraja", json="string").status_code == 400
    assert client.post("/hooks/daraja", json={"payload": "x" * 100}).status_code == 413


def test_capture_saves_only_safe_headers(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/hooks/daraja", json={"hello": "world"}, headers={"authorization": "secret", "x-request-id": "r-1"})
    assert response.status_code == 201
    saved_headers = response.json()["callback"]["headers"]
    assert saved_headers["content-type"] == "application/json"
    assert saved_headers["x-request-id"] == "r-1"
    assert "authorization" not in saved_headers


def test_replay_requires_exact_configured_loopback_target(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    callback_id = client.post("/api/samples", json={"kind": "failure"}).json()["id"]
    assert client.post(f"/api/callbacks/{callback_id}/replay", json={"target": "https://example.com"}).status_code == 403
    assert client.post(f"/api/callbacks/{callback_id}/replay", json={"target": "http://127.0.0.1:9001/hooks"}).status_code == 403


def test_malformed_non_object_sample_is_not_accepted(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/hooks/daraja", content=json.dumps(12), headers={"content-type": "application/json"})
    assert response.status_code == 400


def test_environment_callback_requires_correct_long_token(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    token = "sandbox-token-0123456789-abcdefghijklmnop"
    monkeypatch.setattr(main, "settings", Settings(_env_file=None,
        database_path=str(tmp_path / "test.sqlite3"), sandbox_callback_token=token,
        replay_targets="http://127.0.0.1:9000/hooks/test"))
    payload = {"Body": {"stkCallback": {"ResultCode": 1032}}}
    assert client.post(f"/hooks/daraja/sandbox/{token[:-1]}x", json=payload).status_code == 404
    response = client.post(f"/hooks/daraja/sandbox/{token}", json=payload)
    assert response.status_code == 201
    assert response.json()["callback"]["source"] == "daraja:sandbox"


def test_live_callback_uses_separate_token(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    sandbox = "sandbox-token-0123456789-abcdefghijklmnop"
    live = "live-token-0123456789-abcdefghijklmnop"
    monkeypatch.setattr(main, "settings", Settings(_env_file=None,
        database_path=str(tmp_path / "test.sqlite3"), sandbox_callback_token=sandbox,
        live_callback_token=live, replay_targets="http://127.0.0.1:9000/hooks/test"))
    payload = {"Body": {"stkCallback": {"ResultCode": 0}}}
    assert client.post(f"/hooks/daraja/live/{sandbox}", json=payload).status_code == 404
    response = client.post(f"/hooks/daraja/live/{live}", json=payload)
    assert response.status_code == 201
    assert response.json()["callback"]["source"] == "daraja:live"


def test_sandbox_stk_push_requires_credentials(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/api/daraja/sandbox/stk-push", json={
        "phone_number": "0712345678", "amount": 10, "account_reference": "TEST"
    })
    assert response.status_code == 503
    assert "settings are incomplete" in response.json()["detail"]
