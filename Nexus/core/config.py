# core/config.py

import os
import json
import getpass
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken


class ConfigError(Exception):
    """Erro de configuração/credenciais (cofre ilegível ou ausente)."""

# =========================
# DIRETÓRIO HOME DO USUÁRIO
# =========================
HOME_DIR = Path.home()

# =========================
# ARQUIVOS
# =========================
KEY_FILE = HOME_DIR / "nexus_key.key"
ENV_FILE = HOME_DIR / ".nexus_env.enc"

# =========================
# VARIÁVEIS OBRIGATÓRIAS
# =========================
REQUIRED_VARS = [
    "CPF",
    "SENHA",
    "TARGET_URL"
]

OPTIONAL_VARS = [
    "WEBHOOK_URL",
    "SUCCESS_MARKERS",
    "ERROR_MARKERS",
    "CAPTCHA_PATH",
    "LOGIN_PATH",
    "LOCAL_CODE",
    "FIELD_CODE",
    "ACTION_CODE",
    "SCHEDULE",
    "HOLIDAYS",
    "API_TOKEN",
    "API_BIND",
    "API_PORT"
]


# =========================
# GERAÇÃO DE CHAVE
# =========================
def _secure_chmod(path):
    """Restringe permissões a 0600 (POSIX). Sem efeito no Windows."""
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def generate_key():
    key = Fernet.generate_key()

    with open(KEY_FILE, "wb") as f:
        f.write(key)

    _secure_chmod(KEY_FILE)

    return key


# =========================
# CARREGA CHAVE
# =========================
def load_key():
    if not KEY_FILE.exists():
        return generate_key()

    with open(KEY_FILE, "rb") as f:
        return f.read()


# =========================
# SALVA ENV CRIPTOGRAFADO
# =========================
def save_env(data: dict):
    key = load_key()
    fernet = Fernet(key)

    encrypted = fernet.encrypt(
        json.dumps(data).encode()
    )

    with open(ENV_FILE, "wb") as f:
        f.write(encrypted)

    _secure_chmod(ENV_FILE)


# =========================
# CARREGA ENV
# =========================
def load_env(interactive=True):
    # tenta ENV do SO primeiro
    env_data = {
        k: os.getenv(k)
        for k in REQUIRED_VARS + OPTIONAL_VARS
    }

    if all(env_data.get(k) for k in REQUIRED_VARS):
        return env_data

    # fallback para arquivo criptografado
    if ENV_FILE.exists():
        key = load_key()

        try:
            fernet = Fernet(key)

            with open(ENV_FILE, "rb") as f:
                decrypted = fernet.decrypt(f.read())

        except (InvalidToken, ValueError) as e:
            raise ConfigError(
                "Cofre de credenciais ilegível ou chave ausente. "
                "Apague ~/nexus_key.key e ~/.nexus_env.enc e configure "
                "as credenciais novamente."
            ) from e

        return json.loads(decrypted)

    # sem credenciais: em modo não interativo não deve travar (GUI/API)
    if not interactive:
        raise ConfigError(
            "Credenciais não configuradas. Configure via CLI ou pela janela "
            "de Configuração da interface gráfica."
        )

    # fallback manual (interativo)
    print("Preencha os dados:")

    data = {}

    for var in REQUIRED_VARS + OPTIONAL_VARS:
        if "SENHA" in var:
            data[var] = getpass.getpass(f"{var}: ")
        else:
            data[var] = input(f"{var}: ")

    save_env(data)

    return data


# =========================
# CONFIGURAÇÃO DA API WEB
# =========================
def load_api_config():
    """Lê a configuração da API web (API_TOKEN/API_BIND/API_PORT).

    Prioriza variáveis de ambiente do SO e, em seguida, o cofre criptografado.
    Não exige as credenciais do ponto (CPF/SENHA/TARGET_URL).
    """
    env_token = os.getenv("API_TOKEN")
    env_bind = os.getenv("API_BIND")
    env_port = os.getenv("API_PORT")

    vault = {}

    if ENV_FILE.exists():
        try:
            key = load_key()
            fernet = Fernet(key)

            with open(ENV_FILE, "rb") as f:
                vault = json.loads(fernet.decrypt(f.read()))

        except (InvalidToken, ValueError, OSError):
            vault = {}

    return {
        "API_TOKEN": env_token or vault.get("API_TOKEN"),
        "API_BIND": env_bind or vault.get("API_BIND") or "127.0.0.1",
        "API_PORT": env_port or vault.get("API_PORT") or "5000",
    }