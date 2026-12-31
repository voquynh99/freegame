from pathlib import Path
import json
import csv
from .core import read_json, utcnow, key_for, number

class State:
    def __init__(self, path):
        self.path = Path(path)
        self.data = read_json(self.path) if self.path.exists() else {"version": 1, "sent": {}, "observed": {}, "lookups": {}}
        if self.data.get("version") != 1 or any(not isinstance(self.data.get(k), dict) for k in ("sent", "observed", "lookups")):
            raise ValueError("State bị lỗi hoặc phiên bản không được hỗ trợ; không tự xóa lịch sử.")

    def seen(self, channel, signature, days):
        timestamp = self.data["sent"].get(key_for(channel, signature))
        return isinstance(timestamp, (int, float)) and utcnow().timestamp() - timestamp < days * 86400

    def mark(self, channel, signature):
        self.mark_many(channel, [signature])

    def mark_many(self, channel, signatures):
        # A batch response is one confirmed message; record all contained
        # items together and write state atomically exactly once.
        stamp = int(utcnow().timestamp())
        self.data["sent"].update({key_for(channel, sig): stamp for sig in signatures})
        self.save()

    def observe(self, offer, max_changes=8, *, update=True):
        """Record only real observations/changes, not a fictional pre-v2 timeline.
        Keep the v1 'price' field as the positive minimum for compatibility."""
        if offer.price is None or offer.price <= 0:
            return None
        item = self.data["observed"].get(offer.identity, {})
        old = number(item.get("price"))
        if not update:
            return old
        stamp = utcnow().isoformat(timespec="seconds")
        low = offer.price if old is None else min(old, offer.price)
        # A historical alert requires an observed earlier higher value.
        dropped = bool(item.get("low_was_drop")) or (old is not None and offer.price < old)
        record = dict(item)
        record.update({"price": str(low), "currency": offer.currency, "title": offer.title,
                       "store": offer.store, "appid": offer.appid or item.get("appid"),
                       "low_was_drop": dropped})
        if number(item.get("last")) != offer.price:
            changes = list(item.get("changes", [])) if isinstance(item.get("changes", []), list) else []
            changes.append({"at": stamp, "price": str(offer.price), "discount": offer.discount})
            record.update({"last": str(offer.price), "changed_at": stamp, "changes": changes[-max_changes:]})
        record.setdefault("first_recorded_at", stamp)
        self.data["observed"][offer.identity] = record
        return old

    def local_low(self, offer):
        item = self.data["observed"].get(offer.identity, {})
        low = number(item.get("price"))
        return low if bool(item.get("low_was_drop")) and low is not None and offer.price == low else None

    def prune(self, days, max_games=30000):
        cutoff = utcnow().timestamp() - max(days, 30) * 86400
        self.data["sent"] = {k: v for k, v in self.data["sent"].items() if isinstance(v, (int, float)) and v >= cutoff}
        observed = self.data["observed"]
        if len(observed) > max_games:
            keep = sorted(observed, key=lambda k: observed[k].get("changed_at", ""), reverse=True)[:max_games]
            self.data["observed"] = {k: observed[k] for k in keep}

    def export_history(self, path):
        """Excel-compatible summary; details of price changes remain in state.json."""
        path = Path(path)
        if path.resolve() == self.path.resolve():
            raise ValueError("Không được xuất CSV đè lên state.json.")
        fields = ["appid", "title", "store", "currency", "lowest_observed", "latest_observed",
                  "last_changed_utc", "recorded_changes", "first_recorded_utc"]
        # Neutralize spreadsheet formula prefixes in external text.
        safe_text = lambda s: ("'" + s) if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for item in sorted(self.data["observed"].values(), key=lambda v: str(v.get("title","")).casefold()):
                if not item.get("title"):
                    # v1 entries contain only min price; no title until rediscovered.
                    continue
                writer.writerow({"appid": item.get("appid") or "", "title": safe_text(str(item["title"])),
                                 "store": safe_text(str(item.get("store",""))), "currency": item.get("currency",""),
                                 "lowest_observed": item.get("price",""), "latest_observed": item.get("last",""),
                                 "last_changed_utc": item.get("changed_at",""), "recorded_changes": len(item.get("changes",[])),
                                 "first_recorded_utc": item.get("first_recorded_at","")})

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        content = json.dumps(self.data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        if self.path.exists() and self.path.read_text(encoding="utf-8") == content:
            return
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(self.path)
