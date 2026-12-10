"""Testes de formatação das mensagens HTML do Telegram."""

from smartwatch_bot.models import Alert, AlertReason, Offer, parse_coupon_text
from smartwatch_bot.notifier import format_alert_html, format_brl


def test_format_brl():
    assert format_brl(1899.9) == "R$ 1.899,90"
    assert format_brl(599.0) == "R$ 599,00"


def test_format_alert_html_contains_key_details():
    offer = Offer(
        product_id="huawei-watch-fit-5-pro",
        store="Amazon Brasil",
        title="Huawei Watch Fit 5 Pro Preto GPS",
        price=1199.0,
        original_price=1499.0,
        coupon=parse_coupon_text("Economize R$ 150,00 com cupom"),
        promo_badge="Oferta do Dia",
        url="https://www.amazon.com.br/dp/B0HUAWEI5P",
    )
    alert = Alert(
        product_name="Huawei Watch Fit 5 Pro",
        offer=offer,
        reasons=[AlertReason.ALL_TIME_LOW, AlertReason.COUPON],
        previous_low=1150.0,
        average_price=1290.0,
    )

    html = format_alert_html(alert)
    assert "MENOR PREÇO HISTÓRICO" in html
    assert "CUPOM DISPONÍVEL" in html
    assert "R$ 1.049,00" in html
    assert "R$ 1.199,00" in html
    assert "R$ 1.499,00" in html
    assert "Amazon Brasil" in html
    assert "https://www.amazon.com.br/dp/B0HUAWEI5P" in html


def test_format_daily_report_orders_highest_to_lowest():
    from smartwatch_bot.config import ProductConfig
    from smartwatch_bot.notifier import format_daily_report_messages

    product = ProductConfig(
        id="galaxy-watch-8",
        name="Samsung Galaxy Watch 8",
        queries=["galaxy watch 8"],
    )
    offers = [
        Offer(
            product_id="galaxy-watch-8",
            store="Amazon Brasil",
            title="Galaxy Watch 8",
            price=1699.0,
            url="https://amazon.com.br/dp/1",
        ),
        Offer(
            product_id="galaxy-watch-8",
            store="Magalu",
            title="Galaxy Watch 8",
            price=1999.0,
            url="https://magazineluiza.com.br/1",
        ),
        Offer(
            product_id="galaxy-watch-8",
            store="KaBuM!",
            title="Galaxy Watch 8",
            price=1849.0,
            url="https://kabum.com.br/produto/1",
        ),
    ]

    messages = format_daily_report_messages(
        [product], {"galaxy-watch-8": offers}, "09/12/2026"
    )
    assert len(messages) == 1
    msg = messages[0]
    assert "VALORES DO DIA — 09/12/2026" in msg
    # Verifica ordem do MAIOR para o MENOR: Magalu (1999) -> KaBuM! (1849) -> Amazon (1699)
    pos_magalu = msg.index("Magalu")
    pos_kabum = msg.index("KaBuM!")
    pos_amazon = msg.index("Amazon Brasil")
    assert pos_magalu < pos_kabum < pos_amazon
    assert "https://magazineluiza.com.br/1" in msg
    assert "https://kabum.com.br/produto/1" in msg
    assert "https://amazon.com.br/dp/1" in msg
