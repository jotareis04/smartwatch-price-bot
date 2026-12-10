"""Carregamento e validação das configurações do bot (YAML + variáveis de ambiente)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import os

import yaml
from dotenv import load_dotenv


@dataclass
class ProductConfig:
    """Configuração de um smartwatch monitorado."""

    id: str
    name: str
    queries: list[str]
    required_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    min_price: float = 200.0
    target_price: float | None = None


@dataclass
class SettingsConfig:
    """Parâmetros gerais de execução e sensibilidade dos alertas."""

    state_file: str = "data/state.json"
    check_interval_minutes: int = 60
    alert_cooldown_hours: float = 12.0
    min_discount_pct: float = 15.0
    min_drop_from_avg_pct: float = 10.0
    min_record_drop_brl: float = 5.0
    coupon_max_above_low_pct: float = 15.0
    max_results_per_store: int = 15
    stores: list[str] = field(default_factory=lambda: ["mercadolivre", "amazon"])


@dataclass
class AppConfig:
    """Configuração completa do aplicativo."""

    settings: SettingsConfig
    global_exclude_keywords: list[str]
    products: list[ProductConfig]
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    ml_access_token: str | None = None


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    """Carrega config.yaml e credenciais do ambiente (.env / GitHub Secrets)."""
    load_dotenv()

    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de configuração não encontrado: {path}")

    with path.open("r", encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh) or {}

    raw_settings = raw.get("settings") or {}
    settings = SettingsConfig(
        state_file=str(raw_settings.get("state_file", "data/state.json")),
        check_interval_minutes=int(raw_settings.get("check_interval_minutes", 60)),
        alert_cooldown_hours=float(raw_settings.get("alert_cooldown_hours", 12.0)),
        min_discount_pct=float(raw_settings.get("min_discount_pct", 15.0)),
        min_drop_from_avg_pct=float(raw_settings.get("min_drop_from_avg_pct", 10.0)),
        min_record_drop_brl=float(raw_settings.get("min_record_drop_brl", 5.0)),
        coupon_max_above_low_pct=float(
            raw_settings.get("coupon_max_above_low_pct", 15.0)
        ),
        max_results_per_store=int(raw_settings.get("max_results_per_store", 15)),
        stores=list(raw_settings.get("stores", ["mercadolivre", "amazon"])),
    )

    global_excludes = [str(k).strip() for k in raw.get("global_exclude_keywords", [])]

    products: list[ProductConfig] = []
    for item in raw.get("products", []):
        target_raw = item.get("target_price")
        products.append(
            ProductConfig(
                id=str(item["id"]),
                name=str(item["name"]),
                queries=[str(q) for q in item.get("queries", [])],
                required_keywords=[str(k) for k in item.get("required_keywords", [])],
                exclude_keywords=[str(k) for k in item.get("exclude_keywords", [])],
                min_price=float(item.get("min_price", 200.0)),
                target_price=float(target_raw) if target_raw is not None else None,
            )
        )

    if not products:
        raise ValueError("Nenhum produto configurado em config.yaml.")

    return AppConfig(
        settings=settings,
        global_exclude_keywords=global_excludes,
        products=products,
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN") or None,
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID") or None,
        ml_access_token=os.getenv("ML_ACCESS_TOKEN") or None,
    )
