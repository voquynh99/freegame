from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from gameradar.core import Offer, read_json, validate_config
from gameradar.epic import epic_offer, epic_scan
from gameradar.focus import apply_v4_defaults,validate_focus,eligible_sale,rotate_aaa
from gameradar.freebies import detail_deadline,collapse_free
from gameradar.steam_promotions import offers_from_browse,steam_browse_promotions
from gameradar.runner import sale_qualifies,select_offers,collect
from gameradar.state import State
from gameradar.notify import render

ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2027,1,1,12,tzinfo=timezone.utc)
END=NOW+timedelta(days=2)
def sale(**kw):
    data=dict(uid="steam:101",title="Fixture AAA",store="Steam",kind="sale",source="Steam Store Search",
              source_url="https://store.steampowered.com/app/101",url="https://store.steampowered.com/app/101",
              price=Decimal(150000),regular=Decimal(500000),currency="VND",discount=70,
              appid=101,review_percent=90,review_count=6000)
    data.update(kw)
    return Offer(**data)

def epic_row(**kw):
    row=dict(id="offer-test", title="Fixture Game",offerType="BASE_GAME",
       offerMappings=[{"pageSlug":"fixture-game"}],
       price={"totalPrice":{"originalPrice":1999,"discountPrice":0,"currencyCode":"USD","currencyInfo":{"decimals":2}}},
       promotions={"promotionalOffers":[{"promotionalOffers":[{
          "startDate":(NOW-timedelta(days=1)).isoformat(),"endDate":END.isoformat(),
          "discountSetting":{"discountType":"PERCENTAGE","discountPercentage":0}}]}],
          "upcomingPromotionalOffers":[]})
    row.update(kw)
    return row

class FocusTests(TestCase):
    def setUp(self):
        self.cfg=apply_v4_defaults(read_json(ROOT/"tests/fixtures/config.json"))
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=State(Path(self.tmp.name)/"state.json")

    def test_migration_policy(self):
        cfg=validate_config(self.cfg,[])
        validate_focus(cfg)
        self.assertEqual(cfg["min_discount"],70)
        self.assertEqual(cfg["stores"],["Steam","Epic Games Store"])
        self.assertEqual(apply_v4_defaults(dict(self.cfg,min_discount=90))["min_discount"],90)

    def test_strict_70_even_wishlist_and_historical(self):
        for cut in (20,50,69):
            self.assertFalse(sale_qualifies(sale(discount=cut,wishlist=True,low=Decimal(150000),
                                                  observed_low=Decimal(150000)),self.cfg))
        self.assertTrue(sale_qualifies(sale(),self.cfg))
        self.assertFalse(sale_qualifies(sale(review_count=40,review_percent=100,wishlist=True),self.cfg))
        self.assertFalse(sale_qualifies(sale(store="GOG"),self.cfg))
        self.assertFalse(sale_qualifies(sale(price=Decimal(0)),self.cfg))

    def test_curated_or_popular(self):
        self.assertTrue(eligible_sale(sale(appid=1593500,review_count=None,review_percent=None),self.cfg))
        self.assertTrue(eligible_sale(sale(store="Epic Games Store",title="Alan Wake 2",appid=None,
                                           review_count=None,review_percent=None),self.cfg))
        self.assertFalse(eligible_sale(sale(store="Epic Games Store",appid=None),self.cfg))
        self.assertFalse(eligible_sale(sale(review_count=6000,review_percent=79),self.cfg))
        self.assertFalse(eligible_sale(sale(discount=99,regular=None),self.cfg))

    def test_history_recorded_without_alert(self):
        self.assertEqual(select_offers([sale(discount=40)],self.cfg,self.state),[])
        self.assertTrue(self.state.data["observed"])

    def test_epic_confirmed_and_deadline(self):
        o=epic_offer(epic_row(),self.cfg,NOW)
        self.assertEqual((o.store,o.kind,o.expiry,o.price,o.regular),("Epic Games Store","giveaway",END,Decimal(0),Decimal("19.99")))
        self.assertEqual(o.url,"https://store.epicgames.com/en-US/p/fixture-game")
        with mock.patch("gameradar.notify.utcnow",return_value=NOW):
            msg="\n".join(render(o,"Asia/Ho_Chi_Minh"))
        self.assertIn("19:00 03/01/2027",msg)
        self.assertIn("2 ngày 0 giờ",msg)

    def test_epic_no_upcoming_expired_or_dlc(self):
        for row in (epic_row(offerType="DLC"),epic_row(offerType="BUNDLE"),epic_row(promotions=None)):
            self.assertIsNone(epic_offer(row,self.cfg,NOW))
        row=epic_row()
        row["promotions"]["promotionalOffers"][0]["promotionalOffers"][0]["startDate"]=(NOW+timedelta(hours=1)).isoformat()
        self.assertIsNone(epic_offer(row,self.cfg,NOW))
        self.assertIsNone(epic_offer(epic_row(),self.cfg,END))
        row=epic_row()
        row["price"]["totalPrice"]["originalPrice"]=0
        self.assertIsNone(epic_offer(row,self.cfg,NOW))
        row=epic_row()
        row["promotions"]["upcomingPromotionalOffers"]=row["promotions"]["promotionalOffers"]
        row["promotions"]["promotionalOffers"]=[]
        self.assertIsNone(epic_offer(row,self.cfg,NOW))

    @mock.patch("gameradar.epic.request")
    def test_epic_uses_vn(self,req):
        with mock.patch("gameradar.epic.utcnow",return_value=NOW):
            req.return_value={"data":{"Catalog":{"searchStore":{"elements":[epic_row()]}}}}
            self.assertEqual(len(epic_scan(self.cfg)),1)
        self.assertEqual(req.call_args.kwargs["params"]["country"],"VN")
        self.assertEqual(req.call_args.kwargs["params"]["allowCountries"],"VN")

    def test_epic_paid_price(self):
        row=epic_row(title="Alan Wake 2")
        row["price"]["totalPrice"].update(originalPrice=10000,discountPrice=3000)
        o=epic_offer(row,self.cfg,NOW)
        self.assertEqual((o.kind,o.discount,o.price),("sale",70,Decimal(30)))
        self.assertTrue(eligible_sale(o,self.cfg))

    def test_browse_explicit_free_and_trial(self):
        candidate=sale()
        row={"success":1,"appid":101,"best_purchase_option":{"is_free_to_keep":True,"final_price_in_cents":"0",
              "free_to_keep_ends":int(END.timestamp())},
             "free_weekend":{"start_time":int((NOW-timedelta(hours=1)).timestamp()),"end_time":int(END.timestamp())}}
        result=offers_from_browse(row,candidate,NOW)
        self.assertEqual({(o.kind,o.expiry) for o in result},{("giveaway",END),("weekend",END)})
        self.assertEqual(offers_from_browse(row,candidate,END),[])
        row["best_purchase_option"]["is_free_to_keep"]=False
        self.assertEqual([o.kind for o in offers_from_browse(row,candidate,NOW)],["weekend"])

    @mock.patch("gameradar.steam_promotions.request")
    def test_browse_batches_and_uses_vn(self,request):
        request.return_value={"response":{"store_items":[]}}
        a,w=steam_browse_promotions([sale(),sale(appid=102),sale()],self.cfg)
        self.assertEqual((a,w),([],[]))
        import json
        q=json.loads(request.call_args.kwargs["params"]["input_json"])
        self.assertEqual(q["context"]["country_code"],"VN")
        self.assertEqual(len(q["ids"]),2)

    def test_html_timer_only_claim(self):
        o=sale(kind="zero",discount=100,price=Decimal(0))
        html=f'<div id="game_area_purchase"><div class="game_area_purchase_game"><p>Free to keep when you get it before Jan 3</p><script>InitDailyDealTimer( $DiscountCountdown, {int(END.timestamp())} );</script></div><div id="game_area_description">'
        known=detail_deadline(html,o,NOW)
        self.assertEqual((known.kind,known.expiry),("giveaway",END))
        trial=html.replace("Free to keep when you get it before Jan 3","Play for free! Free Weekend – 2 days remaining")
        self.assertIsNone(detail_deadline(trial,replace(o,kind="weekend"),NOW).expiry)
        old_news=html.replace('id="game_area_purchase"','id="game_area_description"')
        self.assertEqual(detail_deadline(old_news,o,NOW).kind,"zero")

    def test_unknown_and_dedup(self):
        o=sale(kind="zero",discount=100,price=Decimal(0),title="Fixture Game")
        gp=replace(o,kind="giveaway",title="Fixture Game (Steam) Giveaway",source="GamerPower",appid=None,
                   price=None,regular=None,currency="",expiry_raw="2027-01-03 17:00:00")
        official=replace(o,kind="giveaway",source="Steam Store Browse",expiry=END)
        trial=replace(o,kind="weekend")
        result=collapse_free([o,gp,official,trial])
        self.assertEqual(len(result),2)
        claim=next(x for x in result if x.kind=="giveaway")
        self.assertEqual(claim.source,"Steam Store Browse")
        self.assertEqual(claim.expiry,END)
        self.assertIn("chưa công bố","\n".join(render(o,"Asia/Ho_Chi_Minh")))

    def test_rotation(self):
        first=rotate_aaa(self.cfg,self.state)
        second=rotate_aaa(self.cfg,self.state)
        self.assertEqual(len(first),6)
        self.assertFalse(set(first)&set(second))

    @mock.patch("gameradar.runner.scan_catalog",return_value=mock.Mock(offers=[],warnings=[],full_this_run=False))
    @mock.patch("gameradar.runner.enrich_steam_free",side_effect=lambda offers,cfg:offers)
    @mock.patch("gameradar.runner.steam_browse_promotions",return_value=([],[]))
    @mock.patch("gameradar.runner.steam_scan",return_value=([],[]))
    @mock.patch("gameradar.runner.steam_search_scan",return_value=([],[]))
    @mock.patch("gameradar.runner.steam_free_scan",return_value=([],[]))
    @mock.patch("gameradar.runner.gamerpower")
    @mock.patch("gameradar.runner.epic_scan")
    @mock.patch.dict("os.environ",{},clear=True)
    def test_collect_epic_preferred_and_gp_steam(self,epic,gp,*rest):
        future=datetime.now(timezone.utc)+timedelta(days=2)
        e=replace(epic_offer(epic_row(),self.cfg,NOW),expiry=future)
        multi=replace(sale(kind="giveaway"),title="Shared",store="Steam / Epic Games Store",source="GamerPower",
                      expiry=future)
        epic.return_value=[e]
        gp.return_value=[multi]
        offers,w=collect(self.cfg,[],self.state)
        self.assertEqual({o.store for o in offers},{"Steam","Epic Games Store"})
        self.assertEqual(len(offers),2)

    @mock.patch("gameradar.runner.time.sleep")
    def test_focus_cross_source_notification_dedup(self,sleep):
        from gameradar.runner import dispatch
        c=mock.Mock()
        c.identity="channel"
        c.name="Telegram"
        c.kinds={"giveaway","zero"}
        future=datetime.now(timezone.utc)+timedelta(days=3)
        a=sale(kind="giveaway",title="Same Game",price=Decimal(0),source="Steam Store Browse",expiry=future)
        b=replace(a,uid="gp:123",source="GamerPower",appid=None,expiry=None,title="Same Game (Steam) Giveaway")
        self.assertEqual(dispatch([a],[c],self.cfg,self.state),(1,0))
        self.assertEqual(dispatch([b],[c],self.cfg,self.state),(0,0))
        c.send.assert_called_once()
