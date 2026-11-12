# send_webhook.py
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional

import requests
from zoneinfo import ZoneInfo


def _envelope_attachments(card: Dict[str, Any]) -> Dict[str, Any]:
    """
    Embala o Adaptive Card no formato esperado pelo Power Automate/Teams.
    """
    return {
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": card,
            }
        ]
    }


def _post_to_flow(
    flow_uri: str,
    payload: Dict[str, Any],
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 30,
    max_retries: int = 3,
    backoff_sec: float = 1.5,
) -> requests.Response:
    """
    Envia o payload ao endpoint HTTP (Power Automate) com simples retentativas.
    """
    if headers is None:
        headers = {"Content-Type": "application/json; charset=utf-8"}

    data = json.dumps(payload, ensure_ascii=False)
    attempt = 0

    while True:
        try:
            resp = requests.post(flow_uri, data=data, headers=headers, timeout=timeout)
            if 200 <= resp.status_code < 300:
                return resp
            # HTTP errors -> tentar novamente até esgotar
            attempt += 1
            if attempt > max_retries:
                resp.raise_for_status()
            time.sleep(backoff_sec * attempt)
        except requests.RequestException:
            attempt += 1
            if attempt > max_retries:
                raise
            time.sleep(backoff_sec * attempt)


def _build_adaptive_card_post_result(
    *,
    time_str: str,
    status: str | int,
    reason: str,
    body: str,
    outcome: Optional[str] = None,
    message: Optional[str] = None,
    cpf_masked: Optional[str] = None,
    operation: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Monta um Adaptive Card 1.5 simples contendo:
    Time, Status, Outcome, Reason, CPF (mascarado), Operação, message e body.
    """
    facts: list = [
        {"title": "Time", "value": time_str},
        {"title": "Status", "value": str(status)},
        {"title": "Outcome", "value": outcome or "-"},
        {"title": "Reason", "value": reason if reason else "-"},
    ]

    if cpf_masked:
        facts.append({"title": "CPF", "value": cpf_masked})

    if operation:
        facts.append({"title": "Operação", "value": operation})

    card_body: list = [
        {
            "type": "TextBlock",
            "text": "Resultado do POST",
            "weight": "Bolder",
            "size": "Medium",
            "wrap": True,
        },
        {
            "type": "Container",
            "style": "emphasis",
            "bleed": True,
            "items": [
                {
                    "type": "FactSet",
                    "facts": facts,
                }
            ],
        },
    ]

    if message:
        card_body.append(
            {
                "type": "TextBlock",
                "text": message,
                "wrap": True,
            }
        )

    card_body.append(
        {
            "type": "TextBlock",
            "text": body if body else "-",
            "wrap": True,
        }
    )

    card: Dict[str, Any] = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.5",
        "body": card_body,
    }
    return card


def send_webhook(
    *,
    url: str,
    status: int | str,
    reason: str,
    body: str,
    outcome: Optional[str] = None,
    message: Optional[str] = None,
    cpf_masked: Optional[str] = None,
    operation: Optional[str] = None,
    timezone: str = "America/Sao_Paulo",
    truncate_body: int = 4000,
    timeout: int = 30,
) -> requests.Response:
    """
    Envia um webhook (Adaptive Card 1.5) com os campos: Time, Status, Outcome,
    Reason, CPF (mascarado), Operação, message e body.

    Parâmetros:
      - url: Endpoint HTTP do Power Automate/Power Apps.
      - status: Status do POST (ex.: response.status_code).
      - reason: Motivo/descrição (ex.: response.reason).
      - body: Corpo da resposta a ser incluído no card.
      - outcome: Resultado da avaliação ("ok" ou "falha").
      - message: Mensagem descritiva do resultado.
      - cpf_masked: CPF mascarado (ex.: "123*******").
      - operation: Tipo de operação (valor de `acao`).
      - timezone: Timezone para a hora da execução.
      - truncate_body: Limite de caracteres para o body no card.
      - timeout: Timeout da requisição ao Flow.
    """
    now = datetime.now(ZoneInfo(timezone))
    time_str = now.strftime("%d/%m/%Y %H:%M:%S")

    body_str = body or ""
    if truncate_body and len(body_str) > truncate_body:
        body_str = body_str[:truncate_body] + f"\n…(truncado em {truncate_body} caracteres)"

    card = _build_adaptive_card_post_result(
        time_str=time_str,
        status=status,
        reason=reason or "",
        body=body_str,
        outcome=outcome,
        message=message,
        cpf_masked=cpf_masked,
        operation=operation,
    )
    payload = _envelope_attachments(card)
    return _post_to_flow(url, payload, timeout=timeout)