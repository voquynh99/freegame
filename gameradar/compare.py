"""Compare fresh, regional Steam and Epic prices of the same paid game edition.

Never guess a cross-store identity from a substring or use historical prices.
Targeted queries supplement the sale catalog with normal-priced counterparts.
"""
from __future__ import annotations
from dataclasses import replace
from collections import defaultdict
import json
import time
from .core import Offer, PriceQuote, PriceComparison, normalize, safe_url, store_key
from .epic import epic_offer
from .epic_catalog import ENDPOINT, QUERY
from .focus import AAA, apply_v4_defaults, is_hot, curated, eligible_sale
from .http import request, NetworkError
from .providers import STEAM, steam_offer
from urllib.parse import urlparse

KEY="compare_cursor_v1"

def apply_v5_defaults(cfg):
    base=apply_v4_defaults(cfg)
    return {**base, "epic_sale_scope":"hot", "price_compare":cfg.get("price_compare",True),
            "compare_lookup_limit":cfg.get("compare_lookup_limit",36),
            "compare_seconds":cfg.get("compare_seconds",180)}

def validate_compare(cfg):
    if type(cfg["price_compare"]) is not bool:
        raise ValueError("price_compare phải là true hoặc false.")
    for key,lo,hi in (("compare_lookup_limit",0,100),("compare_seconds",10,360)):
        if type(cfg[key]) is not int or not lo<=cfg[key]<=hi:
            raise ValueError("Cấu hình không hợp lệ: "+key)

def edition_key(title):
    """Exact normalized title; preserve sequel numbers, years, edition names.
    Trademark punctuation is harmless, but Deluxe and Standard never collapse.
    """
    return normalize(str(title or "").replace("™","").replace("®","").replace("©",""))

def direct_paid(o):
    if o.kind!="sale" or o.price is None or o.price<=0 or o.expires or not safe_url(o.url):
        return False
    if o.regular is None or o.regular<o.price or not o.currency:
        return False
    host=urlparse(o.url).hostname
    if store_key(o.store)=="steam":
        return o.source.startswith("Steam Store") and host=="store.steampowered.com" and type(o.appid) is int and o.appid>0
    if store_key(o.store)=="epic":
        return o.source=="Epic Games Store" and host=="store.epicgames.com"
    return False

def as_quote(o):
    return PriceQuote(o.store,o.title,o.price,o.currency,o.discount,o.url,o.signature,o.expiry)

def make_pair(steam,epic):
    if (not steam or not epic or not direct_paid(steam) or not direct_paid(epic) or
        store_key(steam.store)!="steam" or store_key(epic.store)!="epic" or
        not edition_key(steam.title) or edition_key(steam.title)!=edition_key(epic.title)):
        return None
    return PriceComparison(as_quote(steam),as_quote(epic))

def direct_index(offers):
    index=defaultdict(dict)
    for o in offers:
        if direct_paid(o) and edition_key(o.title):
            key=(edition_key(o.title),store_key(o.store))
            # Same ID may be present in search and wishlist. Prefer verified
            # appdetails over search if they disagree, never choose a different ID.
            uid=o.appid if store_key(o.store)=="steam" else o.uid
            old=index[key].get(uid)
            if old is None or o.source=="Steam Store":
                index[key][uid]=o
    return index

def unique(index,key,store):
    choices=index.get((key,store),{})
    return next(iter(choices.values())) if len(choices)==1 else None

def steam_lookup(title,cfg):
    key=edition_key(title)
    # Curated IDs avoid search traffic; the returned actual name must match.
    ids=[i for i,name in AAA.items() if edition_key(name)==key]
    if not ids:
        data=request(STEAM+"/api/storesearch/",params={"term":title,"cc":cfg["country"].lower(),"l":"english"},retries=0)
        if not isinstance(data,dict) or not isinstance(data.get("items"),list):
            raise NetworkError("Steam tìm game trả dữ liệu lạ")
        ids=list(dict.fromkeys(i["id"] for i in data["items"] if isinstance(i,dict)
                    and i.get("type")=="app" and type(i.get("id")) is int and i["id"]>0
                    and edition_key(i.get("name"))==key))
    if len(ids)!=1:
        return None
    appid=ids[0]
    data=request(STEAM+"/api/appdetails",params={"appids":appid,"cc":cfg["country"].lower(),"l":"english"},retries=0)
    record=(data or {}).get(str(appid),{})
    if not record.get("success"):
        return None
    o=steam_offer(record.get("data"),appid,cfg)
    return o if o and direct_paid(o) and edition_key(o.title)==key else None

# Search all current product prices for a particular title, not only specials.
LOOKUP_QUERY=QUERY.replace("$onSale:Boolean","$keywords:String").replace("onSale:$onSale","keywords:$keywords")
def epic_lookup(title,cfg):
    key=edition_key(title)
    variables={"country":cfg["country"],"locale":"en-US","category":"games",
               "start":0,"count":40,"keywords":title.replace("™","").replace("®","")}
    body=request(ENDPOINT,params={"operationName":"GameRadarCatalog","query":LOOKUP_QUERY,
                       "variables":json.dumps(variables,separators=(",",":"))},retries=0)
    if not isinstance(body,dict):
        raise NetworkError("Epic tìm game trả lỗi")
    # Epic can return a valid catalog with 404s only for optional mapping
    # fields of a different offer (live observed OTHERS shadow listings).
    # Do not discard a valid base game's price for that reason.
    bad_rows=set()
    for err in body.get("errors") or []:
        path=err.get("path") if isinstance(err,dict) else None
        if not isinstance(path,list) or path[:3]!=["Catalog","searchStore","elements"] or len(path)<5 or type(path[3]) is not int:
            raise NetworkError("Epic tìm game trả lỗi toàn danh mục")
        if path[-1] not in {"offerMappings","mappings","keyImages"}:
            bad_rows.add(path[3])
    try:
        result=body["data"]["Catalog"]["searchStore"]
        rows=result["elements"]
        total=result["paging"]["total"]
        if not isinstance(rows,list) or type(total) is not int or total<0:
            raise TypeError
        # If results are truncated, do not assert uniqueness from just page one.
        if total>len(rows):
            return None
    except (KeyError,TypeError,AttributeError):
        raise NetworkError("Epic tìm game trả dữ liệu lạ")
    choices={}
    for i,row in enumerate(rows):
        if i in bad_rows or not isinstance(row,dict) or edition_key(row.get("title"))!=key:
            continue
        try:
            o=epic_offer(row,cfg,catalog=True,allow_regular=True)
        except (AttributeError,TypeError,ValueError,KeyError):
            continue
        if o and direct_paid(o):
            choices[(row.get("namespace"),row.get("id"))]=o
    return next(iter(choices.values())) if len(choices)==1 else None

class PriceMatcher:
    def __init__(self,offers,cfg,state,*,clock=time.monotonic,sleeper=time.sleep):
        self.cfg=cfg
        self.state=state
        self.index=direct_index(offers)
        self.clock=clock
        self.sleeper=sleeper
        self.start=clock()
        self.lookups=0
        self.errors=0
        self.checked=set()
        self.pairs={}
        self.last_cursor=None

    def existing(self,key):
        return make_pair(unique(self.index,key,"steam"),unique(self.index,key,"epic"))

    def lookup(self,key,title,store):
        token=(key,store)
        if token in self.checked or self.index.get(token):
            # Do not resolve ambiguity by arbitrarily picking another result.
            return
        if self.lookups>=self.cfg.get("compare_lookup_limit",36) or self.clock()-self.start>=self.cfg.get("compare_seconds",180):
            return
        self.lookups+=1
        self.checked.add(token)
        try:
            o=(steam_lookup if store=="steam" else epic_lookup)(title,self.cfg)
            if o and direct_paid(o) and edition_key(o.title)==key and store_key(o.store)==store:
                uid=o.appid if store=="steam" else o.uid
                self.index[token][uid]=o
        except (NetworkError,ValueError,TypeError,AttributeError,KeyError):
            self.errors+=1
        finally:
            self.sleeper(.2)

    def prepare(self,alerts):
        if not self.cfg.get("price_compare",False):
            return alerts,{}
        grouped=defaultdict(list)
        for o in alerts:
            if eligible_sale(o,self.cfg) and edition_key(o.title):
                grouped[edition_key(o.title)].append(o)
        missing=[]
        for key,group in grouped.items():
            if pair:=self.existing(key):
                self.pairs[key]=pair
            else:
                missing.append(key)
        # Rotate missing lookups across runs; do not starve later titles
        # when the runtime/request budget prevents a complete lookup pass.
        missing.sort()
        old=self.state.data.get(KEY,"")
        if not isinstance(old,str):
            old=""
        split=next((i for i,k in enumerate(missing) if k>old),0)
        for key in missing[split:]+missing[:split]:
            if self.lookups>=self.cfg.get("compare_lookup_limit",36) or self.clock()-self.start>=self.cfg.get("compare_seconds",180):
                break
            self.last_cursor=key
            title=grouped[key][0].title
            for store in ("steam","epic"):
                self.lookup(key,title,store)
            if pair:=self.existing(key):
                self.pairs[key]=pair
        if self.last_cursor is not None:
            self.state.data[KEY]=self.last_cursor
        result=[]
        emitted=set()
        for o in alerts:
            if o.kind!="sale":
                result.append(o)
                continue
            if not eligible_sale(o,self.cfg):
                continue
            key=edition_key(o.title)
            pair=self.pairs.get(key)
            own=unique(self.index,key,store_key(o.store))
            if own is not None and not eligible_sale(replace(own,aaa=o.aaa,
                    review_count=o.review_count,review_percent=o.review_percent),self.cfg):
                # A direct check contradicted an aggregator's older sale. If
                # the other store still qualifies, its own alert will handle it.
                if not pair or max(pair.steam.discount,pair.epic.discount)<self.cfg["min_discount"]:
                    continue
            if pair and max(pair.steam.discount,pair.epic.discount)>=self.cfg["min_discount"]:
                if key in emitted:
                    continue
                emitted.add(key)
                # Use the cheaper qualifying store when both trigger; retain
                # the current alert's verified shop when the other isn't a sale.
                candidates=[]
                for store in ("steam","epic"):
                    current=unique(self.index,key,store)
                    if current and current.discount>=self.cfg["min_discount"]:
                        candidates.append(current)
                if not candidates:
                    continue
                primary=next((x for x in candidates if store_key(x.store)==pair.winner),candidates[0])
                # Keep review/Wishlist/history from matching alert; don't
                # carry price history across stores or currencies.
                prev=next((x for x in grouped[key] if store_key(x.store)==store_key(primary.store)
                           and x.price==primary.price),primary)
                rating=next((x for x in grouped[key] if x.review_percent is not None and x.review_count is not None),prev)
                primary=replace(primary,aaa=curated(primary,self.cfg) or prev.aaa,
                    review_percent=rating.review_percent,review_count=rating.review_count,
                    wishlist=any(x.wishlist for x in grouped[key]), low=prev.low,low_scope=prev.low_scope,
                    observed_low=prev.observed_low,comparison=pair,comparison_checked=True)
                result.append(primary)
            else:
                # Prefer newer official same-store quote when an aggregator
                # alerted a different price, while retaining matching metadata.
                fresh=o
                if own and (own.price,own.currency,own.discount)!=(o.price,o.currency,o.discount) and own.discount>=self.cfg["min_discount"]:
                    fresh=replace(own,wishlist=o.wishlist,aaa=o.aaa,review_count=o.review_count,review_percent=o.review_percent)
                result.append(replace(fresh,comparison_checked=True))
        print(f"So sánh Steam/Epic: {len(self.pairs)} cặp giá xác minh | {self.lookups} lượt tìm bổ sung | {self.errors} lỗi nguồn.",flush=True)
        return result,self.pairs

def attach_known(offers,pairs):
    """Daily digest: only reuse a pair verified in the SAME run and for the
    SAME price as the freshly rechecked Steam candidate."""
    result=[]
    for o in offers:
        pair=pairs.get(edition_key(o.title))
        quote=(pair.steam if store_key(o.store)=="steam" else pair.epic) if pair else None
        if quote and (quote.price,quote.currency,quote.discount)==(o.price,o.currency,o.discount):
            result.append(replace(o,comparison=pair,comparison_checked=True))
        else:
            result.append(replace(o,comparison_checked=True))
    return result
