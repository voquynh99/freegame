from __future__ import annotations
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from gameradar.core import Offer, apply_v3_defaults, read_json, validate_config
from gameradar.state import State
from gameradar.smart import deal_score, score_parts, steamdb_url
from gameradar.notify import Destination, render, render_batch, utf16_len
from gameradar.runner import dispatch, sale_qualifies, send_daily
from gameradar.daily import day_key, due, refresh_shortlist, build_digest, digest_signature
from gameradar.http import NetworkError

ROOT = Path(__file__).resolve().parents[1]
TODAY=datetime(2027,1,1,13,7,tzinfo=timezone.utc) # 20:07 Vietnam
BEFORE=datetime(2027,1,1,12,59,tzinfo=timezone.utc)

def game(id=101,price=100000,discount=80,**kwargs):
    data=dict(uid=f"steam:{id}", title=f"Game {id}", store="Steam",kind="sale",source="Steam Store Search",
              source_url=f"https://store.steampowered.com/app/{id}/", url=f"https://store.steampowered.com/app/{id}/",
              price=Decimal(price),regular=Decimal(500000),currency="VND",discount=discount,
              image="https://cdn.example.org/banner.jpg",appid=id,review_percent=93,review_count=12345)
    data.update(kwargs)
    return Offer(**data)

class V3Tests(TestCase):
    def setUp(self):
        self.cfg=apply_v3_defaults(read_json(ROOT/"tests/fixtures/config.json"))
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=State(Path(self.tmp.name)/"state.json")
        self.o=game()
        self.ch=mock.Mock()
        self.ch.identity="newchannel"
        self.ch.name="Telegram"
        self.ch.kinds={"sale","giveaway","zero","weekend"}

    def test_migration_and_validation(self):
        cfg=validate_config(read_json(ROOT/"tests/fixtures/config.json"),read_json(ROOT/"tests/fixtures/wishlist.json"))
        self.assertEqual((cfg["steam_search_pages"],cfg["sale_batch_size"],cfg["daily_top_hour"]),(20,5,20))
        self.assertEqual(cfg["min_discount"],50)
        with self.assertRaises(ValueError):
            validate_config(dict(cfg,sale_batch_size=11),[])
        with self.assertRaises(ValueError):
            validate_config(dict(cfg,daily_top_hour=24),[])

    def test_score_bounded_and_explainable(self):
        o=game(1,price=50000,discount=100,review_percent=100,review_count=100000,
               observed_low=Decimal(50000))
        self.assertEqual(deal_score(o),100)
        self.assertEqual(deal_score(o),sum(score_parts(o).values()))
        self.assertLess(deal_score(replace(o,review_percent=None,review_count=None,observed_low=None)),100)
        self.assertIsNone(deal_score(replace(o,kind="giveaway",price=None)))

    def test_score_monotonic(self):
        self.assertGreater(deal_score(replace(self.o,discount=90)),deal_score(replace(self.o,discount=50)))
        self.assertGreater(deal_score(replace(self.o,review_count=200000)),deal_score(replace(self.o,review_count=10)))
        self.assertGreater(deal_score(replace(self.o,observed_low=self.o.price)),deal_score(self.o))

    def test_steamdb_only_known_steam_id(self):
        self.assertEqual(steamdb_url(self.o),"https://steamdb.info/app/101/")
        self.assertFalse(steamdb_url(replace(self.o,appid=None)))
        self.assertFalse(steamdb_url(replace(self.o,store="GOG")))

    @mock.patch("gameradar.runner.time.sleep")
    def test_group_20_games_into_four_and_mark_each(self,sleep):
        cfg=dict(self.cfg,max_sales_per_run=20,max_featured_sales_per_run=0)
        offers=[game(i) for i in range(1,24)]
        count,failed=dispatch(offers,[self.ch],cfg,self.state)
        self.assertEqual((count,failed),(20,0))
        self.assertEqual(self.ch.send_batch.call_count,4)
        self.assertEqual(self.ch.send.call_count,0)
        self.assertTrue(all(len(c.args[0])==5 for c in self.ch.send_batch.call_args_list))
        self.assertTrue(all(self.state.seen(self.ch.identity,o.signature,30) for o in offers[:20]))
        self.assertFalse(self.state.seen(self.ch.identity,offers[20].signature,30))
        self.ch.reset_mock()
        dispatch(offers[:20],[self.ch],cfg,self.state)
        self.ch.send.assert_not_called()
        self.ch.send_batch.assert_not_called()

    @mock.patch("gameradar.runner.time.sleep")
    def test_featured_and_free_still_single(self,sleep):
        cfg=dict(self.cfg,max_featured_sales_per_run=1,smart_high_score=100,sale_batch_size=5)
        offers=[replace(game(1),wishlist=True),replace(game(2),kind="zero",price=Decimal(0)),
                game(3),game(4)]
        self.assertEqual(dispatch(offers,[self.ch],cfg,self.state),(4,0))
        self.assertEqual(self.ch.send.call_count,2)
        self.assertEqual(self.ch.send_batch.call_count,1)

    @mock.patch("gameradar.runner.time.sleep")
    def test_partial_failure_no_mark_for_failed_batch(self,sleep):
        cfg=dict(self.cfg,max_featured_sales_per_run=0,sale_batch_size=2)
        offers=[game(i) for i in range(1,7)]
        self.ch.send_batch.side_effect=[None,NetworkError("HTTP 429")]
        failed=set()
        self.assertEqual(dispatch(offers,[self.ch],cfg,self.state,failed_channels=failed),(2,1))
        restored=State(self.state.path)
        self.assertTrue(restored.seen(self.ch.identity,offers[0].signature,30))
        self.assertFalse(restored.seen(self.ch.identity,offers[2].signature,30))
        self.assertIn(self.ch.identity,failed)

    @mock.patch("gameradar.notify.request")
    def test_telegram_photo_and_buttons(self,req):
        req.return_value={"ok":True}
        d=Destination("Telegram","test-token","-100")
        d.send(self.o,self.cfg["timezone"])
        self.assertTrue(req.call_args.args[0].endswith("/sendPhoto"))
        payload=req.call_args.kwargs["payload"]
        self.assertEqual(payload["photo"],self.o.image)
        self.assertIn("Điểm ưu đãi",payload["caption"])
        self.assertEqual(payload["reply_markup"]["inline_keyboard"][0][1]["url"],steamdb_url(self.o))

    @mock.patch("gameradar.notify.request")
    def test_telegram_photo_reject_fallback(self,req):
        req.side_effect=[NetworkError("HTTP 400"),{"ok":True}]
        Destination("Telegram","test-token","-100").send(self.o,self.cfg["timezone"])
        self.assertEqual(req.call_count,2)
        self.assertTrue(req.call_args_list[1].args[0].endswith("/sendMessage"))

    @mock.patch("gameradar.notify.request")
    def test_telegram_timeout_does_not_double_send(self,req):
        req.side_effect=NetworkError("Kết nối không hợp lệ")
        with self.assertRaises(NetworkError):
            Destination("Telegram","test-token","-100").send(self.o,self.cfg["timezone"])
        self.assertEqual(req.call_count,1)

    @mock.patch("gameradar.notify.request")
    def test_photo_disabled_and_links_disabled(self,req):
        req.return_value={"ok":True}
        d=Destination("Telegram","test-token","-100")
        d.configure(dict(self.cfg,notify_images=False,steamdb_links=False,smart_deals=False))
        d.send(self.o,self.cfg["timezone"])
        self.assertTrue(req.call_args.args[0].endswith("/sendMessage"))
        payload=req.call_args.kwargs["payload"]
        self.assertEqual(len(payload["reply_markup"]["inline_keyboard"][0]),1)
        self.assertNotIn("Điểm ưu đãi",payload["text"])

    @mock.patch("gameradar.notify.request")
    def test_telegram_top10_long_titles_safe_size(self,req):
        req.return_value={"ok":True}
        o=[game(i,title="🎮"*180) for i in range(1,11)]
        d=Destination("Telegram","test-token","-100")
        d.send_batch(o,self.cfg["timezone"],day="2027-01-01")
        payload=req.call_args.kwargs["payload"]
        self.assertTrue(req.call_args.args[0].endswith("/sendMessage"))
        self.assertLessEqual(utf16_len(payload["text"]),4096)
        self.assertEqual(len(payload["reply_markup"]["inline_keyboard"]),10)

    @mock.patch("gameradar.notify.request")
    def test_discord_batch_one_embed(self,req):
        req.return_value={"id":"abc"}
        o=[game(i) for i in range(1,6)]
        d=Destination("Discord","https://discord.com/api/webhooks/123/fake")
        d.send_batch(o,self.cfg["timezone"])
        payload=req.call_args.kwargs["payload"]
        self.assertEqual(req.call_count,1)
        self.assertEqual(len(payload["embeds"][0]["fields"]),5)
        self.assertIn("SteamDB",payload["embeds"][0]["fields"][0]["value"])
        self.assertEqual(payload["embeds"][0]["image"]["url"],o[0].image)
        self.assertEqual(payload["allowed_mentions"],{"parse":[]})

    def test_daily_time_vietnam(self):
        self.assertFalse(due(self.cfg,BEFORE))
        self.assertTrue(due(self.cfg,TODAY))
        self.assertEqual(day_key(self.cfg,TODAY),"2027-01-01")

    def test_daily_day_cache_removes_expired_sale(self):
        current,cache=refresh_shortlist(self.state,[self.o],[self.o],self.cfg,now=TODAY)
        self.assertEqual(len(cache),1)
        # Reobserved as regular price; no eligible sale now.
        o=replace(self.o,discount=0)
        _,cache=refresh_shortlist(self.state,[o],[],self.cfg,now=TODAY)
        self.assertFalse(cache)
        refresh_shortlist(self.state,[self.o],[self.o],self.cfg,now=TODAY)
        later=datetime(2027,1,2,13,7,tzinfo=timezone.utc)
        _,cache=refresh_shortlist(self.state,[],[],self.cfg,now=later)
        self.assertFalse(cache)

    @mock.patch("gameradar.daily.time.sleep")
    @mock.patch("gameradar.daily.steam_detail")
    def test_daily_revalidates_previous_prices(self,detail,sleep):
        _,cache=refresh_shortlist(self.state,[self.o],[self.o],self.cfg,now=TODAY)
        detail.return_value={"type":"game","name":self.o.title,"is_free":False,
            "price_overview":{"currency":"VND","initial":50000000,"final":20000000,
            "final_formatted":"200.000₫","discount_percent":60}}
        top=build_digest(self.state,{},cache,self.cfg,[],sale_qualifies)
        self.assertEqual(len(top),1)
        self.assertEqual(top[0].price,Decimal(200000))
        self.assertEqual(top[0].discount,60)
        detail.return_value={"type":"game","name":self.o.title,"is_free":False,
            "price_overview":{"currency":"VND","initial":50000000,"final":50000000,
            "final_formatted":"500.000₫","discount_percent":0}}
        self.assertEqual(build_digest(self.state,{},cache,self.cfg,[],sale_qualifies),[])
        detail.side_effect=NetworkError("HTTP 429")
        self.assertEqual(build_digest(self.state,{},cache,self.cfg,[],sale_qualifies),[])

    @mock.patch("gameradar.runner.time.sleep")
    @mock.patch("gameradar.runner.due",return_value=True)
    @mock.patch("gameradar.runner.day_key",return_value="2027-01-01")
    def test_daily_once_per_destination(self,day,due_,sleep):
        second=mock.Mock()
        second.identity="second"
        second.name="Discord"
        second.kinds={"sale"}
        free=mock.Mock()
        free.identity="free"
        free.name="Telegram"
        free.kinds={"giveaway"}
        offers=[self.o]
        self.assertEqual(send_daily(self.state,offers,offers,[self.ch,second,free],self.cfg,[]),(2,0))
        self.assertEqual(send_daily(self.state,offers,offers,[self.ch,second,free],self.cfg,[]),(0,0))
        self.ch.send_batch.assert_called_once()
        second.send_batch.assert_called_once()
        free.send_batch.assert_not_called()
        self.assertTrue(self.state.seen(self.ch.identity,digest_signature("2027-01-01"),2))

    @mock.patch("gameradar.runner.time.sleep")
    @mock.patch("gameradar.runner.due",return_value=True)
    @mock.patch("gameradar.runner.day_key",return_value="2027-01-01")
    def test_daily_failure_can_retry(self,day,due_,sleep):
        self.ch.send_batch.side_effect=NetworkError("HTTP 429")
        self.assertEqual(send_daily(self.state,[self.o],[self.o],[self.ch],self.cfg,[]),(0,1))
        self.assertFalse(self.state.seen(self.ch.identity,digest_signature("2027-01-01"),2))
        self.ch.send_batch.side_effect=None
        self.assertEqual(send_daily(self.state,[self.o],[self.o],[self.ch],self.cfg,[]),(1,0))
