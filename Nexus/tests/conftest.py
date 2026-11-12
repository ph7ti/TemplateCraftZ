import sys
import os

# garante que a raiz do projeto seja importável (core/, cli/, web/)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

import core.config as config_module
import core.logger as logger_module


@pytest.fixture
def isolated_config(monkeypatch, tmp_path):
    """Isola KEY_FILE/ENV_FILE em um diretório temporário."""
    key_file = tmp_path / "nexus_key.key"
    env_file = tmp_path / ".nexus_env.enc"

    monkeypatch.setattr(config_module, "KEY_FILE", key_file)
    monkeypatch.setattr(config_module, "ENV_FILE", env_file)

    return {"key_file": key_file, "env_file": env_file}


@pytest.fixture
def isolated_logdir(monkeypatch, tmp_path):
    """Isola LOG_DIR em um diretório temporário."""
    monkeypatch.setattr(logger_module, "LOG_DIR", str(tmp_path))
    return str(tmp_path)


@pytest.fixture
def sample_env():
    return {
        "CPF": "12345678900",
        "SENHA": "minha-senha",
        "TARGET_URL": "http://ponto.example.com",
    }
