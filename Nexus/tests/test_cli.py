from cli import cli as cli


def test_version(capsys):
    assert cli.main(["--version"]) == cli.EXIT_OK
    assert "0.2.0" in capsys.readouterr().out


def test_invalid_delay(capsys):
    assert cli.main(["--delay", "0"]) == cli.EXIT_FAIL


def test_negative_delay(capsys):
    assert cli.main(["--delay", "-5"]) == cli.EXIT_FAIL


def test_invalid_log(capsys):
    assert cli.main(["--log", "0"]) == cli.EXIT_FAIL


def test_mask():
    assert cli._mask("12345678900", 3) == "123********"
    assert cli._mask("ab", 3) == "**"
    assert cli._mask(None, 3) == ""


def test_dry_run_without_creds(monkeypatch):
    def _raise(*a, **k):
        raise cli.ConfigError("sem creds")

    monkeypatch.setattr(cli, "load_env", _raise)
    assert cli.executar_imediato(dry_run=True) == cli.EXIT_FAIL


def test_dry_run_ok(monkeypatch, capsys):
    env = {"CPF": "12345678900", "SENHA": "s", "TARGET_URL": "http://x"}
    monkeypatch.setattr(cli, "load_env", lambda interactive=False: env)

    assert cli.executar_imediato(dry_run=True) == cli.EXIT_OK

    out = capsys.readouterr().out
    assert "123*******" in out
    assert "http://x" in out


def test_schedule_without_creds(monkeypatch):
    def _raise(*a, **k):
        raise cli.ConfigError("sem creds")

    monkeypatch.setattr(cli, "load_env", _raise)
    assert cli.executar_recorrente() == cli.EXIT_FAIL
