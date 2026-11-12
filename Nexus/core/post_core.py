# core/post_core.py

from core.config import load_env
from core.logger import log_event
from core.session import build_session, DEFAULT_RETRIES, SEC_FETCH_HEADERS
from core.validation import parse_markers, avaliar_resposta  # noqa: F401 (re-export)
from send_webhook import send_webhook

import requests


# =========================
# PADRÕES DO PROTOCOLO (P1-1)
# =========================
DEFAULTS = {
    "CAPTCHA_PATH": "/captcha.asp",
    "LOGIN_PATH": "/default.asp",
    "LOCAL_CODE": "5469",
    "FIELD_CODE": "2",
    "ACTION_CODE": "1",
}


def _get_config(env, key):
    """Retorna o valor configurado ou o padrão do protocolo."""
    value = env.get(key)
    return value if value not in (None, "") else DEFAULTS[key]


def _join_path(base, path):
    """Junta a URL base a um caminho, garantindo barra inicial."""
    if not path.startswith("/"):
        path = "/" + path
    return base.rstrip("/") + path


def _validate_url(url):
    """Valida a TARGET_URL (exige esquema http/https)."""
    if not url or not url.startswith(("http://", "https://")):
        raise ValueError(
            "TARGET_URL inválida: informe uma URL completa (http:// ou https://)."
        )
    return url


# =========================
# FUNÇÃO PRINCIPAL
# =========================
def _count_attempts(response, retries):
    """Retorna o número de tentativas realizadas (1 + retries executados)."""
    raw = getattr(response, "raw", None)
    retries_obj = getattr(raw, "retries", None)
    total = getattr(retries_obj, "total", None)

    if total is not None:
        return int(total) + 1

    return 1


def _mask_cpf(cpf):
    """Mascara o CPF mantendo apenas os 3 primeiros dígitos (ex.: 123*******)."""
    cpf = cpf or ""
    if len(cpf) <= 3:
        return "*" * len(cpf)
    return cpf[:3] + "*" * (len(cpf) - 3)


def _finalize(env, *, status_code, reason, body, attempts, msg, sucesso, cpf_masked=None, operation=None):
    """Propaga o resultado ao webhook e ao log, devolvendo (sucesso, msg)."""
    outcome = "ok" if sucesso else "falha"

    webhook_ok = None
    webhook_url = env.get("WEBHOOK_URL")
    if webhook_url:
        try:
            send_webhook(
                url=webhook_url,
                status=status_code if status_code is not None else "-",
                reason=reason or "",
                body=body or "",
                outcome=outcome,
                message=msg,
                cpf_masked=cpf_masked,
                operation=operation,
            )
            webhook_ok = True
        except Exception:
            webhook_ok = False

    log_event({
        "status": status_code if status_code is not None else "",
        "outcome": outcome,
        "message": msg,
        "attempts": attempts,
        "webhook_ok": "" if webhook_ok is None else ("true" if webhook_ok else "false"),
    })

    return sucesso, msg


def executar_post(interactive=True) -> tuple[bool, str]:
    """Executa o fluxo de batimento (captcha -> login) e retorna (sucesso, msg)."""
    env = load_env(interactive=interactive)

    cpf = env["CPF"]
    senha = env["SENHA"]

    try:
        url = _validate_url(env["TARGET_URL"])
    except ValueError as e:
        return False, str(e)

    success_markers = parse_markers(env.get("SUCCESS_MARKERS"))
    error_markers = parse_markers(env.get("ERROR_MARKERS"))

    captcha_path = _get_config(env, "CAPTCHA_PATH")
    login_path = _get_config(env, "LOGIN_PATH")
    local_code = _get_config(env, "LOCAL_CODE")
    field_code = _get_config(env, "FIELD_CODE")
    action_code = _get_config(env, "ACTION_CODE")

    cpf_masked = _mask_cpf(cpf)

    session = build_session()

    # =========================
    # 1. GET CAPTCHA
    # =========================
    captcha_url = _join_path(url, captcha_path)

    try:
        resp_captcha = session.get(
            captcha_url,
            headers={
                "Referer": url,
                **SEC_FETCH_HEADERS,
            },
            timeout=15,
        )

        if resp_captcha.status_code >= 400:
            return _finalize(
                env,
                status_code=resp_captcha.status_code,
                reason=resp_captcha.reason,
                body="",
                attempts=1,
                msg=f"Erro captcha: {resp_captcha.status_code}",
                sucesso=False,
                cpf_masked=cpf_masked,
                operation=action_code,
            )

    except requests.RequestException as e:
        return _finalize(
            env,
            status_code=None,
            reason="",
            body="",
            attempts=0,
            msg=f"Erro captcha: {e}",
            sucesso=False,
            cpf_masked=cpf_masked,
            operation=action_code,
        )

    captcha_cookie = session.cookies.get("ASPCAPTCHA")

    # =========================
    # 2. POST LOGIN
    # =========================
    post_url = _join_path(url, login_path)

    dados = {
        "acao": action_code,
        "txtValor": cpf,
        "txtSenha": senha,
        "cboCampo": field_code,
        "chkAdicPer": "0",
        "chkAdicIns": "0",
        "chkAdicEmb": "0",
        "LOCALIZACAO": "",
        "captchacode": captcha_cookie or "",
        "cboLocal": local_code,
    }

    try:
        response = session.post(
            post_url,
            data=dados,
            headers={
                "Origin": url.rstrip("/"),
                "Referer": post_url,
                "Content-Type": "application/x-www-form-urlencoded",
                **SEC_FETCH_HEADERS,
            },
            timeout=20,
            allow_redirects=True,
        )

    except requests.exceptions.RetryError as e:
        return _finalize(
            env,
            status_code=None,
            reason="",
            body="",
            attempts=DEFAULT_RETRIES + 1,
            msg=f"Falha após tentativas de retry: {e}",
            sucesso=False,
            cpf_masked=cpf_masked,
            operation=action_code,
        )

    except requests.RequestException as e:
        return _finalize(
            env,
            status_code=None,
            reason="",
            body="",
            attempts=0,
            msg=f"Erro POST: {e}",
            sucesso=False,
            cpf_masked=cpf_masked,
            operation=action_code,
        )

    # =========================
    # AVALIAÇÃO DO RESULTADO
    # =========================
    attempts = _count_attempts(response, DEFAULT_RETRIES)

    sucesso, msg = avaliar_resposta(
        response.status_code,
        response.text,
        success_markers,
        error_markers,
    )

    return _finalize(
        env,
        status_code=response.status_code,
        reason=response.reason,
        body=response.text,
        attempts=attempts,
        msg=msg,
        sucesso=sucesso,
        cpf_masked=cpf_masked,
        operation=action_code,
    )
