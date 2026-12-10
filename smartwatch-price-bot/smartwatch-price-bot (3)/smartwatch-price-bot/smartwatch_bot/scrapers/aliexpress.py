"""Scraper do AliExpress Brasil filtrando SOMENTE produtos com estoque já no Brasil."""

from __future__ import annotations

import json
import logging
import re
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup
import requests

from smartwatch_bot.models import Offer
from smartwatch_bot.scrapers.base import BaseScraper, parse_brl_price

logger = logging.getLogger(__name__)


class AliExpressBrazilScraper(BaseScraper):
    """Busca no AliExpress Brasil filtrando explicitamente envio do Brasil (shpt_co=BR)."""

    store_id = "aliexpress_br"
    store_name = "AliExpress (Brasil)"

    SEARCH_URL = "https://pt.aliexpress.com/w/wholesale-{slug}.html"

    def __init__(self, timeout: int = 20) -> None:
        super().__init__(timeout=timeout)
        self._blocked = False

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        if self._blocked:
            return []

        slug = quote(query.strip().replace(" ", "-"))
        params = {
            "shpt_co": "BR",  # Filtro oficial: enviar a partir do Brasil (estoque nacional)
            "shipFromCountry": "BR",
        }
        try:
            resp = self.session.get(
                self.SEARCH_URL.format(slug=slug),
                params=params,
                timeout=self.timeout,
            )
            if resp.status_code in {403, 429} or "punish" in str(resp.url).lower():
                self._blocked = True
                logger.warning(
                    "AliExpress exigiu verificação anti-bot na busca direta; pulando nesta rodada."
                )
                return []
            if resp.status_code != 200:
                return []
        except requests.RequestException as exc:
            logger.debug("Erro ao consultar AliExpress Brasil (%s): %s", query, exc)
            return []

        return self.parse_html(product_id, resp.text, limit=limit)

    def parse_html(
        self, product_id: str, html: str, limit: int = 15
    ) -> list[Offer]:
        # 1. Tenta extrair JSON embutido (_init_data_)
        init_match = re.search(
            r"_init_data_\s*=\s*\{\s*data:\s*(\{.*?\})\s*\}\s*;",
            html,
            re.DOTALL,
        )
        if init_match:
            try:
                data = json.loads(init_match.group(1))
                offers = self._extract_from_init_data(product_id, data, limit)
                if offers:
                    return offers
            except ValueError:
                pass

        # 2. Fallback HTML
        soup = BeautifulSoup(html, "html.parser")
        offers: list[Offer] = []
        for card in soup.select("a[href*='/item/'], div.search-item-card-wrapper-gallery"):
            if len(offers) >= limit:
                break
            link_el = card if card.name == "a" else card.select_one("a[href*='/item/']")
            if not link_el:
                continue
            href = str(link_el.get("href") or "")
            if not href:
                continue
            if href.startswith("//"):
                url = f"https:{href}"
            elif href.startswith("/"):
                url = f"https://pt.aliexpress.com{href}"
            else:
                url = href
            url = url.split("?")[0]

            title_el = card.select_one("h3, h1, div[class*='title']")
            title = (
                title_el.get_text(" ", strip=True)
                if title_el
                else link_el.get_text(" ", strip=True)
            )
            if not title:
                continue

            card_text = card.get_text(" ", strip=True)
            if self._is_explicitly_international(card_text):
                continue

            price_val = parse_brl_price(card_text)
            if not price_val:
                continue

            ext_match = re.search(r"/item/(\d+)\.html", url)
            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    url=url,
                    promo_badge="Estoque no Brasil",
                    external_id=ext_match.group(1) if ext_match else None,
                )
            )
        return offers

    def _extract_from_init_data(
        self, product_id: str, data: dict[str, Any], limit: int
    ) -> list[Offer]:
        items: list[dict[str, Any]] = []
        self._walk_items(data, items)

        offers: list[Offer] = []
        seen: set[str] = set()
        for item in items:
            if len(offers) >= limit:
                break

            # Garante que não é envio da China/internacional quando o campo existe
            ship_from = str(
                item.get("shipFromCountry")
                or item.get("shipFrom")
                or ""
            ).upper()
            if ship_from and ship_from != "BR":
                continue

            item_id = str(item.get("productId") or "")
            if not item_id or item_id in seen:
                continue
            seen.add(item_id)

            title_obj = item.get("title") or {}
            title = (
                str(title_obj.get("displayTitle") or "")
                if isinstance(title_obj, dict)
                else str(title_obj)
            ).strip()
            if not title:
                continue

            prices_obj = item.get("prices") or {}
            sale_obj = prices_obj.get("salePrice") or {}
            orig_obj = prices_obj.get("originalPrice") or {}

            price_val = (
                sale_obj.get("minPrice")
                or parse_brl_price(str(sale_obj.get("formattedPrice") or ""))
            )
            orig_val = (
                orig_obj.get("minPrice")
                or parse_brl_price(str(orig_obj.get("formattedPrice") or ""))
            )
            try:
                price_f = float(price_val) if price_val else 0.0
                orig_f = float(orig_val) if orig_val else None
            except (TypeError, ValueError):
                continue

            if price_f <= 0:
                continue
            if orig_f is not None and orig_f <= price_f:
                orig_f = None

            url = f"https://pt.aliexpress.com/item/{item_id}.html"
            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_f,
                    original_price=orig_f,
                    url=url,
                    promo_badge="Estoque no Brasil",
                    external_id=item_id,
                )
            )
        return offers

    @staticmethod
    def _is_explicitly_international(text: str) -> bool:
        low = text.lower()
        return any(
            marker in low
            for marker in (
                "enviado da china",
                "envio internacional",
                "compra internacional",
                "imposto de importação",
            )
        )

    def _walk_items(self, node: Any, out: list[dict[str, Any]]) -> None:
        if isinstance(node, dict):
            if "productId" in node and "title" in node and "prices" in node:
                out.append(node)
            for v in node.values():
                self._walk_items(v, out)
        elif isinstance(node, list):
            for item in node:
                self._walk_items(item, out)
