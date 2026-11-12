import os
import stat

import pytest

from core.config import (
    ConfigError,
    load_env,
    save_env,
    load_api_config,
    REQUIRED_VARS,
    OPTIONAL_VARS,
)


def test_save_and_load_roundtrip(isolated_config):
    data = {"CPF": "123", "SENHA": "abc", "TARGET_URL": "http://x", "WEBHOOK_URL": "http://h"}
    save_env(data)

    env = load_env(interactive=False)
    assert env["CPF"] == "123"
    assert env["WEBHOOK_URL"] == "http://h"


def test_load_env_from_os_env(monkeypatch, isolated_config):
    monkeypatch.setenv("CPF", "111")
    monkeypatch.setenv("SENHA", "s")
    monkeypatch.setenv("TARGET_URL", "http://y")

    env = load_env(interactive=False)
    assert env["CPF"] == "111"
    assert env["SENHA"] == "s"
    assert env["TARGET_URL"] == "http://y"


def test_load_env_non_interactive_without_creds_raises(isolated_config):
    with pytest.raises(ConfigError):
        load_env(interactive=False)


def test_load_env_corrupt_vault_raises(isolated_config):
    save_env({"CPF": "1", "SENHA": "2", "TARGET_URL": "http://x"})

    # corrompe o conteúdo do cofre (chave válida, dado inválido)
    isolated_config["env_file"].write_bytes(b"conteudo-corrompido")

    with pytest.raises(ConfigError):
        load_env(interactive=False)


def test_load_env_missing_key_raises(isolated_config):
    save_env({"CPF": "1", "SENHA": "2", "TARGET_URL": "http://x"})

    # remove a chave -> load_key gera uma nova chave diferente -> InvalidToken
    isolated_config["key_file"].unlink()

    with pytest.raises(ConfigError):
        load_env(interactive=False)


def test_load_api_config_from_env(monkeypatch, isolated_config):
    monkeypatch.setenv("API_TOKEN", "tok-env")
    monkeypatch.setenv("API_BIND", "0.0.0.0")
    monkeypatch.setenv("API_PORT", "7000")

    cfg = load_api_config()
    assert cfg["API_TOKEN"] == "tok-env"
    assert cfg["API_BIND"] == "0.0.0.0"
    assert cfg["API_PORT"] == "7000"


def test_load_api_config_from_vault(isolated_config):
    save_env({
        "CPF": "1", "SENHA": "2", "TARGET_URL": "http://x",
        "API_TOKEN": "tok-vault", "API_BIND": "0.0.0.0", "API_PORT": "8080",
    })

    cfg = load_api_config()
    assert cfg["API_TOKEN"] == "tok-vault"
    assert cfg["API_BIND"] == "0.0.0.0"
    assert cfg["API_PORT"] == "8080"


def test_load_api_config_defaults(isolated_config):
    cfg = load_api_config()
    assert cfg["API_TOKEN"] is None
    assert cfg["API_BIND"] == "127.0.0.1"
    assert cfg["API_PORT"] == "5000"


def test_required_and_optional_vars():
    assert "CPF" in REQUIRED_VARS
    assert "SUCCESS_MARKERS" in OPTIONAL_VARS
    assert "SCHEDULE" in OPTIONAL_VARS
    assert "API_TOKEN" in OPTIONAL_VARS


@pytest.mark.skipif(os.name != "posix", reason="chmod 0600 é POSIX")
def test_credential_files_are_0600(isolated_config):
    save_env({"CPF": "1", "SENHA": "2", "TARGET_URL": "http://x"})

    env_mode = isolated_config["env_file"].stat().st_mode & 0o777
    key_mode = isolated_config["key_file"].stat().st_mode & 0o777

    assert env_mode == 0o600
    assert key_mode == 0o600


def test_manual_fallback_uses_getpass(monkeypatch, isolated_config):
    import builtins

    monkeypatch.setattr(builtins, "input", lambda prompt="": "valor-padrao")
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "senha-secreta")

    env = load_env(interactive=True)

    assert env["SENHA"] == "senha-secreta"
    assert env["CPF"] == "valor-padrao"
