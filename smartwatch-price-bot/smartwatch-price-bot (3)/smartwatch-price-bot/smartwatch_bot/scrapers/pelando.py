"""Scraper de promoções e cupons do Pelando (cobre Mercado Livre, Amazon, Magalu, Kabum, etc.)."""

from __future__ import annotations

import json
import logging
from typing import Any

from bs4 import BeautifulSoup
import requests

from smartwatch_bot.models import CouponInfo, Offer, parse_coupon_text
from smartwatch_bot.scrapers.base import BaseScraper, parse_brl_price

logger = logging.getLogger(__name__)


class PelandoScraper(BaseScraper):
    """Busca promoções e cupons ativos no Pelando (pelando.com.br)."""

    store_id = "pelando"
    store_name = "Pelando"

    SEARCH_URL = "https://www.pelando.com.br/search"

    def __init__(self, timeout: int = 20) -> None:
        super().__init__(timeout=timeout)
        self._blocked = False

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        if self._blocked:
            return []
        try:
            resp = self.session.get(
                self.SEARCH_URL, params={"q": query}, timeout=self.timeout
            )
            if resp.status_code in {403, 404, 429}:
                self._blocked = True
                logger.debug(
                    "Pelando retornou HTTP %s para '%s'; pulando nesta rodada.",
                    resp.status_code,
                    query,
                )
                return []
            if resp.status_code != 200:
                return []
        except requests.RequestException as exc:
            logger.debug("Erro ao consultar Pelando (%s): %s", query, exc)
            return []

        return self.parse_html(product_id, resp.text, limit=limit)

    def parse_html(
        self, product_id: str, html: str, limit: int = 15
    ) -> list[Offer]:
        soup = BeautifulSoup(html, "html.parser")

        # 1. Tenta extrair do JSON estruturado __NEXT_DATA__ (Next.js)
        next_script = soup.find("script", id="__NEXT_DATA__")
        if next_script and next_script.string:
            try:
                data = json.loads(next_script.string)
                offers = self._extract_from_next_data(product_id, data, limit)
                if offers:
                    return offers
            except ValueError:
                pass

        # 2. Fallback para cards HTML
        offers: list[Offer] = []
        for card in soup.select("article, li[data-testid*='offer'], div[data-testid*='offer']"):
            if len(offers) >= limit:
                break
            link_el = card.select_one("a[href*='/d/'], a[href*='/ofertas/']")
            if not link_el:
                continue
            title = link_el.get_text(" ", strip=True)
            href = str(link_el.get("href") or "")
            if not title or not href:
                continue
            url = (
                f"https://www.pelando.com.br{href}" if href.startswith("/") else href
            )
            price_val = parse_brl_price(card.get_text(" ", strip=True))
            if not price_val:
                continue

            coupon_text = None
            card_txt = card.get_text(" ", strip=True)
            if "cupom" in card_txt.lower():
                coupon_text = "Cupom informado na oferta Pelando"

            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    url=url,
                    coupon=parse_coupon_text(coupon_text),
                    promo_badge="Promoção Pelando",
                )
            )
        return offers

    def _extract_from_next_data(
        self, product_id: str, data: dict[str, Any], limit: int
    ) -> list[Offer]:
        raw_deals: list[dict[str, Any]] = []
        self._walk_for_deals(data, raw_deals)

        offers: list[Offer] = []
        seen_ids: set[str] = set()
        for deal in raw_deals:
            if len(offers) >= limit:
                break

            # Ignora ofertas encerradas/expiradas
            status = str(deal.get("status") or "").upper()
            if status in {"EXPIRED", "CLOSED", "INACTIVE"}:
                continue

            title = str(deal.get("title") or "").strip()
            price_raw = deal.get("price")
            if not title or price_raw is None:
                continue
            try:
                price_val = float(price_raw)
            except (TypeError, ValueError):
                price_val = parse_brl_price(str(price_raw)) or 0.0
            if price_val <= 0:
                continue

            deal_id = str(deal.get("id") or "")
            if deal_id and deal_id in seen_ids:
                continue
            if deal_id:
                seen_ids.add(deal_id)

            slug = deal.get("slug") or deal_id
            url = str(
                deal.get("sourceUrl")
                or deal.get("url")
                or (f"https://www.pelando.com.br/d/{slug}" if slug else "")
            )
            if not url:
                continue
            if url.startswith("/"):
                url = f"https://www.pelando.com.br{url}"

            store_obj = deal.get("store") or {}
            store_label = (
                store_obj.get("name")
                if isinstance(store_obj, dict)
                else str(store_obj or "")
            )
            store_name = (
                f"Pelando ({store_label})" if store_label else self.store_name
            )

            coupon_code = deal.get("couponCode") or deal.get("coupon")
            coupon: CouponInfo | None = None
            if coupon_code and isinstance(coupon_code, str):
                coupon = CouponInfo(
                    raw_text=f"Cupom: {coupon_code.strip()}",
                    code=coupon_code.strip().upper(),
                )

            temp = deal.get("temperature")
            badge = (
                f"Promoção Pelando ({temp}°)"
                if temp is not None
                else "Promoção Pelando"
            )

            offers.append(
                Offer(
                    product_id=product_id,
                    store=store_name,
                    title=title,
                    price=price_val,
                    url=url,
                    coupon=coupon,
                    promo_badge=badge,
                    external_id=deal_id or None,
                )
            )
        return offers

    def _walk_for_deals(self, node: Any, out: list[dict[str, Any]]) -> None:
        if isinstance(node, dict):
            if "title" in node and "price" in node and (
                "id" in node or "slug" in node or "sourceUrl" in node
            ):
                out.append(node)
            for value in node.values():
                self._walk_for_deals(value, out)
        elif isinstance(node, list):
            for item in node:
                self._walk_for_deals(item, out)
