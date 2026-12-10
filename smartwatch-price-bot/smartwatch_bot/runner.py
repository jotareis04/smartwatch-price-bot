"""Orquestrador principal: coleta preços, filtra, avalia alertas e notifica."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import time

from smartwatch_bot.alerts import evaluate_offers
from smartwatch_bot.config import AppConfig
from smartwatch_bot.filters import filter_and_sort_offers
from smartwatch_bot.models import Alert, Offer
from smartwatch_bot.notifier import TelegramNotifier, format_brl
from smartwatch_bot.scrapers import AmazonBrazilScraper, BaseScraper, MercadoLivreScraper
from smartwatch_bot.storage import PriceStorage

logger = logging.getLogger(__name__)


@dataclass
class RunReport:
    """Resumo de uma execução completa de verificação."""

    offers_by_product: dict[str, list[Offer]]
    alerts_triggered: list[Alert]
    alerts_sent: int


def build_scrapers(config: AppConfig) -> list[BaseScraper]:
    """Instancia os scrapers habilitados em config.yaml."""
    scrapers: list[BaseScraper] = []
    for store in config.settings.stores:
        key = store.strip().lower()
        if key == "mercadolivre":
            scrapers.append(MercadoLivreScraper(access_token=config.ml_access_token))
        elif key == "amazon":
            scrapers.append(AmazonBrazilScraper())
        else:
            logger.warning("Loja desconhecida ignorada em config.yaml: %s", store)
    return scrapers


def run_check(
    config: AppConfig,
    dry_run: bool = False,
    scrapers: list[BaseScraper] | None = None,
    notifier: TelegramNotifier | None = None,
) -> RunReport:
    """Executa uma rodada completa de busca, filtragem e disparo de alertas."""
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
                time.sleep(0.6)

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

    if not dry_run:
        storage.save()

    return RunReport(
        offers_by_product=offers_by_product,
        alerts_triggered=all_alerts,
        alerts_sent=sent_count,
    )
