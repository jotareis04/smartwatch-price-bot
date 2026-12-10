"""Formatação e envio de alertas via Telegram Bot API."""

from __future__ import annotations

from html import escape
import logging

import requests

from smartwatch_bot.models import Alert, AlertReason

logger = logging.getLogger(__name__)

REASON_LABELS: dict[AlertReason, str] = {
    AlertReason.ALL_TIME_LOW: "🏆 MENOR PREÇO HISTÓRICO!",
    AlertReason.TARGET_PRICE: "🎯 PREÇO-ALVO ATINGIDO!",
    AlertReason.COUPON: "🎟️ CUPOM DISPONÍVEL!",
    AlertReason.PROMOTION: "🔥 PROMOÇÃO DETECTADA!",
    AlertReason.PRICE_DROP: "📉 QUEDA BRUSCA DE PREÇO!",
    AlertReason.FIRST_SEEN: "🆕 PRIMEIRO PREÇO REGISTRADO",
}


def format_brl(value: float) -> str:
    """Formata número float no padrão brasileiro (ex.: R$ 1.299,90)."""
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def format_alert_html(alert: Alert) -> str:
    """Monta mensagem HTML limpa e escaneável para o Telegram."""
    offer = alert.offer
    badges = " | ".join(REASON_LABELS.get(r, r.value) for r in alert.reasons)

    lines = [
        f"<b>{escape(badges)}</b>",
        "",
        f"⌚ <b>{escape(alert.product_name)}</b>",
        f"🏪 Loja: <b>{escape(offer.store)}</b>",
    ]

    if offer.coupon and offer.effective_price < offer.price:
        lines.append(
            f"💰 Preço final c/ cupom: <b>{format_brl(offer.effective_price)}</b> "
            f"(anunciado: {format_brl(offer.price)})"
        )
    else:
        lines.append(f"💰 Preço: <b>{format_brl(offer.effective_price)}</b>")

    if offer.original_price and offer.original_price > offer.effective_price:
        lines.append(
            f"🏷️ De <s>{format_brl(offer.original_price)}</s> "
            f"(<b>-{offer.discount_pct:.0f}% OFF</b>)"
        )

    if offer.coupon:
        coupon_line = f"🎟️ Cupom: <code>{escape(offer.coupon.raw_text)}</code>"
        if offer.coupon.code:
            coupon_line += f" — código: <code>{escape(offer.coupon.code)}</code>"
        lines.append(coupon_line)

    if offer.promo_badge:
        lines.append(f"✨ Selo: {escape(offer.promo_badge)}")

    if alert.previous_low is not None:
        diff = alert.previous_low - offer.effective_price
        if diff > 0:
            lines.append(
                f"📊 Menor preço anterior: {format_brl(alert.previous_low)} "
                f"(<b>-{format_brl(diff)}</b>)"
            )
        else:
            lines.append(f"📊 Menor preço histórico: {format_brl(alert.previous_low)}")

    if alert.average_price is not None:
        lines.append(f"📈 Média recente: {format_brl(alert.average_price)}")

    lines.extend(
        [
            "",
            f"📝 <i>{escape(offer.title[:140])}</i>",
            f'🔗 <a href="{escape(offer.url, quote=True)}">Abrir oferta na loja</a>',
        ]
    )
    return "\n".join(lines)


class TelegramNotifier:
    """Envia mensagens via Telegram Bot API."""

    API_TEMPLATE = "https://api.telegram.org/bot{token}/sendMessage"

    def __init__(self, bot_token: str | None, chat_id: str | None, timeout: int = 15) -> None:
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.timeout = timeout

    @property
    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def send_html(
        self, html_message: str, disable_web_page_preview: bool = False
    ) -> bool:
        if not self.is_configured:
            logger.error(
                "Telegram não configurado. Defina TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID."
            )
            return False

        url = self.API_TEMPLATE.format(token=self.bot_token)
        payload = {
            "chat_id": self.chat_id,
            "text": html_message,
            "parse_mode": "HTML",
            "disable_web_page_preview": disable_web_page_preview,
        }
        try:
            resp = requests.post(url, json=payload, timeout=self.timeout)
            if resp.status_code != 200:
                logger.error(
                    "Falha ao enviar mensagem no Telegram (HTTP %s): %s",
                    resp.status_code,
                    resp.text[:300],
                )
                return False
            return True
        except requests.RequestException as exc:
            logger.error("Erro de rede ao enviar alerta no Telegram: %s", exc)
            return False

    def send_alert(self, alert: Alert) -> bool:
        return self.send_html(format_alert_html(alert))

    def send_test_message(self) -> bool:
        msg = (
            "✅ <b>Bot Monitor de Smartwatches conectado!</b>\n\n"
            "Você será bipado aqui sempre que houver promoção, cupom ou "
            "menor preço histórico para:\n"
            "• Samsung Galaxy Watch 8\n"
            "• Amazfit Active Max\n"
            "• Huawei Watch Fit 5\n"
            "• Huawei Watch Fit 5 Pro"
        )
        return self.send_html(msg)

    def fetch_chat_ids(self) -> list[tuple[str, str]]:
        """Consulta getUpdates do próprio bot para descobrir o TELEGRAM_CHAT_ID."""
        if not self.bot_token:
            return []
        url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates"
        try:
            resp = requests.get(url, timeout=self.timeout)
            if resp.status_code != 200:
                logger.error("Erro ao consultar getUpdates (HTTP %s).", resp.status_code)
                return []
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            logger.error("Erro ao consultar getUpdates: %s", exc)
            return []

        found: dict[str, str] = {}
        for update in data.get("result", []):
            msg = update.get("message") or update.get("channel_post") or {}
            chat = msg.get("chat") or {}
            chat_id = chat.get("id")
            if chat_id is not None:
                name = (
                    chat.get("first_name")
                    or chat.get("title")
                    or chat.get("username")
                    or "Chat"
                )
                found[str(chat_id)] = str(name)
        return list(found.items())

    def send_daily_report(
        self,
        products: list,
        offers_by_product: dict[str, list],
        report_date: str,
    ) -> bool:
        """Envia o resumo diário de preços (do maior para o menor) com link de cada loja."""
        messages = format_daily_report_messages(
            products, offers_by_product, report_date
        )
        all_ok = True
        for msg in messages:
            if not self.send_html(msg, disable_web_page_preview=True):
                all_ok = False
        return all_ok


def format_daily_report_messages(
    products: list,
    offers_by_product: dict[str, list],
    report_date: str,
    max_len: int = 3800,
) -> list[str]:
    """Monta mensagens HTML com os valores do dia por loja ordenados do MAIOR para o MENOR preço."""
    header = (
        f"📋 <b>VALORES DO DIA — {escape(report_date)}</b>\n"
        f"<i>Preços por loja ordenados do maior para o menor</i>"
    )

    sections: list[str] = []
    for product in products:
        offers = offers_by_product.get(product.id) or []
        lines = [f"⌚ <b>{escape(product.name)}</b>"]

        if not offers:
            lines.append("  • Nenhuma oferta encontrada hoje nas lojas monitoradas.")
        else:
            # Mantém a melhor oferta de cada loja para evitar duplicatas
            best_by_store: dict[str, object] = {}
            for offer in offers:
                existing = best_by_store.get(offer.store)
                if existing is None or offer.effective_price < existing.effective_price:
                    best_by_store[offer.store] = offer

            # Ordena do MAIOR para o MENOR preço efetivo
            ranked_desc = sorted(
                best_by_store.values(),
                key=lambda o: o.effective_price,
                reverse=True,
            )

            for idx, offer in enumerate(ranked_desc, start=1):
                price_str = format_brl(offer.effective_price)
                extra = ""
                if offer.coupon:
                    extra = f" (c/ cupom: <code>{escape(offer.coupon.code or offer.coupon.raw_text)}</code>)"
                lines.append(
                    f'  {idx}. <b>{escape(offer.store)}</b>: <b>{price_str}</b>{extra} — '
                    f'<a href="{escape(offer.url, quote=True)}">Comprar</a>'
                )

        sections.append("\n".join(lines))

    # Divide em múltiplas mensagens se ultrapassar o limite do Telegram (4096 chars)
    messages: list[str] = []
    current = header
    for sec in sections:
        candidate = f"{current}\n\n{sec}"
        if len(candidate) > max_len and current != header:
            messages.append(current)
            current = sec
        else:
            current = candidate
    if current:
        messages.append(current)
    return messages
