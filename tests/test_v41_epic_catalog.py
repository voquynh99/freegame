"""Deterministic full-catalog pagination, resume, official price and filters."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,mock
import json

from gameradar.core import read_json
from gameradar.epic import epic_offer
from gameradar.epic_catalog import CatalogSchemaError,CatalogScan,STATE_KEY,catalog_page,scan_catalog
from gameradar.focus import apply_v4_defaults,eligible_sale,validate_focus
from gameradar.http import NetworkError
from gameradar.runner import merge_offers
from gameradar.state import State

ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2027,1,1,0,tzinfo=timezone.utc)
END=NOW+timedelta(days=7)

def row(i,title=None,offer_type="BASE_GAME",final=25000,original=100000,**kwargs):
    r={"id":f"offer-{i}","namespace":"fixture","title":title or f"Fixture Game {i}",
       "offerType":offer_type,"status":"ACTIVE","productSlug":f"game-{i}",
       "urlSlug":"f"*32,"categories":[{"path":"games/edition/base"}],
       "price":{"totalPrice":{"originalPrice":original,"discountPrice":final,
                                "currencyCode":"VND","currencyInfo":{"decimals":0}},
                "lineOffers":[{"appliedRules":[{"endDate":END.isoformat(),"discountSetting":{"discountType":"PERCENTAGE"}}]}]},
       "promotions":None}
    r.update(kwargs)
    return r

def page_response(rows,total):
    return {"data":{"Catalog":{"searchStore":{"elements":rows,"paging":{"count":len(rows),"total":total}}}}}

class CatalogTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=State(Path(self.tmp.name)/"state.json")
        self.cfg=apply_v4_defaults(read_json(ROOT/"tests/fixtures/config.json"))
        self.cfg["epic_sale_scope"]="all"

    def scan(self,cfg=None):
        return scan_catalog(cfg or self.cfg,self.state,sleeper=lambda _:None)

    @mock.patch("gameradar.epic_catalog.request")
    def test_public_vn_query_and_full_offset(self,req):
        req.return_value=page_response([row(42)],3000)
        rows,total=catalog_page("VN",80)
        self.assertEqual((len(rows),total),(1,3000))
        self.assertEqual(req.call_args.args[0],"https://store.epicgames.com/graphql")
        params=req.call_args.kwargs["params"]
        v=json.loads(params["variables"])
        self.assertEqual(v,{"country":"VN","locale":"en-US","category":"games","start":80,"count":40,"onSale":True})
        self.assertIn("allowCountries:$country",params["query"])
        self.assertNotIn("Authorization",req.call_args.kwargs.get("headers",{}))

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_more_than_60_and_full_pagination(self,fetch):
        n=3073
        def get(country,start,**kw):
            return [row(i) for i in range(start,min(start+40,n))],n
        fetch.side_effect=get
        with mock.patch("gameradar.epic.utcnow",return_value=NOW), mock.patch("gameradar.core.utcnow",return_value=NOW):
            result=self.scan()
        self.assertEqual((result.rows,result.total,result.pages,result.next_offset),(n,n,77,0))
        self.assertEqual(len(result.offers),n)
        self.assertTrue(result.complete and result.full_this_run)
        self.assertEqual(fetch.call_args_list[-1].args,("VN",3040))
        self.assertEqual(self.state.data[STATE_KEY]["next_offset"],0)

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_page_limit_checkpoint_then_resume(self,fetch):
        fetch.side_effect=lambda country,start,**kw: ([row(i) for i in range(start,min(start+40,93))],93)
        first=self.scan(dict(self.cfg,epic_catalog_page_limit=1))
        self.assertEqual((first.rows,first.next_offset,first.complete),(40,40,False))
        self.state.save()
        self.state=State(self.state.path)
        final=self.scan()
        self.assertEqual((final.start,final.rows,final.next_offset,final.complete),(40,53,0,True))
        self.assertFalse(final.full_this_run)

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_network_failure_does_not_skip_page(self,fetch):
        fetch.side_effect=[([row(i) for i in range(40)],100),NetworkError("HTTP 429")]
        result=self.scan()
        self.assertEqual((result.rows,result.next_offset,result.complete),(40,40,False))
        self.assertIn("429"," ".join(result.warnings))
        fetch.side_effect=lambda c,s,**kw: ([row(i) for i in range(s,min(s+40,100))],100)
        result=self.scan()
        self.assertEqual((result.start,result.rows,result.complete),(40,60,True))

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_schema_fallback_retains_paging(self,fetch):
        fetch.side_effect=[CatalogSchemaError("schema"),([row(1)],2),([row(2)],2)]
        result=self.scan()
        self.assertTrue(result.complete)
        self.assertEqual(result.rows,2)
        self.assertTrue(fetch.call_args_list[1].kwargs["lean"])
        self.assertTrue(fetch.call_args_list[2].kwargs["lean"])

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_duplicate_page_detection(self,fetch):
        fetch.return_value=([row(i) for i in range(40)],100)
        result=self.scan()
        self.assertEqual((result.pages,result.rows,result.complete,result.next_offset),(1,40,False,40))
        self.assertIn("trùng"," ".join(result.warnings))

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_empty_page_in_middle_is_not_complete(self,fetch):
        fetch.side_effect=[([row(i) for i in range(40)],100),([],100)]
        result=self.scan()
        self.assertEqual((result.rows,result.next_offset,result.complete),(40,40,False))

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_empty_store_is_complete(self,fetch):
        fetch.return_value=([],0)
        result=self.scan()
        self.assertTrue(result.complete)
        self.assertEqual(result.rows,0)

    @mock.patch("gameradar.epic_catalog.catalog_page")
    def test_time_limit_preserves_cursor(self,fetch):
        fetch.return_value=([row(i) for i in range(40)],100)
        clock=mock.Mock(side_effect=[0,999])
        result=scan_catalog(self.cfg,self.state,clock=clock,sleeper=lambda _:None)
        self.assertEqual((result.rows,result.next_offset,result.complete),(40,40,False))
        fetch.assert_called_once()

    def test_coin_and_edition_dlc_filters(self):
        base=epic_offer(row(1,title="Alan Wake 2",final=30000),self.cfg,NOW,catalog=True)
        edition=epic_offer(row(2,title="Alan Wake 2 Deluxe Edition",offer_type="EDITION"),self.cfg,NOW,catalog=True)
        self.assertEqual((base.price,base.regular,base.discount,base.currency,base.expiry),
                         (Decimal(30000),Decimal(100000),70,"VND",END))
        self.assertIsNotNone(edition)
        for kind in ("DLC","ADD_ON","BUNDLE","VIRTUAL_CURRENCY"):
            self.assertIsNone(epic_offer(row(3,offer_type=kind),self.cfg,NOW,catalog=True))
        self.assertIsNone(epic_offer(row(4,status="INACTIVE"),self.cfg,NOW,catalog=True))

    def test_free_catalog_uncertain_ownership_and_f2p(self):
        zero=epic_offer(row(1,final=0),self.cfg,NOW,catalog=True)
        self.assertEqual((zero.kind,zero.expiry,zero.discount),("zero",END,100))
        self.assertIsNone(epic_offer(row(2,final=0,original=0),self.cfg,NOW,catalog=True))
        r=row(3,final=0)
        r["promotions"]={"promotionalOffers":[{"promotionalOffers":[{
            "startDate":(NOW-timedelta(hours=2)).isoformat(),"endDate":END.isoformat(),
            "discountSetting":{"discountType":"PERCENTAGE","discountPercentage":0}}]}]}
        free=epic_offer(r,self.cfg,NOW,catalog=True)
        self.assertEqual((free.kind,free.expiry),("giveaway",END))

    def test_link_fallback_for_opaque_urlslug(self):
        r=row(1,productSlug=None)
        self.assertIn("/browse?q=",epic_offer(r,self.cfg,NOW,catalog=True).url)
        r["offerMappings"]=[{"pageSlug":"actual-game","pageType":"productHome"}]
        self.assertTrue(epic_offer(r,self.cfg,NOW,catalog=True).url.endswith("/p/actual-game"))

    def test_scope_hot_default_all_optional_and_70_floor(self):
        hot=dict(self.cfg,epic_sale_scope="hot")
        a=epic_offer(row(1,title="Alan Wake 2™ Deluxe Edition"),hot,NOW,catalog=True)
        b=epic_offer(row(2,title="Unknown Game"),hot,NOW,catalog=True)
        c=epic_offer(row(3,title="Alan Wake 2",final=31000),hot,NOW,catalog=True)
        with mock.patch("gameradar.core.utcnow",return_value=NOW):
            self.assertTrue(eligible_sale(a,hot))
            self.assertFalse(eligible_sale(b,hot))
            self.assertTrue(eligible_sale(b,self.cfg))
            self.assertFalse(eligible_sale(c,self.cfg))
        with self.assertRaises(ValueError):
            validate_focus(dict(self.cfg,epic_sale_scope="whatever"))

    def test_direct_store_price_wins_over_stale_itad(self):
        official=epic_offer(row(1,title="Alan Wake 2"),self.cfg,NOW,catalog=True)
        stale=replace(official,source="IsThereAnyDeal",price=Decimal("20000"),discount=80)
        self.assertEqual(merge_offers([official,stale])[0].price,official.price)
        self.assertEqual(merge_offers([stale,official])[0].source,"Epic Games Store")

    def test_expired_discount_rule_rejected(self):
        r=row(1,final=0)
        r["price"]["lineOffers"][0]["appliedRules"][0]["endDate"]=(NOW-timedelta(seconds=1)).isoformat()
        self.assertIsNone(epic_offer(r,self.cfg,NOW,catalog=True))

    @mock.patch("gameradar.runner.scan_catalog")
    def test_epic_check_is_read_only_and_starts_from_zero(self,scan):
        from gameradar.runner import main
        self.state.data[STATE_KEY]={"country":"VN","next_offset":120}
        self.state.save()
        initial=self.state.path.read_bytes()
        def run(cfg,state):
            self.assertNotIn(STATE_KEY,state.data)
            state.data[STATE_KEY]={"country":"VN","next_offset":0}
            return CatalogScan([],1,0,0,0,0,True,[],0)
        scan.side_effect=run
        result=main(["--epic-check","--config",str(ROOT/"tests/fixtures/config.json"),
                     "--wishlist",str(ROOT/"tests/fixtures/wishlist.json"),"--state",str(self.state.path)])
        self.assertEqual(result,0)
        self.assertEqual(self.state.path.read_bytes(),initial)
