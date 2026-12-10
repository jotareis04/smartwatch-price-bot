"""Scraper de preços, promoções e cupons da Amazon Brasil."""

from __future__ import annotations

import logging
from urllib.parse import quote_plus

from bs4 import BeautifulSoup
import requests

from smartwatch_bot.models import Offer, parse_coupon_text
from smartwatch_bot.scrapers.base import BaseScraper, parse_brl_price

logger = logging.getLogger(__name__)


class AmazonBrazilScraper(BaseScraper):
    """Busca ofertas na Amazon Brasil (amazon.com.br) com detecção de cupons e ofertas."""

    store_id = "amazon"
    store_name = "Amazon Brasil"

    SEARCH_URL = "https://www.amazon.com.br/s"

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        params = {"k": query}
        try:
            resp = self.session.get(
                self.SEARCH_URL, params=params, timeout=self.timeout
            )
            if resp.status_code != 200:
                logger.warning(
                    "Amazon Brasil retornou HTTP %s para '%s'.",
                    resp.status_code,
                    query,
                )
                return []
        except requests.RequestException as exc:
            logger.warning("Erro ao consultar Amazon Brasil (%s): %s", query, exc)
            return []

        html = resp.text
        if self._is_bot_challenge(html):
            logger.warning(
                "Amazon Brasil exibiu verificação anti-bot para '%s'; pulando nesta rodada.",
                query,
            )
            return []

        return self.parse_html(product_id, html, limit=limit)

    @staticmethod
    def _is_bot_challenge(html: str) -> bool:
        lower = html.lower()
        return (
            "errors/validatecaptcha" in lower
            or "digite os caracteres que você vê abaixo" in lower
            or "enter the characters you see below" in lower
        )

    def parse_html(
        self, product_id: str, html: str, limit: int = 15
    ) -> list[Offer]:
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select('div[data-component-type="s-search-result"]')
        offers: list[Offer] = []

        for card in cards:
            if len(offers) >= limit:
                break

            asin = (card.get("data-asin") or "").strip()
            title_el = card.select_one("h2 span") or card.select_one("h2 a span")
            if not title_el:
                continue
            title = title_el.get_text(" ", strip=True)
            if not title:
                continue

            # Preço atual
            price_el = card.select_one("span.a-price:not(.a-text-price) span.a-offscreen")
            price_val = parse_brl_price(price_el.get_text(strip=True)) if price_el else None
            if price_val is None:
                whole = card.select_one("span.a-price-whole")
                frac = card.select_one("span.a-price-fraction")
                if whole:
                    raw = whole.get_text(strip=True).rstrip(",.")
                    if frac:
                        raw = f"{raw},{frac.get_text(strip=True)}"
                    price_val = parse_brl_price(raw)

            if not price_val:
                continue

            # Preço original (riscado)
            orig_el = card.select_one("span.a-price.a-text-price span.a-offscreen")
            orig_val = parse_brl_price(orig_el.get_text(strip=True)) if orig_el else None

            # Link canônico por ASIN
            if asin:
                url = f"https://www.amazon.com.br/dp/{asin}"
            else:
                link_el = card.select_one("h2 a")
                href = link_el.get("href") if link_el else ""
                if not href:
                    continue
                url = (
                    f"https://www.amazon.com.br{href}"
                    if str(href).startswith("/")
                    else str(href)
                )

            # Detecção de cupom ("Economize R$ 100 com cupom", "Economize 10% com cupom")
            coupon_text: str | None = None
            coupon_el = card.select_one(
                "span.s-coupon-unclipped, span[data-component-type='s-coupon-component']"
            )
            if coupon_el:
                coupon_text = coupon_el.get_text(" ", strip=True)
            else:
                for span in card.select("span"):
                    txt = span.get_text(" ", strip=True)
                    if "cupom" in txt.lower() and len(txt) < 80:
                        coupon_text = txt
                        break

            # Badges de promoção ("Oferta do Dia", "Oferta", "Menor preço nos últimos 30 dias")
            promo_badge: str | None = None
            badge_el = card.select_one(
                "span.a-badge-text, span[data-a-badge-color='sx-lightning-deal-red']"
            )
            if badge_el:
                btxt = badge_el.get_text(" ", strip=True)
                if btxt:
                    promo_badge = btxt

            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    original_price=orig_val,
                    url=url,
                    coupon=parse_coupon_text(coupon_text),
                    promo_badge=promo_badge,
                    external_id=asin or quote_plus(title[:40]),
                )
            )
        return offers
