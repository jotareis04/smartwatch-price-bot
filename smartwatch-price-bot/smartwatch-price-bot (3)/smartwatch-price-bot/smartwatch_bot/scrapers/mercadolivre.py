"""Scraper de preços, promoções e cupons do Mercado Livre Brasil."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup
import requests

from smartwatch_bot.models import Offer, parse_coupon_text
from smartwatch_bot.scrapers.base import BaseScraper, parse_brl_price

logger = logging.getLogger(__name__)


class MercadoLivreScraper(BaseScraper):
    """Consulta o Mercado Livre via API oficial (MLB) com OAuth ou fallback HTML."""

    store_id = "mercadolivre"
    store_name = "Mercado Livre"

    API_URL = "https://api.mercadolibre.com/sites/MLB/search"
    OAUTH_URL = "https://api.mercadolibre.com/oauth/token"
    WEB_URL = "https://lista.mercadolivre.com.br/{slug}_OrderId_PRICE_ITEM*CONDITION_2230284"

    def __init__(
        self,
        access_token: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        timeout: int = 20,
    ) -> None:
        super().__init__(timeout=timeout)
        self.access_token = access_token
        self.client_id = client_id
        self.client_secret = client_secret
        self._oauth_attempted = False
        self._html_blocked = False

    def _ensure_access_token(self) -> str | None:
        """Obtém token OAuth oficial (client_credentials) se ML_CLIENT_ID e ML_CLIENT_SECRET estiverem configurados."""
        if self.access_token:
            return self.access_token
        if self._oauth_attempted or not (self.client_id and self.client_secret):
            return None

        self._oauth_attempted = True
        try:
            resp = self.session.post(
                self.OAUTH_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                },
                headers={"Accept": "application/json"},
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                token = resp.json().get("access_token")
                if token:
                    self.access_token = str(token)
                    logger.info("Token OAuth oficial do Mercado Livre obtido com sucesso.")
                    return self.access_token
            logger.warning(
                "Não foi possível obter token OAuth do Mercado Livre (HTTP %s).",
                resp.status_code,
            )
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Erro ao autenticar na API do Mercado Livre: %s", exc)
        return None

    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        offers = self._search_api(product_id, query, limit)
        if offers:
            return offers
        if self._html_blocked:
            return []
        logger.debug(
            "Mercado Livre API sem resultados para '%s'; tentando fallback HTML.", query
        )
        return self._search_html(product_id, query, limit)

    def _search_api(self, product_id: str, query: str, limit: int) -> list[Offer]:
        headers = {"Accept": "application/json"}
        token = self._ensure_access_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"

        params = {
            "q": query,
            "condition": "new",
            "limit": min(limit, 50),
        }
        try:
            resp = self.session.get(
                self.API_URL, params=params, headers=headers, timeout=self.timeout
            )
            if resp.status_code != 200:
                if resp.status_code == 403 and not token:
                    logger.debug(
                        "Mercado Livre API retornou HTTP 403 sem credenciais para '%s'.",
                        query,
                    )
                else:
                    logger.warning(
                        "Mercado Livre API retornou HTTP %s para '%s'.",
                        resp.status_code,
                        query,
                    )
                return []
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Erro na API do Mercado Livre (%s): %s", query, exc)
            return []

        return self.parse_api_response(product_id, payload)

    def parse_api_response(
        self, product_id: str, payload: dict[str, Any]
    ) -> list[Offer]:
        offers: list[Offer] = []
        for item in payload.get("results", []):
            title = str(item.get("title") or "").strip()
            price = item.get("price")
            url = str(item.get("permalink") or "").strip()
            if not title or not price or not url:
                continue

            original_price = item.get("original_price")
            try:
                price_f = float(price)
                orig_f = float(original_price) if original_price else None
            except (TypeError, ValueError):
                continue

            tags = [str(t).lower() for t in item.get("tags", [])]
            promo_badge: str | None = None
            if "deal_of_the_day" in tags:
                promo_badge = "Oferta do Dia"
            elif "lightning_deal" in tags:
                promo_badge = "Oferta Relâmpago"
            elif orig_f and orig_f > price_f:
                promo_badge = "Em oferta"

            # Verifica menção a cupom em tags ou metadados de promoção
            coupon_text: str | None = None
            for tag in tags:
                if "coupon" in tag or "cupom" in tag:
                    coupon_text = "Cupom disponível no anúncio"
                    break

            seller_info = item.get("seller") or {}
            seller_name = seller_info.get("nickname")

            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_f,
                    original_price=orig_f,
                    url=url,
                    coupon=parse_coupon_text(coupon_text),
                    promo_badge=promo_badge,
                    seller=str(seller_name) if seller_name else None,
                    external_id=str(item.get("id")) if item.get("id") else None,
                )
            )
        return offers

    def _search_html(self, product_id: str, query: str, limit: int) -> list[Offer]:
        slug = quote_plus(query.strip()).replace("+", "-")
        url = self.WEB_URL.format(slug=slug)
        try:
            resp = self.session.get(url, timeout=self.timeout)
            if "account-verification" in str(resp.url).lower():
                self._html_blocked = True
                logger.warning(
                    "Mercado Livre exigiu verificação de conta na busca direta. "
                    "Configure ML_CLIENT_ID e ML_CLIENT_SECRET (API oficial) para consultar "
                    "o Mercado Livre diretamente; ofertas do ML continuam sendo monitoradas via Pelando/Gatry."
                )
                return []
            if resp.status_code != 200:
                logger.warning(
                    "Mercado Livre HTML retornou HTTP %s para '%s'.",
                    resp.status_code,
                    query,
                )
                return []
        except requests.RequestException as exc:
            logger.warning("Erro ao buscar HTML do Mercado Livre (%s): %s", query, exc)
            return []

        return self.parse_html(product_id, resp.text, limit=limit)

    def parse_html(
        self, product_id: str, html: str, limit: int = 15
    ) -> list[Offer]:
        soup = BeautifulSoup(html, "html.parser")
        cards = (
            soup.select("li.ui-search-layout__item")
            or soup.select("div.poly-card")
            or soup.select("div.ui-search-result__wrapper")
        )
        offers: list[Offer] = []

        for card in cards:
            if len(offers) >= limit:
                break

            title_el = card.select_one(
                "a.poly-component__title, h2.ui-search-item__title, h3.poly-component__title-wrapper a"
            )
            link_el = card.select_one(
                "a.poly-component__title, a.ui-search-link, a.ui-search-item__group__element"
            )
            if not title_el:
                continue

            title = title_el.get_text(" ", strip=True)
            href = (
                link_el.get("href")
                if link_el and link_el.get("href")
                else title_el.get("href")
            )
            if not title or not href:
                continue

            # Preço atual (evita pegar o preço riscado ou valor da parcela)
            current_container = card.select_one(
                "div.poly-price__current, div.ui-search-price__second-line"
            )
            price_val = self._extract_ml_price(current_container or card)
            if not price_val:
                continue

            orig_el = card.select_one(
                "s.andes-money-amount--previous, s.ui-search-price__original-value"
            )
            orig_val = self._extract_ml_price(orig_el) if orig_el else None

            # Cupom / badge de promoção
            coupon_text: str | None = None
            promo_badge: str | None = None
            for badge in card.select(
                "span.poly-phrase-label, span.ui-search-item__highlight-label__text, "
                "span.poly-coupons__pill, div.poly-component__coupons"
            ):
                txt = badge.get_text(" ", strip=True)
                low = txt.lower()
                if "cupom" in low or "off" in low and "cupom" in low:
                    coupon_text = txt
                elif any(w in low for w in ("oferta", "relâmpago", "mais vendido")):
                    promo_badge = txt

            # Extrai MLB ID se existir na URL
            ext_match = re.search(r"(MLB-?\d+)", str(href))
            ext_id = ext_match.group(1).replace("-", "") if ext_match else None

            offers.append(
                Offer(
                    product_id=product_id,
                    store=self.store_name,
                    title=title,
                    price=price_val,
                    original_price=orig_val,
                    url=str(href).split("#")[0],
                    coupon=parse_coupon_text(coupon_text),
                    promo_badge=promo_badge,
                    external_id=ext_id,
                )
            )
        return offers

    @staticmethod
    def _extract_ml_price(container: Any) -> float | None:
        if container is None:
            return None
        frac = container.select_one("span.andes-money-amount__fraction")
        if frac:
            cents = container.select_one("span.andes-money-amount__cents")
            raw = frac.get_text(strip=True)
            if cents:
                raw = f"{raw},{cents.get_text(strip=True)}"
            return parse_brl_price(raw)
        return parse_brl_price(container.get_text(" ", strip=True))
