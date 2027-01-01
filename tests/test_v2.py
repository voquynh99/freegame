from __future__ import annotations
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from gameradar.core import Offer, apply_v2_defaults, read_json, validate_config
from gameradar.http import NetworkError
from gameradar.steam_search import parse_search_page, steam_search_scan, fetch_page, vnd_price
from gameradar.runner import merge_offers, select_offers, dispatch, sale_filter
from gameradar.state import State
from gameradar.notify import destinations, render

ROOT = Path(__file__).resolve().parents[1]

def row(appid=101, title="Example &amp; Game", final="100.000₫", regular="500.000₫",
        raw="10000000", cut=80, review="Very Positive&lt;br&gt;91% of the 1,234 user reviews for this game are positive.",
        link_type="app", itemkey=None):
    itemkey = itemkey or f"App_{appid}"
    return f'''
<a href="https://store.steampowered.com/{link_type}/{appid}/Example/" data-ds-appid="{appid}" data-ds-itemkey="{itemkey}" class="search_result_row">
<div class="search_capsule"><img src="https://cdn.example.org/example.jpg"></div>
<span class="title">{title}</span>
<div><span class="search_review_summary positive" data-tooltip-html="{review}"></span></div>
<div class="discount_block search_discount_block" data-price-final="{raw}" data-bundlediscount="0" data-discount="{cut}">
<div class="discount_pct">-{cut}%</div>
<div class="discount_prices"><div class="discount_original_price">{regular}</div>
<div class="discount_final_price">{final}</div></div></div></a>'''

class V2Tests(TestCase):
    def setUp(self):
        self.cfg = apply_v2_defaults(read_json(ROOT / "tests/fixtures/config.json"))
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = State(Path(self.tmp.name) / "state.json")
        self.sale = parse_search_page(row(), self.cfg)[0][0]

    def test_migration_keeps_custom_threshold_and_defaults(self):
        cfg = apply_v2_defaults({"min_discount":70,"max_sales_per_run":8})
        self.assertEqual((cfg["min_discount"],cfg["max_sales_per_run"],cfg["steam_search_pages"]),(50,20,20))
        custom = apply_v2_defaults({"min_discount":90,"max_sales_per_run":3})
        self.assertEqual((custom["min_discount"],custom["max_sales_per_run"]),(90,3))
        explicit = apply_v2_defaults({"min_discount":70,"steam_search_pages":10})
        self.assertEqual(explicit["min_discount"],70)

    def test_parse_many_rows_price_rating(self):
        offers, n = parse_search_page(row()+row(102), self.cfg)
        self.assertEqual(n,2)
        self.assertEqual(len(offers),2)
        self.assertEqual(offers[0].title,"Example & Game")
        self.assertEqual(offers[0].price, Decimal(100000))
        self.assertEqual(offers[0].regular,Decimal(500000))
        self.assertEqual((offers[0].review_percent,offers[0].review_count),(91,1234))

    def test_reject_non_vnd_wrong_raw_and_bundle(self):
        offers, n = parse_search_page(row(final="$1.99")+row(raw="1")+row(link_type="sub",itemkey="Sub_101"),self.cfg)
        self.assertEqual(n,3)
        self.assertEqual(offers,[])

    def test_free_to_keep_not_claimed(self):
        offer = parse_search_page(row(final="Free",cut=100,raw="0"),self.cfg)[0][0]
        self.assertEqual(offer.kind,"zero")
        self.assertIn("KIỂM TRA",render(offer,self.cfg["timezone"])[0])
        self.assertEqual(parse_search_page(row(final="Free",cut=0,raw="0"),self.cfg)[0],[])

    def test_prices_reject_decimal_usd(self):
        self.assertEqual(vnd_price("2.099.000 ₫"),Decimal(2099000))
        self.assertIsNone(vnd_price("2.99 USD"))
        self.assertIsNone(vnd_price("1.50₫"))

    @mock.patch("gameradar.steam_search.request")
    def test_fetch_page_checks_offset(self, request):
        request.return_value = {"success":1,"results_html":row(),"total_count":502,"start":50}
        offers,total,rows = fetch_page(1,self.cfg)
        self.assertEqual((len(offers),total,rows),(1,502,1))
        with self.assertRaises(NetworkError):
            fetch_page(2,self.cfg)

    @mock.patch("gameradar.steam_search.time.sleep")
    @mock.patch("gameradar.steam_search.fetch_page")
    def test_cursor_rotation_and_first_page(self, fetch, sleep):
        def sample(page,cfg):
            return [replace(self.sale,appid=100+page)], 500, 50
        fetch.side_effect=sample
        cfg=dict(self.cfg,steam_search_pages=4)
        a,w=steam_search_scan(cfg,[],self.state)
        self.assertEqual(len(a),4)
        self.assertFalse(w)
        self.assertEqual(self.state.data["steam_search"]["next_page"],4)
        fetch.reset_mock()
        steam_search_scan(cfg,[],self.state)
        self.assertEqual([c.args[0] for c in fetch.call_args_list],[0,4,5,6])
        self.assertEqual(self.state.data["steam_search"]["next_page"],7)

    @mock.patch("gameradar.steam_search.time.sleep")
    @mock.patch("gameradar.steam_search.fetch_page")
    def test_cursor_stops_on_failure(self, fetch, sleep):
        fetch.side_effect=[([self.sale],500,50),NetworkError("429")]
        offers,w=steam_search_scan(dict(self.cfg,steam_search_pages=5),[],self.state)
        self.assertEqual(len(offers),1)
        self.assertTrue(w)
        self.assertEqual(self.state.data["steam_search"]["next_page"],1)

    def test_review_and_aaa_filters(self):
        self.assertFalse(sale_filter(self.sale,dict(self.cfg,steam_min_review_percent=95)))
        self.assertTrue(sale_filter(self.sale,dict(self.cfg,steam_min_review_percent=90,steam_min_review_count=1000)))
        self.assertFalse(sale_filter(self.sale,dict(self.cfg,steam_aaa_only=True)))
        self.assertTrue(sale_filter(self.sale,dict(self.cfg,steam_aaa_only=True,steam_aaa_appids=[101])))
        self.assertFalse(sale_filter(replace(self.sale,review_percent=None),dict(self.cfg,steam_min_review_percent=1)))

    def test_wishlist_overrides_review_filter(self):
        cfg=dict(self.cfg,steam_min_review_percent=100)
        self.assertEqual(select_offers([self.sale],cfg,self.state),[])
        self.assertEqual(len(select_offers([replace(self.sale,wishlist=True)],cfg,self.state)),1)

    def test_local_history_and_drop(self):
        cfg=dict(self.cfg,min_discount=95)
        self.assertEqual(select_offers([self.sale],cfg,self.state),[])
        self.assertEqual(select_offers([self.sale],cfg,self.state),[])
        discounted=replace(self.sale,price=Decimal(75000),discount=85)
        alerts=select_offers([discounted],cfg,self.state)
        self.assertEqual(len(alerts),1)
        self.assertEqual(alerts[0].observed_low,Decimal(75000))
        item=self.state.data["observed"][self.sale.identity]
        self.assertEqual(len(item["changes"]),2)
        self.assertEqual(item["price"],"75000")
        select_offers([discounted],cfg,self.state)
        self.assertEqual(len(item["changes"]),2)

    def test_dry_run_history_read_only(self):
        old=dict(self.state.data["observed"])
        select_offers([self.sale],self.cfg,self.state,update=False)
        self.assertEqual(self.state.data["observed"],old)

    def test_merge_reviews_with_detail(self):
        direct=replace(self.sale,title="Different title",source="Steam Store",review_count=None,review_percent=None,wishlist=True)
        a=merge_offers([direct,self.sale])
        self.assertEqual(len(a),1)
        self.assertEqual(a[0].review_percent,91)
        self.assertTrue(a[0].wishlist)

    @mock.patch.dict("os.environ",{"TELEGRAM_BOT_TOKEN":"123:fake","TELEGRAM_CHAT_ID":"-100","TELEGRAM_FREE_CHAT_ID":"-200","DISCORD_WEBHOOK_URL":"https://discord.com/api/webhooks/123/fake"},clear=True)
    def test_routes(self):
        x,w=destinations()
        self.assertFalse(w)
        self.assertEqual(len(x),3)
        self.assertEqual(x[0].kinds,{"sale"})
        self.assertEqual(x[1].kinds,{"giveaway","weekend","zero"})
        self.assertEqual(x[2].kinds,{"sale","giveaway","weekend","zero"})

    @mock.patch("gameradar.runner.time.sleep")
    def test_dispatch_routes(self,sleep):
        c=mock.Mock()
        c.identity="sale-only"
        c.name="Telegram"
        c.kinds={"sale"}
        free=replace(self.sale,kind="zero",price=Decimal(0))
        delivered,fail=dispatch([free,self.sale],[c],self.cfg,self.state)
        self.assertEqual((delivered,fail),(1,0))
        c.send.assert_called_once()
        self.assertEqual(c.send.call_args.args[0].kind,"sale")

    def test_history_csv_export(self):
        self.state.observe(self.sale)
        path=Path(self.tmp.name)/"prices.csv"
        self.state.export_history(path)
        data=path.read_text(encoding="utf-8-sig")
        self.assertIn("lowest_observed", data)
        self.assertIn("Example & Game",data)
        self.assertIn("100000",data)
        with self.assertRaises(ValueError):
            self.state.export_history(self.state.path)
