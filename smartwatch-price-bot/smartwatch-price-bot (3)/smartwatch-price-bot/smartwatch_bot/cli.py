"""Interface de linha de comando (CLI) do bot monitor de smartwatches."""

from __future__ import annotations

import argparse
import logging
import sys
import time

from smartwatch_bot.config import load_config
from smartwatch_bot.notifier import TelegramNotifier, format_brl
from smartwatch_bot.runner import run_check
from smartwatch_bot.storage import PriceStorage


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _print_summary(config_path: str) -> int:
    config = load_config(config_path)
    storage = PriceStorage(config.settings.state_file)
    print("\n=== Resumo de Menores Preços Registrados ===")
    for product in config.products:
        state = storage.get_product_state(product.id)
        if state.all_time_low is None:
            print(f"• {product.name}: ainda sem histórico registrado.")
        else:
            avg_str = (
                format_brl(state.average_price)
                if state.average_price is not None
                else "N/D"
            )
            print(
                f"• {product.name}: menor histórico {format_brl(state.all_time_low)} "
                f"({state.all_time_low_store}) | média: {avg_str} | "
                f"último: {format_brl(state.last_best_price or 0)}"
            )
            if state.all_time_low_url:
                print(f"  Link: {state.all_time_low_url}")
    print()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="smartwatch-bot",
        description="Bot monitor de preços, promoções e cupons de smartwatches.",
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Caminho para o arquivo config.yaml (padrão: config.yaml).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--once",
        action="store_true",
        help="Executa uma única verificação e encerra (padrão).",
    )
    mode.add_argument(
        "--loop",
        action="store_true",
        help="Roda continuamente verificando preços no intervalo configurado.",
    )
    mode.add_argument(
        "--test-telegram",
        action="store_true",
        help="Envia uma mensagem de teste para o Telegram configurado e encerra.",
    )
    mode.add_argument(
        "--get-chat-id",
        action="store_true",
        help="Descobre automaticamente seu TELEGRAM_CHAT_ID a partir das mensagens enviadas ao seu bot.",
    )
    mode.add_argument(
        "--summary",
        action="store_true",
        help="Exibe o resumo dos menores preços salvos em data/state.json.",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=None,
        help="Intervalo em minutos para o modo --loop (sobrescreve config.yaml).",
    )
    parser.add_argument(
        "--daily-report",
        action="store_true",
        help="Força o envio imediato do resumo com os valores do dia no Telegram.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Busca e exibe ofertas sem enviar mensagens no Telegram nem salvar histórico.",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Ativa logs detalhados (DEBUG).",
    )

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)

    if args.summary:
        return _print_summary(args.config)

    config = load_config(args.config)

    if args.get_chat_id:
        notifier = TelegramNotifier(config.telegram_bot_token, None)
        chats = notifier.fetch_chat_ids()
        if not chats:
            print(
                "Nenhum chat encontrado ainda.\n"
                "1. Abra o Telegram, entre na conversa com o SEU bot e envie 'oi'.\n"
                "2. Rode este comando novamente.",
                file=sys.stderr,
            )
            return 1
        print("Chat IDs encontrados no seu bot:")
        for cid, name in chats:
            print(f"  TELEGRAM_CHAT_ID={cid}  ({name})")
        return 0

    if args.test_telegram:
        notifier = TelegramNotifier(config.telegram_bot_token, config.telegram_chat_id)
        ok = notifier.send_test_message()
        if ok:
            print("Mensagem de teste enviada com sucesso para o Telegram!")
            return 0
        print(
            "Erro ao enviar mensagem. Verifique TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID.",
            file=sys.stderr,
        )
        return 1

    if args.loop:
        interval_min = args.interval or config.settings.check_interval_minutes
        logging.info(
            "Iniciando monitoramento contínuo a cada %d minuto(s). Ctrl+C para sair.",
            interval_min,
        )
        try:
            while True:
                report = run_check(
                    config,
                    dry_run=args.dry_run,
                    force_daily_report=args.daily_report,
                )
                logging.info(
                    "Rodada concluída: %d alerta(s) disparado(s), %d enviado(s).",
                    len(report.alerts_triggered),
                    report.alerts_sent,
                )
                time.sleep(max(1, interval_min) * 60)
        except KeyboardInterrupt:
            logging.info("Monitoramento interrompido pelo usuário.")
            return 0

    # Padrão: --once
    report = run_check(
        config,
        dry_run=args.dry_run,
        force_daily_report=args.daily_report,
    )
    logging.info(
        "Verificação concluída: %d alerta(s) disparado(s), %d enviado(s), resumo diário: %s.",
        len(report.alerts_triggered),
        report.alerts_sent,
        "enviado" if report.daily_report_sent else "não enviado",
    )
    return 0
