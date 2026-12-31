"""Daily Steam shortlist. Retain only a bounded set of observed candidates.
Prices from previous scans must be checked again before sending a daily digest.
"""
from __future__ import annotations

from dataclasses import replace
import time
from .core import Offer, number, parse_time, safe_url, key_for, store_key, timezone_for, utcnow, wishlist_match
from .providers import steam_detail, steam_offer
from .http import NetworkError
from .smart import score_sort

def day_key(cfg, now=None):
    return (now or utcnow()).astimezone(timezone_for(cfg["timezone"])).date().isoformat()

def due(cfg, now=None):
    local = (now or utcnow()).astimezone(timezone_for(cfg["timezone"]))
    return bool(cfg.get("daily_top_enabled", False)) and local.hour >= cfg.get("daily_top_hour", 20)

def digest_signature(day):
    return key_for("daily-top-v3", day)

def is_candidate(o):
    return (o.kind == "sale" and store_key(o.store) == "steam" and o.source.startswith("Steam Store") and type(o.appid) is int
            and o.appid > 0 and o.currency == "VND" and o.price is not None
            and o.price > 0 and o.discount > 0 and not o.expires)

def serialize(o):
    return {
        "appid": o.appid, "title": o.title, "price": str(o.price),
        "regular": str(o.regular) if o.regular is not None else None,
        "discount": o.discount, "review_percent": o.review_percent, "review_count": o.review_count,
        "image": o.image, "aaa": o.aaa, "low": str(o.low) if o.low is not None else None,
        "low_scope": o.low_scope, "observed_low": str(o.observed_low) if o.observed_low is not None else None,
        "expiry": o.expiry.isoformat() if o.expiry else None,
        "seen_at": utcnow().isoformat(timespec="seconds"),
    }

def deserialize(data):
    if not isinstance(data, dict) or type(data.get("appid")) is not int or data["appid"] <= 0:
        return None
    price = number(data.get("price"))
    if price is None or price <= 0:
        return None
    try:
        appid = data["appid"]
        cut = int(data["discount"])
        if not 1 <= cut <= 100:
            return None
        expiry = parse_time(data.get("expiry"))
        url = f"https://store.steampowered.com/app/{appid}/"
        pct = data.get("review_percent")
        n = data.get("review_count")
        if type(pct) is not int or not 0 <= pct <= 100 or type(n) is not int or n < 0:
            pct = n = None
        return Offer(uid=f"steam:{appid}", title=str(data["title"]), store="Steam",
            kind="sale", source="Steam Store", source_url=url, url=url,
            price=price, regular=number(data.get("regular")), currency="VND",
            discount=cut, expiry=expiry, image=safe_url(data.get("image")),
            appid=appid, review_percent=pct, review_count=n, aaa=bool(data.get("aaa")),
            low=number(data.get("low")), low_scope=str(data.get("low_scope") or ""),
            observed_low=number(data.get("observed_low")))
    except (KeyError, TypeError, ValueError):
        return None

def refresh_shortlist(state, all_offers, alerts, cfg, *, now=None):
    """Retain same-day top candidates across rotating search pages.
    Remove any prior candidate observed again but now ineligible.
    """
    if not cfg.get("daily_top_enabled", False):
        return {}, {}
    day = day_key(cfg, now)
    old = state.data.get("daily_top", {})
    cache = old.get("candidates", {}) if isinstance(old, dict) and old.get("day") == day else {}
    if not isinstance(cache, dict):
        cache = {}
    cache = dict(cache)
    current = {o.appid: o for o in alerts if is_candidate(o)}
    for o in all_offers:
        if store_key(o.store) == "steam" and type(o.appid) is int and o.appid not in current and o.kind in {"sale","zero"}:
            cache.pop(str(o.appid), None)
    for o in current.values():
        cache[str(o.appid)] = serialize(o)
    # Keep just the strongest currently known candidates; no unbounded daily cache.
    valid = [(k, v, deserialize(v)) for k,v in cache.items()]
    valid = sorted((x for x in valid if x[2] is not None and not x[2].expires), key=lambda x: score_sort(x[2]))
    cache = {k: v for k,v,_ in valid[:cfg.get("daily_cache_limit", 80)]}
    state.data["daily_top"] = {"day":day, "candidates":cache}
    return current, cache

def build_digest(state, current, cache, cfg, wishlist, qualify, *, record=False):
    """Prefer strongest across whole day. Recheck old candidates, skip errors/expired.
    Fresh current scan rows need no duplicate HTTP lookup. The daily digest is
    not a claim about every game on Steam.
    """
    known = dict(current)
    old = sorted((o for v in cache.values() if (o:=deserialize(v)) is not None and o.appid not in known and not o.expires),
                 key=score_sort)
    checks = 0
    consecutive_errors = 0
    for cached in old:
        if checks >= cfg.get("daily_recheck_limit", 12):
            break
        checks += 1
        try:
            data = steam_detail(cached.appid,cfg)
            fresh = steam_offer(data,cached.appid,cfg)
            consecutive_errors = 0
        except (NetworkError, ValueError, TypeError, AttributeError):
            consecutive_errors += 1
            if consecutive_errors >= 3:
                break
            continue
        finally:
            time.sleep(0.25)
        if not fresh:
            continue
        older_low = state.observe(fresh,cfg.get("history_max_changes",8),update=record)
        if not is_candidate(fresh):
            if record:
                cache.pop(str(cached.appid),None)
            continue
        local = state.local_low(fresh)
        if not record and older_low is not None and fresh.price < older_low:
            local = fresh.price
        same_price = fresh.price == cached.price
        fresh = replace(fresh, review_percent=cached.review_percent, review_count=cached.review_count,
                        aaa=fresh.appid in cfg.get("steam_aaa_appids", []),
                        wishlist=wishlist_match(fresh,wishlist,cfg["min_discount"]),
                        low=cached.low if same_price else None,
                        low_scope=cached.low_scope if same_price else "",
                        observed_low=local)
        if qualify(fresh,cfg):
            known[fresh.appid] = fresh
            if record:
                cache[str(fresh.appid)] = serialize(fresh)
        elif record:
            cache.pop(str(fresh.appid),None)
    return sorted((o for o in known.values() if is_candidate(o)), key=score_sort)[:cfg.get("daily_top_count",10)]
