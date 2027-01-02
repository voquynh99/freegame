from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

class NetworkError(RuntimeError):
    pass

def request(url, *, params=None, payload=None, headers=None, as_json=True, retries=2):
    """Không ghi URL/response chứa token vào log. Retry chỉ lỗi nhất thời."""
    if params:
        url += ("&" if "?" in url else "?") + urlencode(params)
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdr = {"User-Agent": "GameRadar/0.6.0 (personal game deal notifier)", "Accept": "application/json" if as_json else "text/html"}
    if body is not None:
        hdr["Content-Type"] = "application/json"
    hdr.update(headers or {})
    # Khi gửi thông báo, chỉ retry lỗi HTTP 429 (server xác nhận chưa nhận);
    # lỗi mạng có thể xảy ra sau khi server đã nhận, nên không retry tức thì.
    for attempt in range(retries + 1):
        try:
            with urlopen(Request(url, data=body, headers=hdr), timeout=18) as res:
                if res.status == 204:
                    return None
                raw = res.read(8_000_001)
                if len(raw) > 8_000_000:
                    raise NetworkError("Phản hồi quá lớn")
                content = raw.decode("utf-8", errors="replace")
                return json.loads(content) if as_json and content else (None if as_json else content)
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                try:
                    delay = min(20, max(1, float(exc.headers.get("Retry-After", 2 ** attempt))))
                except (ValueError, TypeError):
                    delay = 2 ** attempt
                time.sleep(delay)
                continue
            raise NetworkError(f"HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError, ValueError):
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            raise NetworkError("Kết nối hoặc dữ liệu phản hồi không hợp lệ") from None
    raise NetworkError("Không thể kết nối")
