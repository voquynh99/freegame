from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import argparse
import os
import sys
import time

from .core import (load_dotenv, read_json, validate_config, wishlist_match, utcnow,
                   normalize, store_key, key_for)
from .http import NetworkError
from .notify import destinations, print_chat_ids, render
from .providers import gamerpower, itad_sales, lookup_wishlist, steam_scan
from .state import State

ROOT = Path(__file__).resolve().parents[1]

def merge_offers(offers):
    merged = {}
    for offer in offers:
        key = (store_key(offer.store), normalize(offer.title), offer.kind, offer.currency)
        previous = merged.get(key)
        if previous is None:
            merged[key] = offer
            continue
        # Ưu tiên báo giá thấp hơn, rồi dữ liệu lịch sử ITAD và dữ liệu wishlist.
        if offer.price is not None and previous.price is not None and offer.price != previous.price:
            preferred = offer if offer.price < previous.price else previous
        else:
            preferred = max((previous, offer), key=lambda x: (x.is_low, x.source == "IsThereAnyDeal", bool(x.expiry)))
        merged[key] = replace(preferred, wishlist=offer.wishlist or previous.wishlist, appid=preferred.appid or previous.appid or offer.appid)
    return list(merged.values())

def collect(cfg, wishlist, state):
    warnings, offers = [], []
    if cfg.get("notify_free") or cfg.get("notify_weekend"):
        try:
            offers.extend(gamerpower(cfg))
        except (NetworkError, ValueError, TypeError, AttributeError):
            warnings.append("GamerPower không phản hồi hoặc thay đổi dữ liệu.")
    key = os.getenv("ITAD_API_KEY", "").strip()
    if key:
        try:
            itad, w = itad_sales(cfg, key)
            offers.extend(itad)
            warnings.extend(w)
            wish, w = lookup_wishlist(cfg, wishlist, key, state)
            offers.extend(wish)
            warnings.extend(w)
        except (NetworkError, ValueError, TypeError, AttributeError):
            warnings.append("ITAD gặp lỗi, tiếp tục với Steam/GamerPower.")
    else:
        warnings.append("Thiếu ITAD_API_KEY: giá đa cửa hàng và lịch sử ITAD không khả dụng.")
    if "steam" in {store_key(s) for s in cfg["stores"]}:
        try:
            steam, w = steam_scan(cfg, wishlist, check_featured=True)
            warnings.extend(w)
            offers.extend(steam)
        except (NetworkError, ValueError, TypeError, AttributeError):
            warnings.append("Steam không phản hồi.")
    # Đánh dấu wishlist từ tên chính xác hoặc app ID; giữ lại kết quả ITAD đã match.
    offers = [replace(offer, wishlist=offer.wishlist or wishlist_match(offer, wishlist, cfg["min_discount"]))
              for offer in offers]
    return merge_offers(offers), warnings

def select_offers(offers, cfg, state, *, update=True):
    alerts = []
    for offer in offers:
        if offer.expires:
            continue
        if offer.kind == "giveaway" and cfg.get("notify_free"):
            alerts.append(offer)
        elif offer.kind == "weekend" and cfg.get("notify_weekend"):
            alerts.append(offer)
        elif offer.kind == "zero" and cfg.get("notify_free"):
            alerts.append(offer)
        elif offer.kind == "sale":
            old_low = state.observe(offer) if update else None
            if (offer.low is None and old_low is not None and offer.price is not None
                    and offer.price > 0 and offer.price <= old_low and offer.discount > 0):
                # Không gọi đây là giá thấp lịch sử toàn thị trường.
                offer = replace(offer, note=(offer.note + " Thấp nhất kể từ khi GameRadar theo dõi (không phải lịch sử toàn thị trường).").strip())
            if offer.wishlist or (cfg.get("notify_sales") and offer.discount > 0 and offer.discount >= cfg["min_discount"]) or (cfg.get("notify_history_low") and offer.discount > 0 and offer.is_low):
                alerts.append(offer)
    return sorted(alerts, key=lambda o: (
        o.kind == "sale", not o.wishlist, not o.is_low, -o.discount, o.title.casefold()
    ))

def dispatch(alerts, channels, cfg, state, dry_run=False):
    failures, delivered = 0, 0
    for channel in channels if not dry_run else [None]:
        sale_count = free_count = 0
        for offer in alerts:
            sale = offer.kind == "sale"
            cap = cfg["max_sales_per_run"] if sale else cfg["max_free_per_run"]
            if (sale_count if sale else free_count) >= cap:
                continue
            signature = offer.signature
            seen = channel is not None and state.seen(channel.identity, signature, cfg["dedup_days"])
            reminder = bool(seen and offer.expiry and cfg["reminder_hours"] > 0 and
                            timedelta(0) < offer.expiry - utcnow() <= timedelta(hours=cfg["reminder_hours"]) and
                            offer.kind in {"giveaway", "weekend", "zero"})
            if seen:
                if not reminder:
                    continue
                signature = key_for(signature, "reminder")
                if state.seen(channel.identity, signature, cfg["dedup_days"]):
                    continue
            try:
                if dry_run:
                    print("\n" + "\n".join(render(offer, cfg["timezone"], reminder)) + "\n" + offer.url)
                else:
                    channel.send(offer, cfg["timezone"], reminder)
                    state.mark(channel.identity, signature)
                    time.sleep(1)
                if sale:
                    sale_count += 1
                else:
                    free_count += 1
                delivered += 1
            except (NetworkError, OSError):
                failures += 1
                print(f"⚠️ Gửi {channel.name} thất bại; dừng kênh để tránh spam, sẽ thử ở lần sau.", file=sys.stderr)
                break
    return delivered, failures

def main(argv=None):
    parser = argparse.ArgumentParser(description="GameRadar – Steam, Epic, GOG, Ubisoft")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Quét và xem thông báo, không gửi/ghi state")
    mode.add_argument("--test-message", action="store_true", help="Chỉ thử kết nối Telegram và Discord")
    mode.add_argument("--telegram-chat-id", action="store_true", help="Tìm chat ID sau khi gửi /start")
    parser.add_argument("--config", type=Path, default=ROOT / "config.json")
    parser.add_argument("--wishlist", type=Path, default=ROOT / "wishlist.json")
    parser.add_argument("--state", type=Path, default=ROOT / "data/state.json")
    args = parser.parse_args(argv)
    load_dotenv(ROOT / ".env")
    if args.telegram_chat_id:
        print_chat_ids()
        return 0
    channels, warnings = destinations()
    for warning in warnings:
        print("⚠️ " + warning, file=sys.stderr)
    if not channels and not args.dry_run:
        print("Chưa cấu hình kênh nhận. Xem README.md hoặc chạy --dry-run.", file=sys.stderr)
        return 2
    print("GameRadar v0.1.0")
    if args.test_message:
        fail = bool(warnings)
        for channel in channels:
            try:
                channel.test()
                print("✅ " + channel.name)
            except NetworkError as exc:
                print(f"❌ {channel.name}: {exc}", file=sys.stderr)
                fail = True
        return int(fail)
    cfg = read_json(args.config)
    wishlist = read_json(args.wishlist)
    validate_config(cfg, wishlist)
    state = State(args.state)
    offers, source_warnings = collect(cfg, wishlist, state)
    for warning in source_warnings:
        print("⚠️ " + warning, file=sys.stderr)
    alerts = select_offers(offers, cfg, state, update=not args.dry_run)
    delivered, failures = dispatch(alerts, channels, cfg, state, args.dry_run)
    if not args.dry_run:
        state.prune(cfg["dedup_days"])
        state.save()
    print(f"Hoàn tất: {len(offers)} ưu đãi, {len(alerts)} đủ điều kiện, {delivered} {'hiển thị' if args.dry_run else 'đã gửi'}, {failures} lỗi gửi.")
    return int(bool(failures or warnings or (source_warnings and not offers)))

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (NetworkError, ValueError, OSError, KeyError) as exc:
        print(f"❌ {exc}", file=sys.stderr)
        raise SystemExit(2)
