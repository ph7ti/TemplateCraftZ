import send_webhook as sw


def test_build_card_has_no_empty_textblock():
    card = sw._build_adaptive_card_post_result(
        time_str="16/08/2026 23:00:00",
        status=200,
        reason="OK",
        body="<html>corpo</html>",
        outcome="ok",
        message="Sucesso",
    )

    assert card["type"] == "AdaptiveCard"

    # todo TextBlock deve possuir texto não vazio (regressão do TextBlock vazio)
    for block in card["body"]:
        if block.get("type") == "TextBlock":
            assert block.get("text"), "TextBlock sem text encontrado"


def test_build_card_contains_outcome():
    card = sw._build_adaptive_card_post_result(
        time_str="t", status=200, reason="OK", body="b", outcome="falha", message="erro"
    )

    facts = card["body"][1]["items"][0]["facts"]
    titles = [f["title"] for f in facts]
    assert "Outcome" in titles

    outcome_fact = next(f for f in facts if f["title"] == "Outcome")
    assert outcome_fact["value"] == "falha"


def test_build_card_includes_cpf_and_operation():
    card = sw._build_adaptive_card_post_result(
        time_str="t",
        status=200,
        reason="OK",
        body="b",
        cpf_masked="123*******",
        operation="1",
    )

    facts = card["body"][1]["items"][0]["facts"]
    titles = {f["title"]: f["value"] for f in facts}
    assert titles["CPF"] == "123*******"
    assert titles["Operação"] == "1"


def test_build_card_without_cpf_and_operation():
    card = sw._build_adaptive_card_post_result(
        time_str="t", status=200, reason="OK", body="b"
    )

    facts = card["body"][1]["items"][0]["facts"]
    titles = [f["title"] for f in facts]
    assert "CPF" not in titles
    assert "Operação" not in titles


def test_envelope():
    payload = sw._envelope_attachments({"type": "AdaptiveCard"})
    assert payload["attachments"][0]["contentType"] == "application/vnd.microsoft.card.adaptive"
    assert payload["attachments"][0]["content"] == {"type": "AdaptiveCard"}


def test_send_webhook_posts_envelope(monkeypatch):
    sent = {}

    class FakeResp:
        status_code = 200

    def fake_post(url, data=None, headers=None, timeout=None):
        sent["url"] = url
        sent["data"] = data
        sent["headers"] = headers
        return FakeResp()

    monkeypatch.setattr(sw.requests, "post", fake_post)

    resp = sw.send_webhook(url="http://flow", status=200, reason="OK", body="b")

    assert resp.status_code == 200
    assert sent["url"] == "http://flow"
    assert "attachments" in __import__("json").loads(sent["data"])
