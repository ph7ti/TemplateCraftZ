"""Validação do resultado do POST (P3-1).

Separa a avaliação de sucesso/erro do fluxo HTTP, tornando-a uma função
pura e testável.
"""


def parse_markers(value):
    """Converte string separada por vírgula em lista de substrings (sem vazios)."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(m).strip() for m in value if str(m).strip()]
    return [m.strip() for m in str(value).split(",") if m.strip()]


def avaliar_resposta(status_code, body, success_markers=None, error_markers=None) -> tuple[bool, str]:
    """Avalia se o apontamento foi efetivado de fato.

    Regras (D1):
      1. status >= 400 é sempre falha.
      2. Se SUCCESS_MARKERS estiver configurado, o corpo DEVE conter ao menos
         um marcador de sucesso; caso contrário, é falha.
      3. Se ERROR_MARKERS estiver configurado, qualquer ocorrência de um
         marcador de erro torna o resultado falha (prevalece sobre sucesso).
      4. Sem marcadores configurados, fallback para status 2xx/3xx.

    Retorna (sucesso: bool, mensagem: str).
    """
    body = body or ""
    success_markers = success_markers or []
    error_markers = error_markers or []

    if status_code is not None and status_code >= 400:
        return False, f"Falha HTTP: status {status_code}"

    for marker in error_markers:
        if marker in body:
            return False, f"Marcador de erro detectado: {marker!r}"

    if success_markers:
        for marker in success_markers:
            if marker in body:
                return True, f"Status {status_code}, marcador de sucesso detectado"
        return False, "Marcador de sucesso não encontrado na resposta"

    if status_code is not None and 200 <= status_code < 400:
        return True, f"Status {status_code}"
    return False, f"Status {status_code}"
