#!/usr/bin/env python3
"""Gera um token de autenticação seguro para a API web do Nexus.

Uso:
    python scripts/generate_token.py [--length N] [--prefix PREFIX]

O token é gerado com `secrets.token_urlsafe`, que usa entropia do sistema
(cryptographically secure) e produz uma string sem espaços nem caracteres
especiais, adequada para uso no header `Authorization: Bearer <token>`.

Por padrão são 32 bytes de entropia (256 bits).
"""

import argparse
import secrets


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="generate_token.py",
        description="Gera um token de autenticação seguro para a API web do Nexus.",
    )
    parser.add_argument(
        "--length",
        type=int,
        default=32,
        help="Bytes de entropia (padrão: 32 = 256 bits). Mínimo: 16.",
    )
    parser.add_argument(
        "--prefix",
        default="",
        help="Prefixo opcional do token (ex.: 'nexus_').",
    )
    args = parser.parse_args()

    if args.length < 16:
        parser.error("--length deve ser pelo menos 16 bytes (128 bits de entropia)")

    print(args.prefix + secrets.token_urlsafe(args.length))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
