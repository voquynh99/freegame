from __future__ import annotations

import os
from urllib.parse import urlparse
from .core import Offer, display_time, key_for, money, safe_url, utcnow, store_key
from .http import request, NetworkError
from .smart import deal_score, score_label, steamdb_url

LABEL = {"giveaway": "🎁 GAME TẶNG MIỄN PHÍ", "weekend": "⏳ CHƠI THỬ MIỄN PHÍ",
         "sale": "🔥 GAME GIẢM GIÁ", "zero": "🎁 GIẢM 100% – KIỂM TRA QUYỀN NHẬN"}
COLORS = {"giveaway": 0x24BE82, "weekend": 0xF5AE38, "sale": 0x5865F2, "zero": 0x22A8A2}

def quote_text(q):
    return money(q.price, q.currency) + (f" (-{q.discount}%)" if q.discount else " (giá thường)")

def comparison_result(pair):
    if pair.winner is None:
        return "⚠️ Khác tiền tệ, chưa thể so sánh trực tiếp."
    if pair.winner == "tie":
        return "🤝 Hai store cùng giá."
    shop = "Steam" if pair.winner == "steam" else "Epic Games"
    return f"🏆 {shop} rẻ hơn {money(pair.savings, pair.steam.currency)}"

def render(offer: Offer, tz, reminder=False, *, smart=True):
    label = "🔥 SO SÁNH GIÁ GAME" if offer.comparison and offer.kind == "sale" else LABEL[offer.kind]
    if reminder:
        label = "⏰ SẮP HẾT HẠN • " + label
    lines = [label, offer.title[:180], f"🎮 Cửa hàng: {offer.store}"]
    if offer.comparison and offer.kind == "sale":
        pair = offer.comparison
        lines = [label, offer.title[:180],
                 "🔵 Steam: " + quote_text(pair.steam),
                 "⚫ Epic Games: " + quote_text(pair.epic),
                 comparison_result(pair)]
        for name, quote in (("Steam", pair.steam), ("Epic Games", pair.epic)):
            if quote.discount and quote.expiry:
                lines.append(f"🕓 Hạn {name}: {display_time(quote.expiry, tz)} ({tz})")
        lines.append("🌏 Khu vực yêu cầu: Việt Nam")
    elif offer.kind == "giveaway":
        lines.append("💸 Miễn phí theo nguồn; kiểm tra điều kiện nhận.")
        if offer.regular is not None and offer.regular > 0 and offer.currency:
            lines.append("💰 Giá gốc: " + money(offer.regular, offer.currency))
        lines.append("🌏 Khu vực theo dõi: Việt Nam")
    elif offer.kind == "weekend":
        lines.append("💸 Miễn phí trong thời gian sự kiện; không giữ vĩnh viễn.")
    else:
        if offer.discount:
            lines.append(f"🏷️ Giảm {offer.discount}%")
        if offer.regular is not None and offer.regular != offer.price:
            lines.append(f"💰 Giá gốc: {money(offer.regular, offer.currency)}")
        lines.append(f"💳 Giá hiện tại: {money(offer.price, offer.currency)}")
        if offer.currency != "VND":
            lines.append("⚠️ Tiền tệ gốc của cửa hàng – không phải VND.")
        else:
            lines.append("🌏 Khu vực yêu cầu: Việt Nam")
    if offer.kind == "sale" and offer.comparison_checked and not offer.comparison:
        other = "Epic Games" if store_key(offer.store) == "steam" else "Steam"
        lines.append(f"🔎 Chưa xác minh giá cùng phiên bản tại {other}.")
    if smart and (score := deal_score(offer)) is not None:
        bar = "█" * (score // 10) + "░" * (10 - score // 10)
        lines.append(f"🎯 Điểm ưu đãi: {score}/100 • {score_label(score)}")
        lines.append(bar)
    if offer.is_low:
        lines.append(f"🏆 Chạm giá thấp lịch sử: {money(offer.low, offer.currency)} ({offer.low_scope})")
    if offer.observed_low is not None:
        lines.append(f"📉 Mức thấp nhất GameRadar đã quan sát: {money(offer.observed_low, offer.currency)} (không phải toàn bộ lịch sử Steam)")
    if offer.review_percent is not None and offer.review_count is not None:
        lines.append(f"👍 {offer.review_percent}% tích cực • {offer.review_count:,} đánh giá Steam".replace(",", "."))
    if offer.aaa:
        lines.append("🎯 Trong danh sách game hot/AAA chọn lọc")
    if offer.wishlist:
        lines.append("⭐ Có trong Wishlist – đạt điều kiện theo dõi.")
    if offer.expiry and not offer.comparison:
        lines.append("🕓 Hết hạn: " + display_time(offer.expiry, tz) + f" ({tz})")
        if offer.kind in {"giveaway","zero","weekend"}:
            minutes=max(0,int((offer.expiry-utcnow()).total_seconds()//60))
            days,remainder=divmod(minutes,1440)
            hours,mins=divmod(remainder,60)
            lines.append(f"⏳ Còn lại: {days} ngày {hours} giờ {mins} phút")
    elif offer.expiry_raw and not offer.comparison:
        lines.append("🕓 Hạn theo nguồn: " + offer.expiry_raw[:100] + " (múi giờ chưa xác định)")
    elif offer.kind in {"giveaway","zero","weekend"}:
        lines.append("🕓 Hết hạn: nguồn chưa công bố giờ chính xác; mở trang game để kiểm tra.")
    if offer.note:
        lines.append(offer.note[:400])
    lines.append("Nguồn giá: Steam Store và Epic Games Store" if offer.comparison else f"Nguồn: {offer.source}")
    return lines

def short_sale(o: Offer, smart=True):
    score = deal_score(o) if smart else None
    flags = (" ⭐ Wishlist" if o.wishlist else "") + (" 🏆 Giá thấp" if o.is_low or o.observed_low is not None else "") + (" 🎯 Hot/AAA" if o.aaa else "")
    detail = (f"-{o.discount}% • {money(o.price, o.currency)}" if o.discount else money(o.price, o.currency)) + f" • {o.store}"
    if o.comparison:
        pair = o.comparison
        detail = "Steam: " + quote_text(pair.steam) + " | Epic: " + quote_text(pair.epic) + "\n" + comparison_result(pair)
    elif o.comparison_checked:
        detail += " • Chưa xác minh store còn lại"
    if score is not None:
        detail += f" • {score}/100"
    if o.review_percent is not None:
        detail += f" • 👍 {o.review_percent}%"
    return detail + flags

def digest_title(count, day=None):
    return f"🏆 TOP {count} ƯU ĐÃI STEAM • {day}" if day else f"🔥 {count} GAME ĐANG GIẢM GIÁ"

def render_batch(offers, *, day=None, smart=True):
    lines = [digest_title(len(offers), day)]
    if day:
        lines.append("Xếp hạng theo điểm ưu đãi, giá kiểm tra trong lượt gửi.")
    for idx,o in enumerate(offers, 1):
        title = " ".join(o.title.split())[:90]
        lines += [f"{idx}. {title}", short_sale(o, smart)]
    lines.append("Giá có thể thay đổi; bấm nút để mở trang game.")
    return "\n".join(lines)

def utf16_len(text):
    return len(text.encode("utf-16-le")) // 2

class Destination:
    def __init__(self, name, secret, chat_id=None, kinds=None):
        self.name, self.secret, self.chat_id = name, secret, chat_id
        self.kinds = set(kinds) if kinds is not None else {"sale", "giveaway", "weekend", "zero"}
        # Keep identity exactly the same as v1/v2 so old state still deduplicates.
        self.identity = key_for(name, secret, chat_id)
        self.show_images = True
        self.smart = True
        self.steamdb_links = True

    def configure(self, cfg):
        self.show_images = cfg.get("notify_images", True)
        self.smart = cfg.get("smart_deals", True)
        self.steamdb_links = cfg.get("steamdb_links", True)

    def _telegram(self, text, keyboard, image=""):
        payload = {"chat_id": self.chat_id, "reply_markup": {"inline_keyboard": keyboard}}
        # Telegram allows 1024 caption characters, 4096 message chars.
        # Use a conservative UTF-16 budget for emoji and CJK titles.
        if self.show_images and safe_url(image) and utf16_len(text) <= 950:
            photo = {**payload, "photo": image, "caption": text}
            try:
                result = request(f"https://api.telegram.org/bot{self.secret}/sendPhoto", payload=photo, retries=0)
                if not isinstance(result, dict) or not result.get("ok"):
                    raise NetworkError("Telegram không xác nhận gửi ảnh")
                return
            except NetworkError as exc:
                # Only fall back when Telegram explicitly rejected the request.
                # Never retry after a timeout or ambiguous server response.
                if str(exc) not in {"HTTP 400","HTTP 413","HTTP 415"}:
                    raise
        result = request(f"https://api.telegram.org/bot{self.secret}/sendMessage",
            payload={**payload, "text": text, "link_preview_options": {"is_disabled": True}}, retries=0)
        if not isinstance(result, dict) or not result.get("ok"):
            raise NetworkError("Telegram không xác nhận gửi")

    def _discord(self, embed):
        result = request(self.secret, params={"wait": "true"}, payload={"username": "GameRadar",
                    "embeds": [embed], "allowed_mentions": {"parse": []}}, retries=0)
        if not isinstance(result, dict) or not result.get("id"):
            raise NetworkError("Discord không xác nhận gửi")

    def _buttons(self, offer, idx=None):
        prefix = f"{idx}. " if idx is not None else ""
        row = [{"text": prefix + ("🎮 Mở Steam" if store_key(offer.store)=="steam" else "🎮 Mở Epic" if store_key(offer.store)=="epic" else "🎮 Mở ưu đãi"),
                "url": offer.url}]
        if offer.comparison:
            row = [{"text": prefix + "🔵 Steam", "url": offer.comparison.steam.url},
                   {"text": prefix + "⚫ Epic", "url": offer.comparison.epic.url}]
        if self.steamdb_links and (link := steamdb_url(offer)):
            row.append({"text": prefix + "SteamDB", "url": link})
        return row

    def _links(self, offer):
        result = f"[Mở ưu đãi](<{offer.url}>)"
        if offer.comparison:
            result = f"[Mở Steam](<{offer.comparison.steam.url}>) • [Mở Epic](<{offer.comparison.epic.url}>)"
        if self.steamdb_links and (link := steamdb_url(offer)):
            result += f" • [SteamDB](<{link}>)"
        return result

    def send(self, offer, tz, reminder=False):
        lines = render(offer, tz, reminder, smart=self.smart)
        if self.name == "Telegram":
            text = "\n".join(lines) + "\n" + offer.source_url
            # v2-render bounds notes/title already; still cap unusually long source text.
            while utf16_len(text) > 3800:
                text = text[:-100]
            self._telegram(text, [self._buttons(offer)], offer.image)
        else:
            embed = {"title": lines[1], "description": ("\n".join([lines[0]] + lines[2:])[:3500] + "\n" + self._links(offer) +
                        f" • [Nguồn](<{offer.source_url}>)")[:4096],
                     "url": offer.url, "color": COLORS[offer.kind],
                     "footer": {"text": "GameRadar • Giá và điều kiện có thể thay đổi"}}
            if self.show_images and safe_url(offer.image):
                embed["image"] = {"url": offer.image}
            self._discord(embed)

    def send_batch(self, offers, tz, day=None):
        if not 1 <= len(offers) <= 10:
            raise ValueError("Nhóm thông báo phải có 1–10 game.")
        if self.name == "Telegram":
            text = render_batch(offers, day=day, smart=self.smart)
            keyboard = [self._buttons(o, i) for i,o in enumerate(offers,1)]
            self._telegram(text, keyboard, offers[0].image)
        else:
            embed = {"title": digest_title(len(offers), day), "color": 0xCFA83C if day else COLORS["sale"],
                     "description": "Xếp hạng theo điểm ưu đãi, giá kiểm tra trong lượt gửi." if day else "Danh sách ưu đãi mới đủ điều kiện.",
                     "fields": [{
                         "name": f"{i}. {' '.join(o.title.split())[:140]}",
                         "value": short_sale(o, self.smart) + f"\n{self._links(o)}",
                         "inline": False} for i,o in enumerate(offers,1)],
                     "footer": {"text": "GameRadar • Giá có thể thay đổi khi mở cửa hàng"}}
            if self.show_images and safe_url(offers[0].image):
                embed["image"] = {"url": offers[0].image}
            self._discord(embed)

    def test(self):
        text = "✅ GameRadar đã kết nối thành công! Đây là thông báo kiểm tra, không phải ưu đãi thật."
        if self.name == "Telegram":
            res = request(f"https://api.telegram.org/bot{self.secret}/sendMessage",
                          payload={"chat_id": self.chat_id, "text": text}, retries=0)
            if not isinstance(res, dict) or not res.get("ok"):
                raise NetworkError("Telegram không xác nhận gửi")
        else:
            result = request(self.secret, params={"wait": "true"}, payload={
                "username": "GameRadar", "content": text, "allowed_mentions": {"parse": []}}, retries=0)
            if not isinstance(result, dict) or not result.get("id"):
                raise NetworkError("Discord không xác nhận gửi")

def destinations():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    result, warnings = [], []
    routes = {"SALE": {"sale"}, "FREE": {"giveaway", "weekend", "zero"}}
    common_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    common_webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    by_identity = {}
    def add(dest):
        if dest.identity in by_identity:
            by_identity[dest.identity].kinds.update(dest.kinds)
        else:
            by_identity[dest.identity] = dest

    chats = {kind: os.getenv(f"TELEGRAM_{kind}_CHAT_ID", "").strip() or common_chat for kind in routes}
    if token and not any(chats.values()):
        warnings.append("Telegram thiếu CHAT_ID.")
    if not token and any(chats.values()):
        warnings.append("Telegram thiếu TOKEN.")
    if token:
        for kind, chat in chats.items():
            if not chat:
                continue
            if "/" in token or " " in token or not chat.lstrip("-").isdigit():
                warnings.append(f"Telegram {kind}: TOKEN hoặc CHAT_ID không hợp lệ.")
            else:
                add(Destination("Telegram", token, chat, routes[kind]))
    for kind in routes:
        webhook = os.getenv(f"DISCORD_{kind}_WEBHOOK_URL", "").strip() or common_webhook
        if not webhook:
            continue
        try:
            u = urlparse(webhook)
            valid = (safe_url(webhook) and u.hostname in {"discord.com", "discordapp.com", "canary.discord.com", "ptb.discord.com"}
                     and u.path.startswith("/api/webhooks/") and not u.query and not u.fragment)
        except ValueError:
            valid = False
        if valid:
            add(Destination("Discord", webhook, kinds=routes[kind]))
        else:
            warnings.append(f"Discord {kind}: URL webhook không hợp lệ.")
    return list(by_identity.values()), list(dict.fromkeys(warnings))

def print_chat_ids():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or "/" in token or " " in token:
        raise ValueError("Hãy đặt TELEGRAM_BOT_TOKEN trong .env trước.")
    result = request(f"https://api.telegram.org/bot{token}/getUpdates", params={"limit": 50}, retries=0)
    ids = set()
    for update in (result or {}).get("result", []):
        for field in ("message", "channel_post", "my_chat_member"):
            chat = (update.get(field) or {}).get("chat") or {}
            if chat.get("id") is not None:
                ids.add((str(chat["id"]), str(chat.get("type") or "")))
    for chat_id, kind in sorted(ids):
        print(f"TELEGRAM_CHAT_ID={chat_id} ({kind})")
    if not ids:
        print("Chưa có chat. Mở bot trên Telegram, gửi /start rồi chạy lại.")
