import pytest
from fastapi.testclient import TestClient

from integracao_impact import webhook

ENV = {
    "REDCAP_API_URL": "https://redcap.test/api/",
    "REDCAP_API_KEY": "k",
    "POLOTRIAL_API_URL": "https://polo.test/api/",
    "POLOTRIAL_API_USERNAME": "u",
    "POLOTRIAL_API_PASSWORD": "p",
    "WEBHOOK_TOKEN": "s3cret",
    "REDCAP_PROJECT_ID": "74",
    "LOG_PATH": "",
}
DET = {"project_id": "74", "record": "IMP-001", "redcap_event_name": "visita_1_arm_1", "instrument": "demografia"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(webhook, "load_dotenv", lambda **_: None)  # não ler o .env real
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    calls = []
    monkeypatch.setattr(webhook, "dispatch_event", lambda **kw: calls.append(kw) or "fake")
    with TestClient(webhook.app) as c:
        c.calls = calls
        yield c


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_rejects_missing_or_wrong_token(client):
    assert client.post("/redcap-impact-det", data=DET).status_code == 403
    assert client.post("/redcap-impact-det?token=errado", data=DET).status_code == 403
    assert client.calls == []


def test_rejects_other_project(client):
    r = client.post("/redcap-impact-det?token=s3cret", data={**DET, "project_id": "99"})
    assert r.status_code == 403


def test_accepts_and_dispatches(client):
    r = client.post("/redcap-impact-det?token=s3cret", data={**DET, "redcap_repeat_instance": "2"})
    assert r.status_code == 200
    assert client.calls[0]["record_id"] == "IMP-001"
    assert client.calls[0]["instrument"] == "demografia"
    assert client.calls[0]["repeat_instance"] == "2"
