"""Base comum para scrapers de lojas brasileiras."""

from __future__ import annotations

from abc import ABC, abstractmethod
import logging
import re

import requests

from smartwatch_bot.models import Offer

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def parse_brl_price(text: str | None) -> float | None:
    """Converte strings como 'R$ 1.299,90' ou '1.299' para float."""
    if not text:
        return None
    match = re.search(r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:,\d{1,2})?)", text)
    if not match:
        return None
    normalized = match.group(1).replace(".", "").replace(",", ".")
    try:
        value = float(normalized)
        return value if value > 0 else None
    except ValueError:
        return None


class BaseScraper(ABC):
    """Interface padrão de scraper de preços."""

    store_id: str = ""
    store_name: str = ""

    def __init__(self, timeout: int = 20) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    @abstractmethod
    def search(self, product_id: str, query: str, limit: int = 15) -> list[Offer]:
        """Busca ofertas para `query` e retorna lista de Offer."""
