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
from .notify import Destination, destinations, print_chat_ids, render, render_batch
from .smart import deal_score, steamdb_url
from .daily import refresh_shortlist, build_digest, day_key, due, digest_signature
from .providers import gamerpower, itad_sales, lookup_wishlist, steam_scan
from .state import State
from .steam_search import steam_search_scan, steam_free_scan
from .epic import epic_scan
from .epic_catalog import scan_catalog, STATE_KEY as EPIC_STATE_KEY
from .focus import validate_focus, curated, eligible_sale, rotate_aaa
from .freebies import enrich_steam_free, collapse_free, clean_title
from .steam_promotions import steam_browse_promotions
from .compare import apply_v5_defaults,validate_compare,PriceMatcher,attach_known
from . import __version__

ROOT = Path(__file__).resolve().parents[1]

def merge_offers(offers):
    merged = {}
    known_ids = {(store_key(o.store), normalize(o.title)): o.appid for o in offers if o.appid}
    for offer in offers:
        store = store_key(offer.store)
        name = normalize(offer.title)
        appid = offer.appid or known_ids.get((store, name))
        key = (store, f"appid:{appid}" if store == "steam" and appid else name, offer.kind, offer.currency)
        previous = merged.get(key)
        if previous is None:
            merged[key] = offer
            continue
        # Ưu tiên báo giá thấp hơn, rồi dữ liệu lịch sử ITAD và dữ liệu wishlist.
        if offer.kind in {"giveaway","weekend","zero"}:
            preferred = max((previous,offer),key=lambda x:(x.source in {"Epic Games Store","Steam Store Browse"},bool(x.expiry),x.source.startswith("Steam Store")))
        elif store=="epic" and (offer.source=="Epic Games Store") != (previous.source=="Epic Games Store"):
            preferred=offer if offer.source=="Epic Games Store" else previous
        elif offer.price is not None and previous.price is not None and offer.price != previous.price:
            preferred = offer if offer.price < previous.price else previous
        else:
            preferred = max((previous, offer), key=lambda x: (x.is_low, x.source == "IsThereAnyDeal", bool(x.expiry)))
        # Keep review fields and App ID from the Search row even if another
        # provider has the better price.
        rating = next((x for x in (preferred, previous, offer) if x.review_percent is not None), preferred)
        merged[key] = replace(preferred, wishlist=offer.wishlist or previous.wishlist,
                              appid=preferred.appid or previous.appid or offer.appid,
                              review_percent=rating.review_percent, review_count=rating.review_count,
                              aaa=offer.aaa or previous.aaa)
    return list(merged.values())

def collect(cfg, wishlist, state, *, comparison_offers=None):
    warnings, offers = [], []
    focus = cfg.get("focus_mode",False)
    epic_ok = False
    epic_catalog = None
    if focus and "epic" in {store_key(s) for s in cfg["stores"]}:
        try:
            offers.extend(epic_scan(cfg))
            epic_ok = True
        except (NetworkError, ValueError, TypeError, AttributeError, KeyError):
            warnings.append("Epic Promotions không phản hồi; dùng GamerPower dự phòng, hạn có thể chưa rõ.")
        if cfg.get("notify_sales") or cfg.get("notify_free"):
            epic_catalog=scan_catalog(cfg,state)
            offers.extend(epic_catalog.offers)
            warnings.extend(epic_catalog.warnings)
    if cfg.get("notify_free") or cfg.get("notify_weekend"):
        try:
            gp = gamerpower(cfg)
            if focus:
                for o in gp:
                    for store in o.store.split(" / "):
                        sk = store_key(store)
                        if sk == "steam" or (sk == "epic" and not epic_ok):
                            offers.append(replace(o,store=store))
            else:
                offers.extend(gp)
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
        print("Không dùng ITAD_API_KEY; ưu tiên Steam Search, Epic Catalog, GamerPower và lịch sử quan sát.")
    if "steam" in {store_key(s) for s in cfg["stores"]}:
        try:
            if focus and cfg.get("notify_free"):
                freebies, w = steam_free_scan(cfg)
                offers.extend(freebies)
                warnings.extend(w)
            broad, w = steam_search_scan(cfg, wishlist, state)
            offers.extend(broad)
            warnings.extend(w)
            # Preserve direct wishlist and Free Weekend checks. Featured is
            # also a fallback when the public search endpoint changes.
            steam, w = steam_scan(cfg, wishlist, check_featured=(not broad or cfg.get("notify_weekend", True)),
                                 extra_ids=rotate_aaa(cfg,state) if focus else ())
            warnings.extend(w)
            offers.extend(steam)
        except (NetworkError, ValueError, TypeError, AttributeError):
            warnings.append("Steam không phản hồi.")
    # Đánh dấu wishlist từ tên chính xác hoặc app ID; giữ lại kết quả ITAD đã match.
    offers = [replace(offer, wishlist=offer.wishlist or wishlist_match(offer, wishlist, cfg["min_discount"]),
                      aaa=offer.aaa or (store_key(offer.store) == "steam" and offer.appid in cfg.get("steam_aaa_appids", [])))
              for offer in offers]
    if focus:
        # Direct regional prices take precedence over stale aggregator deals.
        # When a complete scan covered every page in this run, ITAD is not
        # needed for Epic sale coverage. Retain it for unscanned pages on errors.
        direct_epic={(normalize(o.title),o.kind) for o in offers if store_key(o.store)=="epic"
                     and o.source=="Epic Games Store"}
        offers=[o for o in offers if not (store_key(o.store)=="epic" and o.kind=="sale"
                and o.source!="Epic Games Store"
                and ((normalize(o.title),o.kind) in direct_epic or
                     (epic_catalog is not None and epic_catalog.full_this_run)))]
        # Use the Epic storefront as authoritative for its weekly free promotions.
        offers = [o for o in offers if not (epic_ok and store_key(o.store)=="epic"
                    and o.kind in {"zero","giveaway","weekend"} and o.source!="Epic Games Store")]
        if cfg.get("notify_free") or cfg.get("notify_weekend"):
            found,w = steam_browse_promotions(offers,cfg)
            warnings.extend(w)
            offers.extend(found)
            offers = enrich_steam_free(offers,cfg)
        offers = [replace(o,aaa=curated(o,cfg)) if o.kind=="sale" else o for o in offers]
        if comparison_offers is not None:
            comparison_offers.extend(offers)
        return collapse_free(merge_offers(offers)), warnings
    return merge_offers(offers), warnings

def sale_filter(offer, cfg):
    if store_key(offer.store) != "steam":
        return not cfg.get("steam_aaa_only", False)
    if cfg.get("steam_aaa_only") and not (offer.aaa or offer.appid in cfg.get("steam_aaa_appids", [])):
        return False
    pct = cfg.get("steam_min_review_percent", 0)
    count = cfg.get("steam_min_review_count", 0)
    if pct and (offer.review_percent is None or offer.review_percent < pct):
        return False
    if count and (offer.review_count is None or offer.review_count < count):
        return False
    return True

def sale_qualifies(offer, cfg):
    if cfg.get("focus_mode"):
        return eligible_sale(offer,cfg)
    normal = cfg.get("notify_sales") and offer.discount > 0 and offer.discount >= cfg["min_discount"]
    historical = cfg.get("notify_history_low") and offer.discount > 0 and (offer.is_low or offer.observed_low is not None)
    return offer.wishlist or ((normal or historical) and sale_filter(offer, cfg))

def select_offers(offers, cfg, state, *, update=True):
    alerts = []
    for offer in offers:
        if offer.expires or (cfg.get("focus_mode") and store_key(offer.store) not in {"steam","epic"}):
            continue
        if offer.kind == "giveaway" and cfg.get("notify_free"):
            alerts.append(offer)
        elif offer.kind == "weekend" and cfg.get("notify_weekend"):
            alerts.append(offer)
        elif offer.kind == "zero" and cfg.get("notify_free"):
            alerts.append(offer)
        elif offer.kind == "sale":
            old_low = state.observe(offer, cfg.get("history_max_changes", 8), update=update)
            observed_low = state.local_low(offer)
            if not update and old_low is not None and offer.price is not None and offer.price < old_low:
                observed_low = offer.price
            if offer.discount > 0 and observed_low is not None:
                offer = replace(offer, observed_low=observed_low)
            if sale_qualifies(offer, cfg):
                alerts.append(offer)
    popular = cfg.get("steam_priority_popular", True)
    return sorted(alerts, key=lambda o: (
        o.kind == "sale", not o.wishlist, not (o.is_low or o.observed_low is not None),
        -(deal_score(o) or 0) if cfg.get("smart_deals", True) and o.kind == "sale" else 0,
        not (o.aaa and popular),
        -(o.review_count or 0) if popular else 0,
        -(o.review_percent or 0) if popular else 0,
        -o.discount, o.title.casefold()
    ))

def dispatch(alerts, channels, cfg, state, dry_run=False, failed_channels=None):
    """Build per-destination plans, cap number of games (not messages),
    and mark each game only after the corresponding message is confirmed."""
    failures, delivered, message_count = 0, 0, 0
    failed_channels = failed_channels if failed_channels is not None else set()
    for channel in channels if not dry_run else [None]:
        sale_count = free_count = 0
        featured_count = 0
        seen_in_plan = set()
        singles, ordinary = [], []
        if isinstance(channel, Destination):
            channel.configure(cfg)
        for offer in alerts:
            kinds = getattr(channel, "kinds", None)
            if isinstance(kinds, (set, frozenset)) and offer.kind not in kinds:
                continue
            sale = offer.kind == "sale"
            cap = cfg["max_sales_per_run"] if sale else cfg["max_free_per_run"]
            if (sale_count if sale else free_count) >= cap:
                continue
            signature = offer.comparison.signature if sale and offer.comparison else offer.signature
            dedup_days = cfg["dedup_days"]
            if cfg.get("focus_mode") and not sale:
                # Stable across direct-store/GamerPower fallback and later-known deadlines.
                promo = "trial" if offer.kind=="weekend" else "claim"
                signature = key_for("v4-free",store_key(offer.store),normalize(clean_title(offer.title)),promo)
                if promo=="trial":
                    dedup_days=min(dedup_days,5)
            seen = channel is not None and (state.seen(channel.identity, signature, dedup_days)
                or (cfg.get("focus_mode") and not sale and state.seen(channel.identity, offer.signature, dedup_days)))
            reminder = bool(seen and offer.expiry and cfg["reminder_hours"] > 0 and
                            timedelta(0) < offer.expiry - utcnow() <= timedelta(hours=cfg["reminder_hours"]) and
                            offer.kind in {"giveaway", "weekend", "zero"})
            if seen:
                if not reminder:
                    continue
                signature = key_for(signature, "reminder")
                if state.seen(channel.identity, signature, dedup_days):
                    continue
            if signature in seen_in_plan:
                continue
            seen_in_plan.add(signature)
            item = (offer, signature, reminder)
            if sale:
                sale_count += 1
                strong = offer.wishlist or (cfg.get("smart_deals", True) and (deal_score(offer) or 0) >= cfg.get("smart_high_score",75))
                if cfg.get("sale_batch_size",1) <= 1 or (strong and featured_count < cfg.get("max_featured_sales_per_run",3)):
                    singles.append([item])
                    featured_count += 1
                else:
                    ordinary.append(item)
            else:
                free_count += 1
                singles.append([item])
        batch_size = max(1, min(10, cfg.get("sale_batch_size",1)))
        messages = singles + [ordinary[i:i+batch_size] for i in range(0,len(ordinary),batch_size)]
        for group in messages:
            try:
                items = [x[0] for x in group]
                if dry_run:
                    if len(group) == 1:
                        offer,_,reminder = group[0]
                        print("\n" + "\n".join(render(offer,cfg["timezone"],reminder,smart=cfg.get("smart_deals",True))) + "\n" + offer.url)
                        if cfg.get("steamdb_links",True) and steamdb_url(offer):
                            print(steamdb_url(offer))
                    else:
                        print("\n" + render_batch(items,smart=cfg.get("smart_deals",True)))
                elif len(group) == 1:
                    offer,signature,reminder = group[0]
                    channel.send(offer,cfg["timezone"],reminder)
                    if offer.comparison:
                        state.mark_many(channel.identity,[signature,offer.comparison.steam.signature,offer.comparison.epic.signature])
                    else:
                        state.mark(channel.identity,signature)
                    time.sleep(1)
                else:
                    channel.send_batch(items,cfg["timezone"])
                    signatures=[]
                    for item,sig,_ in group:
                        signatures.append(sig)
                        if item.comparison:
                            signatures.extend([item.comparison.steam.signature,item.comparison.epic.signature])
                    state.mark_many(channel.identity,list(dict.fromkeys(signatures)))
                    time.sleep(1)
                delivered += len(group)
                message_count += 1
            except (NetworkError, OSError):
                failures += 1
                if channel is not None:
                    failed_channels.add(channel.identity)
                print(f"⚠️ Gửi {channel.name if channel else 'preview'} thất bại; dừng kênh, thử lại lượt sau.",file=sys.stderr)
                break
    print(f"Anti-Spam: {delivered} game / {message_count} tin nhắn.")
    return delivered, failures

def send_daily(state, all_offers, alerts, channels, cfg, wishlist, dry_run=False, failed_channels=None, comparisons=None):
    """One confirmed digest per local day per sale destination. Dry-run previews
    regardless of hour and never commits state. No old price is sent unchecked."""
    if not cfg.get("daily_top_enabled", False):
        return 0,0
    current, cache = refresh_shortlist(state,all_offers,alerts,cfg)
    if not due(cfg) and not dry_run:
        return 0,0
    day = day_key(cfg)
    sig = digest_signature(day)
    failed_channels = failed_channels or set()
    eligible = [c for c in channels if "sale" in c.kinds and c.identity not in failed_channels
                and not state.seen(c.identity,sig,2)]
    if not dry_run and not eligible:
        return 0,0
    top = build_digest(state,current,cache,cfg,wishlist,sale_qualifies,record=not dry_run)
    if cfg.get("price_compare"):
        top=attach_known(top,comparisons or {})
    if not top:
        print("Daily Top: chưa có ứng viên Steam VND đã xác minh; thử lại lượt sau.")
        return 0,0
    if dry_run:
        print("\n" + render_batch(top,day=day,smart=cfg.get("smart_deals",True)))
        return 0,0
    sent, failures = 0,0
    for c in eligible:
        try:
            if isinstance(c,Destination):
                c.configure(cfg)
            c.send_batch(top,cfg["timezone"],day=day)
            state.mark(c.identity,sig)
            sent += 1
            time.sleep(1)
        except (NetworkError,OSError):
            failures += 1
            print(f"⚠️ Daily Top gửi {c.name} lỗi; chưa đánh dấu, thử lại lượt sau.",file=sys.stderr)
    return sent,failures

def main(argv=None):
    parser = argparse.ArgumentParser(description="GameRadar – Steam + Epic, game hot/AAA giảm từ 70%")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Quét và xem thông báo, không gửi/ghi state")
    mode.add_argument("--epic-check", action="store_true", help="Chỉ kiểm tra toàn bộ danh mục sale Epic từ đầu, không gửi/ghi state")
    mode.add_argument("--test-message", action="store_true", help="Chỉ thử kết nối Telegram và Discord")
    mode.add_argument("--export-history", type=Path, metavar="CSV", help="Xuất lịch sử giá đã lưu ra CSV, không quét/gửi")
    mode.add_argument("--telegram-chat-id", action="store_true", help="Tìm chat ID sau khi gửi /start")
    parser.add_argument("--config", type=Path, default=ROOT / "config.json")
    parser.add_argument("--wishlist", type=Path, default=ROOT / "wishlist.json")
    parser.add_argument("--state", type=Path, default=ROOT / "data/state.json")
    args = parser.parse_args(argv)
    load_dotenv(ROOT / ".env")
    if args.export_history:
        State(args.state).export_history(args.export_history)
        print("✅ Đã xuất lịch sử giá: " + str(args.export_history))
        return 0
    if args.telegram_chat_id:
        print_chat_ids()
        return 0
    if args.epic_check:
        cfg=validate_config(apply_v5_defaults(read_json(args.config)),read_json(args.wishlist))
        validate_focus(cfg)
        validate_compare(cfg)
        state=State(args.state)
        # Diagnostic deliberately starts at zero and never saves the state.
        state.data.pop(EPIC_STATE_KEY,None)
        print("GameRadar v"+__version__+" – kiểm tra Epic Catalog",flush=True)
        result=scan_catalog(cfg,state)
        for w in result.warnings:
            print("⚠️ "+w,file=sys.stderr)
        return 0 if result.complete else 1
    channels, warnings = destinations()
    for warning in warnings:
        print("⚠️ " + warning, file=sys.stderr)
    if not channels and not args.dry_run:
        print("Chưa cấu hình kênh nhận. Xem README.md hoặc chạy --dry-run.", file=sys.stderr)
        return 2
    print("GameRadar v" + __version__)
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
    cfg = apply_v5_defaults(cfg)
    cfg = validate_config(cfg, wishlist)
    validate_focus(cfg)
    validate_compare(cfg)
    state = State(args.state)
    comparison_offers = []
    offers, source_warnings = collect(cfg, wishlist, state, comparison_offers=comparison_offers)
    for warning in source_warnings:
        print("⚠️ " + warning, file=sys.stderr)
    alerts = select_offers(offers, cfg, state, update=not args.dry_run)
    dispatch_alerts, comparisons = PriceMatcher(comparison_offers or offers,cfg,state).prepare(alerts)
    failed_channels = set()
    delivered, failures = dispatch(dispatch_alerts, channels, cfg, state,args.dry_run,failed_channels=failed_channels)
    daily_sent,daily_failures = send_daily(state,offers,alerts,channels,cfg,wishlist,args.dry_run,failed_channels,comparisons=comparisons)
    failures += daily_failures
    if daily_sent:
        print(f"Daily Top: gửi {daily_sent} bản tổng hợp.")
    if not args.dry_run:
        state.prune(cfg["dedup_days"], cfg["history_max_games"])
        state.save()
    print(f"Hoàn tất: {len(offers)} ưu đãi, {len(dispatch_alerts)} thông báo game đủ điều kiện (đã gộp cặp), {delivered} {'hiển thị' if args.dry_run else 'đã gửi'}, {failures} lỗi gửi.")
    return int(bool(failures or warnings or (source_warnings and not offers)))

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (NetworkError, ValueError, OSError, KeyError) as exc:
        print(f"❌ {exc}", file=sys.stderr)
        raise SystemExit(2)
