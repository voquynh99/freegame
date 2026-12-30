from __future__ import annotations

import os
from urllib.parse import urlparse
from .core import Offer, display_time, key_for, money, safe_url
from .http import request, NetworkError

LABEL = {"giveaway": "🎁 GAME TẶNG MIỄN PHÍ", "weekend": "⏳ CHƠI THỬ MIỄN PHÍ",
         "sale": "🔥 GAME GIẢM GIÁ", "zero": "🎁 GIẢM 100% – KIỂM TRA QUYỀN NHẬN"}
COLORS = {"giveaway": 0x24BE82, "weekend": 0xF5AE38, "sale": 0x5865F2, "zero": 0x22A8A2}

def render(offer: Offer, tz, reminder=False):
    label = LABEL[offer.kind]
    if reminder:
        label = "⏰ SẮP HẾT HẠN • " + label
    lines = [label, offer.title[:180], f"🎮 Cửa hàng: {offer.store}"]
    if offer.kind == "giveaway":
        lines.append("💸 Miễn phí theo nguồn; kiểm tra điều kiện nhận.")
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
    if offer.is_low:
        lines.append(f"🏆 Chạm giá thấp lịch sử: {money(offer.low, offer.currency)} ({offer.low_scope})")
    if offer.wishlist:
        lines.append("⭐ Có trong Wishlist – đạt điều kiện theo dõi.")
    if offer.expiry:
        lines.append("🕓 Hết hạn: " + display_time(offer.expiry, tz) + f" ({tz})")
    elif offer.expiry_raw:
        lines.append("🕓 Hạn theo nguồn: " + offer.expiry_raw[:100] + " (múi giờ chưa xác định)")
    if offer.note:
        lines.append(offer.note[:400])
    lines.append(f"Nguồn: {offer.source}")
    return lines

class Destination:
    def __init__(self, name, secret, chat_id=None):
        self.name, self.secret, self.chat_id = name, secret, chat_id
        # Thông tin lưu vào state chỉ là mã băm không chứa ID/token.
        self.identity = key_for(name, secret, chat_id)

    def send(self, offer, tz, reminder=False):
        lines = render(offer, tz, reminder)
        if self.name == "Telegram":
            text = "\n".join(lines) + "\n" + offer.source_url
            payload = {"chat_id": self.chat_id, "text": text[:3800],
                       "link_preview_options": {"is_disabled": True},
                       "reply_markup": {"inline_keyboard": [[{"text": "🎮 Mở trang ưu đãi", "url": offer.url}]]}}
            result = request(f"https://api.telegram.org/bot{self.secret}/sendMessage", payload=payload, retries=0)
            if not isinstance(result, dict) or not result.get("ok"):
                raise NetworkError("Telegram không xác nhận gửi")
        else:
            embed = {"title": lines[1], "description": "\n".join([lines[0]] + lines[2:] + [f"[{offer.source}]({offer.source_url})"])[:3900],
                     "url": offer.url, "color": COLORS[offer.kind],
                     "footer": {"text": "GameRadar • Giá và điều kiện có thể thay đổi"}}
            if safe_url(offer.image):
                embed["image"] = {"url": offer.image}
            result = request(self.secret, params={"wait": "true"}, payload={"username": "GameRadar",
                    "embeds": [embed], "allowed_mentions": {"parse": []}}, retries=0)
            if not isinstance(result, dict) or not result.get("id"):
                raise NetworkError("Discord không xác nhận gửi")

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
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    result, warnings = [], []
    if token and chat_id:
        if "/" in token or " " in token or not chat_id.lstrip("-").isdigit():
            warnings.append("TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID không hợp lệ.")
        else:
            result.append(Destination("Telegram", token, chat_id))
    elif token or chat_id:
        warnings.append("Telegram thiếu TOKEN hoặc CHAT_ID.")
    if webhook:
        u = urlparse(webhook)
        if safe_url(webhook) and u.hostname in {"discord.com", "discordapp.com", "canary.discord.com", "ptb.discord.com"} and u.path.startswith("/api/webhooks/") and not u.query and not u.fragment:
            result.append(Destination("Discord", webhook))
        else:
            warnings.append("DISCORD_WEBHOOK_URL không phải URL webhook Discord hợp lệ.")
    return result, warnings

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
