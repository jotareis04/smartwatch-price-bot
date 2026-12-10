"""Scraper de promoções e cupons do Gatry (cobre Mercado Livre, Amazon, Magalu, Kabum, etc.)."""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup
import requests

from smartwatch_bot.models import Offer, parse_coupon_text
from smartwatch_bot.scrapers.base import BaseScraper, parse_brl_price

logger = logging.getLogger(__name__)


class GatryScraper(BaseScraper):
    """Busca promoções e cupons recentes no Gatry (gatry.com)."""

    store_id = "gatry"
    store_name = "Gatry"

    SEARCH_URL = "https://gatry.com/promocoes"

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        try:
            resp = self.session.get(
                self.SEARCH_URL, params={"q": query}, timeout=self.timeout
            )
            if resp.status_code != 200:
                logger.warning(
                    "Gatry retornou HTTP %s para '%s'.", resp.status_code, query
                )
                return []
        except requests.RequestException as exc:
            logger.warning("Erro ao consultar Gatry (%s): %s", query, exc)
            return []

        return self.parse_html(product_id, resp.text, limit=limit)

    def parse_html(
        self, product_id: str, html: str, limit: int = 15
    ) -> list[Offer]:
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select("article.promocao, article")
        offers: list[Offer] = []

        for card in cards:
            if len(offers) >= limit:
                break

            title_el = card.select_one("h3 a, h2 a, a.titulo, .informacoes h3 a")
            if not title_el:
                continue
            title = title_el.get_text(" ", strip=True)
            href = str(title_el.get("href") or "")
            if not title or not href:
                continue

            url = f"https://gatry.com{href}" if href.startswith("/") else href

            price_el = card.select_one("p.preco, .preco, span[itemprop='price']")
            price_val = (
                parse_brl_price(price_el.get_text(" ", strip=True))
                if price_el
                else None
            )
            if not price_val:
                continue

            store_el = card.select_one(".loja, .store, p.loja")
            origin_store = store_el.get_text(" ", strip=True) if store_el else ""
            store_name = (
                f"Gatry ({origin_store})" if origin_store else self.store_name
            )

            # Detecta cupom mencionado no título ou descrição do card
            full_text = card.get_text(" ", strip=True)
            coupon_text = None
            if "cupom" in full_text.lower():
                m = re.search(
                    r"(cupom[^\n,.]{0,40})", full_text, re.IGNORECASE
                )
                coupon_text = m.group(1).strip() if m else "Cupom na promoção Gatry"

            ext_match = re.search(r"/(\d+)", url)
            ext_id = f"gatry-{ext_match.group(1)}" if ext_match else None

            offers.append(
                Offer(
                    product_id=product_id,
                    store=store_name,
                    title=title,
                    price=price_val,
                    url=url,
                    coupon=parse_coupon_text(coupon_text),
                    promo_badge="Promoção Gatry",
                    external_id=ext_id,
                )
            )
        return offers
