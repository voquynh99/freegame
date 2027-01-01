from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
import hashlib
import json
import os
import re
import unicodedata

UTC = timezone.utc

def utcnow():
    return datetime.now(UTC)

def read_json(path: Path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)

def load_dotenv(path: Path):
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if re.fullmatch(r"[A-Z_][A-Z0-9_]*", key):
                os.environ.setdefault(key, value.strip().strip('"').strip("'"))

def key_for(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:32]

def normalize(value):
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return " ".join(re.findall(r"\w+", text))

def store_key(value):
    text = normalize(value)
    if text in {"epic", "epic games", "epic game store", "epic games store"}:
        return "epic"
    if text in {"gog", "gog com"}:
        return "gog"
    if text in {"ubisoft", "ubisoft store", "ubisoft connect", "uplay"}:
        return "ubisoft"
    return text

def safe_url(value):
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlparse(value)
        return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password and not any(c.isspace() for c in value) else ""
    except ValueError:
        return ""

def number(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result >= 0 else None
    except (ValueError, TypeError, InvalidOperation):
        return None

def parse_time(value):
    if not isinstance(value, str) or not value.strip() or value.strip().upper() == "N/A":
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        # Không giả định múi giờ khi nguồn không công bố offset.
        return dt.astimezone(UTC) if dt.tzinfo else None
    except ValueError:
        return None

def timezone_for(tz):
    # Windows không có cơ sở dữ liệu IANA mặc định. Hai múi giờ này
    # không đổi giờ mùa hè, nên không cần thêm thư viện tzdata.
    if tz == "Asia/Ho_Chi_Minh":
        return timezone(timedelta(hours=7), tz)
    if tz == "Asia/Tokyo":
        return timezone(timedelta(hours=9), tz)
    return ZoneInfo(tz)

def display_time(value, tz):
    return value.astimezone(timezone_for(tz)).strftime("%H:%M %d/%m/%Y") if value else ""

def money(value, currency):
    if value is None:
        return "Chưa có giá"
    if currency == "VND":
        return f"{value:,.0f}".replace(",", ".") + " ₫"
    return f"{value:,.2f} {currency}"

def get_money(obj):
    if not isinstance(obj, dict):
        return None, ""
    amount = number(obj.get("amount"))
    currency = str(obj.get("currency") or "").upper()
    return (amount, currency) if re.fullmatch(r"[A-Z]{3}", currency) else (None, "")

@dataclass(frozen=True)
class PriceQuote:
    store: str
    title: str
    price: Decimal
    currency: str
    discount: int
    url: str
    signature: str
    expiry: datetime | None = None

@dataclass(frozen=True)
class PriceComparison:
    steam: PriceQuote
    epic: PriceQuote

    @property
    def winner(self):
        if self.steam.currency != self.epic.currency:
            return None
        if self.steam.price == self.epic.price:
            return "tie"
        return "steam" if self.steam.price < self.epic.price else "epic"

    @property
    def savings(self):
        if self.winner is None:
            return None
        return abs(self.steam.price-self.epic.price)

    @property
    def signature(self):
        # Stable regardless of which store triggered the sale. A price change
        # on either store is a new comparison; expiry timestamps are ignored.
        return key_for("compare-v1",self.steam.signature,self.epic.signature)

@dataclass(frozen=True)
class Offer:
    uid: str
    title: str
    store: str
    kind: str  # giveaway, weekend, sale, zero
    source: str
    source_url: str
    url: str
    price: Decimal | None = None
    regular: Decimal | None = None
    currency: str = ""
    discount: int = 0
    expiry: datetime | None = None
    expiry_raw: str = ""
    image: str = ""
    low: Decimal | None = None
    low_scope: str = ""
    wishlist: bool = False
    appid: int | None = None
    note: str = ""
    review_percent: int | None = None
    review_count: int | None = None
    aaa: bool = False
    observed_low: Decimal | None = None
    comparison: PriceComparison | None = None
    comparison_checked: bool = False

    @property
    def is_low(self):
        return self.low is not None and self.price is not None and self.price > 0 and self.price <= self.low

    @property
    def signature(self):
        # Giữ ổn định khi nguồn thay đổi timestamp làm mới; phân biệt mức giá.
        return key_for(store_key(self.store), normalize(self.title), self.kind,
                       self.price, self.currency, self.discount,
                       self.expiry.isoformat() if self.expiry and self.kind == "giveaway" else "",
                       self.uid if self.kind == "giveaway" else "")

    @property
    def identity(self):
        return key_for(store_key(self.store), normalize(self.title), self.currency)

    @property
    def expires(self):
        return self.expiry is not None and self.expiry <= utcnow()

# Defaults for v0.1 configuration files: no new secrets are needed.
V2_DEFAULTS = {
    "steam_search_pages": 20, "steam_min_review_percent": 0,
    "steam_min_review_count": 0, "steam_aaa_only": False,
    "steam_aaa_appids": [1593500, 2322010, 2358720, 1245620, 292030, 1091500, 1174180, 1716740, 2050650, 1817070, 1888930, 1778820, 1151640, 2420110, 990080, 1086940],
    "history_max_games": 30000, "history_max_changes": 8,
    "steam_priority_popular": True
}

def apply_v2_defaults(cfg):
    # Preserve explicitly selected settings; update the old factory defaults
    # only on first migration. Save config.example to opt into different values.
    if "steam_search_pages" not in cfg:
        cfg = dict(cfg)
        if cfg.get("min_discount") == 70:
            cfg["min_discount"] = 50
        if cfg.get("max_sales_per_run") == 8:
            cfg["max_sales_per_run"] = 20
    return {**V2_DEFAULTS, **cfg}

V3_DEFAULTS = {
    "smart_deals": True, "smart_high_score": 75,
    "sale_batch_size": 5, "max_featured_sales_per_run": 3,
    "notify_images": True, "steamdb_links": True,
    "daily_top_enabled": True, "daily_top_hour": 20,
    "daily_top_count": 10, "daily_cache_limit": 80,
    "daily_recheck_limit": 12
}

def apply_v3_defaults(cfg):
    return {**V3_DEFAULTS, **apply_v2_defaults(cfg)}

def validate_config(cfg, wishlist):
    cfg = apply_v3_defaults(cfg)
    if cfg.get("country") != "VN":
        raise ValueError("Phiên bản này được cấu hình khu vực VN.")
    timezone_for(cfg["timezone"])
    for name, lo, hi in (("min_discount",0,100), ("max_sales_per_run",0,50),
                         ("max_free_per_run",0,50), ("itad_deals_per_store",1,200),
                         ("steam_featured_limit",0,30), ("steam_weekend_checks",0,15),
                         ("reminder_hours",0,72), ("dedup_days",1,90),
                         ("steam_search_pages",0,40), ("steam_min_review_percent",0,100),
                         ("steam_min_review_count",0,10000000),
                         ("history_max_games",1000,50000), ("history_max_changes",1,20),
                         ("smart_high_score",0,100), ("sale_batch_size",1,10),
                         ("max_featured_sales_per_run",0,50), ("daily_top_hour",0,23),
                         ("daily_top_count",1,10), ("daily_cache_limit",10,200),
                         ("daily_recheck_limit",0,30)):
        value = cfg.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            raise ValueError("Cấu hình không hợp lệ: " + name)
    if not isinstance(cfg["steam_aaa_appids"], list) or len(cfg["steam_aaa_appids"]) > 1000 or not all(type(x) is int and x > 0 for x in cfg["steam_aaa_appids"]):
        raise ValueError("steam_aaa_appids phải là danh sách tối đa 1000 Steam App ID.")
    for name in ("steam_aaa_only", "steam_priority_popular", "smart_deals", "notify_images", "steamdb_links", "daily_top_enabled"):
        if type(cfg[name]) is not bool:
            raise ValueError("Cấu hình không hợp lệ: " + name)
    if not isinstance(cfg.get("stores"), list) or not cfg["stores"] or len(cfg["stores"]) > 8:
        raise ValueError("stores phải là danh sách 1–8 cửa hàng.")
    if not all(isinstance(s, str) and s.strip() for s in cfg["stores"]):
        raise ValueError("Tên cửa hàng không hợp lệ.")
    if not isinstance(wishlist, list) or len(wishlist) > 30:
        raise ValueError("Wishlist tối đa 30 game.")
    for entry in wishlist:
        if not isinstance(entry, dict) or not (entry.get("steam_appid") or entry.get("name")):
            raise ValueError("Wishlist cần steam_appid hoặc name.")
        if entry.get("steam_appid") and (not isinstance(entry["steam_appid"], int) or entry["steam_appid"] < 1):
            raise ValueError("steam_appid phải là số nguyên dương.")
        if "min_discount" in entry and (not isinstance(entry["min_discount"], int) or not 0 <= entry["min_discount"] <= 100):
            raise ValueError("min_discount wishlist phải từ 0–100.")
        if "target_vnd" in entry and number(entry["target_vnd"]) is None:
            raise ValueError("target_vnd không hợp lệ.")
    return cfg

def wishlist_match(offer, entries, default_cut):
    for item in entries:
        same = (offer.appid is not None and offer.appid == item.get("steam_appid")) or normalize(offer.title) == normalize(item.get("name"))
        if not same:
            continue
        target = number(item.get("target_vnd"))
        hit_price = target is not None and offer.currency == "VND" and offer.price is not None and offer.price <= target
        hit_cut = offer.discount > 0 and offer.discount >= item.get("min_discount", default_cut)
        if offer.kind in {"giveaway", "weekend", "zero"} or hit_price or hit_cut:
            return True
    return False
