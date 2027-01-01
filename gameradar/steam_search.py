"""Steam Store search: one public search response contains dozens of game prices.
This is an unofficial Store endpoint. Fall back to the old featured scan if it changes.
"""
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlparse
import re
import time

from .core import Offer, safe_url, wishlist_match
from .http import request, NetworkError

STEAM = "https://store.steampowered.com"
PAGE_SIZE = 50

class SearchRows(HTMLParser):
    """Collect only single-app search rows; ignore bundles/packages and unknown markup."""
    void = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
    targets = {"title", "discount_original_price", "discount_final_price", "discount_pct"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.stack = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        if tag == "a" and "search_result_row" in classes:
            if self.row:
                self.finish()
            self.row = {"attrs": a, "text": {}, "review": "", "image": "", "raw": None, "cut": None}
            self.stack = []
        if self.row is None:
            return
        field = next((x for x in self.targets if x in classes), None)
        if tag not in self.void:
            self.stack.append((tag, field))
        if "search_review_summary" in classes:
            self.row["review"] = a.get("data-tooltip-html") or a.get("title") or ""
        if tag == "img" and not self.row["image"]:
            self.row["image"] = a.get("src") or a.get("data-src") or ""
        if "discount_block" in classes:
            self.row["raw"] = a.get("data-price-final")
            self.row["cut"] = a.get("data-discount")
            self.row["bundled"] = a.get("data-bundlediscount", "0")
        elif "search_price_discount_combined" in classes and self.row["raw"] is None:
            self.row["raw"] = a.get("data-price-final")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self.row is None:
            return
        for _, field in reversed(self.stack):
            if field:
                texts = self.row["text"]
                texts[field] = texts.get(field, "") + data
                break

    def handle_endtag(self, tag):
        if self.row is None:
            return
        if tag == "a":
            self.finish()
            return
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def finish(self):
        if self.row is not None:
            self.rows.append(self.row)
        self.row = None
        self.stack = []

def vnd_price(text):
    """Do not label ambiguous currencies VND; accept integer VND grouping only."""
    text = str(text or "").strip()
    if not re.fullmatch(r"(?:\d+|\d{1,3}(?:[., ]\d{3})+)\s*(?:₫|đ|VND)", text, flags=re.I):
        return None
    return Decimal(re.sub(r"\D", "", text))

def row_to_offer(row, cfg):
    a, texts = row["attrs"], row["text"]
    raw_id = a.get("data-ds-appid") or ""
    if not raw_id.isdigit() or int(raw_id) <= 0:
        return None
    appid = int(raw_id)
    if a.get("data-ds-itemkey") not in (None, "", f"App_{appid}"):
        return None
    href = safe_url(a.get("href"))
    if not href:
        return None
    parsed = urlparse(href)
    if parsed.hostname != "store.steampowered.com" or not re.match(rf"/app/{appid}(?:/|$)", parsed.path):
        return None
    if row.get("bundled", "0") not in ("0", "", None):
        return None
    title = texts.get("title", "").strip()
    if not title:
        return None
    cut_text = re.fullmatch(r"-?(\d{1,3})\s*%", texts.get("discount_pct", "").strip())
    if not cut_text:
        return None
    cut = int(cut_text[1])
    if not 1 <= cut <= 100 or (row.get("cut") is not None and row["cut"] != str(cut)):
        return None
    regular = vnd_price(texts.get("discount_original_price", ""))
    price_text = texts.get("discount_final_price", "").strip()
    price = vnd_price(price_text)
    # 100% only when original is VND, the final price is explicitly zero,
    # and Steam data-price-final agrees. "Free to Play" without discount is excluded.
    if price is None and cut == 100 and price_text.casefold() in {"free", "free to keep", "0", "free to play"}:
        price = Decimal(0)
    raw = row.get("raw")
    if (price is None or regular is None or regular <= 0 or price >= regular or
            not isinstance(raw, str) or not raw.isdigit() or Decimal(raw)/100 != price):
        return None
    if price == 0 and cut != 100:
        return None
    if cut == 100 and price != 0:
        return None
    review = unescape(row["review"])
    m = re.search(r"(\d{1,3})%\s+of\s+the\s+([\d,]+)\s+user reviews", review, flags=re.I)
    pct = count = None
    if m:
        pct, count = int(m[1]), int(m[2].replace(",", ""))
        if not 0 <= pct <= 100:
            pct = count = None
    url = f"{STEAM}/app/{appid}/"
    return Offer(uid=f"steam:{appid}", title=title, store="Steam",
                 kind="zero" if price == 0 else "sale", source="Steam Store Search",
                 source_url=url, url=url, price=price, regular=regular,
                 currency="VND", discount=cut, image=safe_url(row["image"]), appid=appid,
                 review_percent=pct, review_count=count,
                 aaa=appid in cfg.get("steam_aaa_appids", []),
                 note="Giảm 100%; kiểm tra quyền giữ game trên Steam." if price == 0 else "")

def parse_search_page(html, cfg):
    parser = SearchRows()
    parser.feed(html)
    parser.close()
    parser.finish()
    return [o for row in parser.rows if (o := row_to_offer(row, cfg))], len(parser.rows)

def fetch_page(page, cfg, *, free_only=False):
    result = request(STEAM + "/search/results/", params={
        "query": "", "start": page * PAGE_SIZE, "count": PAGE_SIZE,
        "dynamic_data": "", "sort_by": "_ASC", "specials": 1, "category1": 998,
        "infinite": 1, "cc": cfg["country"].lower(), "l": "english",
        "ignore_preferences": 1, **({"maxprice": "free"} if free_only else {})}, retries=1)
    if not isinstance(result, dict) or not result.get("success") or not isinstance(result.get("results_html"), str):
        raise NetworkError("Steam Search thay đổi định dạng")
    total = result.get("total_count")
    if not isinstance(total, int) or total < 0:
        raise NetworkError("Steam Search thiếu tổng số kết quả")
    start = result.get("start")
    if start is not None and str(start) != str(page * PAGE_SIZE):
        raise NetworkError("Steam Search trả sai vị trí trang")
    offers, rows = parse_search_page(result["results_html"], cfg)
    if rows == 0 and page * PAGE_SIZE < total:
        raise NetworkError("Steam Search trả trang trống ngoài dự kiến")
    return offers, total, rows

def steam_search_scan(cfg, wishlist, state):
    """Always revisit first page, then rotate the next pages. Cursor moves only after successful pages."""
    budget = cfg.get("steam_search_pages", 20)
    if budget <= 0:
        return [], []
    try:
        first, total, rows = fetch_page(0, cfg)
    except (NetworkError, ValueError, TypeError, AttributeError):
        return [], ["Steam Search không phản hồi; dùng quét nổi bật dự phòng."]
    if rows and not first:
        return [], ["Steam Search không trả giá VND hợp lệ ở trang đầu; chuyển nguồn dự phòng."]
    all_offers = list(first)
    visited, raw_rows = 1, rows
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    if pages <= 1:
        state.data["steam_search"] = {"next_page": 1}
        print(f"Steam Search: {raw_rows} dòng, {len(first)} giá VND, 1 trang.")
        return all_offers, []
    scan = state.data.get("steam_search", {})
    cursor = scan.get("next_page", 1) if isinstance(scan, dict) else 1
    if type(cursor) is not int or not 1 <= cursor < pages:
        cursor = 1
    warnings = []
    # one page is reserved for the most relevant deals, all remaining pages rotate.
    for _ in range(min(budget - 1, pages - 1)):
        time.sleep(0.5)
        try:
            offers, latest_total, rows = fetch_page(cursor, cfg)
            latest_pages = (latest_total + PAGE_SIZE - 1) // PAGE_SIZE
            if cursor >= latest_pages:
                cursor = 1
                break
            all_offers.extend(offers)
            raw_rows += rows
            visited += 1
            pages = latest_pages
            cursor = cursor + 1 if cursor + 1 < pages else 1
        except (NetworkError, ValueError, TypeError, AttributeError):
            warnings.append(f"Steam Search lỗi tại trang {cursor+1}; giữ con trỏ, tiếp tục lần sau.")
            break
    state.data["steam_search"] = {"next_page": cursor}
    unique = {o.appid: o for o in all_offers}
    result = [replace(o, wishlist=wishlist_match(o, wishlist, cfg["min_discount"])) for o in unique.values()]
    print(f"Steam Search: {visited} trang, {raw_rows} dòng, {len(result)} game có giá VND; tổng nguồn {total:,}; trang tiếp theo {cursor+1}.")
    return result, warnings


def steam_free_scan(cfg):
    """A separate cheap query for discounted-to-zero games, not permanent F2P."""
    offers, warnings = [], []
    for page in range(cfg.get("steam_free_pages", 2)):
        try:
            found, total, _ = fetch_page(page, cfg, free_only=True)
            offers.extend(o for o in found if o.kind == "zero")
            if (page + 1) * PAGE_SIZE >= total:
                break
        except (NetworkError, ValueError, TypeError, AttributeError):
            warnings.append("Steam Search miễn phí lỗi; giữ nguồn GamerPower và quét thường.")
            break
    return offers, warnings
