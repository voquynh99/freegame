"""Transparent, deterministic deal score. No external AI or SteamDB requests."""
from __future__ import annotations

from decimal import Decimal
import math
from .core import Offer, store_key


def score_parts(offer: Offer) -> dict[str, int]:
    """Bounded heuristic (0–100): discount 45, reviews 25+10,
    verified/observed low 15, price affordability 5.
    Missing data earns no points; never invent reviews or historical lows.
    """
    if offer.kind != "sale" or offer.price is None or offer.price <= 0:
        return {}
    discount = round(max(0, min(100, offer.discount)) * 0.45)
    pct = offer.review_percent
    count = offer.review_count
    # Confidence is small for a title with few reviews, logarithmic for scale.
    confidence = min(1.0, math.log10(max(0, count or 0) + 1) / 4)
    positive = round(25 * max(0, min(100, pct)) / 100 * confidence) if pct is not None and count else 0
    volume = round(10 * confidence) if pct is not None and count else 0
    history = 15 if offer.is_low or offer.observed_low is not None else 0
    affordability = 0
    if offer.currency == "VND":
        affordability = 5 if offer.price <= Decimal(100000) else (3 if offer.price <= Decimal(300000) else (1 if offer.price <= Decimal(500000) else 0))
    return {"discount": discount, "positive": positive, "reviews": volume,
            "history": history, "affordability": affordability}


def deal_score(offer: Offer) -> int | None:
    parts = score_parts(offer)
    return min(100, max(0, sum(parts.values()))) if parts else None


def score_label(score: int | None) -> str:
    if score is None:
        return ""
    if score >= 80:
        return "Rất đáng chú ý"
    if score >= 65:
        return "Ưu đãi tốt"
    if score >= 50:
        return "Cân nhắc"
    return "Tham khảo"


def steamdb_url(offer: Offer) -> str:
    # Link only; never query or scrape SteamDB. App IDs may also be mapped
    # by ITAD for other stores, but we only add SteamDB to actual Steam deals.
    if store_key(offer.store) == "steam" and type(offer.appid) is int and offer.appid > 0:
        return f"https://steamdb.info/app/{offer.appid}/"
    return ""


def score_sort(offer: Offer):
    return (-(deal_score(offer) or 0), -offer.discount, -(offer.review_count or 0), offer.title.casefold())
