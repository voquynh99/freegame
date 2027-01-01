"""Epic public storefront promotions feed (unofficial interface, no API key)."""
from decimal import Decimal
import re
from urllib.parse import urlencode
from .core import Offer, number, parse_time, safe_url, utcnow
from .http import request, NetworkError

ENDPOINT = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
STORE = "https://store.epicgames.com"

def slug_for(row):
    # Prefer the offer or catalog mapping used for the actual product page.
    mappings = row.get("offerMappings") or []
    catalog = row.get("catalogNs") or {}
    if isinstance(catalog, dict):
        mappings = list(mappings) + list(catalog.get("mappings") or [])
    candidates = [m.get("pageSlug") for m in mappings if isinstance(m,dict)]
    candidates += [row.get("productSlug"), row.get("urlSlug")]
    for slug in candidates:
        if isinstance(slug,str):
            slug = slug.removesuffix("/home")
            if (re.fullmatch(r"[A-Za-z0-9_-]+",slug) and slug.lower() not in {"[]","home"}
                    and not re.fullmatch(r"[a-fA-F0-9]{32}",slug)):
                return slug
    return ""

def epic_offer(row, cfg, now=None, *, catalog=False, allow_regular=False):
    now = now or utcnow()
    allowed={"BASE_GAME","EDITION"} if catalog else {"BASE_GAME"}
    if not isinstance(row,dict) or row.get("offerType") not in allowed:
        return None
    if row.get("status") not in (None,"ACTIVE"):
        return None
    if not row.get("id") or not row.get("title"):
        return None
    price_data = (row.get("price") or {}).get("totalPrice") or {}
    currency = str(price_data.get("currencyCode") or "").upper()
    if not re.fullmatch(r"[A-Z]{3}",currency):
        return None
    original, final = number(price_data.get("originalPrice")),number(price_data.get("discountPrice"))
    decimals = (price_data.get("currencyInfo") or {}).get("decimals")
    if type(decimals) is not int or not 0 <= decimals <= 4:
        return None
    if original is None or final is None or original <= 0 or not 0 <= final <= original or (final == original and not allow_regular):
        return None
    promos = (row.get("promotions") or {}).get("promotionalOffers") or []
    active = []
    for group in promos:
        for promo in group.get("promotionalOffers") or []:
            start,end = parse_time(promo.get("startDate")),parse_time(promo.get("endDate"))
            if start and end and start <= now < end:
                active.append(promo)
    # Only time-limited free-to-claim promotional offers. Upcoming and permanent F2P excluded.
    expiry = None
    kind = "sale" if final > 0 else "giveaway"
    # Price line rules are discounts actually applied to this regional price.
    # Use the earliest future rule end as a conservative time bound.
    rule_ends=[]
    known_rule_ends=[]
    for line in (row.get("price") or {}).get("lineOffers") or []:
        for rule in line.get("appliedRules") or []:
            end=parse_time(rule.get("endDate"))
            if end:
                known_rule_ends.append(end)
                if end>now:
                    rule_ends.append(end)
    if catalog and final<original and known_rule_ends and not rule_ends and not active:
        # A stale offer whose known applied promotion(s) all ended.
        return None
    if final == 0:
        free = [parse_time(p["endDate"]) for p in active
                if (p.get("discountSetting") or {}).get("discountType") == "PERCENTAGE"
                and (p.get("discountSetting") or {}).get("discountPercentage") == 0]
        if not free:
            if not catalog:
                return None
            # 100% price drop observed but claim rights/time window may be
            # unclear. Preserve it as zero, not an inferred permanent license.
            kind="zero"
            expiry=min(rule_ends) if rule_ends else None
        else:
            expiry = min(free)
    else:
        # Paid offers are based on current catalog price; only attach an
        # expiry if the promotional window and price percentage agree.
        remaining = final * 100 / original
        matching = [parse_time(p["endDate"]) for p in active
                    if (p.get("discountSetting") or {}).get("discountType") == "PERCENTAGE"
                    and (pct:=number((p.get("discountSetting") or {}).get("discountPercentage"))) is not None
                    and abs(pct-remaining) <= Decimal("0.51")]
        expiry = (min(matching) if matching else (min(rule_ends) if rule_ends else None)) if final<original else None
    slug = slug_for(row)
    if slug:
        url=f"{STORE}/en-US/p/{slug}"
    elif catalog:
        url=f"{STORE}/en-US/browse?"+urlencode({"q":str(row["title"])})
    else:
        url=f"{STORE}/en-US/free-games"
    images = [x for x in row.get("keyImages",[]) if isinstance(x,dict)]
    image = next((safe_url(x.get("url")) for x in images if x.get("type") in {"OfferImageWide","DieselStoreFrontWide","Featured"} and safe_url(x.get("url"))),"")
    divisor = Decimal(10) ** decimals
    return Offer(uid="epic:"+str(row["id"]), title=str(row["title"]), store="Epic Games Store",
                 kind=kind, source="Epic Games Store",
                 source_url=url, url=url, price=final/divisor,
                 regular=original/divisor, currency=currency,
                 discount=int((original-final)*100/original), expiry=expiry,image=image,
                 note=("Nhận trước khi hết hạn để giữ game trong thư viện Epic; kiểm tra quyền nhận ở khu vực Việt Nam."
                       if kind == "giveaway" else
                       "Epic đang giảm 100%; mở trang game để xác minh quyền nhận và giữ game."
                       if kind == "zero" else "Giá theo cửa hàng Epic khu vực yêu cầu VN; tiền tệ gốc."))
    
def epic_scan(cfg):
    result=request(ENDPOINT,params={"locale":"en-US","country":cfg["country"],
                                    "allowCountries":cfg["country"]},retries=1)
    try:
        rows=result["data"]["Catalog"]["searchStore"]["elements"]
        if not isinstance(rows,list):
            raise TypeError
    except (KeyError,TypeError):
        raise NetworkError("Epic thay đổi cấu trúc dữ liệu")
    offers=[]
    for row in rows:
        try:
            offer=epic_offer(row,cfg)
            if offer:
                offers.append(offer)
        except (AttributeError,TypeError,ValueError,KeyError):
            continue
    return offers
