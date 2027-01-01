from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,mock
import json
from gameradar.compare import (apply_v5_defaults,validate_compare,edition_key,make_pair,
    PriceMatcher,epic_lookup,steam_lookup,attach_known,KEY)
from gameradar.core import Offer,read_json
from gameradar.notify import Destination,render,render_batch
from gameradar.runner import select_offers,dispatch
from gameradar.http import NetworkError
from gameradar.state import State
from test_v41_epic_catalog import row,page_response,NOW

ROOT=Path(__file__).resolve().parents[1]
def steam(title="Cyberpunk 2077",price=300000,cut=70,appid=1091500):
    url=f"https://store.steampowered.com/app/{appid}/"
    return Offer(f"steam:{appid}",title,"Steam","sale","Steam Store",url,url,
        Decimal(price),Decimal(price)*100/(100-cut),"VND",cut,appid=appid)
def epic(title="Cyberpunk 2077",price=250000,cut=75,id="game"):
    url=f"https://store.epicgames.com/en-US/p/{id}"
    return Offer(f"epic:{id}",title,"Epic Games Store","sale","Epic Games Store",url,url,
        Decimal(price),Decimal(price)*100/(100-cut),"VND",cut)

class CompareTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=State(Path(self.tmp.name)/"state.json")
        self.cfg=apply_v5_defaults(read_json(ROOT/"tests/fixtures/config.json"))
        self.s=steam()
        self.e=epic()
    def run_match(self,offers,alerts=None,**kw):
        return PriceMatcher(offers,self.cfg,self.state,sleeper=lambda _:None,**kw).prepare(
            select_offers(offers,self.cfg,self.state) if alerts is None else alerts)
    def test_defaults(self):
        cfg=apply_v5_defaults(dict(self.cfg,epic_sale_scope="all",min_discount=30))
        self.assertEqual((cfg["epic_sale_scope"],cfg["min_discount"],cfg["price_compare"]),("hot",70,True))
        validate_compare(cfg)
        with self.assertRaises(ValueError): validate_compare(dict(cfg,compare_lookup_limit=True))
    def test_pair_exact_version(self):
        self.assertEqual(edition_key("Cyberpunk™ 2077"),edition_key("CYBERPUNK 2077"))
        self.assertIsNone(make_pair(self.s,replace(self.e,title="Cyberpunk 2077 Ultimate Edition")))
        self.assertIsNone(make_pair(self.s,replace(self.e,title="Cyberpunk 2078")))
        self.assertIsNone(make_pair(self.s,replace(self.e,source="IsThereAnyDeal")))
        self.assertIsNone(make_pair(self.s,replace(self.e,kind="giveaway",price=Decimal(0))))
    def test_single_pair_and_cheaper(self):
        alerts,pairs=self.run_match([self.s,self.e])
        self.assertEqual(len(alerts),1)
        self.assertEqual(alerts[0].store,"Epic Games Store")
        self.assertEqual(alerts[0].comparison.savings,Decimal(50000))
        self.assertEqual(len(pairs),1)
    def test_normal_other_store(self):
        normal=epic(price=1000000,cut=0)
        alerts,_=self.run_match([self.s,normal])
        self.assertEqual(len(alerts),1)
        self.assertEqual(alerts[0].comparison.epic.discount,0)
        self.assertIn("giá thường"," ".join(render(alerts[0],"Asia/Ho_Chi_Minh")))
    def test_cheaper_lower_discount(self):
        cheaper=epic(price=100000,cut=50)
        alerts,_=self.run_match([self.s,cheaper])
        self.assertEqual(alerts[0].store,"Steam")
        self.assertEqual(alerts[0].comparison.winner,"epic")
    def test_currency_no_winner(self):
        pair=make_pair(self.s,replace(self.e,currency="USD",price=Decimal(10)))
        self.assertIsNone(pair.winner)
        self.assertIsNone(pair.savings)
        self.assertIn("Khác tiền tệ"," ".join(render(replace(self.s,comparison=pair),"Asia/Ho_Chi_Minh")))
    def test_only_hot_sale_free_separate(self):
        cold=epic(title="Unlisted Random Game",id="cold")
        free=replace(cold,kind="giveaway",price=Decimal(0),discount=100)
        alerts,_=self.run_match([cold,free,steam(price=500000,cut=50)])
        self.assertEqual(alerts,[free])
    @mock.patch("gameradar.compare.epic_lookup")
    def test_look_up_missing_normal(self,lookup):
        lookup.return_value=epic(price=1000000,cut=0)
        alerts,_=self.run_match([self.s])
        lookup.assert_called_once()
        self.assertEqual(alerts[0].comparison.epic.discount,0)
    @mock.patch("gameradar.compare.epic_lookup")
    def test_error_keeps_sale(self,lookup):
        lookup.side_effect=NetworkError("HTTP 429")
        alerts,_=self.run_match([self.s])
        self.assertTrue(alerts[0].comparison_checked)
        self.assertIsNone(alerts[0].comparison)
        self.assertIn("Chưa xác minh"," ".join(render(alerts[0],"Asia/Ho_Chi_Minh")))
    def test_ambiguous_direct_ids_never_pair(self):
        alerts,pairs=self.run_match([self.s,self.e,replace(self.e,uid="another")],[self.s])
        self.assertFalse(pairs)
        self.assertIsNone(alerts[0].comparison)
    @mock.patch("gameradar.compare.epic_lookup",return_value=None)
    def test_rotation(self,lookup):
        self.cfg["compare_lookup_limit"]=1
        a=steam("Cyberpunk 2077")
        b=steam("Red Dead Redemption 2",appid=1174180)
        self.run_match([a,b])
        cursor=self.state.data[KEY]
        self.run_match([a,b])
        self.assertNotEqual(cursor,self.state.data[KEY])
        self.assertEqual(lookup.call_count,2)
    @mock.patch("gameradar.compare.request")
    def test_epic_normal_lookup_and_optional_mapping_error(self,req):
        r=row(1,title=self.s.title,final=100000,original=100000)
        result=page_response([r],1)
        result["errors"]=[{"path":["Catalog","searchStore","elements",0,"offerMappings"]}]
        req.return_value=result
        found=epic_lookup(self.s.title,self.cfg)
        self.assertEqual(found.discount,0)
        self.assertEqual(found.price,Decimal(100000))
        self.assertIn("keywords",req.call_args.kwargs["params"]["query"])
        self.assertEqual(json.loads(req.call_args.kwargs["params"]["variables"])["country"],"VN")
        result["data"]["Catalog"]["searchStore"]["paging"]["total"]=2
        self.assertIsNone(epic_lookup(self.s.title,self.cfg))
    @mock.patch("gameradar.compare.request")
    def test_steam_reject_wrong_edition(self,req):
        req.return_value={"1091500":{"success":True,"data":{"type":"game","name":"Cyberpunk 2077 Ultimate Edition",
            "is_free":False,"price_overview":{"currency":"VND","initial":100000000,"final":30000000,"discount_percent":70}}}}
        self.assertIsNone(steam_lookup(self.s.title,self.cfg))
    @mock.patch("gameradar.runner.time.sleep")
    def test_dedup_and_changed_other_price(self,_):
        offers,_=self.run_match([self.s,self.e])
        c=mock.Mock(identity="channel",name="Telegram",kinds={"sale"})
        self.assertEqual(dispatch(offers,[c],self.cfg,self.state),(1,0))
        self.assertEqual(dispatch(offers,[c],self.cfg,self.state),(0,0))
        self.assertEqual(dispatch([self.s],[c],self.cfg,self.state),(0,0))
        changed,_=self.run_match([self.s,epic(price=200000,cut=80)])
        self.assertEqual(dispatch(changed,[c],self.cfg,self.state),(1,0))
    @mock.patch("gameradar.notify.request")
    def test_notification_links(self,req):
        offers,_=self.run_match([self.s,self.e])
        o=offers[0]
        t=Destination("Telegram","123:fake","-100")
        req.return_value={"ok":True}
        t.send(o,"Asia/Ho_Chi_Minh")
        data=req.call_args.kwargs["payload"]
        self.assertEqual([b["url"] for b in data["reply_markup"]["inline_keyboard"][0]],[self.s.url,self.e.url])
        self.assertIn("Epic Games rẻ hơn 50.000 ₫",data["text"])
        d=Destination("Discord","https://discord.com/api/webhooks/1/fake")
        req.return_value={"id":"1"}
        d.send_batch([o],"Asia/Ho_Chi_Minh")
        field=req.call_args.kwargs["payload"]["embeds"][0]["fields"][0]["value"]
        self.assertIn(self.s.url,field)
        self.assertIn(self.e.url,field)
        self.assertLess(len(render_batch([o]*10)),4096)
    def test_daily_attach_current_price_only(self):
        _,pairs=self.run_match([self.s,self.e])
        self.assertIsNotNone(attach_known([self.s],pairs)[0].comparison)
        self.assertIsNone(attach_known([replace(self.s,price=Decimal(1))],pairs)[0].comparison)
