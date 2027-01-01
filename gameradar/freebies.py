"""Find claim/trial deadlines conservatively; do not use a paid-sale timer for a trial."""
from dataclasses import replace
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urlparse
import re
from .core import normalize, store_key, parse_time, utcnow
from .http import request, NetworkError

STEAM = "https://store.steampowered.com"
PURCHASE = re.compile(r'<div[^>]+id=["\']game_area_purchase["\'][^>]*>(.*?)(?:<div[^>]+id=["\'](?:game_area_description|game_area_details|game_area_reviews|recommended_block)["\']|<h2[^>]*>\s*About This Game|\Z)',re.I|re.S)
BLOCK = re.compile(r'<div\b[^>]*\bclass=["\'][^"\']*\bgame_area_purchase_game\b[^"\']*["\'][^>]*>',re.I)
CLAIM = re.compile(r"\b(?:free to keep|keep (?:it|the game) forever|claim (?:it|the game) for free)\b",re.I)
TRIAL = re.compile(r"\b(?:free weekend|free trial|free week|play for free until|play for free!?[^.]{0,160}(?:ends in|time remaining|hours? (?:left|remaining)|days? (?:left|remaining)))\b",re.I)
TIMER = re.compile(r"InitDailyDealTimer\s*\(\s*\$DiscountCountdown\s*,\s*(\d{10})\s*\)",re.I)
END_TEXT = re.compile(r"(?:free to keep when you get it before|play for free until|offer ends|free weekend ends|free trial ends)\s*:?\s*([^.!\n]{3,75})",re.I)

def clean_title(title):
    # GamerPower commonly appends its platform and giveaway labels.
    original=title
    for _ in range(3):
        title=re.sub(r"\s*(?:\((?:Steam|Epic Games Store|Epic Games|PC)\)|(?:[-–:]\s*)?(?:Steam|Epic Games Store|Epic Games)\s+(?:Giveaway|Free Game)|(?:[-–:]\s*)?Giveaway)\s*$","",title,flags=re.I).strip()
    return title or original

def readable(html):
    html=re.sub(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>"," ",html,flags=re.I|re.S)
    return " ".join(unescape(re.sub(r"<[^>]+>"," ",html)).split())

def purchase_blocks(html):
    found=PURCHASE.search(html)
    if not found:
        return []
    area=found[1]
    starts=[m.start() for m in BLOCK.finditer(area)]
    return [area[a:b] for a,b in zip(starts,starts[1:]+[len(area)])] if starts else [area]

def detail_deadline(html, offer, now=None):
    now=now or utcnow()
    for block in purchase_blocks(html):
        text=readable(block)
        claim=bool(CLAIM.search(text))
        trial=bool(TRIAL.search(text) and re.search(r"\bplay for free\b",text,re.I))
        if offer.kind == "weekend" and not trial:
            continue
        if offer.kind in {"zero","giveaway"} and not claim:
            continue
        if offer.kind == "sale":
            continue
        # For a free trial, a paid discount can coexist even in one block.
        # Only accept explicit trial text (not InitDailyDealTimer for paid discount).
        expiry=None
        raw=""
        match=END_TEXT.search(text)
        if match:
            raw=match[1].strip()
            # Accept only a timezone-qualified machine-readable date.
            iso=re.search(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:\d\d)",raw)
            expiry=parse_time(iso[0]) if iso else None
        if claim and offer.kind in {"zero","giveaway"} and not trial:
            timestamps=set(TIMER.findall(block))
            if len(timestamps)==1:
                stamp=datetime.fromtimestamp(int(next(iter(timestamps))),timezone.utc)
                if stamp > now:
                    expiry=stamp
        if expiry and expiry<=now:
            return None
        if claim and offer.kind in {"zero","giveaway"}:
            return replace(offer, kind="giveaway",expiry=expiry or offer.expiry,
                           expiry_raw="" if expiry or offer.expiry else raw or offer.expiry_raw,
                           note="Steam hiển thị ưu đãi nhận game để giữ trong thư viện.")
        return replace(offer, expiry=expiry or offer.expiry,expiry_raw="" if expiry or offer.expiry else raw or offer.expiry_raw)
    return offer

def enrich_steam_free(offers,cfg):
    eligible=[o for o in offers if store_key(o.store)=="steam" and o.kind in {"zero","giveaway","weekend"}]
    budget=cfg.get("steam_free_checks",10)
    pages={}
    known={o.appid for o in eligible if o.appid and o.source=="Steam Store Browse" and o.expiry}
    for o in eligible:
        appid=o.appid
        if not appid:
            for url in (o.url,o.source_url):
                parsed=urlparse(url)
                m=re.match(r"/app/(\d+)(?:/|$)",parsed.path)
                if parsed.hostname=="store.steampowered.com" and m:
                    appid=int(m[1]);break
        if not appid or appid in pages or appid in known or len(pages)>=budget:
            continue
        try:
            pages[appid]=request(f"{STEAM}/app/{appid}/",params={"cc":cfg["country"].lower(),"l":"english"},
                                 as_json=False,retries=0)
        except NetworkError:
            pages[appid]=""
    result=[]
    for o in offers:
        if store_key(o.store)=="steam" and o.kind in {"zero","giveaway","weekend"}:
            appid=o.appid
            if not appid:
                parsed=urlparse(o.url)
                m=re.match(r"/app/(\d+)(?:/|$)",parsed.path)
                if parsed.hostname=="store.steampowered.com" and m:
                    appid=int(m[1])
            if appid and pages.get(appid):
                o=detail_deadline(pages[appid], replace(o,appid=appid))
                if o is None:
                    continue
        result.append(o)
    return result

def collapse_free(offers):
    """Coalesce zero-price/giveaway duplicates across feeds; trials remain separate."""
    sales=[o for o in offers if o.kind=="sale"]
    groups={}
    titles={}
    for o in offers:
        if o.kind=="sale":
            continue
        if store_key(o.store)=="steam" and o.appid:
            titles[normalize(clean_title(o.title))]=o.appid
    for o in offers:
        if o.kind=="sale" or o.expires:
            continue
        # GamerPower rows may mention multiple platforms; collector splits them.
        sk=store_key(o.store)
        name=normalize(clean_title(o.title))
        appid=(o.appid or titles.get(name)) if sk=="steam" else None
        key=(sk,appid or name,"trial" if o.kind=="weekend" else "claim")
        groups.setdefault(key,[]).append(o)
    for candidates in groups.values():
        def preference(o):
            return (o.source in {"Epic Games Store","Steam Store Browse"},
                    o.source.startswith("Steam Store") and o.kind=="giveaway",
                    bool(o.expiry),o.kind=="giveaway",o.source.startswith("Steam Store"))
        chosen=max(candidates,key=preference)
        # Only use a precise deadline from an explicitly matching promotion;
        # never transfer the deadline of a trial to a giveaway.
        expiry=chosen.expiry
        if expiry is None:
            exact=[x.expiry for x in candidates if x.expiry and x.kind==chosen.kind]
            if exact:
                expiry=min(exact)
        direct=next((x for x in candidates if x.appid and x.source.startswith("Steam Store")),None)
        chosen=replace(chosen,title=clean_title(chosen.title),expiry=expiry,
                       expiry_raw="" if expiry else chosen.expiry_raw or next((x.expiry_raw for x in candidates if x.expiry_raw),""),
                       wishlist=any(x.wishlist for x in candidates),
                       appid=chosen.appid or (direct.appid if direct else None),
                       url=direct.url if direct and store_key(chosen.store)=="steam" else chosen.url)
        sales.append(chosen)
    return sales
