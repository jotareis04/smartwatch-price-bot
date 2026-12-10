"""Motor de decisão de alertas (menor preço histórico, cupom, promoção e preço-alvo)."""

from __future__ import annotations

from datetime import datetime

from smartwatch_bot.config import ProductConfig, SettingsConfig
from smartwatch_bot.models import Alert, AlertReason, Offer
from smartwatch_bot.storage import PriceStorage


def evaluate_offers(
    product: ProductConfig,
    offers: list[Offer],
    storage: PriceStorage,
    settings: SettingsConfig,
    now: datetime | None = None,
) -> list[Alert]:
    """Avalia ofertas já filtradas e ordenadas e retorna os alertas que devem ser disparados."""
    if not offers:
        return []

    state = storage.get_product_state(product.id)
    prev_low = state.all_time_low
    avg_price = state.average_price
    alerts: list[Alert] = []

    # Analisa as 3 melhores ofertas (evita spam de dezenas de anúncios parecidos)
    candidates = offers[:3]
    best_price_now = offers[0].effective_price

    for idx, offer in enumerate(candidates):
        if storage.was_recently_notified(
            product.id, offer, settings.alert_cooldown_hours, now=now
        ):
            continue

        reasons: list[AlertReason] = []
        eff = offer.effective_price

        # 1. Preço-alvo atingido
        if product.target_price is not None and eff <= product.target_price:
            reasons.append(AlertReason.TARGET_PRICE)

        # 2. Menor preço histórico (apenas para a melhor oferta da rodada)
        if idx == 0:
            if prev_low is None:
                # Primeiro registro do produto: só avisa se tiver promoção, cupom ou preço-alvo
                # (ou se for o primeiro registro com desconto relevante)
                pass
            elif eff <= prev_low - settings.min_record_drop_brl:
                reasons.append(AlertReason.ALL_TIME_LOW)

        # 3. Queda brusca em relação à média recente
        if avg_price and avg_price > 0:
            drop_pct = ((avg_price - eff) / avg_price) * 100.0
            if drop_pct >= settings.min_drop_from_avg_pct:
                reasons.append(AlertReason.PRICE_DROP)

        # 4. Cupom detectado (somente se o preço final for competitivo)
        if offer.coupon is not None:
            ref_price = prev_low if prev_low is not None else best_price_now
            max_allowed = ref_price * (1.0 + settings.coupon_max_above_low_pct / 100.0)
            if eff <= max_allowed:
                reasons.append(AlertReason.COUPON)

        # 5. Promoção / desconto forte sobre o preço original
        if offer.discount_pct >= settings.min_discount_pct:
            ref_price = prev_low if prev_low is not None else best_price_now
            # Evita "metade do dobro": só alerta promoção se estiver perto do menor preço
            if eff <= ref_price * 1.15:
                reasons.append(AlertReason.PROMOTION)

        if reasons:
            alerts.append(
                Alert(
                    product_name=product.name,
                    offer=offer,
                    reasons=reasons,
                    previous_low=prev_low,
                    average_price=avg_price,
                )
            )
            # Evita enviar múltiplos alertas redundantes na mesma rodada se já achou um excelente
            if AlertReason.ALL_TIME_LOW in reasons or AlertReason.TARGET_PRICE in reasons:
                break

    return alerts
