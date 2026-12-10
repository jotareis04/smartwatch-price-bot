"""Persistência leve em JSON do histórico de preços e deduplicação de alertas."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

from smartwatch_bot.models import Offer

MAX_HISTORY_ENTRIES = 120


@dataclass
class ProductState:
    """Histórico salvo de um produto monitorado."""

    all_time_low: float | None = None
    all_time_low_store: str | None = None
    all_time_low_url: str | None = None
    all_time_low_at: str | None = None
    last_best_price: float | None = None
    last_checked_at: str | None = None
    price_history: list[dict[str, Any]] = field(default_factory=list)
    notified_offers: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def average_price(self) -> float | None:
        """Média dos menores preços registrados nas últimas verificações."""
        if not self.price_history:
            return None
        prices = [float(item["price"]) for item in self.price_history if "price" in item]
        if not prices:
            return None
        return round(sum(prices) / len(prices), 2)

    def to_dict(self) -> dict[str, Any]:
        return {
            "all_time_low": self.all_time_low,
            "all_time_low_store": self.all_time_low_store,
            "all_time_low_url": self.all_time_low_url,
            "all_time_low_at": self.all_time_low_at,
            "last_best_price": self.last_best_price,
            "last_checked_at": self.last_checked_at,
            "price_history": self.price_history[-MAX_HISTORY_ENTRIES:],
            "notified_offers": self.notified_offers,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProductState:
        return cls(
            all_time_low=data.get("all_time_low"),
            all_time_low_store=data.get("all_time_low_store"),
            all_time_low_url=data.get("all_time_low_url"),
            all_time_low_at=data.get("all_time_low_at"),
            last_best_price=data.get("last_best_price"),
            last_checked_at=data.get("last_checked_at"),
            price_history=list(data.get("price_history", [])),
            notified_offers=dict(data.get("notified_offers", {})),
        )


class PriceStorage:
    """Gerencia leitura e escrita segura de data/state.json."""

    def __init__(self, state_file: str | Path) -> None:
        self.path = Path(state_file)
        self.products: dict[str, ProductState] = {}
        self.last_daily_report_date: str | None = None
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.products = {}
            self.last_daily_report_date = None
            return
        with self.path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        self.last_daily_report_date = raw.get("last_daily_report_date")
        raw_products = raw.get("products", {})
        self.products = {
            pid: ProductState.from_dict(pdata) for pid, pdata in raw_products.items()
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "last_daily_report_date": self.last_daily_report_date,
            "products": {
                pid: state.to_dict() for pid, state in sorted(self.products.items())
            },
        }
        tmp_path = self.path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        tmp_path.replace(self.path)

    def get_product_state(self, product_id: str) -> ProductState:
        if product_id not in self.products:
            self.products[product_id] = ProductState()
        return self.products[product_id]

    def was_recently_notified(
        self,
        product_id: str,
        offer: Offer,
        cooldown_hours: float,
        now: datetime | None = None,
    ) -> bool:
        """Retorna True se a mesma oferta já foi avisada recentemente por preço igual ou menor."""
        state = self.get_product_state(product_id)
        record = state.notified_offers.get(offer.offer_key)
        if not record:
            return False

        last_price = float(record.get("price", 0.0))
        # Se o preço caiu mais de R$ 2 desde o último alerta, permite re-notificar imediatamente
        if offer.effective_price < last_price - 2.0:
            return False

        notified_at_raw = record.get("notified_at")
        if not notified_at_raw:
            return False

        now_dt = now or datetime.now(timezone.utc)
        try:
            notified_dt = datetime.fromisoformat(notified_at_raw)
        except ValueError:
            return False

        return (now_dt - notified_dt) < timedelta(hours=cooldown_hours)

    def mark_notified(
        self,
        product_id: str,
        offer: Offer,
        now: datetime | None = None,
    ) -> None:
        state = self.get_product_state(product_id)
        now_dt = now or datetime.now(timezone.utc)
        state.notified_offers[offer.offer_key] = {
            "price": offer.effective_price,
            "store": offer.store,
            "notified_at": now_dt.isoformat(),
        }
        # Limpeza de notificações muito antigas (> 14 dias)
        cutoff = now_dt - timedelta(days=14)
        pruned: dict[str, dict[str, Any]] = {}
        for key, rec in state.notified_offers.items():
            try:
                dt = datetime.fromisoformat(rec["notified_at"])
                if dt >= cutoff:
                    pruned[key] = rec
            except (KeyError, ValueError):
                continue
        state.notified_offers = pruned

    def record_best_offer(
        self,
        product_id: str,
        best_offer: Offer,
        now: datetime | None = None,
    ) -> None:
        """Atualiza histórico e menor preço histórico com a melhor oferta da rodada."""
        state = self.get_product_state(product_id)
        now_iso = (now or datetime.now(timezone.utc)).isoformat()
        eff_price = best_offer.effective_price

        state.last_best_price = eff_price
        state.last_checked_at = now_iso
        state.price_history.append(
            {
                "price": eff_price,
                "store": best_offer.store,
                "at": now_iso,
            }
        )
        state.price_history = state.price_history[-MAX_HISTORY_ENTRIES:]

        if state.all_time_low is None or eff_price < state.all_time_low:
            state.all_time_low = eff_price
            state.all_time_low_store = best_offer.store
            state.all_time_low_url = best_offer.url
            state.all_time_low_at = now_iso
