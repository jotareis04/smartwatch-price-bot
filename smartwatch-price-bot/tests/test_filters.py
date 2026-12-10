"""Testes para os filtros anti-acessórios e correspondência de modelos."""

from smartwatch_bot.config import ProductConfig
from smartwatch_bot.filters import filter_and_sort_offers, is_valid_offer, normalize_text
from smartwatch_bot.models import Offer, parse_coupon_text

GLOBAL_EXCLUDES = [
    "pulseira",
    "película",
    "capa",
    "carregador",
    "usado",
]


def test_normalize_text_strips_accents_and_punctuation():
    assert normalize_text("Película 3D - Galaxy Watch 8!") == "pelicula 3d galaxy watch 8"


def test_excludes_accessories_and_wrong_variants():
    fit5 = ProductConfig(
        id="huawei-watch-fit-5",
        name="Huawei Watch Fit 5",
        queries=["huawei watch fit 5"],
        required_keywords=["huawei", "fit", "5"],
        exclude_keywords=["pro"],
        min_price=350.0,
    )

    valid = Offer(
        product_id=fit5.id,
        store="Mercado Livre",
        title="Smartwatch Huawei Watch Fit 5 Preto Lacrado",
        price=699.0,
        url="https://mercadolivre.com.br/p/MLB1",
    )
    pro_variant = Offer(
        product_id=fit5.id,
        store="Mercado Livre",
        title="Smartwatch Huawei Watch Fit 5 Pro Titânio",
        price=999.0,
        url="https://mercadolivre.com.br/p/MLB2",
    )
    accessory = Offer(
        product_id=fit5.id,
        store="Amazon Brasil",
        title="Pulseira Silicone para Huawei Watch Fit 5",
        price=49.90,
        url="https://amazon.com.br/dp/B001",
    )
    cheap_fake = Offer(
        product_id=fit5.id,
        store="Mercado Livre",
        title="Huawei Watch Fit 5 Promoção Imperdível",
        price=120.0,
        url="https://mercadolivre.com.br/p/MLB3",
    )

    assert is_valid_offer(valid, fit5, GLOBAL_EXCLUDES) is True
    assert is_valid_offer(pro_variant, fit5, GLOBAL_EXCLUDES) is False
    assert is_valid_offer(accessory, fit5, GLOBAL_EXCLUDES) is False
    assert is_valid_offer(cheap_fake, fit5, GLOBAL_EXCLUDES) is False


def test_filter_and_sort_uses_effective_price_with_coupon():
    gw8 = ProductConfig(
        id="galaxy-watch-8",
        name="Samsung Galaxy Watch 8",
        queries=["galaxy watch 8"],
        required_keywords=["galaxy", "watch", "8"],
        exclude_keywords=[],
        min_price=700.0,
    )

    o1 = Offer(
        product_id=gw8.id,
        store="Amazon Brasil",
        title="Samsung Galaxy Watch 8 44mm Bluetooth",
        price=1799.0,
        url="https://amazon.com.br/dp/B001",
        external_id="B001",
    )
    o2 = Offer(
        product_id=gw8.id,
        store="Mercado Livre",
        title="Samsung Galaxy Watch 8 44mm Grafite",
        price=1850.0,
        coupon=parse_coupon_text("Cupom R$ 200 OFF"),
        url="https://mercadolivre.com.br/p/MLB10",
        external_id="MLB10",
    )

    ranked = filter_and_sort_offers([o1, o2], gw8, GLOBAL_EXCLUDES)
    assert len(ranked) == 2
    # o2 fica em primeiro porque 1850 - 200 = 1650 < 1799
    assert ranked[0].external_id == "MLB10"
    assert ranked[0].effective_price == 1650.0
