"""Testes de parsing dos scrapers do Mercado Livre e Amazon Brasil."""

from smartwatch_bot.scrapers.amazon import AmazonBrazilScraper
from smartwatch_bot.scrapers.base import parse_brl_price
from smartwatch_bot.scrapers.mercadolivre import MercadoLivreScraper


def test_parse_brl_price():
    assert parse_brl_price("R$ 1.899,90") == 1899.90
    assert parse_brl_price("R$ 749") == 749.0
    assert parse_brl_price("699,50") == 699.50
    assert parse_brl_price("sem preço") is None


def test_mercadolivre_api_parser():
    scraper = MercadoLivreScraper()
    payload = {
        "results": [
            {
                "id": "MLB123456",
                "title": "Smartwatch Samsung Galaxy Watch 8 44mm Bluetooth",
                "price": 1699.0,
                "original_price": 2199.0,
                "permalink": "https://produto.mercadolivre.com.br/MLB-123456",
                "tags": ["deal_of_the_day", "good_quality_picture"],
                "seller": {"nickname": "SAMSUNG_OFICIAL"},
            }
        ]
    }
    offers = scraper.parse_api_response("galaxy-watch-8", payload)
    assert len(offers) == 1
    offer = offers[0]
    assert offer.price == 1699.0
    assert offer.original_price == 2199.0
    assert offer.promo_badge == "Oferta do Dia"
    assert offer.discount_pct == 22.7
    assert offer.external_id == "MLB123456"


def test_mercadolivre_html_parser():
    html = """
    <li class="ui-search-layout__item">
      <div class="poly-card">
        <a class="poly-component__title" href="https://produto.mercadolivre.com.br/MLB-998877-amazfit">
          Amazfit Active Max Smartwatch GPS AMOLED
        </a>
        <s class="andes-money-amount--previous">
          <span class="andes-money-amount__fraction">1.299</span>
        </s>
        <div class="poly-price__current">
          <span class="andes-money-amount__fraction">989</span>
          <span class="andes-money-amount__cents">90</span>
        </div>
        <span class="poly-coupons__pill">Cupom R$ 100 OFF</span>
      </div>
    </li>
    """
    scraper = MercadoLivreScraper()
    offers = scraper.parse_html("amazfit-active-max", html)
    assert len(offers) == 1
    offer = offers[0]
    assert offer.price == 989.90
    assert offer.original_price == 1299.0
    assert offer.coupon is not None
    assert offer.coupon.discount_amount == 100.0
    assert offer.effective_price == 889.90
    assert offer.external_id == "MLB998877"


def test_amazon_html_parser_with_coupon_and_badge():
    html = """
    <div data-component-type="s-search-result" data-asin="B0HUAWEI5P">
      <span class="a-badge-text">Oferta do Dia</span>
      <h2><span>Huawei Watch Fit 5 Pro Preto GPS</span></h2>
      <span class="a-price"><span class="a-offscreen">R$ 1.199,00</span></span>
      <span class="a-price a-text-price"><span class="a-offscreen">R$ 1.499,00</span></span>
      <span class="s-coupon-unclipped">Economize R$ 150,00 com cupom</span>
    </div>
    """
    scraper = AmazonBrazilScraper()
    offers = scraper.parse_html("huawei-watch-fit-5-pro", html)
    assert len(offers) == 1
    offer = offers[0]
    assert offer.url == "https://www.amazon.com.br/dp/B0HUAWEI5P"
    assert offer.price == 1199.0
    assert offer.original_price == 1499.0
    assert offer.promo_badge == "Oferta do Dia"
    assert offer.coupon is not None
    assert offer.coupon.discount_amount == 150.0
    assert offer.effective_price == 1049.0
