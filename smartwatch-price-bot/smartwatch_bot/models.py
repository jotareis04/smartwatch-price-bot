"""Modelos de dados usados em todo o bot de monitoramento de preços."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import re


class AlertReason(str, Enum):
    """Motivos que disparam uma notificação no Telegram."""

    ALL_TIME_LOW = "menor_preco_historico"
    TARGET_PRICE = "preco_alvo"
    COUPON = "cupom"
    PROMOTION = "promocao"
    PRICE_DROP = "queda_brusca"
    FIRST_SEEN = "primeiro_registro"


@dataclass(frozen=True)
class CouponInfo:
    """Informações de cupom detectado em uma oferta."""

    raw_text: str
    discount_amount: float | None = None
    discount_percent: float | None = None
    code: str | None = None

    def apply_to(self, price: float) -> float:
        """Retorna o preço efetivo após aplicar o cupom."""
        if self.discount_amount is not None and self.discount_amount > 0:
            return round(max(0.0, price - self.discount_amount), 2)
        if self.discount_percent is not None and 0 < self.discount_percent < 100:
            return round(price * (1.0 - self.discount_percent / 100.0), 2)
        return price


@dataclass
class Offer:
    """Representa um anúncio/oferta encontrada em uma loja."""

    product_id: str
    store: str
    title: str
    price: float
    url: str
    original_price: float | None = None
    coupon: CouponInfo | None = None
    promo_badge: str | None = None
    seller: str | None = None
    external_id: str | None = None
    fetched_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def effective_price(self) -> float:
        """Preço final considerando eventual cupom aplicável."""
        if self.coupon:
            return self.coupon.apply_to(self.price)
        return round(self.price, 2)

    @property
    def discount_pct(self) -> float:
        """Percentual de desconto total em relação ao preço original."""
        base = self.original_price if (self.original_price and self.original_price > self.price) else None
        if base is None:
            if self.coupon and self.effective_price < self.price and self.price > 0:
                return round(((self.price - self.effective_price) / self.price) * 100.0, 1)
            return 0.0
        return round(((base - self.effective_price) / base) * 100.0, 1)

    @property
    def offer_key(self) -> str:
        """Chave única estável para deduplicar alertas da mesma oferta."""
        if self.external_id:
            return f"{self.store}:{self.external_id}"
        clean_url = self.url.split("?")[0].rstrip("/")
        return f"{self.store}:{clean_url}"


@dataclass
class Alert:
    """Alerta pronto para ser enviado ao usuário."""

    product_name: str
    offer: Offer
    reasons: list[AlertReason]
    previous_low: float | None = None
    average_price: float | None = None


def parse_coupon_text(text: str | None) -> CouponInfo | None:
    """Extrai valor (R$), percentual (%) ou código de um texto de cupom em PT-BR."""
    if not text:
        return None
    cleaned = " ".join(text.split())
    if not cleaned:
        return None

    discount_amount: float | None = None
    discount_percent: float | None = None
    code: str | None = None

    # Ex.: "Cupom R$ 150 OFF", "Economize R$ 80,00 com cupom", "R$100 de desconto"
    brl_match = re.search(r"R\$\s*([\d.]+(?:,\d{1,2})?)", cleaned, re.IGNORECASE)
    if brl_match:
        raw_val = brl_match.group(1).replace(".", "").replace(",", ".")
        try:
            discount_amount = float(raw_val)
        except ValueError:
            discount_amount = None

    # Ex.: "10% OFF", "Economize 15% com cupom"
    pct_match = re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*%", cleaned)
    if pct_match:
        try:
            discount_percent = float(pct_match.group(1).replace(",", "."))
        except ValueError:
            discount_percent = None

    # Ex.: "Cupom: RELAMPAGO10" ou "código WATCH15"
    code_match = re.search(
        r"(?:cupom|c[oó]digo)\s*[:\-]\s*([A-Z0-9]{4,20})", cleaned, re.IGNORECASE
    )
    if code_match:
        code = code_match.group(1).upper()

    return CouponInfo(
        raw_text=cleaned,
        discount_amount=discount_amount,
        discount_percent=discount_percent,
        code=code,
    )
