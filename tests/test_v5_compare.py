"""Replacement for legacy v0.5 comparison tests; v0.6 single-game profile."""
from dataclasses import replace
from decimal import Decimal
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from gameradar.core import Offer, read_json, utcnow
from gameradar.focus import apply_v6_defaults
from gameradar.runner import select_offers, dispatch, collect, main
from gameradar.notify import Destination, render
from gameradar.state import State
from gameradar.epic import epic_offer
from test_v41_epic_catalog import row

ROOT=Path(__file__).resolve().parents[1]

def deal(store="Steam",title="Cyberpunk 2077",discount=70,**kw):
    steam=store=="Steam"
    url="https://store.steampowered.com/app/1091500/" if steam else "https://store.epicgames.com/en-US/p/cyberpunk-2077"
    args=dict(uid=("steam:1091500" if steam else "epic:cp"),title=title,store=store,
        kind="sale",source="Steam Store" if steam else "Epic Games Store",
        source_url=url,url=url,price=Decimal(300000),regular=Decimal(1000000),
        discount=discount,currency="VND",appid=1091500 if steam else None)
    args.update(kw)
    return Offer(**args)

class SimpleTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=State(Path(self.tmp.name)/"state.json")
        self.cfg=apply_v6_defaults(read_json(ROOT/"tests/fixtures/config.json"))
        self.s=deal()
        self.e=deal("Epic Games Store",price=Decimal(250000),discount=75)

    def test_old_config_cannot_enable_comparison_or_batch(self):
        cfg=apply_v6_defaults(dict(self.cfg,price_compare=True,compare_lookup_limit=100,
            compare_seconds=300,daily_top_enabled=True,sale_batch_size=10,smart_deals=True,
            notify_weekend=True,notify_free=False,notify_sales=False,epic_sale_scope="all"))
        self.assertNotIn("price_compare",cfg)
        self.assertNotIn("compare_lookup_limit",cfg)
        self.assertNotIn("compare_seconds",cfg)
        self.assertEqual(cfg["sale_batch_size"],1)
        self.assertFalse(cfg["daily_top_enabled"])
        self.assertFalse(cfg["notify_weekend"])
        self.assertFalse(cfg["smart_deals"])
        self.assertFalse(cfg["notify_history_low"])
        self.assertTrue(cfg["notify_free"] and cfg["notify_sales"])
        self.assertEqual(cfg["epic_sale_scope"],"hot")
        self.assertEqual(cfg["min_discount"],70)

    def test_only_free_and_hot_deep_sales(self):
        cold=deal(title="Unknown Game",appid=123,review_count=1,review_percent=100)
        out=replace(self.s,discount=69,wishlist=True,low=Decimal(300000))
        free=replace(cold,kind="giveaway",price=Decimal(0),discount=100)
        free_epic=replace(free,store="Epic Games Store",appid=None,uid="epic:free")
        trial=replace(free,kind="weekend")
        other=replace(free,store="GOG")
        expired=replace(free,expiry=utcnow()-timedelta(days=1))
        alerts=select_offers([self.s,self.e,cold,out,free,free_epic,trial,other,expired],self.cfg,self.state)
        self.assertCountEqual(alerts,[self.s,self.e,free,free_epic])
        self.assertEqual(self.state.data["observed"],{})

    @mock.patch("gameradar.runner.time.sleep")
    def test_each_game_sent_separately_even_same_title(self,_):
        c=mock.Mock(identity="test-channel",name="Telegram",kinds={"sale","giveaway","zero"})
        free=replace(self.e,title="Free Game",uid="epic:free",kind="giveaway",price=Decimal(0),discount=100)
        alerts=select_offers([self.s,self.e,free],self.cfg,self.state)
        # Extra guard even if batch_size was changed in memory.
        cfg=dict(self.cfg,sale_batch_size=10)
        self.assertEqual(dispatch(alerts,[c],cfg,self.state),(3,0))
        self.assertEqual(c.send.call_count,3)
        c.send_batch.assert_not_called()
        self.assertCountEqual([call.args[0] for call in c.send.call_args_list],alerts)
        self.assertEqual(dispatch(alerts,[c],cfg,self.state),(0,0))

    @mock.patch("gameradar.notify.request")
    def test_only_one_store_link_and_no_comparison(self,req):
        for o in (self.s,self.e):
            t=Destination("Telegram","123:fake","-100")
            t.configure(self.cfg)
            req.return_value={"ok":True}
            t.send(o,"Asia/Ho_Chi_Minh")
            payload=req.call_args.kwargs["payload"]
            self.assertEqual([item["url"] for item in payload["reply_markup"]["inline_keyboard"][0]],[o.url])
            self.assertIn(o.store,payload["text"])
            self.assertNotIn("SO SÁNH",payload["text"])
            self.assertNotIn("rẻ hơn",payload["text"])
            self.assertNotIn("Điểm ưu đãi",payload["text"])

    @mock.patch("gameradar.notify.request")
    def test_discord_individual_embed(self,req):
        d=Destination("Discord","https://discord.com/api/webhooks/1/fake")
        d.configure(self.cfg)
        req.return_value={"id":"1"}
        d.send(self.e,"Asia/Ho_Chi_Minh")
        payload=req.call_args.kwargs["payload"]
        self.assertEqual(len(payload["embeds"]),1)
        embed=payload["embeds"][0]
        self.assertEqual(embed["title"],self.e.title)
        self.assertEqual(embed["url"],self.e.url)
        self.assertNotIn(self.s.url,embed["description"])

    def test_no_regular_price_epic(self):
        self.assertIsNone(epic_offer(row(1,final=100000,original=100000),self.cfg,catalog=True))

    @mock.patch("gameradar.runner.itad_sales")
    @mock.patch("gameradar.runner.lookup_wishlist")
    @mock.patch("gameradar.runner.epic_scan",return_value=[])
    @mock.patch("gameradar.runner.scan_catalog",return_value=mock.Mock(offers=[],warnings=[],full_this_run=True))
    @mock.patch("gameradar.runner.gamerpower",return_value=[])
    @mock.patch("gameradar.runner.steam_free_scan",return_value=([],[]))
    @mock.patch("gameradar.runner.steam_search_scan",return_value=([],[]))
    @mock.patch("gameradar.runner.steam_scan",return_value=([],[]))
    @mock.patch("gameradar.runner.steam_browse_promotions",return_value=([],[]))
    @mock.patch("gameradar.runner.enrich_steam_free",side_effect=lambda offers,cfg:offers)
    @mock.patch.dict("os.environ",{"ITAD_API_KEY":"unused-old-key"},clear=True)
    def test_sources_are_scanned_but_not_itad(self,enrich,browse,steam,broad,free,gp,catalog,epic,wishlist,itad):
        collect(self.cfg,[],self.state)
        for source in (epic,catalog,gp,free,broad,steam,browse):
            source.assert_called_once()
        itad.assert_not_called()
        wishlist.assert_not_called()
        self.assertFalse(steam.call_args.args[0]["notify_weekend"])

    @mock.patch("gameradar.runner.send_daily")
    @mock.patch("gameradar.runner.dispatch",return_value=(0,0))
    @mock.patch("gameradar.runner.collect",return_value=([],[]))
    @mock.patch("gameradar.runner.destinations",return_value=([],[]))
    def test_dry_run_no_digest_and_no_state_write(self,dest,collect,dispatch,daily):
        cfg_path=ROOT/"tests/fixtures/config.json"
        wishlist_path=ROOT/"tests/fixtures/wishlist.json"
        res=main(["--dry-run","--config",str(cfg_path),"--wishlist",str(wishlist_path),"--state",str(self.state.path)])
        self.assertEqual(res,0)
        self.assertFalse(self.state.path.exists())
        daily.assert_not_called()
        self.assertEqual(dispatch.call_args.args[2]["sale_batch_size"],1)
