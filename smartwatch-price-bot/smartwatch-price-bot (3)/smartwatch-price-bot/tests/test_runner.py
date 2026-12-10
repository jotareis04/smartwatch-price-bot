"""Teste ponta-a-ponta do runner com config.yaml real e dependências simuladas."""

from pathlib import Path

from smartwatch_bot.config import load_config
from smartwatch_bot.models import Offer, parse_coupon_text
from smartwatch_bot.runner import run_check
from smartwatch_bot.scrapers.base import BaseScraper


class FakeScraper(BaseScraper):
    store_id = "fake"
    store_name = "Mercado Livre"

    def __init__(self, offers_by_product: dict[str, list[Offer]]) -> None:
        self._offers = offers_by_product

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        return list(self._offers.get(product_id, []))


class FakeNotifier:
    def __init__(self) -> None:
        self.sent = []
        self.daily_reports = []

    def send_alert(self, alert) -> bool:
        self.sent.append(alert)
        return True

    def send_daily_report(self, products, offers_by_product, report_date) -> bool:
        self.daily_reports.append((report_date, offers_by_product))
        return True


def test_run_check_end_to_end(tmp_path):
    from datetime import datetime, timezone

    repo_root = Path(__file__).resolve().parent.parent
    config = load_config(repo_root / "config.yaml")
    config.settings.state_file = str(tmp_path / "state.json")

    fake_offers = {
        "galaxy-watch-8": [
            Offer(
                product_id="galaxy-watch-8",
                store="Mercado Livre",
                title="Pulseira Silicone Galaxy Watch 8",
                price=39.90,
                url="https://mercadolivre.com.br/p/MLB_ACC",
                external_id="MLB_ACC",
            ),
            Offer(
                product_id="galaxy-watch-8",
                store="Mercado Livre",
                title="Samsung Galaxy Watch 8 44mm Bluetooth",
                price=1799.0,
                original_price=2299.0,
                coupon=parse_coupon_text("Cupom R$ 150 OFF"),
                url="https://mercadolivre.com.br/p/MLB_GW8",
                external_id="MLB_GW8",
            ),
        ],
        "amazfit-active-max": [
            Offer(
                product_id="amazfit-active-max",
                store="Amazon Brasil",
                title="Amazfit Active Max Smartwatch GPS",
                price=899.0,
                url="https://amazon.com.br/dp/B0AMAZFIT",
                external_id="B0AMAZFIT",
            )
        ],
    }

    scraper = FakeScraper(fake_offers)
    notifier = FakeNotifier()

    # 13:00 UTC = 10:00 BRT (>= 09:00 BRT -> dispara resumo diário)
    t_morning = datetime(2026, 12, 9, 13, 0, tzinfo=timezone.utc)
    report = run_check(
        config, dry_run=False, scrapers=[scraper], notifier=notifier, now=t_morning
    )

    # Pulseira foi filtrada; apenas o relógio real permaneceu
    assert len(report.offers_by_product["galaxy-watch-8"]) == 1
    assert report.offers_by_product["galaxy-watch-8"][0].effective_price == 1649.0

    # Galaxy Watch 8 dispara alerta (promoção + cupom)
    assert report.alerts_sent == 1
    assert len(notifier.sent) == 1
    assert notifier.sent[0].product_name == "Samsung Galaxy Watch 8"

    # Resumo diário enviado 1 vez
    assert report.daily_report_sent is True
    assert len(notifier.daily_reports) == 1

    # Rodando de novo no mesmo dia -> não repete resumo diário
    report2 = run_check(
        config, dry_run=False, scrapers=[scraper], notifier=notifier, now=t_morning
    )
    assert report2.daily_report_sent is False
    assert len(notifier.daily_reports) == 1

    # Arquivo de estado foi salvo
    assert (tmp_path / "state.json").exists()
