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
