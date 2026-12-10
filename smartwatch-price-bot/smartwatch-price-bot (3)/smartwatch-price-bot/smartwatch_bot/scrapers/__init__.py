"""Scrapers de lojas e agregadores suportados."""

from smartwatch_bot.scrapers.aliexpress import AliExpressBrazilScraper
from smartwatch_bot.scrapers.amazon import AmazonBrazilScraper
from smartwatch_bot.scrapers.base import BaseScraper
from smartwatch_bot.scrapers.gatry import GatryScraper
from smartwatch_bot.scrapers.google_shopping import GoogleShoppingScraper
from smartwatch_bot.scrapers.kabum import KabumScraper
from smartwatch_bot.scrapers.magalu import MagaluScraper
from smartwatch_bot.scrapers.mercadolivre import MercadoLivreScraper
from smartwatch_bot.scrapers.pelando import PelandoScraper
from smartwatch_bot.scrapers.shopee import ShopeeBrazilScraper

__all__ = [
    "BaseScraper",
    "GoogleShoppingScraper",
    "MercadoLivreScraper",
    "AmazonBrazilScraper",
    "MagaluScraper",
    "KabumScraper",
    "ShopeeBrazilScraper",
    "AliExpressBrazilScraper",
    "PelandoScraper",
    "GatryScraper",
]
