"""Scraper de preços da Shopee Brasil."""

from __future__ import annotations

import logging
from typing import Any

import requests

from smartwatch_bot.models import Offer
from smartwatch_bot.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)


class ShopeeBrazilScraper(BaseScraper):
    """Consulta a busca pública da Shopee Brasil (trata bloqueios de forma silenciosa)."""

    store_id = "shopee"
    store_name = "Shopee"

    API_URL = "https://shopee.com.br/api/v4/search/search_items"

    def __init__(self, timeout: int = 20) -> None:
        super().__init__(timeout=timeout)
        self._blocked = False

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        if self._blocked:
            return []

        params = {
            "by": "relevancy",
            "keyword": query,
            "limit": min(limit, 30),
            "newest": 0,
            "order": "desc",
            "page_type": "search",
            "scenario": "PAGE_GLOBAL_SEARCH",
            "version": 2,
        }
        headers = {
            "Accept": "application/json",
            "Referer": "https://shopee.com.br/",
            "X-Requested-With": "XMLHttpRequest",
        }
        try:
            resp = self.session.get(
                self.API_URL, params=params, headers=headers, timeout=self.timeout
            )
            if resp.status_code in {403, 418, 429}:
                self._blocked = True
                logger.warning(
                    "Shopee bloqueou a consulta direta (HTTP %s); ofertas da Shopee continuam "
                    "sendo monitoradas via Pelando/Gatry.",
                    resp.status_code,
                )
                return []
            if resp.status_code != 200:
                return []
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            logger.debug("Erro ao consultar Shopee (%s): %s", query, exc)
            return []

        return self.parse_api_response(product_id, payload, limit=limit)

    def parse_api_response(
        self, product_id: str, payload: dict[str, Any], limit: int = 15
    ) -> list[Offer]:
        offers: list[Offer] = []
        for entry in payload.get("items") or []:
            if len(offers) >= limit:
                break
            basic = entry.get("item_basic") or entry
            if not isinstance(basic, dict):
                continue

            title = str(basic.get("name") or "").strip()
            shop_id = basic.get("shopid")
            item_id = basic.get("itemid")
            if not title or not shop_id or not item_id:
                continue

            # Shopee armazena preços multiplicados por 100000
            raw_price = basic.get("price") or basic.get("price_min")
            raw_orig = basic.get("price_before_discount") or basic.get("price_max_before_discount")
            if not raw_price:
                continue

            try:
                price_val = round(float(raw_price) / 100000.0, 2)
                orig_val = (
                    round(float(raw_orig) / 100000.0, 2)
                    if raw_orig and float(raw_orig) > 0
                    else None
                )
            except (TypeError, ValueError):
                continue

            if price_val <= 0:
                continue
            if orig_val is not None and orig_val <= price_val:
                orig_val = None

            url = f"https://shopee.com.br/product/{shop_id}/{item_id}"
            badge = "Oferta Shopee" if basic.get("show_discount") else None

            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    original_price=orig_val,
                    url=url,
                    promo_badge=badge,
                    external_id=f"{shop_id}-{item_id}",
                )
            )
        return offers
