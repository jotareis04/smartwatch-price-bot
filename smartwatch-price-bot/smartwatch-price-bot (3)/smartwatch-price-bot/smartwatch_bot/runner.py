"""Orquestrador principal: coleta preços, filtra, avalia alertas e notifica."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
import time

from smartwatch_bot.alerts import evaluate_offers
from smartwatch_bot.config import AppConfig
from smartwatch_bot.filters import filter_and_sort_offers
from smartwatch_bot.models import Alert, Offer
from smartwatch_bot.notifier import TelegramNotifier, format_brl
from smartwatch_bot.scrapers import (
    AliExpressBrazilScraper,
    AmazonBrazilScraper,
    BaseScraper,
    GatryScraper,
    GoogleShoppingScraper,
    KabumScraper,
    MagaluScraper,
    MercadoLivreScraper,
    PelandoScraper,
    ShopeeBrazilScraper,
)
from smartwatch_bot.storage import PriceStorage

logger = logging.getLogger(__name__)
BRT = timezone(timedelta(hours=-3))


@dataclass
class RunReport:
    """Resumo de uma execução completa de verificação."""

    offers_by_product: dict[str, list[Offer]]
    alerts_triggered: list[Alert]
    alerts_sent: int
    daily_report_sent: bool = False


def build_scrapers(config: AppConfig) -> list[BaseScraper]:
    """Instancia os scrapers habilitados em config.yaml."""
    has_google_shopping = bool(
        config.serpapi_api_key and "google_shopping" in [s.strip().lower() for s in config.settings.stores]
    )
    has_ml_auth = bool(
        config.ml_access_token or (config.ml_client_id and config.ml_client_secret)
    )

    scrapers: list[BaseScraper] = []
    for store in config.settings.stores:
        key = store.strip().lower()
        if key == "google_shopping":
            scrapers.append(GoogleShoppingScraper(api_key=config.serpapi_api_key))
        elif key == "mercadolivre":
            if has_google_shopping and not has_ml_auth:
                logger.debug(
                    "Mercado Livre coberto via Google Shopping (sem credenciais diretas ML)."
                )
                continue
            scrapers.append(
                MercadoLivreScraper(
                    access_token=config.ml_access_token,
                    client_id=config.ml_client_id,
                    client_secret=config.ml_client_secret,
                )
            )
        elif key == "amazon":
            scrapers.append(AmazonBrazilScraper())
        elif key == "kabum":
            scrapers.append(KabumScraper())
        elif key == "magalu":
            if has_google_shopping:
                logger.debug("Magalu coberta via Google Shopping.")
                continue
            scrapers.append(MagaluScraper())
        elif key == "shopee":
            if has_google_shopping:
                logger.debug("Shopee coberta via Google Shopping.")
                continue
            scrapers.append(ShopeeBrazilScraper())
        elif key in {"aliexpress_br", "aliexpress"}:
            scrapers.append(AliExpressBrazilScraper())
        elif key == "pelando":
            scrapers.append(PelandoScraper())
        elif key == "gatry":
            scrapers.append(GatryScraper())
        else:
            logger.warning("Loja desconhecida ignorada em config.yaml: %s", store)
    return scrapers


def run_check(
    config: AppConfig,
    dry_run: bool = False,
    scrapers: list[BaseScraper] | None = None,
    notifier: TelegramNotifier | None = None,
    force_daily_report: bool = False,
    now: datetime | None = None,
) -> RunReport:
    """Executa uma rodada completa de busca, filtragem, alertas e resumo diário."""
    storage = PriceStorage(config.settings.state_file)
    active_scrapers = scrapers if scrapers is not None else build_scrapers(config)
    tg = notifier or TelegramNotifier(
        config.telegram_bot_token, config.telegram_chat_id
    )

    offers_by_product: dict[str, list[Offer]] = {}
    all_alerts: list[Alert] = []
    sent_count = 0

    for product in config.products:
        logger.info("Pesquisando: %s", product.name)
        raw_offers: list[Offer] = []

        for scraper in active_scrapers:
            for query in product.queries:
                found = scraper.search(
                    product_id=product.id,
                    query=query,
                    limit=config.settings.max_results_per_store,
                )
                logger.debug(
                    "[%s] '%s' retornou %d anúncios brutos",
                    scraper.store_name,
                    query,
                    len(found),
                )
                raw_offers.extend(found)
                # Pequena pausa amigável entre requisições
                time.sleep(0.5)

        valid_offers = filter_and_sort_offers(
            raw_offers, product, config.global_exclude_keywords
        )
        offers_by_product[product.id] = valid_offers

        if not valid_offers:
            logger.info("  -> Nenhuma oferta válida encontrada para %s.", product.name)
            continue

        best = valid_offers[0]
        logger.info(
            "  -> Melhor oferta: %s em %s (%s)",
            format_brl(best.effective_price),
            best.store,
            best.title[:70],
        )

        alerts = evaluate_offers(product, valid_offers, storage, config.settings)
        all_alerts.extend(alerts)

        for alert in alerts:
            if dry_run:
                logger.info(
                    "  [DRY-RUN] Alerta gerado (%s): %s - %s",
                    ", ".join(r.value for r in alert.reasons),
                    alert.product_name,
                    format_brl(alert.offer.effective_price),
                )
            else:
                if tg.send_alert(alert):
                    sent_count += 1
                    storage.mark_notified(product.id, alert.offer)

        if not dry_run:
            storage.record_best_offer(product.id, best)

    # Resumo diário com valores do dia em todas as lojas (do maior para o menor)
    now_brt = (now or datetime.now(timezone.utc)).astimezone(BRT)
    today_iso = now_brt.strftime("%Y-%m-%d")
    today_br = now_brt.strftime("%d/%m/%Y")
    should_send_daily = force_daily_report or (
        config.settings.daily_report_enabled
        and storage.last_daily_report_date != today_iso
        and now_brt.hour >= config.settings.daily_report_hour_brt
    )

    daily_sent = False
    if should_send_daily:
        if dry_run:
            logger.info("[DRY-RUN] Resumo diário de preços (%s) seria enviado.", today_br)
        else:
            if tg.send_daily_report(config.products, offers_by_product, today_br):
                daily_sent = True
                storage.last_daily_report_date = today_iso
                logger.info("Resumo diário de preços (%s) enviado no Telegram.", today_br)

    if not dry_run:
        storage.save()

    return RunReport(
        offers_by_product=offers_by_product,
        alerts_triggered=all_alerts,
        alerts_sent=sent_count,
        daily_report_sent=daily_sent,
    )
