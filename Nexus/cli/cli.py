import sys
import os

# 🔧 garantir import do core
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import argparse
import time
from datetime import datetime, timedelta

from core.post_core import executar_post
from core.config import load_env, ConfigError
from core.logger import read_logs
from core.scheduler import parse_times, parse_holidays, next_run, load_last_run, save_last_run

VERSION = "0.2.0-beta"

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_CANCELLED = 2


def _mask(value, visible=3):
    value = value or ""
    if len(value) <= visible:
        return "*" * len(value)
    return value[:visible] + "*" * (len(value) - visible)


def executar_imediato(dry_run=False, interactive=True):
    if dry_run:
        try:
            env = load_env(interactive=False)
        except ConfigError as e:
            print(f"[ERRO] {e}", file=sys.stderr)
            return EXIT_FAIL

        print("[DRY-RUN] Simulação de envio iniciada...")
        print("----- CONFIG -----")
        print(f"CPF: {_mask(env.get('CPF'), 3)}")
        print(f"SENHA: {_mask(env.get('SENHA'))}")
        print(f"URL: {env.get('TARGET_URL')}")
        print(f"Webhook: {(env.get('WEBHOOK_URL') or '')[:60]}[...]")
        print(f"SUCCESS_MARKERS: {env.get('SUCCESS_MARKERS') or '(não configurado)'}")
        print(f"ERROR_MARKERS: {env.get('ERROR_MARKERS') or '(não configurado)'}")
        print("------------------")
        print("[DRY-RUN] Nenhuma requisição foi enviada.")
        return EXIT_OK

    try:
        sucesso, msg = executar_post(interactive=interactive)
    except ConfigError as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        return EXIT_FAIL

    if sucesso:
        print(f"[OK] {msg}")
        print("Encerrando...")
        time.sleep(3)
        return EXIT_OK
    else:
        print(f"[ERRO] {msg}", file=sys.stderr)
        return EXIT_FAIL


def executar_agendado(minutos, dry_run=False, interactive=True):
    horario = datetime.now() + timedelta(minutes=minutos)

    print(f"[INFO] Envio agendado para: {horario.strftime('%H:%M:%S')}")
    if dry_run:
        print("[INFO] Modo DRY-RUN ativo")

    print("Pressione CTRL+C para cancelar...")

    try:
        total_segundos = minutos * 60

        for i in range(total_segundos):
            restante = total_segundos - i

            if restante % 10 == 0 or restante <= 10:
                print(f"⏳ Faltam {restante}s...", end="\r")

            time.sleep(1)

        print("\n[INFO] Executando envio...")
        return executar_imediato(dry_run=dry_run, interactive=interactive)

    except KeyboardInterrupt:
        print("\n[INFO] Agendamento cancelado pelo usuário.")
        return EXIT_CANCELLED


def _show_config():
    try:
        env = load_env(interactive=False)
    except ConfigError as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        return EXIT_FAIL

    print("----- CONFIG -----")
    print(f"CPF: {_mask(env.get('CPF'), 3)}")
    print(f"SENHA: {_mask(env.get('SENHA'))}")
    print(f"TARGET_URL: {env.get('TARGET_URL')}")
    print(f"WEBHOOK_URL: {_mask(env.get('WEBHOOK_URL'), 8)}")
    print(f"SUCCESS_MARKERS: {env.get('SUCCESS_MARKERS') or '(não configurado)'}")
    print(f"ERROR_MARKERS: {env.get('ERROR_MARKERS') or '(não configurado)'}")
    print(f"CAPTCHA_PATH: {env.get('CAPTCHA_PATH') or '/captcha.asp'}")
    print(f"LOGIN_PATH: {env.get('LOGIN_PATH') or '/default.asp'}")
    print("------------------")
    return EXIT_OK


def _show_logs(limit):
    rows = read_logs(limit=limit)

    if not rows:
        print("[INFO] Nenhum registro de log encontrado.")
        return EXIT_OK

    for row in rows:
        ts = row["local_time"] or row["timestamp_utc"]
        print(f"{ts} | status={row['status']} | outcome={row['outcome'] or '-'} | {row['message']}")

    return EXIT_OK


def _sleep_interruptible(seconds):
    end = time.time() + seconds

    while True:
        remaining = end - time.time()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 1))


def executar_recorrente(interactive=True):
    try:
        env = load_env(interactive=False)
    except ConfigError as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        return EXIT_FAIL

    try:
        times = parse_times(env.get("SCHEDULE"))
        holidays = parse_holidays(env.get("HOLIDAYS"))
    except ValueError as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        return EXIT_FAIL

    if not times:
        print(
            "[ERRO] SCHEDULE não configurado. "
            "Ex.: SCHEDULE=\"08:45,13:00,14:20,18:00\"",
            file=sys.stderr,
        )
        return EXIT_FAIL

    print("[INFO] Agenda diária ativa (dias úteis):")
    print("       " + ", ".join(f"{h:02d}:{m:02d}" for h, m in times))

    if holidays:
        print("[INFO] Feriados: " + ", ".join(str(d) for d in sorted(holidays)))

    print("[INFO] Pressione CTRL+C para encerrar...")

    try:
        while True:
            now = datetime.now()
            nxt = next_run(times, now=now, holidays=holidays)

            if nxt is None:
                print("[ERRO] Não foi possível calcular o próximo disparo.", file=sys.stderr)
                return EXIT_FAIL

            seconds = max(1, int((nxt - now).total_seconds()))
            print(f"[INFO] Próximo envio: {nxt.strftime('%d/%m/%Y %H:%M:%S')}")

            _sleep_interruptible(seconds)

            now = datetime.now()
            last_run = load_last_run()

            # evita re-disparar o mesmo horário logo após um reinício
            if last_run and (now - last_run) < timedelta(minutes=1):
                continue

            print("[INFO] Executando envio...")
            executar_imediato(dry_run=False, interactive=interactive)
            save_last_run(datetime.now())

    except KeyboardInterrupt:
        print("\n[INFO] Agenda encerrada pelo usuário.")
        return EXIT_CANCELLED


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="""
CLI para envio de POST com suporte a execução imediata ou agendada.

Funcionalidades:
- Envio imediato
- Agendamento por minutos
- Simulação (dry-run)
- Exibição de configuração e logs
""",
        formatter_class=argparse.RawTextHelpFormatter,
        epilog="""
Exemplos:

1) Enviar imediatamente:
   python cli/cli.py

2) Agendar envio em 5 minutos:
   python cli/cli.py --delay 5

3) Simular envio (sem executar):
   python cli/cli.py --dry-run

4) Simular envio agendado:
   python cli/cli.py --delay 5 --dry-run

Exit codes: 0=sucesso, 1=falha, 2=agendamento cancelado
""",
    )

    parser.add_argument(
        "--delay",
        type=int,
        help="Tempo em minutos para agendar o envio"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula a execução sem enviar requisições ou gerar logs"
    )

    parser.add_argument(
        "--version",
        action="store_true",
        help="Exibe a versão e sai"
    )

    parser.add_argument(
        "--show-config",
        action="store_true",
        help="Exibe a configuração atual (valores sensíveis mascarados)"
    )

    parser.add_argument(
        "--log",
        type=int,
        const=20,
        nargs="?",
        metavar="N",
        help="Exibe os últimos N registros de log (padrão: 20)"
    )

    parser.add_argument(
        "--schedule",
        action="store_true",
        help="Executa em agenda diária recorrente (SCHEDULE), pulando fins de semana e feriados"
    )

    parser.add_argument(
        "--no-input",
        action="store_true",
        help="Não solicita entrada interativa de credenciais (falha se não configuradas)"
    )

    args = parser.parse_args(argv)

    interactive = not args.no_input

    if args.version:
        print(f"Nexus Ponto Digital {VERSION}")
        return EXIT_OK

    if args.show_config:
        return _show_config()

    if args.log is not None:
        if args.log <= 0:
            print("[ERRO] --log deve ser um número positivo", file=sys.stderr)
            return EXIT_FAIL
        return _show_logs(args.log)

    if args.schedule:
        return executar_recorrente(interactive=interactive)

    if args.delay is not None:
        if args.delay <= 0:
            print("[ERRO] --delay deve ser um número positivo de minutos", file=sys.stderr)
            return EXIT_FAIL
        return executar_agendado(args.delay, dry_run=args.dry_run, interactive=interactive)

    return executar_imediato(dry_run=args.dry_run, interactive=interactive)


if __name__ == "__main__":
    sys.exit(main())
