"""Testes de parsing dos scrapers do Mercado Livre e Amazon Brasil."""

from smartwatch_bot.scrapers.amazon import AmazonBrazilScraper
from smartwatch_bot.scrapers.base import parse_brl_price
from smartwatch_bot.scrapers.gatry import GatryScraper
from smartwatch_bot.scrapers.mercadolivre import MercadoLivreScraper
from smartwatch_bot.scrapers.pelando import PelandoScraper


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


def test_pelando_next_data_parser():
    html = """
    <html><head>
    <script id="__NEXT_DATA__" type="application/json">
    {
      "props": {
        "pageProps": {
          "offers": [
            {
              "id": "deal-1",
              "title": "Samsung Galaxy Watch 8 44mm Bluetooth",
              "price": 1599.0,
              "status": "ACTIVE",
              "couponCode": "WATCH100",
              "temperature": 250,
              "store": {"name": "Mercado Livre"},
              "sourceUrl": "https://mercadolivre.com.br/p/MLB555"
            },
            {
              "id": "deal-expired",
              "title": "Samsung Galaxy Watch 8 Expirado",
              "price": 1100.0,
              "status": "EXPIRED",
              "store": {"name": "Amazon"}
            }
          ]
        }
      }
    }
    </script></head><body></body></html>
    """
    scraper = PelandoScraper()
    offers = scraper.parse_html("galaxy-watch-8", html)
    assert len(offers) == 1
    offer = offers[0]
    assert offer.store == "Pelando (Mercado Livre)"
    assert offer.price == 1599.0
    assert offer.coupon is not None
    assert offer.coupon.code == "WATCH100"
    assert offer.promo_badge == "Promoção Pelando (250°)"


def test_gatry_html_parser():
    html = """
    <article class="promocao">
      <h3><a href="/promocoes/987654">Amazfit Active Max GPS AMOLED - Cupom: FIT50</a></h3>
      <p class="preco">R$ 849,90</p>
      <p class="loja">Mercado Livre</p>
    </article>
    """
    scraper = GatryScraper()
    offers = scraper.parse_html("amazfit-active-max", html)
    assert len(offers) == 1
    offer = offers[0]
    assert offer.store == "Gatry (Mercado Livre)"
    assert offer.price == 849.90
    assert offer.coupon is not None
    assert offer.coupon.code == "FIT50"
    assert offer.url == "https://gatry.com/promocoes/987654"


def test_kabum_api_parser():
    from smartwatch_bot.scrapers.kabum import KabumScraper

    payload = {
        "data": [
            {
                "id": "555123",
                "attributes": {
                    "title": "Smartwatch Samsung Galaxy Watch 8 44mm",
                    "price": 1999.0,
                    "price_with_discount": 1799.0,
                    "friendly_name": "smartwatch-samsung-galaxy-watch-8-44mm",
                    "available": True,
                    "offer": True,
                },
            }
        ]
    }
    offers = KabumScraper().parse_api_response("galaxy-watch-8", payload)
    assert len(offers) == 1
    assert offers[0].store == "KaBuM!"
    assert offers[0].price == 1799.0
    assert offers[0].original_price == 1999.0
    assert "kabum.com.br/produto/555123" in offers[0].url


def test_magalu_next_data_parser():
    from smartwatch_bot.scrapers.magalu import MagaluScraper

    html = """
    <html><head>
    <script id="__NEXT_DATA__" type="application/json">
    {
      "props": {
        "pageProps": {
          "products": [
            {
              "id": "mag-1",
              "title": "Samsung Galaxy Watch 8 Bluetooth 44mm",
              "path": "/smartwatch-samsung-galaxy-watch-8/p/mag1/",
              "price": {"bestPrice": "1.849,00", "fullPrice": "2.199,00"}
            }
          ]
        }
      }
    }
    </script></head><body></body></html>
    """
    offers = MagaluScraper().parse_html("galaxy-watch-8", html)
    assert len(offers) == 1
    assert offers[0].store == "Magalu"
    assert offers[0].price == 1849.0
    assert offers[0].original_price == 2199.0
    assert offers[0].url == "https://www.magazineluiza.com.br/smartwatch-samsung-galaxy-watch-8/p/mag1/"


def test_shopee_api_parser():
    from smartwatch_bot.scrapers.shopee import ShopeeBrazilScraper

    payload = {
        "items": [
            {
                "item_basic": {
                    "name": "Amazfit Active Max Smartwatch GPS Original",
                    "shopid": 111222,
                    "itemid": 333444,
                    "price": 89990000,
                    "price_before_discount": 109900000,
                    "show_discount": 18,
                }
            }
        ]
    }
    offers = ShopeeBrazilScraper().parse_api_response("amazfit-active-max", payload)
    assert len(offers) == 1
    assert offers[0].store == "Shopee"
    assert offers[0].price == 899.90
    assert offers[0].original_price == 1099.0
    assert offers[0].url == "https://shopee.com.br/product/111222/333444"


def test_aliexpress_only_keeps_brazil_stock():
    from smartwatch_bot.scrapers.aliexpress import AliExpressBrazilScraper

    html = """
    <script>
    window._dida_config_._init_data_ = { data: {
      "items": [
        {
          "productId": "100500111",
          "shipFromCountry": "BR",
          "title": {"displayTitle": "Huawei Watch Fit 5 Pro GPS Estoque Brasil"},
          "prices": {"salePrice": {"minPrice": 999.0}}
        },
        {
          "productId": "100500222",
          "shipFromCountry": "CN",
          "title": {"displayTitle": "Huawei Watch Fit 5 Pro Envio da China"},
          "prices": {"salePrice": {"minPrice": 799.0}}
        }
      ]
    } };
    </script>
    """
    offers = AliExpressBrazilScraper().parse_html("huawei-watch-fit-5-pro", html)
    assert len(offers) == 1
    assert offers[0].store == "AliExpress (Brasil)"
    assert offers[0].external_id == "100500111"
    assert offers[0].price == 999.0


def test_google_shopping_parser():
    from smartwatch_bot.scrapers.google_shopping import GoogleShoppingScraper

    payload = {
        "shopping_results": [
            {
                "product_id": "gs-1",
                "title": "Samsung Galaxy Watch8 44mm Bluetooth",
                "source": "Mercado Livre",
                "extracted_price": 1699.0,
                "extracted_old_price": 2199.0,
                "product_link": "https://www.mercadolivre.com.br/p/MLB123",
                "tag": "Cupom R$ 100 OFF",
            },
            {
                "product_id": "gs-2",
                "title": "Samsung Galaxy Watch8 44mm",
                "source": "Magazine Luiza",
                "extracted_price": 1899.0,
                "product_link": "https://www.magazineluiza.com.br/p/123",
            },
            {
                "product_id": "gs-3",
                "title": "Samsung Galaxy Watch8 44mm",
                "source": "shopee.com.br",
                "extracted_price": 1750.0,
                "product_link": "https://shopee.com.br/p/123",
            },
            {
                "product_id": "gs-4",
                "title": "Samsung Galaxy Watch8 44mm",
                "source": "Netshoes",
                "extracted_price": 1600.0,
                "product_link": "https://netshoes.com.br/p/123",
            },
            {
                "product_id": "gs-5",
                "title": "Samsung Galaxy Watch8 44mm",
                "source": "Track&Field",
                "extracted_price": 1550.0,
                "product_link": "https://tf.com.br/p/123",
            },
        ]
    }
    offers = GoogleShoppingScraper().parse_api_response("galaxy-watch-8", payload)
    assert len(offers) == 3
    assert offers[0].store == "Mercado Livre"
    assert offers[0].effective_price == 1599.0
    assert offers[1].store == "Magalu"
    assert offers[2].store == "Shopee"
