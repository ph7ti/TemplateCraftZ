import datetime

import web.app as webapp
import core.agenda as agenda


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _iso_agenda(monkeypatch, tmp_path):
    monkeypatch.setattr(agenda, "AGENDA_FILE", tmp_path / "agenda.json")
    monkeypatch.setattr(agenda, "LOCK_FILE", tmp_path / "agenda.json.lock")


def test_require_token_missing(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()
    assert client.get("/logs").status_code == 401


def test_require_token_wrong(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()
    assert client.get("/logs", headers=_auth("errado")).status_code == 401


def test_no_token_configured(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", None)
    client = webapp.app.test_client()
    assert client.get("/logs", headers=_auth("qualquer")).status_code == 503


def test_logs_with_token(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    monkeypatch.setattr(webapp, "read_logs", lambda limit=50: [])
    client = webapp.app.test_client()

    r = client.get("/logs", headers=_auth("tok"))
    assert r.status_code == 200
    assert r.get_json()["count"] == 0


def test_send_ok(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    monkeypatch.setattr(
        webapp, "_run_cli",
        lambda args, timeout=120: {"exit_code": 0, "stdout": "ok\n", "stderr": "", "timed_out": False},
    )
    client = webapp.app.test_client()

    r = client.post("/send", headers=_auth("tok"))
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"


def test_send_failure(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    monkeypatch.setattr(
        webapp, "_run_cli",
        lambda args, timeout=120: {"exit_code": 1, "stdout": "", "stderr": "erro", "timed_out": False},
    )
    client = webapp.app.test_client()

    r = client.post("/send", headers=_auth("tok"))
    assert r.status_code == 502
    assert r.get_json()["status"] == "falha"


def test_schedule_invalid_delay(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()

    assert client.post("/schedule", json={"delay": 0}, headers=_auth("tok")).status_code == 400
    assert client.post("/schedule", json={"delay": "x"}, headers=_auth("tok")).status_code == 400
    assert client.post("/schedule", json={}, headers=_auth("tok")).status_code == 400


def test_schedule_ok(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    monkeypatch.setattr(webapp.subprocess, "Popen", lambda *a, **k: None)
    client = webapp.app.test_client()

    r = client.post("/schedule", json={"delay": 5}, headers=_auth("tok"))
    assert r.status_code == 202
    assert r.get_json()["delay_minutos"] == 5


def test_index_serves_dashboard(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()

    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.content_type
    assert "Ponto Digital" in r.get_data(as_text=True)


def test_login_ok(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()

    r = client.post("/login", json={"token": "tok"})
    assert r.status_code == 200
    assert r.get_json()["ok"] is True


def test_login_wrong_token(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()

    r = client.post("/login", json={"token": "errado"})
    assert r.status_code == 401


def test_login_missing_token(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()

    r = client.post("/login", json={})
    assert r.status_code == 401


def test_login_no_token_configured(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", None)
    client = webapp.app.test_client()

    r = client.post("/login", json={"token": "qualquer"})
    assert r.status_code == 503


def test_agenda_add_list_remove(monkeypatch, tmp_path):
    _iso_agenda(monkeypatch, tmp_path)
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()
    h = _auth("tok")

    future_date = (datetime.datetime.now() + datetime.timedelta(days=1)).strftime("%Y-%m-%d")

    r = client.post("/agenda", json={"date": future_date, "time": "08:45"}, headers=h)
    assert r.status_code == 201
    sched = r.get_json()
    assert sched["status"] == "pending"
    assert "id" in sched

    r = client.get("/agenda", headers=h)
    assert r.status_code == 200
    assert r.get_json()["count"] == 1

    r = client.delete(f"/agenda/{sched['id']}", headers=h)
    assert r.status_code == 200

    r = client.delete(f"/agenda/{sched['id']}", headers=h)
    assert r.status_code == 404


def test_agenda_add_invalid(monkeypatch, tmp_path):
    _iso_agenda(monkeypatch, tmp_path)
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()
    h = _auth("tok")

    assert client.post("/agenda", json={"date": "invalida", "time": "08:45"}, headers=h).status_code == 400
    assert client.post("/agenda", json={"date": "2026-01-01", "time": "25:00"}, headers=h).status_code == 400
    # horário no passado
    assert client.post("/agenda", json={"date": "2020-01-01", "time": "08:00"}, headers=h).status_code == 400


def test_agenda_requires_token(monkeypatch):
    monkeypatch.setattr(webapp, "API_TOKEN", "tok")
    client = webapp.app.test_client()

    assert client.get("/agenda").status_code == 401
    assert client.post("/agenda", json={"date": "2026-01-01", "time": "08:00"}).status_code == 401
