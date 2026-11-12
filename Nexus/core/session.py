"""Montagem da sessão HTTP (P3-1).

Headers que simulam um navegador Chrome e configuração de retry,
extraídos para uma função pura e testável.
"""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

SESSION_HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

SEC_FETCH_HEADERS = {
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-User": "?1",
    "Sec-Fetch-Dest": "document",
}

DEFAULT_RETRIES = 3
DEFAULT_STATUS_FORCELIST = (429, 500, 502, 503, 504)


def build_session(
    retries: int = DEFAULT_RETRIES,
    status_forcelist: tuple = DEFAULT_STATUS_FORCELIST,
    backoff_factor: float = 0.8,
    raise_on_status: bool = True,
) -> requests.Session:
    """Cria uma `requests.Session` com headers de navegador e retry configurado."""
    session = requests.Session()
    session.headers.update(SESSION_HEADERS)

    retry = Retry(
        total=retries,
        status_forcelist=status_forcelist,
        allowed_methods=("GET", "POST"),
        backoff_factor=backoff_factor,
        raise_on_status=raise_on_status,
    )

    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    return session
