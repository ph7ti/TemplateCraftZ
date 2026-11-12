import pytest

import core.post_core as pc
from core.post_core import (
    _validate_url,
    _join_path,
    _get_config,
    _count_attempts,
    _mask_cpf,
    executar_post,
)
from core.session import build_session
from core.validation import avaliar_resposta, parse_markers


# ---------- funções puras ----------

def test_parse_markers():
    assert parse_markers(None) == []
    assert parse_markers("a, b, ,c") == ["a", "b", "c"]
    assert parse_markers(["x", " y "]) == ["x", "y"]


@pytest.mark.parametrize(
    "status, body, success, error, expected_ok",
    [
        # fallback por status (sem marcadores)
        (200, "<html>ok</html>", None, None, True),
        (302, "", None, None, True),
        (404, "not found", None, None, False),
        (500, "erro", None, None, False),
        # marcador de erro prevalece
        (200, "usuário inválido", ["Registro efetuado"], ["inválido"], False),
        # marcador de sucesso obrigatório
        (200, "Registro efetuado com sucesso", ["Registro efetuado"], None, True),
        (200, "sem o marcador aqui", ["Registro efetuado"], None, False),
        # 4xx sempre falha, mesmo com marcador de sucesso
        (200, "Registro efetuado", ["Registro efetuado"], None, True),
        (401, "Registro efetuado", ["Registro efetuado"], None, False),
    ],
)
def test_avaliar_resposta(status, body, success, error, expected_ok):
    ok, _ = avaliar_resposta(status, body, success, error)
    assert ok is expected_ok


def test_avaliar_resposta_messages():
    ok, msg = avaliar_resposta(500, "x")
    assert ok is False and "500" in msg

    ok, msg = avaliar_resposta(200, "abc", ["nope"], [])
    assert ok is False and "não encontrado" in msg


def test_validate_url():
    assert _validate_url("https://a.b") == "https://a.b"
    with pytest.raises(ValueError):
        _validate_url("a.b")


def test_join_path():
    assert _join_path("http://x/", "captcha.asp") == "http://x/captcha.asp"
    assert _join_path("http://x", "/default.asp") == "http://x/default.asp"


def test_get_config():
    assert _get_config({}, "LOCAL_CODE") == "5469"
    assert _get_config({"LOCAL_CODE": "9999"}, "LOCAL_CODE") == "9999"
    assert _get_config({"LOCAL_CODE": ""}, "LOCAL_CODE") == "5469"


def test_count_attempts_default():
    class Resp:
        pass

    assert _count_attempts(Resp(), None) == 1


def test_mask_cpf():
    assert _mask_cpf("12345678900") == "123********"
    assert _mask_cpf("12") == "**"
    assert _mask_cpf(None) == ""


def test_count_attempts_with_retries():
    class R:
        total = 2

    class Raw:
        retries = R()

    class Resp:
        raw = Raw()

    assert _count_attempts(Resp(), None) == 3


def test_build_session_mounts_adapters():
    session = build_session()
    assert session.headers.get("User-Agent")
    assert "https://" in session.adapters
    assert "http://" in session.adapters


def test_build_session_custom_retries():
    session = build_session(retries=1)
    adapter = session.adapters["https://"]
    assert adapter.max_retries.total == 1


# ---------- executar_post (com requests mockado) ----------

class FakeResponse:
    def __init__(self, status_code, text="", reason="OK"):
        self.status_code = status_code
        self.text = text
        self.reason = reason


class FakeSession:
    def __init__(self, captcha_resp, post_resp):
        self._captcha_resp = captcha_resp
        self._post_resp = post_resp
        self.headers = {}
        self.cookies = {}

    def mount(self, *a, **k):
        pass

    def get(self, *a, **k):
        self.cookies["ASPCAPTCHA"] = "captcha123"
        return self._captcha_resp

    def post(self, *a, **k):
        return self._post_resp


def _make_env(**overrides):
    env = {
        "CPF": "123",
        "SENHA": "s",
        "TARGET_URL": "http://ponto.example.com",
    }
    env.update(overrides)
    return env


def _setup(monkeypatch, tmp_path, env, captcha_status=200, post_status=200, post_text="ok"):
    monkeypatch.setattr(pc, "load_env", lambda interactive=True: env)
    monkeypatch.setattr(
        pc.requests,
        "Session",
        lambda: FakeSession(FakeResponse(captcha_status), FakeResponse(post_status, post_text)),
    )
    monkeypatch.setattr("core.logger.LOG_DIR", str(tmp_path))


def test_executar_post_success_fallback(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, _make_env(), post_status=200, post_text="ok")
    ok, msg = executar_post(interactive=False)
    assert ok is True


def test_executar_post_success_with_markers(monkeypatch, tmp_path):
    _setup(
        monkeypatch, tmp_path,
        _make_env(SUCCESS_MARKERS="Registro efetuado"),
        post_status=200,
        post_text="Registro efetuado com sucesso",
    )
    ok, msg = executar_post(interactive=False)
    assert ok is True


def test_executar_post_failure_401(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, _make_env(), post_status=401, post_text="não autorizado")
    ok, msg = executar_post(interactive=False)
    assert ok is False


def test_executar_post_failure_missing_marker(monkeypatch, tmp_path):
    _setup(
        monkeypatch, tmp_path,
        _make_env(SUCCESS_MARKERS="Registro efetuado"),
        post_status=200,
        post_text="não efetuado",
    )
    ok, msg = executar_post(interactive=False)
    assert ok is False


def test_executar_post_captcha_failure(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, _make_env(), captcha_status=500)
    ok, msg = executar_post(interactive=False)
    assert ok is False
    assert "captcha" in msg


def test_executar_post_invalid_url(monkeypatch, tmp_path):
    monkeypatch.setattr(pc, "load_env", lambda interactive=True: _make_env(TARGET_URL="sem-scheme"))
    monkeypatch.setattr("core.logger.LOG_DIR", str(tmp_path))
    ok, msg = executar_post(interactive=False)
    assert ok is False
    assert "TARGET_URL" in msg


# ---------- integração (servidor HTTP local) ----------

import http.server
import threading


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/captcha.asp":
            self.send_response(200)
            self.send_header("Set-Cookie", "ASPCAPTCHA=abc123; Path=/")
            self.end_headers()
            self.wfile.write(b"<html>captcha</html>")
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/default.asp":
            length = int(self.headers.get("Content-Length", 0))
            self.rfile.read(length)
            self.send_response(200)
            self.end_headers()
            self.wfile.write("Registro efetuado com sucesso".encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


def test_executar_post_integration(monkeypatch, tmp_path):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        env = _make_env(
            TARGET_URL=f"http://127.0.0.1:{port}",
            SUCCESS_MARKERS="Registro efetuado",
        )
        monkeypatch.setattr(pc, "load_env", lambda interactive=True: env)
        monkeypatch.setattr("core.logger.LOG_DIR", str(tmp_path))

        ok, msg = executar_post(interactive=False)
        assert ok is True
    finally:
        server.shutdown()
        server.server_close()
