from pathlib import Path
import json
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
        self.data["sent"][key_for(channel, signature)] = int(utcnow().timestamp())
        self.save()

    def observe(self, offer):
        if offer.price is None or offer.price <= 0:
            return None
        item = self.data["observed"].get(offer.identity, {})
        old = number(item.get("price"))
        if old is None or offer.price < old:
            self.data["observed"][offer.identity] = {"price": str(offer.price), "currency": offer.currency}
        return old

    def prune(self, days):
        cutoff = utcnow().timestamp() - max(days, 30) * 86400
        self.data["sent"] = {k: v for k, v in self.data["sent"].items() if isinstance(v, (int, float)) and v >= cutoff}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        content = json.dumps(self.data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        if self.path.exists() and self.path.read_text(encoding="utf-8") == content:
            return
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(self.path)
