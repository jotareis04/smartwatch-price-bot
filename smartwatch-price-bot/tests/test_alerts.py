"""Testes do motor de alertas, menor preço histórico, cupons e cooldown."""

from datetime import datetime, timedelta, timezone

from smartwatch_bot.alerts import evaluate_offers
from smartwatch_bot.config import ProductConfig, SettingsConfig
from smartwatch_bot.models import AlertReason, Offer, parse_coupon_text
from smartwatch_bot.storage import PriceStorage


def _make_product(target_price: float | None = None) -> ProductConfig:
    return ProductConfig(
        id="galaxy-watch-8",
        name="Samsung Galaxy Watch 8",
        queries=["galaxy watch 8"],
        required_keywords=["galaxy", "watch", "8"],
        min_price=700.0,
        target_price=target_price,
    )


def test_triggers_all_time_low_and_respects_cooldown(tmp_path):
    storage = PriceStorage(tmp_path / "state.json")
    settings = SettingsConfig(alert_cooldown_hours=12, min_record_drop_brl=5.0)
    product = _make_product()

    t0 = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
    baseline = Offer(
        product_id=product.id,
        store="Mercado Livre",
        title="Samsung Galaxy Watch 8",
        price=1900.0,
        url="https://mercadolivre.com.br/p/MLB1",
        external_id="MLB1",
    )
    storage.record_best_offer(product.id, baseline, now=t0)

    # Nova oferta mais barata -> dispara ALL_TIME_LOW
    cheaper = Offer(
        product_id=product.id,
        store="Amazon Brasil",
        title="Samsung Galaxy Watch 8 44mm",
        price=1750.0,
        url="https://amazon.com.br/dp/B001",
        external_id="B001",
    )
    t1 = t0 + timedelta(hours=1)
    alerts = evaluate_offers(product, [cheaper], storage, settings, now=t1)
    assert len(alerts) == 1
    assert AlertReason.ALL_TIME_LOW in alerts[0].reasons
    assert alerts[0].previous_low == 1900.0

    # Marca como notificada e testa cooldown 1h depois pelo mesmo preço
    storage.mark_notified(product.id, cheaper, now=t1)
    storage.record_best_offer(product.id, cheaper, now=t1)
    t2 = t1 + timedelta(hours=1)
    alerts_again = evaluate_offers(product, [cheaper], storage, settings, now=t2)
    assert alerts_again == []

    # Se cair mais R$ 50 dentro do cooldown, deve re-alertar!
    even_cheaper = Offer(
        product_id=product.id,
        store="Amazon Brasil",
        title="Samsung Galaxy Watch 8 44mm",
        price=1700.0,
        url="https://amazon.com.br/dp/B001",
        external_id="B001",
    )
    alerts_drop = evaluate_offers(product, [even_cheaper], storage, settings, now=t2)
    assert len(alerts_drop) == 1
    assert AlertReason.ALL_TIME_LOW in alerts_drop[0].reasons


def test_triggers_coupon_and_target_price(tmp_path):
    storage = PriceStorage(tmp_path / "state.json")
    settings = SettingsConfig()
    product = _make_product(target_price=1600.0)

    offer = Offer(
        product_id=product.id,
        store="Mercado Livre",
        title="Samsung Galaxy Watch 8",
        price=1700.0,
        original_price=2100.0,
        coupon=parse_coupon_text("Cupom: WATCH150 R$ 150 OFF"),
        url="https://mercadolivre.com.br/p/MLB99",
        external_id="MLB99",
    )

    alerts = evaluate_offers(product, [offer], storage, settings)
    assert len(alerts) == 1
    reasons = set(alerts[0].reasons)
    assert AlertReason.TARGET_PRICE in reasons
    assert AlertReason.COUPON in reasons
    assert AlertReason.PROMOTION in reasons
