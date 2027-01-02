"""Steam StoreBrowse public endpoint. Read explicit free-to-keep and trial fields.
Unofficial interface; HTML/GamerPower remain fallbacks if it changes.
"""
from dataclasses import replace
from datetime import datetime, timezone
import json

from .core import number, store_key, utcnow
from .http import request, NetworkError

ENDPOINT="https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"

def timestamp(value):
    try:
        if isinstance(value,bool):
            return None
        val=int(value)
        if not 0<val<4102444800:
            return None
        return datetime.fromtimestamp(val,timezone.utc)
    except (ValueError,TypeError,OverflowError,OSError):
        return None

def offers_from_browse(row, candidate, now=None):
    now=now or utcnow()
    if not isinstance(row,dict) or row.get("success") not in (1,True) or str(row.get("appid"))!=str(candidate.appid):
        return []
    options=[row.get("best_purchase_option"),row.get("self_purchase_option"),*(row.get("purchase_options") or [])]
    free=[]
    for opt in options:
        if not isinstance(opt,dict) or opt.get("bundleid") or opt.get("is_free_to_keep") is not True:
            continue
        if number(opt.get("final_price_in_cents")) not in (None,0):
            continue
        end=timestamp(opt.get("free_to_keep_ends"))
        if end is None:
            ends=[timestamp(d.get("discount_end_date")) for d in opt.get("active_discounts") or [] if isinstance(d,dict)]
            ends=[t for t in ends if t and t>now]
            end=min(ends) if ends else None
        if end and end<=now:
            continue
        free.append(end)
    offers=[]
    url=f"https://store.steampowered.com/app/{candidate.appid}/"
    if free:
        ends=[d for d in free if d is not None]
        original=candidate.regular
        # A sale candidate already has a known original Steam price; do not
        # infer currency or price from an unformatted protobuf value.
        offers.append(replace(candidate, kind="giveaway",price=number(0),regular=original,
                              discount=100,expiry=min(ends) if ends else None,expiry_raw="",
                              source="Steam Store Browse",source_url=url,url=url,low=None,low_scope="",observed_low=None,
                              note="Steam xác nhận Free to Keep: nhận trước hạn để giữ trong thư viện."))
    trial=row.get("free_weekend")
    if isinstance(trial,dict):
        start,end=timestamp(trial.get("start_time")),timestamp(trial.get("end_time"))
        if start and end and start<=now<end:
            offers.append(replace(candidate,kind="weekend",price=None,regular=None,currency="",discount=0,
                                  expiry=end,expiry_raw="",source="Steam Store Browse",source_url=url,url=url,low=None,low_scope="",observed_low=None,
                                  note="Steam xác nhận chơi miễn phí có thời hạn; không giữ vĩnh viễn."))
    return offers

def steam_browse_promotions(offers,cfg):
    # Prioritize existing free candidates, then popular discounted games to
    # catch weekend trials and free-to-keep promotions missed in other feeds.
    candidates={}
    ordered=sorted((o for o in offers if store_key(o.store)=="steam" and o.appid
                   and (not cfg.get("simple_mode") or o.kind in {"giveaway","zero"})),
                   key=lambda o:(o.kind=="sale",-(o.review_count or 0),-o.discount))
    for o in ordered:
        candidates.setdefault(o.appid,o)
    ids=list(candidates)[:50]
    if not ids:
        return [],[]
    input_json={"ids":[{"appid":i} for i in ids],
                "context":{"language":"english","country_code":cfg["country"],"steam_realm":1},
                "data_request":{"include_basic_info":True,"include_all_purchase_options":True}}
    try:
        response=request(ENDPOINT,params={"input_json":json.dumps(input_json,separators=(",",":"))},retries=0)
        rows=response["response"]["store_items"]
        if not isinstance(rows,list):
            raise TypeError
        result=[]
        for row in rows:
            try:
                appid=int(row.get("appid",0))
                if appid in candidates:
                    result.extend(o for o in offers_from_browse(row,candidates[appid])
                                  if not cfg.get("simple_mode") or o.kind != "weekend")
            except (ValueError,TypeError,AttributeError):
                continue
        return result,[]
    except (NetworkError,KeyError,TypeError,ValueError,AttributeError):
        return [],["Steam Store Browse không phản hồi; dùng thời hạn từ trang Steam/GamerPower."]
