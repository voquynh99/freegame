from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from gameradar.core import Offer, key_for, money, parse_time, read_json, store_key, utcnow, validate_config, wishlist_match
from gameradar.providers import giveaway_from_gp, itad_offer, steam_offer, steam_weekend, lookup_wishlist
from gameradar.state import State
from gameradar.runner import dispatch, merge_offers, select_offers
from gameradar.notify import render, destinations

ROOT = Path(__file__).resolve().parents[1]

class GameRadarTests(TestCase):
    def setUp(self):
        self.cfg = read_json(ROOT / "tests/fixtures/config.json")
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = State(Path(self.tmp.name) / "state.json")
        self.sale = Offer("demo", "Example Game", "Steam", "sale", "IsThereAnyDeal",
                          "https://isthereanydeal.com/", "https://store.steampowered.com/app/1/",
                          Decimal("100000"), Decimal("500000"), "VND", 80,
                          low=Decimal("100000"), low_scope="Steam", appid=1)

    def game_fixture(self):
        return {"id": "example-id", "title": "Example Game", "slug": "example-game", "type": "game"}

    def deal_fixture(self):
        return {"shop": {"id": 61, "name": "Steam"},
                "price": {"amount": 100000, "currency": "VND"},
                "regular": {"amount": 500000, "currency": "VND"},
                "cut": 80, "storeLow": {"amount": 100000, "currency": "VND"},
                "url": "https://isthereanydeal.com/link/example/"}

    def gp_fixture(self):
        return {"type": "Game", "id": 222, "title": "Example Game", "description": "Get the full game for free!",
                "platforms": "PC, Steam", "status": "Active", "end_date": "N/A",
                "open_giveaway_url": "https://www.gamerpower.com/open/example", "gamerpower_url": "https://www.gamerpower.com/example"}

    def test_config(self):
        self.assertEqual(validate_config(self.cfg, read_json(ROOT / "tests/fixtures/wishlist.json"))["country"], "VN")

    def test_epic_shop_name(self):
        self.assertEqual(store_key("Epic Game Store"), store_key("Epic Games Store"))

    def test_money(self):
        self.assertEqual(money(Decimal(150000), "VND"), "150.000 ₫")
        self.assertEqual(money(Decimal("2.99"), "USD"), "2.99 USD")

    def test_giveaway(self):
        obj = giveaway_from_gp(self.gp_fixture(), self.cfg)
        self.assertEqual(obj.kind, "giveaway")
        self.assertEqual(obj.store, "Steam")
        self.assertIn("GamerPower", "\n".join(render(obj, self.cfg["timezone"])))

    def test_exclude_mobile_only(self):
        row = self.gp_fixture()
        row["platforms"] = "Epic Games Store, Android, iOS"
        self.assertIsNone(giveaway_from_gp(row, self.cfg))
        row["platforms"] = "PC, Epic Games Store, Android, iOS"
        self.assertIsNotNone(giveaway_from_gp(row, self.cfg))

    def test_trial_not_permanent(self):
        row = self.gp_fixture()
        row["description"] = "Free weekend – play until Sunday"
        self.assertEqual(giveaway_from_gp(row, self.cfg).kind, "weekend")

    def test_dlc_and_inactive(self):
        row = self.gp_fixture()
        row["type"] = "Loot"
        self.assertIsNone(giveaway_from_gp(row, self.cfg))
        row = self.gp_fixture()
        row["status"] = "Expired"
        self.assertIsNone(giveaway_from_gp(row, self.cfg))

    def test_naive_time_not_invented(self):
        self.assertIsNone(parse_time("2026-12-31 19:00:00"))
        self.assertIsNotNone(parse_time("2026-12-31T19:00:00Z"))

    def test_expired_giveaway(self):
        item = self.gp_fixture()
        item["end_date"] = (utcnow() - timedelta(hours=1)).isoformat()
        self.assertIsNone(giveaway_from_gp(item, self.cfg))

    def test_itad_sale_and_low(self):
        offer = itad_offer(self.game_fixture(), self.deal_fixture(), self.cfg)
        self.assertEqual(offer.price, Decimal("100000"))
        self.assertTrue(offer.is_low)

    def test_itad_wrong_currency(self):
        deal = self.deal_fixture()
        deal["price"]["currency"] = "USD"
        self.assertIsNone(itad_offer(self.game_fixture(), deal, self.cfg))

    def test_low_currency_match(self):
        deal = self.deal_fixture()
        deal["storeLow"]["currency"] = "USD"
        offer = itad_offer(self.game_fixture(), deal, self.cfg)
        self.assertFalse(offer.is_low)

    def test_zero_is_not_claimed_permanent(self):
        deal = self.deal_fixture()
        deal["price"]["amount"] = 0
        deal["cut"] = 100
        obj = itad_offer(self.game_fixture(), deal, self.cfg)
        self.assertEqual(obj.kind, "zero")
        self.assertIn("KIỂM TRA", render(obj, self.cfg["timezone"])[0])

    def test_steam_vnd(self):
        obj = {"type": "game", "name": "Example Game", "is_free": False, "required_age": 18,
               "price_overview": {"currency": "VND", "initial": 50000000, "final": 10000000,
                                  "final_formatted": "100.000₫", "discount_percent": 80}}
        offer = steam_offer(obj, 1, self.cfg)
        self.assertEqual(offer.price, Decimal("100000"))
        obj["is_free"] = True
        self.assertIsNone(steam_offer(obj, 1, self.cfg))

    def test_weekend_only_purchase_area(self):
        html = '<div id="game_area_purchase"><h3>Play for free!</h3><p>Free Weekend – 2 days remaining</p></div><div id="game_area_description">'
        self.assertEqual(steam_weekend(html, self.sale).kind, "weekend")
        old_news = '<div id="game_area_purchase">Buy Example Game</div><div id="game_area_description">Play for free! Free Weekend</div>'
        self.assertIsNone(steam_weekend(old_news, self.sale))

    def test_wishlist_target(self):
        self.assertTrue(wishlist_match(self.sale, [{"steam_appid": 1, "target_vnd": 150000}], 95))
        self.assertFalse(wishlist_match(self.sale, [{"steam_appid": 2, "target_vnd": 150000}], 95))
        self.assertFalse(wishlist_match(replace(self.sale, currency="USD"), [{"steam_appid": 1, "target_vnd": 150000}], 95))

    @mock.patch("gameradar.providers.itad_call")
    def test_wishlist_batched(self, call):
        call.side_effect = [{"found": True, "game": self.game_fixture()}, [{"id": "example-id", "deals": [self.deal_fixture()]}]]
        offers, warnings = lookup_wishlist(self.cfg, [{"steam_appid": 1, "target_vnd": 150000}], "mock", self.state)
        self.assertEqual(len(offers), 1)
        self.assertTrue(offers[0].wishlist)
        self.assertEqual(warnings, [])

    def test_merge_prefers_itad(self):
        steam = replace(self.sale, source="Steam Store", low=None, wishlist=True)
        result = merge_offers([steam, self.sale])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].source, "IsThereAnyDeal")
        self.assertTrue(result[0].wishlist)

    def test_state_independent_channels(self):
        self.state.mark("telegram", self.sale.signature)
        state = State(self.state.path)
        self.assertTrue(state.seen("telegram", self.sale.signature, 30))
        self.assertFalse(state.seen("discord", self.sale.signature, 30))
        self.assertFalse(state.seen("telegram", replace(self.sale, price=Decimal(50000)).signature, 30))

    def test_history_filter(self):
        cfg = dict(self.cfg, min_discount=95)
        self.assertEqual(len(select_offers([self.sale], cfg, self.state)), 1)
        self.assertEqual(len(select_offers([replace(self.sale, low=None)], cfg, self.state)), 0)

    @mock.patch("gameradar.runner.time.sleep")
    def test_dispatch_dedup(self, sleep):
        channel = mock.Mock()
        channel.identity = "test"
        channel.name = "test"
        self.assertEqual(dispatch([self.sale], [channel], self.cfg, self.state), (1,0))
        self.assertEqual(dispatch([self.sale], [channel], self.cfg, self.state), (0,0))
        channel.send.assert_called_once()

    @mock.patch("gameradar.runner.time.sleep")
    def test_reminder_once(self, sleep):
        channel = mock.Mock()
        channel.identity = "test"
        channel.name = "test"
        promo = replace(self.sale, kind="giveaway", expiry=utcnow()+timedelta(hours=12))
        self.state.mark(channel.identity, promo.signature)
        self.assertEqual(dispatch([promo], [channel], self.cfg, self.state), (1,0))
        self.assertEqual(dispatch([promo], [channel], self.cfg, self.state), (0,0))
        self.assertTrue(channel.send.call_args.args[2])

    @mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "123:fake", "TELEGRAM_CHAT_ID": "-123", "DISCORD_WEBHOOK_URL": "https://discord.com/api/webhooks/123/fake"}, clear=True)
    def test_destinations(self):
        result, warnings = destinations()
        self.assertEqual([x.name for x in result], ["Telegram", "Discord"])
        self.assertEqual(warnings, [])
        self.assertNotIn("fake", result[0].identity)
