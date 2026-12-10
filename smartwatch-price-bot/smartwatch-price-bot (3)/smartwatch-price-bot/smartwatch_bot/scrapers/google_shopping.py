"""Scraper do Google Shopping Brasil via API oficial SerpApi (cobre ML, Amazon, Magalu, KaBuM, Shopee, AliExpress)."""

from __future__ import annotations

import logging
from typing import Any

import requests

from smartwatch_bot.models import Offer, parse_coupon_text
from smartwatch_bot.scrapers.base import BaseScraper, parse_brl_price

logger = logging.getLogger(__name__)


class GoogleShoppingScraper(BaseScraper):
    """Consulta o Google Shopping Brasil via SerpApi (requer SERPAPI_API_KEY gratuita)."""

    store_id = "google_shopping"
    store_name = "Google Shopping"

    API_URL = "https://serpapi.com/search.json"

    def __init__(self, api_key: str | None = None, timeout: int = 25) -> None:
        super().__init__(timeout=timeout)
        self.api_key = api_key
        self._warned_missing_key = False

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        if not self.api_key:
            if not self._warned_missing_key:
                self._warned_missing_key = True
                logger.debug(
                    "SERPAPI_API_KEY não configurada; pulando Google Shopping."
                )
            return []

        params = {
            "engine": "google_shopping",
            "q": query,
            "gl": "br",
            "hl": "pt",
            "num": min(limit, 30),
            "api_key": self.api_key,
        }
        try:
            resp = self.session.get(self.API_URL, params=params, timeout=self.timeout)
            if resp.status_code != 200:
                logger.warning(
                    "Google Shopping (SerpApi) retornou HTTP %s para '%s'.",
                    resp.status_code,
                    query,
                )
                return []
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Erro ao consultar Google Shopping (%s): %s", query, exc)
            return []

        return self.parse_api_response(product_id, payload, limit=limit)

    # Mapeamento estrito: aceita SOMENTE as lojas escolhidas pelo usuário
    ALLOWED_STORE_MAP: tuple[tuple[str, str], ...] = (
        ("mercado livre", "Mercado Livre"),
        ("mercadolivre", "Mercado Livre"),
        ("amazon", "Amazon Brasil"),
        ("magalu", "Magalu"),
        ("magazine luiza", "Magalu"),
        ("magazineluiza", "Magalu"),
        ("kabum", "KaBuM!"),
        ("shopee", "Shopee"),
    )

    @classmethod
    def normalize_allowed_store(cls, source: str) -> str | None:
        """Retorna o nome padronizado se a loja for permitida, ou None para descartar."""
        low = source.strip().lower()
        for needle, canonical in cls.ALLOWED_STORE_MAP:
            if needle in low:
                return canonical
        return None

    def parse_api_response(
        self, product_id: str, payload: dict[str, Any], limit: int = 15
    ) -> list[Offer]:
        offers: list[Offer] = []
        for item in payload.get("shopping_results") or []:
            if len(offers) >= limit:
                break

            title = str(item.get("title") or "").strip()
            raw_source = str(item.get("source") or "").strip()
            store_name = self.normalize_allowed_store(raw_source)
            if not store_name:
                # Descarta lojas não solicitadas (Netshoes, Track&Field, etc.) e AliExpress sem filtro BR
                continue

            url = str(item.get("product_link") or item.get("link") or "").strip()
            if not title or not url:
                continue

            price_val = item.get("extracted_price")
            if price_val is None:
                price_val = parse_brl_price(str(item.get("price") or ""))
            try:
                price_f = float(price_val) if price_val is not None else 0.0
            except (TypeError, ValueError):
                continue
            if price_f <= 0:
                continue

            orig_raw = item.get("extracted_old_price") or parse_brl_price(
                str(item.get("old_price") or "")
            )
            orig_f = float(orig_raw) if orig_raw and float(orig_raw) > price_f else None

            tag = str(item.get("tag") or "").strip() or None
            coupon = parse_coupon_text(tag) if (tag and "cupom" in tag.lower()) else None

            offers.append(
                Offer(
                    product_id=product_id,
                    store=store_name,
                    title=title,
                    price=price_f,
                    original_price=orig_f,
                    url=url,
                    coupon=coupon,
                    promo_badge=tag,
                    external_id=str(item.get("product_id")) if item.get("product_id") else None,
                )
            )
        return offers
