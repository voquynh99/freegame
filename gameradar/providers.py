from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from html import unescape
from urllib.parse import urlparse
import re
import time

from .core import (Offer, get_money, normalize, number, parse_time, safe_url,
                   store_key, utcnow, wishlist_match)
from .http import request, NetworkError

GP = "https://www.gamerpower.com"
ITAD = "https://api.isthereanydeal.com"
STEAM = "https://store.steampowered.com"

def as_list(data, *keys):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in keys:
            if isinstance(data.get(key), list):
                return data[key]
    raise NetworkError("Cấu trúc danh sách từ nguồn đã thay đổi")

TRIAL = re.compile(r"\b(?:free weekend|free week|free trial|play (?:it )?for free (?:until|this weekend)|temporar(?:y|ily) free to play|limited.time (?:free )?trial)\b", re.I)
NOT_GAME = re.compile(r"\b(?:beta access|closed beta|open beta|demo|early access key|dlc|in.game loot|skin pack|free.to.play)\b", re.I)

def giveaway_from_gp(row, cfg):
    if not isinstance(row, dict) or normalize(row.get("status", "active")) != "active":
        return None
    if normalize(row.get("type")) != "game":
        return None
    title = str(row.get("title") or "").strip()
    text = title + " " + str(row.get("description") or "")
    if not title:
        return None
    kind = "weekend" if TRIAL.search(text) else "giveaway"
    if kind != "weekend" and NOT_GAME.search(title):
        return None
    platforms = str(row.get("platforms") or "")
    platform_tokens = {normalize(x) for x in platforms.split(",")}
    # Epic có cả cửa hàng mobile. Chỉ nhận game PC hoặc store desktop rõ ràng.
    if platform_tokens.intersection({"android", "ios", "mobile"}) and "pc" not in platform_tokens and "steam" not in platform_tokens and "gog" not in platform_tokens:
        return None
    available = {store_key(x) for x in cfg["stores"]}
    supported = []
    for store in ("Steam", "Epic Games Store", "GOG", "Ubisoft Store"):
        sk = store_key(store)
        if sk in available and (sk in normalize(platforms)):
            supported.append(store)
    if not supported:
        return None
    expiry_text = str(row.get("end_date") or "")
    expiry = parse_time(expiry_text)
    if expiry and expiry <= utcnow():
        return None
    url = safe_url(row.get("open_giveaway_url")) or safe_url(row.get("gamerpower_url"))
    if not url or row.get("id") is None:
        return None
    parsed=urlparse(url)
    app=re.match(r"/app/(\d+)(?:/|$)",parsed.path) if parsed.hostname=="store.steampowered.com" else None
    return Offer(
        uid=f"gp:{row['id']}", title=title, store=" / ".join(supported), kind=kind,
        source="GamerPower", source_url=safe_url(row.get("gamerpower_url")) or GP,
        url=url, image=safe_url(row.get("image")) or safe_url(row.get("thumbnail")),
        expiry=expiry, expiry_raw=expiry_text if not expiry and expiry_text.upper() != "N/A" else "",
        appid=int(app[1]) if app else None,
        note=("Chỉ chơi trong thời gian ưu đãi; không sở hữu vĩnh viễn." if kind == "weekend" else
              "Quà tặng theo nguồn; hãy kiểm tra điều kiện nhận, khu vực và số key còn lại.")
    )

def gamerpower(cfg):
    response = request(GP + "/api/giveaways", params={"type": "game"})
    return [offer for row in as_list(response or []) if (offer := giveaway_from_gp(row, cfg))]

def itad_call(path, key, *, params=None, payload=None):
    return request(ITAD + path, params=params, payload=payload,
                   headers={"ITAD-API-Key": key} if key else {})

def itad_offer(game, deal, cfg, *, history=None, appid=None):
    if not isinstance(game, dict) or not isinstance(deal, dict) or game.get("type") not in (None, "game"):
        return None
    if game.get("mature") is True or not game.get("id") or not game.get("title"):
        return None
    shop = deal.get("shop") or {}
    store = str(shop.get("name") or "")
    if store_key(store) not in {store_key(x) for x in cfg["stores"]}:
        return None
    price, currency = get_money(deal.get("price"))
    regular, reg_currency = get_money(deal.get("regular"))
    if price is None or not currency:
        return None
    if currency != "VND" and not cfg["allow_other_currencies"]:
        return None
    if reg_currency != currency:
        regular = None
    try:
        discount = max(0, min(100, int(deal.get("cut") or 0)))
    except (TypeError, ValueError):
        return None
    if price == 0 and (discount != 100 or regular is None or regular <= 0):
        return None
    expiry = parse_time(deal.get("expiry"))
    if expiry and expiry <= utcnow():
        return None
    # So sánh trong cùng tiền tệ; ưu tiên mức thấp nhất từng có trên toàn bộ
    # cửa hàng ITAD theo khu vực. Không gộp USD vào VND.
    low, low_currency = get_money(history or deal.get("historyLow"))
    low_scope = "toàn bộ cửa hàng ITAD (khu vực VN)"
    if low is None or low_currency != currency or (price > low):
        low, low_currency = get_money(deal.get("storeLow"))
        low_scope = "cửa hàng này (dữ liệu ITAD)"
    if low is None or low_currency != currency or low <= 0:
        low, low_scope = None, ""
    url = safe_url(deal.get("url"))
    if not url:
        return None
    slug = game.get("slug")
    source_url = f"https://isthereanydeal.com/game/{slug}/info/" if isinstance(slug, str) and re.fullmatch(r"[\w-]+", slug) else "https://isthereanydeal.com/"
    assets = game.get("assets") or {}
    note = "Giảm 100% theo dữ liệu giá; xác minh quyền giữ game trên cửa hàng." if price == 0 else ""
    voucher = deal.get("voucher")
    if isinstance(voucher, str) and voucher.strip():
        note += " Mã giảm giá: " + voucher.strip()[:100]
    return Offer(
        uid="itad:" + str(game["id"]), title=str(game["title"]), store=store,
        kind="zero" if price == 0 else "sale", source="IsThereAnyDeal",
        source_url=source_url, url=url, price=price, regular=regular,
        currency=currency, discount=discount, expiry=expiry,
        image=safe_url(assets.get("banner600")) or safe_url(assets.get("banner400")),
        low=low, low_scope=low_scope, appid=appid, note=note.strip()
    )

def itad_sales(cfg, key):
    warnings = []
    desired = {store_key(x) for x in cfg["stores"]}
    try:
        shops = as_list(itad_call("/service/shops/v1", key, params={"country": cfg["country"]}))
        store_ids = [(int(s["id"]), str(s["title"])) for s in shops if store_key(s.get("title")) in desired]
        missing = desired - {store_key(name) for _, name in store_ids}
        if missing:
            warnings.append("ITAD không liệt kê cửa hàng tại VN: " + ", ".join(sorted(missing)))
    except (NetworkError, KeyError, ValueError, TypeError) as exc:
        warnings.append("Không tải được danh sách shop ITAD; thử Steam/GOG.")
        store_ids = [(i, n) for i, n in [(61, "Steam"), (35, "GOG")] if store_key(n) in desired]
    offers = []
    for shop_id, name in store_ids:
        try:
            result = itad_call("/deals/v2", key, params={
                "country": cfg["country"], "shops": shop_id, "limit": cfg["itad_deals_per_store"],
                "sort": "-cut", "mature": "false"})
            for row in as_list(result, "list", "deals"):
                if isinstance(row, dict):
                    offer = itad_offer(row, row.get("deal"), cfg)
                    if offer:
                        offers.append(offer)
        except (NetworkError, KeyError, TypeError, ValueError) as exc:
            warnings.append(f"ITAD – {name}: {exc if isinstance(exc, NetworkError) else 'Dữ liệu không hợp lệ'}")
    return offers, warnings

def lookup_wishlist(cfg, entries, key, state):
    mapped = {}
    warnings = []
    for item in entries:
        lookup = str(item.get("steam_appid") or normalize(item.get("name")))
        try:
            cached = state.data["lookups"].get(lookup, {})
            if cached.get("game") and utcnow().timestamp() - cached.get("time", 0) < 7 * 86400:
                game = cached["game"]
            else:
                params = {"appid": item["steam_appid"]} if item.get("steam_appid") else {"title": item["name"]}
                result = itad_call("/games/lookup/v1", key, params=params)
                if not result.get("found") or not result.get("game"):
                    warnings.append("Không tìm được wishlist ITAD: " + str(item.get("name") or lookup))
                    continue
                game = result["game"]
                state.data["lookups"][lookup] = {"time": int(utcnow().timestamp()), "game": {
                    k: game[k] for k in ("id", "title", "slug", "type", "assets", "mature") if k in game}}
            mapped[game["id"]] = (game, item)
        except (NetworkError, ValueError, TypeError, KeyError, AttributeError):
            warnings.append("Lỗi tra wishlist ITAD: " + str(item.get("name") or lookup))
    if not mapped:
        return [], warnings
    offers = []
    try:
        data = as_list(itad_call("/games/prices/v3", key, params={
            "country": cfg["country"], "deals": "false", "vouchers": "true", "capacity": 0},
            payload=list(mapped)))
        for row in data:
            if row.get("id") not in mapped:
                continue
            game, item = mapped[row["id"]]
            for deal in row.get("deals") or []:
                offer = itad_offer(game, deal, cfg, history=(row.get("historyLow") or {}).get("all"),
                                   appid=item.get("steam_appid"))
                if offer and wishlist_match(offer, [item], cfg["min_discount"]):
                    offers.append(replace(offer, wishlist=True))
    except (NetworkError, ValueError, TypeError, KeyError, AttributeError) as exc:
        warnings.append("Không lấy được giá wishlist từ ITAD.")
    return offers, warnings

def steam_price(obj):
    if not isinstance(obj, dict):
        return None, None, "", 0
    currency = str(obj.get("currency") or "").upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        return None, None, "", 0
    initial, final = number(obj.get("initial")), number(obj.get("final"))
    if initial is None or final is None:
        return None, None, "", 0
    # Steam Store API dùng giá theo đơn vị 1/100, kể cả VND.
    # Ưu tiên đối chiếu final_formatted cho VND khi có.
    price, regular = final / 100, initial / 100
    if currency == "VND" and obj.get("final_formatted"):
        formatted = str(obj["final_formatted"])
        digits = re.sub(r"[^0-9]", "", formatted)
        if digits and re.search(r"₫|VND|đ", formatted, re.I):
            price = Decimal(digits)
    try:
        cut = max(0, min(100, int(obj.get("discount_percent") or 0)))
    except (ValueError, TypeError):
        cut = 0
    return price, regular, currency, cut

def steam_detail(appid, cfg):
    data = request(STEAM + "/api/appdetails", params={
        "appids": appid, "cc": cfg["country"].lower(), "l": "english"}, retries=1)
    record = (data or {}).get(str(appid), {})
    return record.get("data") if record.get("success") else None

def steam_offer(data, appid, cfg):
    if not isinstance(data, dict) or data.get("type") != "game" or data.get("is_free") is True:
        return None
    title = str(data.get("name") or "").strip()
    if not title:
        return None
    price, regular, currency, cut = steam_price(data.get("price_overview"))
    if price is None or (currency != "VND" and not cfg["allow_other_currencies"]):
        return None
    if price == 0 and (cut != 100 or regular is None or regular <= 0):
        return None
    url = f"{STEAM}/app/{appid}/"
    return Offer(uid=f"steam:{appid}", title=title, store="Steam", kind="zero" if price == 0 else "sale",
                 source="Steam Store", source_url=url, url=url, price=price, regular=regular,
                 currency=currency, discount=cut, appid=appid, image=safe_url(data.get("header_image")),
                 note="Giảm 100%; kiểm tra quyền giữ game trên Steam." if price == 0 else "")

def steam_weekend(html, offer):
    # Chỉ xem khu vực nút mua/chơi, không đọc bài viết tin cũ ở phần community/news.
    # Steam thay đổi HTML: nhận dạng bảo thủ, không tự suy diễn khi không rõ.
    if not offer or offer.price is None or offer.price <= 0:
        return None
    purchase = re.search(r'<div[^>]+id=["\']game_area_purchase["\'][^>]*>(.*?)(?:<div[^>]+id=["\'](?:game_area_description|game_area_details|game_area_reviews|recommended_block)["\']|<h2[^>]*>\s*About This Game)', html, re.I | re.S)
    if not purchase:
        return None
    text = unescape(re.sub(r"<[^>]+>", " ", purchase.group(1)))
    text = re.sub(r"\s+", " ", text)
    if not (re.search(r"\bplay for free!?\b", text, re.I) and
            re.search(r"\b(?:free weekend|free trial|ends in|time remaining|hours? (?:left|remaining)|days? (?:left|remaining)|play for free until)\b", text, re.I)):
        return None
    return replace(offer, kind="weekend", price=None, regular=None, currency="", discount=0, low=None,
                   low_scope="", note="Steam hiển thị nút chơi miễn phí có thời hạn; mở trang game để xem giờ kết thúc.")

def steam_scan(cfg, wishlist, check_featured=True, extra_ids=()):
    warnings = []
    ids = [item["steam_appid"] for item in wishlist if item.get("steam_appid")] + list(extra_ids)
    if check_featured:
        try:
            result = request(STEAM + "/api/featuredcategories", params={"cc": cfg["country"].lower(), "l": "english"}, retries=1)
            items = (result or {}).get("specials", {}).get("items", [])
            for row in items[:cfg["steam_featured_limit"]]:
                if row.get("type") == 0 and isinstance(row.get("id"), int):
                    ids.append(row["id"])
        except (NetworkError, TypeError, ValueError, AttributeError):
            warnings.append("Không tải được Steam Specials.")
    offers = []
    weekend_checks = 0
    failure_count = 0
    for appid in dict.fromkeys(ids):
        try:
            details = steam_detail(appid, cfg)
            offer = steam_offer(details, appid, cfg)
            if offer:
                if wishlist_match(offer, wishlist, cfg["min_discount"]):
                    offer = replace(offer, wishlist=True)
                offers.append(offer)
                if cfg.get("notify_weekend") and weekend_checks < cfg["steam_weekend_checks"] and offer.discount > 0:
                    weekend_checks += 1
                    try:
                        page = request(offer.url, params={"cc": cfg["country"].lower(), "l": "english"}, as_json=False, retries=0)
                        trial = steam_weekend(page, offer)
                        if trial:
                            if cfg.get("focus_mode"):
                                from .freebies import detail_deadline
                                trial = detail_deadline(page, trial)
                            if trial:
                                offers.append(trial)
                    except NetworkError:
                        warnings.append(f"Không kiểm tra được Free Weekend Steam app {appid}.")
            failure_count = 0
        except (NetworkError, ValueError, TypeError, AttributeError):
            warnings.append(f"Không tải được Steam app {appid}.")
            failure_count += 1
            if failure_count >= 3:
                warnings.append("Tạm dừng quét Steam sau 3 lỗi liên tiếp.")
                break
        time.sleep(0.25)
    return offers, warnings
