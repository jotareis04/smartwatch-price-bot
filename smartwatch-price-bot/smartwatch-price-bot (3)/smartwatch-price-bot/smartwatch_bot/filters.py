"""Filtros inteligentes para descartar acessórios, usados e modelos errados."""

from __future__ import annotations

import re
import unicodedata

from smartwatch_bot.config import ProductConfig
from smartwatch_bot.models import Offer


def normalize_text(text: str) -> str:
    """Remove acentos, converte para minúsculas, separa letras/números (Watch8 -> watch 8) e normaliza espaços."""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = ascii_only.lower()
    # Separa fronteiras letra<->número (ex.: "watch8" -> "watch 8", "fit5" -> "fit 5")
    lowered = re.sub(r"([a-z])(\d)", r"\1 \2", lowered)
    lowered = re.sub(r"(\d)([a-z])", r"\1 \2", lowered)
    # Substitui pontuação por espaço para matching por palavra inteira
    cleaned = re.sub(r"[^a-z0-9]+", " ", lowered)
    return " ".join(cleaned.split())


def _contains_phrase(normalized_title: str, phrase: str) -> bool:
    """Verifica se a palavra/frase aparece respeitando fronteiras de token."""
    norm_phrase = normalize_text(phrase)
    if not norm_phrase:
        return False
    pattern = rf"(?:^|\s){re.escape(norm_phrase)}(?:$|\s)"
    return re.search(pattern, normalized_title) is not None


def is_valid_offer(
    offer: Offer,
    product: ProductConfig,
    global_exclude_keywords: list[str],
) -> bool:
    """Retorna True se a oferta corresponder de fato ao smartwatch desejado."""
    if offer.price <= 0 or offer.effective_price < product.min_price:
        return False

    norm_title = normalize_text(offer.title)
    if not norm_title:
        return False

    # 1. Excluir acessórios / usados / modelos incompatíveis
    all_excludes = list(global_exclude_keywords) + list(product.exclude_keywords)
    for bad_kw in all_excludes:
        if _contains_phrase(norm_title, bad_kw):
            return False

    # 2. Exigir todas as palavras-chave obrigatórias do modelo
    for req_kw in product.required_keywords:
        if not _contains_phrase(norm_title, req_kw):
            return False

    return True


def filter_and_sort_offers(
    offers: list[Offer],
    product: ProductConfig,
    global_exclude_keywords: list[str],
) -> list[Offer]:
    """Filtra ofertas válidas, remove duplicatas por chave e ordena pelo menor preço efetivo."""
    best_by_key: dict[str, Offer] = {}
    for offer in offers:
        if not is_valid_offer(offer, product, global_exclude_keywords):
            continue
        key = offer.offer_key
        existing = best_by_key.get(key)
        if existing is None or offer.effective_price < existing.effective_price:
            best_by_key[key] = offer

    return sorted(best_by_key.values(), key=lambda o: o.effective_price)
