"""Full, paginated scan of the public Epic storefront's currently discounted game catalog.

The storefront's GraphQL interface is unofficial; offsets, totals and errors
are checked, no credentials or paid API needed. A partial job resumes next run.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from .core import key_for, utcnow
from .epic import epic_offer
from .http import NetworkError, request

ENDPOINT = "https://store.epicgames.com/graphql"
PAGE_SIZE = 40  # The storefront caps larger requests to 40.
STATE_KEY = "epic_catalog_v1"
CATEGORY = "games"
QUERY_HEAD = """query GameRadarCatalog($country:String!,$count:Int,$start:Int,$category:String,$locale:String,$onSale:Boolean){
Catalog{searchStore(country:$country,allowCountries:$country,locale:$locale,category:$category,
count:$count,start:$start,onSale:$onSale,sortBy:"title",sortDir:"ASC",comingSoon:false){
paging{count total}
elements{id namespace title offerType status categories{path} productSlug urlSlug
"""
RICH_FIELDS = """catalogNs{mappings(pageType:"productHome"){pageSlug pageType}} offerMappings{pageSlug pageType}
keyImages{type url}
price(country:$country){totalPrice{originalPrice discountPrice currencyCode currencyInfo{decimals}}
lineOffers{appliedRules{id endDate discountSetting{discountType}}}}
promotions(category:$category){promotionalOffers{promotionalOffers{startDate endDate discountSetting{discountType discountPercentage}}}}
"""
LEAN_FIELDS = """keyImages{type url}
price(country:$country){totalPrice{originalPrice discountPrice currencyCode currencyInfo{decimals}}}
"""
QUERY = QUERY_HEAD + RICH_FIELDS + "}}}}"
LEAN_QUERY = QUERY_HEAD + LEAN_FIELDS + "}}}}"

class CatalogSchemaError(NetworkError):
    pass

@dataclass
class CatalogScan:
    offers: list
    pages: int
    rows: int
    total: int | None
    start: int
    next_offset: int
    complete: bool
    warnings: list[str]
    eligible: int
    # A complete scan that started at offset 0 covers the entire result set
    # in this process (rather than completing a cycle started earlier).
    @property
    def full_this_run(self):
        return self.complete and self.start == 0

def catalog_page(country, start, *, lean=False):
    variables = {"country": country, "locale": "en-US", "category": CATEGORY,
                 "start": start, "count": PAGE_SIZE, "onSale": True}
    response = request(ENDPOINT, params={"operationName":"GameRadarCatalog",
                       "query": LEAN_QUERY if lean else QUERY,
                       "variables":json.dumps(variables,separators=(",",":"))}, retries=1)
    if not isinstance(response,dict) or response.get("errors"):
        raise CatalogSchemaError("GraphQL trả lỗi hoặc schema thay đổi")
    try:
        result=response["data"]["Catalog"]["searchStore"]
        rows=result["elements"]
        paging=result["paging"]
        count,total=paging["count"],paging["total"]
        if (not isinstance(rows,list) or type(total) is not int or total<0
                or type(count) is not int or not 0<=count<=PAGE_SIZE
                or len(rows)>PAGE_SIZE or len(rows)>count):
            raise TypeError
        if any(not isinstance(r,dict) or not r.get("id") for r in rows):
            raise TypeError
    except (KeyError,TypeError,AttributeError):
        raise CatalogSchemaError("Thiếu danh sách hoặc thông tin phân trang")
    return rows,total

def scan_catalog(cfg,state, *, clock=time.monotonic, sleeper=time.sleep):
    """Scan all page offsets until the server's total is reached.

    No fixed listing limit by default. The time guard prevents running into
    GitHub's job timeout. Keep a cursor for failed/unfinished pages. Do not
    cache old prices for later alerts: only rows actually read in this run.
    """
    checkpoint=state.data.get(STATE_KEY,{})
    if not isinstance(checkpoint,dict) or checkpoint.get("country")!=cfg["country"]:
        checkpoint={}
    offset=checkpoint.get("next_offset",0)
    if type(offset) is not int or offset<0:
        offset=0
        checkpoint={}
    start=offset
    total=None
    pages=processed=qualified=0
    offers={}
    warnings=[]
    seen_pages=set()
    last_page=checkpoint.get("last_page") if offset else None
    if last_page:
        seen_pages.add(last_page)
    complete=False
    lean=False
    begin=clock()
    budget=cfg.get("epic_catalog_seconds",480)
    max_pages=cfg.get("epic_catalog_page_limit",0)
    while True:
        if pages and (clock()-begin>=budget or (max_pages and pages>=max_pages)):
            warnings.append("Epic chưa hết danh mục trong ngân sách lượt này; sẽ tiếp tục từ vị trí "+str(offset)+".")
            break
        try:
            try:
                rows,total=catalog_page(cfg["country"],offset,lean=lean)
            except CatalogSchemaError:
                if lean:
                    raise
                # Optional storefront fields can change; use a smaller,
                # still paginated price query rather than assume a partial list.
                lean=True
                warnings.append("Epic thay đổi trường mở rộng; dùng truy vấn giá tối giản.")
                rows,total=catalog_page(cfg["country"],offset,lean=True)
        except (NetworkError,ValueError,TypeError,KeyError,AttributeError) as err:
            warnings.append(f"Epic lỗi khi đọc vị trí {offset}: {err if isinstance(err,NetworkError) else 'dữ liệu không hợp lệ'}. Sẽ thử lại từ vị trí này.")
            break
        if not rows and offset<total:
            warnings.append(f"Epic trả trang rỗng bất thường ở vị trí {offset}/{total}; giữ con trỏ để thử lại.")
            break
        if not rows and offset>total:
            # Catalog shrank in the middle of a previous cycle.
            warnings.append("Epic đã thay đổi số lượng deal; bắt đầu lại từ trang đầu ở lượt sau.")
            offset=0
            break
        if rows:
            fingerprint=key_for(*sorted(f"{r.get('namespace','')}:{r['id']}" for r in rows))
            if fingerprint in seen_pages:
                warnings.append("Epic trả lại trang trùng; dừng để tránh vòng lặp và giữ con trỏ chưa quét.")
                break
            seen_pages.add(fingerprint)
            last_page=fingerprint
        pages+=1
        processed+=len(rows)
        for row in rows:
            try:
                offer=epic_offer(row,cfg,catalog=True)
            except (AttributeError,TypeError,ValueError,KeyError):
                continue
            if offer is not None:
                offers[(row.get("namespace",""),row["id"])]=offer
        offset+=len(rows)
        if offset>=total:
            complete=True
            offset=0
            last_page=None
            break
        # Polite, sequential requests: no parallel crawling or bypassing limits.
        sleeper(0.20)
    state.data[STATE_KEY]={"country":cfg["country"],"next_offset":offset,
                         "last_page":last_page if offset else None,
                         "total":total if total is not None else checkpoint.get("total"),
                         "last_complete":utcnow().isoformat() if complete else checkpoint.get("last_complete"),
                         "updated_at":utcnow().isoformat()}
    from .focus import eligible_sale
    qualified=sum(eligible_sale(o,cfg) for o in offers.values())
    label="HOÀN TẤT vòng quét" if complete else "CHƯA HOÀN TẤT"
    print(f"Epic Catalog: {label} | vị trí bắt đầu {start} | {pages} trang / {processed} mục | "
          f"tổng API {total if total is not None else 'chưa rõ'} | {len(offers)} game giảm giá/free hợp lệ | "
          f"{qualified} sale đạt bộ lọc | vị trí tiếp theo {offset}.",flush=True)
    return CatalogScan(list(offers.values()),pages,processed,total,start,offset,complete,warnings,qualified)
