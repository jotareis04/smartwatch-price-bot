"""Scraper de preços e ofertas da KaBuM! Brasil."""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup
import requests

from smartwatch_bot.models import Offer
from smartwatch_bot.scrapers.base import BaseScraper, parse_brl_price

logger = logging.getLogger(__name__)


class KabumScraper(BaseScraper):
    """Consulta a API de catálogo da KaBuM! com fallback para HTML (__NEXT_DATA__)."""

    store_id = "kabum"
    store_name = "KaBuM!"

    API_URL = "https://servicespub.prod.api.aws.kabum.com.br/catalog/v2/products"
    WEB_URL = "https://www.kabum.com.br/busca/{slug}"

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        offers = self._search_api(product_id, query, limit)
        if offers:
            return offers
        return self._search_html(product_id, query, limit)

    def _search_api(self, product_id: str, query: str, limit: int) -> list[Offer]:
        params = {
            "query": query,
            "page_number": 1,
            "page_size": min(limit, 30),
            "sort": "most_searched",
        }
        try:
            resp = self.session.get(
                self.API_URL,
                params=params,
                headers={"Accept": "application/json"},
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                logger.debug(
                    "KaBuM! API retornou HTTP %s para '%s'.", resp.status_code, query
                )
                return []
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            logger.debug("Erro na API da KaBuM! (%s): %s", query, exc)
            return []

        return self.parse_api_response(product_id, payload, limit=limit)

    def parse_api_response(
        self, product_id: str, payload: dict[str, Any], limit: int = 15
    ) -> list[Offer]:
        offers: list[Offer] = []
        items = payload.get("data") or payload.get("products") or []
        for item in items:
            if len(offers) >= limit:
                break
            attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else item
            title = str(attrs.get("title") or attrs.get("name") or "").strip()
            if not title:
                continue

            # Ignora produtos indisponíveis
            if attrs.get("available") is False:
                continue

            price_raw = (
                attrs.get("price_with_discount")
                or attrs.get("priceWithDiscount")
                or attrs.get("price")
            )
            orig_raw = attrs.get("old_price") or attrs.get("oldPrice") or attrs.get("price")
            try:
                price_val = float(price_raw) if price_raw is not None else 0.0
                orig_val = float(orig_raw) if orig_raw is not None else None
            except (TypeError, ValueError):
                continue

            if price_val <= 0:
                continue
            if orig_val is not None and orig_val <= price_val:
                orig_val = None

            code = str(item.get("id") or attrs.get("code") or "").strip()
            friendly = str(attrs.get("friendly_name") or attrs.get("friendlyName") or "").strip()
            if code and friendly:
                url = f"https://www.kabum.com.br/produto/{code}/{friendly}"
            elif code:
                url = f"https://www.kabum.com.br/produto/{code}"
            else:
                continue

            badge = "Oferta KaBuM!" if attrs.get("offer") else None

            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    original_price=orig_val,
                    url=url,
                    promo_badge=badge,
                    external_id=code or None,
                )
            )
        return offers

    def _search_html(self, product_id: str, query: str, limit: int) -> list[Offer]:
        slug = quote(query.strip().replace(" ", "-"))
        try:
            resp = self.session.get(
                self.WEB_URL.format(slug=slug), timeout=self.timeout
            )
            if resp.status_code != 200:
                return []
        except requests.RequestException:
            return []

        return self.parse_html(product_id, resp.text, limit=limit)

    def parse_html(
        self, product_id: str, html: str, limit: int = 15
    ) -> list[Offer]:
        soup = BeautifulSoup(html, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        if script and script.string:
            try:
                data = json.loads(script.string)
                products: list[dict[str, Any]] = []
                self._walk_products(data, products)
                if products:
                    return self.parse_api_response(
                        product_id, {"products": products}, limit=limit
                    )
            except ValueError:
                pass

        offers: list[Offer] = []
        for card in soup.select("article.productCard, div.productCard"):
            if len(offers) >= limit:
                break
            link = card.select_one("a.productLink, a[href*='/produto/']")
            name_el = card.select_one("span.nameCard, h2, h3")
            price_el = card.select_one("span.priceCard")
            if not link or not name_el or not price_el:
                continue
            price_val = parse_brl_price(price_el.get_text(" ", strip=True))
            if not price_val:
                continue
            href = str(link.get("href") or "")
            url = f"https://www.kabum.com.br{href}" if href.startswith("/") else href
            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=name_el.get_text(" ", strip=True),
                    price=price_val,
                    url=url,
                )
            )
        return offers

    def _walk_products(self, node: Any, out: list[dict[str, Any]]) -> None:
        if isinstance(node, dict):
            if "code" in node and "name" in node and ("price" in node or "priceWithDiscount" in node):
                out.append(node)
            for v in node.values():
                self._walk_products(v, out)
        elif isinstance(node, list):
            for item in node:
                self._walk_products(item, out)
