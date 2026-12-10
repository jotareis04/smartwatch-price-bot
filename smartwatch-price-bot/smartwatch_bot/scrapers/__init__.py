"""Scrapers de lojas suportadas (Mercado Livre e Amazon Brasil)."""

from smartwatch_bot.scrapers.amazon import AmazonBrazilScraper
from smartwatch_bot.scrapers.base import BaseScraper
from smartwatch_bot.scrapers.mercadolivre import MercadoLivreScraper

__all__ = ["BaseScraper", "MercadoLivreScraper", "AmazonBrazilScraper"]
