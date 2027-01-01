"""Epic public storefront promotions feed (unofficial interface, no API key)."""
from decimal import Decimal
import re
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
            if re.fullmatch(r"[A-Za-z0-9_-]+",slug) and slug.lower() not in {"[]","home"}:
                return slug
    return ""

def epic_offer(row, cfg, now=None):
    now = now or utcnow()
    if not isinstance(row,dict) or row.get("offerType") != "BASE_GAME":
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
    if original is None or final is None or original <= 0 or not 0 <= final < original:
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
    if final == 0:
        free = [parse_time(p["endDate"]) for p in active
                if (p.get("discountSetting") or {}).get("discountType") == "PERCENTAGE"
                and (p.get("discountSetting") or {}).get("discountPercentage") == 0]
        if not free:
            return None
        expiry = min(free)
    else:
        # Paid offers are based on current catalog price; only attach an
        # expiry if the promotional window and price percentage agree.
        remaining = final * 100 / original
        matching = [parse_time(p["endDate"]) for p in active
                    if (p.get("discountSetting") or {}).get("discountType") == "PERCENTAGE"
                    and (pct:=number((p.get("discountSetting") or {}).get("discountPercentage"))) is not None
                    and abs(pct-remaining) <= Decimal("0.51")]
        expiry = min(matching) if matching else None
    slug = slug_for(row)
    url = f"{STORE}/en-US/p/{slug}" if slug else f"{STORE}/en-US/free-games"
    images = [x for x in row.get("keyImages",[]) if isinstance(x,dict)]
    image = next((safe_url(x.get("url")) for x in images if x.get("type") in {"OfferImageWide","DieselStoreFrontWide","Featured"} and safe_url(x.get("url"))),"")
    divisor = Decimal(10) ** decimals
    return Offer(uid="epic:"+str(row["id"]), title=str(row["title"]), store="Epic Games Store",
                 kind="giveaway" if final == 0 else "sale", source="Epic Games Store",
                 source_url=url, url=url, price=final/divisor,
                 regular=original/divisor, currency=currency,
                 discount=int((original-final)*100/original), expiry=expiry,image=image,
                 note=("Nhận trước khi hết hạn để giữ game trong thư viện Epic; kiểm tra quyền nhận ở khu vực Việt Nam."
                       if final == 0 else "Giá theo cửa hàng Epic khu vực yêu cầu VN; tiền tệ gốc."))
    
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
