import csv
import io
import json
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import integrations as api
import measurement
import ops
import panel
import providers
import vault


class PanelTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for mock in (patch.dict(os.environ, {"OP_HOME":folder.name, "OP_VAULT":"env"}, clear=True),
                     patch("socket.socket.connect", side_effect=AssertionError("network disabled"))):
            mock.start()
            self.addCleanup(mock.stop)
        for name in ("one","two"):
            api.setup(name, dict(name=name, domain=name+".example", budget="1"), True)
        self.p, _ = api.load("one")

    def test_clean_setup(self):
        self.assertEqual(panel.projects(), ["one","two"])
        api.setup("three", dict(name="Three", preset="organic"), True)
        state = api.state("three")
        self.assertEqual(set(state["routes"]), set(api.PRESETS["organic"]))
        self.assertEqual({r["provider"] for r in state["routes"].values()}, {"csv"})
        self.assertEqual(state["budget"], 0)
        self.assertFalse(state["runs"])
        with self.assertRaises(FileExistsError):
            api.setup("one", dict(name="overwrite"), True)
        with self.assertRaises(ValueError):
            api.configure("one","search",{"provider":"apollo"})
        with self.assertRaises(ValueError):
            api.execute("two","research",dict(provider="exa", query="x", approved=True))

    def test_loopback_protocol(self):
        class Connection:
            def __init__(self, data):
                self.input, self.output = io.BytesIO(data), io.BytesIO()
            def makefile(self, mode, *args):
                return self.input
            def sendall(self, data):
                self.output.write(data)
        host="127.0.0.1:51888"
        origin="http://"+host
        server=SimpleNamespace(host=host, origin=origin, token="abc")
        def send(path, body=None, session="abc", site=origin, authority=host):
            payload=json.dumps(body).encode() if body else b""
            method="POST" if body else "GET"
            request=(f"{method} {path} HTTP/1.0\r\nHost: {authority}\r\nOrigin: {site}\r\n"
                     f"X-Session: {session}\r\nContent-Length: {len(payload)}\r\nContent-Type: application/json\r\n\r\n")
            stream=Connection(request.encode()+payload)
            panel.Handler(stream,("127.0.0.1",42),server)
            return stream.output.getvalue()
        boot={"action":"boot"}
        for opts in [{"session":""},{"site":"https://other.example"},{"authority":"other.example"}]:
            self.assertIn(b"403", send("/api",boot,**opts))
        self.assertIn(b'"projects": ["one", "two"]',send("/api",boot))
        self.assertIn(b"no-store", send("/"))
        self.assertIn(b"404",send("/../providers.py"))
        for path in panel.STATIC:
            self.assertIn(b"200 OK", send(path))
        os.environ["OP_ONE_EXA_KEY"]="do-not-return"
        response=send("/api",dict(action="keys",project="one",vendor="exa"))
        self.assertIn(b"Environment",response)
        self.assertNotIn(b"do-not-return",response)

    def test_stale_panel(self):
        cfg = panel.dispatch(dict(action="state",project="one"),"")
        api.configure("one","search",dict(provider="gsc", gsc_site="sc-domain:example.org"))
        with self.assertRaisesRegex(ValueError, "changed"):
            panel.dispatch(dict(action="configure",project="one",kind="search",
                                provider="off",revision=cfg["revision"]),"")

    def test_csv_windows(self):
        header="campaign,sent,delivered,replies,positive,meetings,won\n"
        for month,count in [(1,3),(1,4),(2,7)]:
            result=api.execute("one","outreach",dict(provider="csv",start=f"2026-0{month}-01",
                end=f"2026-0{month}-28",csv=header+f"Midmarket,20,18,10,8,{count},1\n"))
        latest=api.history(self.p)["latest"]
        self.assertEqual([r["metrics"]["Meetings"] for r in latest],[7,4])
        self.assertEqual(latest[0]["metrics"]["Reply %"],"55.56")
        with self.assertRaises(ValueError):
            api.preview("two",result["id"])
        for csv_data in [header+"X,1,4,3,2,1,0",header+"X,1,1,1,1,0,0\nX,2,1,0,0,0,0",
                         header+"X,,2,1,1,0,0",header+"X,1.5,1,1,1,0,0"]:
            with self.assertRaises(ValueError):
                api.execute("one","outreach",dict(provider="csv",csv=csv_data,start="2026-01-01",end="2026-01-31"))
        self.assertEqual(len(api.history(self.p)["runs"]),3)
        with self.assertRaises(ValueError):
            api.execute("one","search",dict(provider="csv",csv="query,page,impressions,clicks,position\nx,y,2,9,2",
                                             start="2026-01-01",end="2026-01-02"))

    @patch("providers.request_json")
    def test_swap(self, request):
        os.environ.update(OP_ONE_EXA_KEY="abc", OP_ONE_TAVILY_KEY="def")
        request.return_value={"results":[{"title":"Title","url":"https://example.org","content":"text"}]}
        for vendor in ("exa","tavily"):
            api.configure("one","research",dict(provider=vendor,price=".10"))
            result=api.execute("one","research",dict(provider=vendor,query="q",approved=True))
            self.assertIn(vendor,request.call_args.args[0])
            self.assertEqual(list(api.preview("one",result["id"])["rows"][0]),["title","url","excerpt"])
        self.assertEqual(api.history(self.p)["used"],.2)
        self.assertEqual(api.state("two")["used"],0)
        api.change_keys("one","tavily",{},True)
        self.assertEqual(api.state("one")["routes"]["research"]["provider"],"csv")

    @patch("providers.request_json")
    def test_explicit_approval_and_hold(self, request):
        api.configure("one","research",dict(provider="exa", price=".60"))
        with self.assertRaisesRegex(ValueError,"Connect"):
            api.execute("one","research",dict(provider="exa",query="q",approved=True))
        os.environ["OP_ONE_EXA_KEY"]="secret"
        request.side_effect=ValueError("timeout")
        for approved in (False,"true",True,True):
            with self.assertRaises(ValueError):
                api.execute("one","research",dict(provider="exa",query="q",approved=approved))
        self.assertEqual(request.call_count,1)
        self.assertEqual(api.history(self.p)["used"],.6)
        self.assertEqual(api.history(self.p)["runs"][0]["state"],"failed")

    def test_concurrent_calls(self):
        project, cfg=api.load("one")
        def call(i):
            try:
                return api.reserve(project,"verify",dict(provider="mv",reserve=600000),cfg,"","",True)
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(bool(r) for r in pool.map(call, range(4))),1)
        self.assertEqual(api.history(project)["used"],.6)

    @patch("providers.request_json")
    def test_visibility(self, request):
        api.configure("one","visibility",dict(provider="exa", price=".5"))
        os.environ["OP_ONE_EXA_KEY"]="abc"
        request.return_value=dict(answer="One is an option.", citations=[{"url":"https://notone.example"}],
                                  costDollars={"total":.02})
        result=api.execute("one","visibility",dict(provider="exa", query="Who?", approved=True))
        self.assertEqual(api.history(self.p)["used"],.02)
        self.assertEqual(result["metrics"]["Mention %"],100)
        self.assertEqual(result["metrics"]["Citation %"],0)
        request.return_value["citations"]=[{"url":"https://blog.one.example/guide"}]
        self.assertEqual(providers.visibility("one","Who?","One","one.example")[0][0]["cited"],1)

    @patch("providers.post")
    def test_google_ai(self, post):
        os.environ["OP_ONE_GSC_TOKEN"]="fixture"
        api.configure("one","ai_search",dict(provider="gsc", gsc_site="sc-domain:one.example"))
        post.return_value={"rows":[dict(keys=["https://one.example"],impressions=10,clicks=2)]}
        data=api.execute("one","ai_search",dict(provider="gsc",start="2026-09-01",end="2026-09-10"))
        self.assertEqual(post.call_args.args[2]["scope"],"generativeAi")
        self.assertEqual(data["metrics"]["CTR %"],20)

    @patch("providers.request_json")
    def test_outbound(self, request):
        os.environ.update(OP_ONE_APOLLO_KEY="foo", OP_ONE_MV_KEY="bar")
        cases=[
            ("companies","saas",{"organizations":[{"name":"Test","id":"1"}]}),
            ("people","test.example",{"people":[{"id":"p1","first_name":"A"}]}),
            ("enrichment","p1",{"person":{"id":"p1","email":"x@test.example"}}),
            ("verify","x@test.example",{"email":"x@test.example","result":"catch_all"})]
        for k,q,resp in cases:
            vendor="mv" if k=="verify" else "apollo"
            api.configure("one",k,dict(provider=vendor,price=".1"))
            request.return_value=resp
            args=dict(query=q, provider=vendor,approved=True)
            if k in ("enrichment","verify"):
                with self.assertRaises(ValueError):
                    api.execute("one",k,args)
            result=api.execute("one",k,dict(args,cleared=True))
            if k=="enrichment":
                self.assertIn("reveal_personal_emails=false",request.call_args.args[0])
        self.assertEqual(api.preview("one",result["id"])["rows"][0]["status"],"hold")
        self.assertEqual(request.call_count,4)

    def test_oauth(self):
        store={}
        def entry(slug,name,value=None):
            if value is not None:
                store[slug,name]=value
            return store.get((slug,name))
        with patch("vault.backend",return_value="fake"), patch("vault.entry",side_effect=entry), \
             patch("vault.exchange",return_value={"refresh_token":"abc","access_token":"access"}) as exchange:
            url=vault.begin("one","gsc",{"installed":{"client_id":"a.apps.googleusercontent.com",
                "client_secret":"private"}},"http://127.0.0.1:123/oauth")
            self.assertNotIn("private",url)
            params=parse_qs(urlparse(url).query)
            self.assertEqual(params["code_challenge_method"],["S256"])
            self.assertTrue(params["scope"][0].endswith("webmasters.readonly"))
            panel.complete({"state":params["state"],"code":["code"]})
            with self.assertRaises(ValueError):
                panel.complete({"state":params["state"],"code":["code"]})
            self.assertEqual(vault.google_token("one","GSC_TOKEN"),"access")
            self.assertEqual(exchange.call_args.kwargs["grant_type"],"refresh_token")
            self.assertFalse(vault.get("two","GSC_OAUTH"))
            self.assertNotIn(b"private", (self.p/"project.json").read_bytes())

    def test_stack_template_cannot_supply_accounts_or_prices(self):
        template={"version":1,"sources":{"search":"gsc","research":"tavily","volume":"dataforseo"}}
        api.setup("new",dict(name="New",domain="new.example",stack=template),True)
        s=api.state("new")
        self.assertEqual(s["fields"]["gsc_site"],"sc-domain:new.example")
        self.assertEqual(s["budget"],0)
        self.assertTrue(all(r["price"] == 0 for r in s["routes"].values()))
        self.assertEqual(s["routes"]["research"]["provider"],"tavily")
        for invalid in (dict(template,project="one"),dict(template,sources={"search":"apollo"}),
                        dict(template,sources={"research":{"provider":"tavily","price":10}})):
            with self.assertRaises(ValueError):
                api.setup("wrong",dict(name="Wrong",stack=invalid),True)
        self.assertNotIn("wrong",panel.projects())

    def test_csv_override_keeps_vendor_and_mismatched_panels_separate(self):
        api.configure("one","visibility",dict(provider="exa",price=".01"))
        for day,question in (("01","A"),("02","B")):
            api.execute("one","visibility",dict(provider="csv",csv="engine,prompt,mentioned,cited\nX,"+question+",0,1",
                                               start="2026-01-"+day,end="2026-01-"+day))
        s=api.state("one")
        self.assertEqual(s["used"],0)
        self.assertEqual(s["routes"]["visibility"]["provider"],"exa")
        self.assertNotEqual(s["latest"][0]["series"],s["latest"][1]["series"])

    @patch("providers.request_json")
    def test_suppression_precedes_spend(self, request):
        api.configure("one","verify",dict(provider="mv",price=".05"))
        (self.p/"inputs/suppression.csv").write_text("email\nBLOCK@example.org\n")
        with self.assertRaisesRegex(ValueError,"suppressed"):
            api.execute("one","verify",dict(provider="mv",approved=True,cleared=True,query="block@example.org"))
        request.assert_not_called()
        self.assertFalse(api.history(self.p)["runs"])

    def test_qualified_inquiries(self):
        result=api.execute("one","leads",dict(provider="csv",start="2026-01-01",end="2026-01-31",
            csv="source,campaign,inquiries,qualified,meetings,won\nOrganic,Guides,6,2,1,1\nReferral,Partner,4,1,1,0"))
        self.assertEqual(result["metrics"]["Qualified %"],30)
        self.assertEqual(result["metrics"]["Won"],1)
