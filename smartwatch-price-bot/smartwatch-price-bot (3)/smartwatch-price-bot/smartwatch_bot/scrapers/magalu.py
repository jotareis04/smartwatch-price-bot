"""Scraper de preços e ofertas da Magazine Luiza (Magalu)."""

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


class MagaluScraper(BaseScraper):
    """Busca produtos na Magazine Luiza via __NEXT_DATA__ e fallback HTML."""

    store_id = "magalu"
    store_name = "Magalu"

    SEARCH_URL = "https://www.magazineluiza.com.br/busca/{slug}/"

    def __init__(self, timeout: int = 20) -> None:
        super().__init__(timeout=timeout)
        self._blocked = False

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        if self._blocked:
            return []
        slug = quote(query.strip().replace(" ", "+"))
        try:
            resp = self.session.get(
                self.SEARCH_URL.format(slug=slug), timeout=self.timeout
            )
            if resp.status_code in {403, 429}:
                self._blocked = True
                logger.warning(
                    "Magalu bloqueou a consulta direta (HTTP %s). Configure SERPAPI_API_KEY "
                    "(Google Shopping) para consultar Magalu/ML/Shopee sem bloqueios.",
                    resp.status_code,
                )
                return []
            if resp.status_code != 200:
                return []
        except requests.RequestException as exc:
            logger.debug("Erro ao consultar Magalu (%s): %s", query, exc)
            return []

        return self.parse_html(product_id, resp.text, limit=limit)

    def parse_html(
        self, product_id: str, html: str, limit: int = 15
    ) -> list[Offer]:
        soup = BeautifulSoup(html, "html.parser")

        # 1. Tenta JSON __NEXT_DATA__ do Next.js da Magalu
        script = soup.find("script", id="__NEXT_DATA__")
        if script and script.string:
            try:
                data = json.loads(script.string)
                offers = self._extract_from_next_data(product_id, data, limit)
                if offers:
                    return offers
            except ValueError:
                pass

        # 2. Fallback HTML (cards data-testid)
        offers: list[Offer] = []
        for card in soup.select('a[data-testid="product-card-container"]'):
            if len(offers) >= limit:
                break
            title_el = card.select_one('[data-testid="product-title"]')
            price_el = card.select_one('[data-testid="price-value"]')
            orig_el = card.select_one('[data-testid="price-original"]')
            if not title_el or not price_el:
                continue

            title = title_el.get_text(" ", strip=True)
            price_val = parse_brl_price(price_el.get_text(" ", strip=True))
            if not title or not price_val:
                continue

            orig_val = (
                parse_brl_price(orig_el.get_text(" ", strip=True)) if orig_el else None
            )
            href = str(card.get("href") or "")
            if not href:
                continue
            url = (
                f"https://www.magazineluiza.com.br{href}"
                if href.startswith("/")
                else href
            )

            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    original_price=orig_val,
                    url=url,
                )
            )
        return offers

    def _extract_from_next_data(
        self, product_id: str, data: dict[str, Any], limit: int
    ) -> list[Offer]:
        raw_products: list[dict[str, Any]] = []
        self._walk_products(data, raw_products)

        offers: list[Offer] = []
        seen: set[str] = set()
        for item in raw_products:
            if len(offers) >= limit:
                break
            title = str(item.get("title") or "").strip()
            path = str(item.get("path") or "").strip()
            if not title or not path:
                continue
            pid = str(item.get("id") or path)
            if pid in seen:
                continue
            seen.add(pid)

            price_obj = item.get("price") or {}
            best_raw = (
                price_obj.get("bestPrice")
                or price_obj.get("price")
                if isinstance(price_obj, dict)
                else None
            )
            full_raw = price_obj.get("fullPrice") if isinstance(price_obj, dict) else None
            price_val = parse_brl_price(str(best_raw)) if best_raw is not None else None
            orig_val = parse_brl_price(str(full_raw)) if full_raw is not None else None
            if not price_val:
                continue
            if orig_val is not None and orig_val <= price_val:
                orig_val = None

            url = (
                f"https://www.magazineluiza.com.br{path}"
                if path.startswith("/")
                else path
            )
            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    original_price=orig_val,
                    url=url,
                    external_id=str(item.get("id")) if item.get("id") else None,
                )
            )
        return offers

    def _walk_products(self, node: Any, out: list[dict[str, Any]]) -> None:
        if isinstance(node, dict):
            if "title" in node and "path" in node and isinstance(node.get("price"), dict):
                out.append(node)
            for v in node.values():
                self._walk_products(v, out)
        elif isinstance(node, list):
            for item in node:
                self._walk_products(item, out)
