import io
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout

import demo
import ops
import providers
import reports


class Toolkit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for ctx in (patch.dict(os.environ, {"OP_VAULT":"env", "OP_HOME": tmp.name, "PATH": os.environ["PATH"]}, clear=True),
                    redirect_stdout(io.StringIO()), patch("socket.socket.connect", side_effect=AssertionError("network"))):
            ctx.__enter__()
            self.addCleanup(ctx.__exit__, None, None, None)
        self.a, _ = ops.workspace("test-a", True)
        self.b, _ = ops.workspace("test-b", True)

    def test_demo(self):
        d = demo.run() / "outputs"
        self.assertEqual(len(list(d.glob("*/report.html"))), 7)
        def output(kind):
            return json.loads(next(d.glob("*-" + kind + "/report.json")).read_text())
        self.assertEqual(output("channels")[0]["share_pct"], "90.00")
        self.assertEqual(output("ads")[0]["roas"], "5.00")
        self.assertIsNone(output("ads")[1]["cpa"])
        self.assertEqual(output("search")[0]["ctr_pct"], "2.50")
        self.assertEqual(output("visibility")[0]["mention_pct"], "50.00")
        self.assertEqual(output("gaps")[0]["gap"], "1.000")
        self.assertEqual([r["disposition"] for r in output("contacts")], ["exclude", "hold"])
        self.assertEqual(output("accounts")[0]["heat"], 15)
        self.assertEqual(output("accounts")[1]["action"], "Exclude")

    def test_start(self):
        self.assertEqual(len(ops.skill_names()), 22)
        for skill in ops.skill_names():
            job = ops.start_job(self.a, skill, "Review the campaign")
            self.assertEqual(job.parent.parent, self.a / "outputs")
            content = job.read_text()
            self.assertIn(str(ops.ROOT / "skills" / skill / "SKILL.md"), content)
            self.assertIn(str(self.a / "brief.md"), content)
            self.assertNotIn(str(self.b), content)
        for skill in ["../other", "disabled"]:
            with self.assertRaises(ValueError):
                ops.start_job(self.a, skill, "Bad workflow")
        with self.assertRaises(ValueError):
            ops.start_job(self.a, "seo", "  ")
        self.assertFalse(list((self.b / "outputs").iterdir()))

    def test_scope(self):
        for name in ("..", "../test-b", "test_b", "/tmp", "Test-b"):
            with self.assertRaises(ValueError):
                ops.workspace(name)
        with self.assertRaises(FileExistsError):
            ops.workspace("test-a", True)
        (self.b/"inputs/ads.csv").write_text(demo.SAMPLES["ads.csv"])
        (self.a/"inputs/ads.csv").symlink_to(self.b/"inputs/ads.csv")
        for name in ("ads.csv", "../../test-b/inputs/ads.csv", str(self.b/"inputs/ads.csv")):
            with self.assertRaises(ValueError):
                ops.main(["run", "test-a", "ads", "--file", name])
        self.assertFalse(list((self.a/"outputs").iterdir()))
        (self.a/"project.json").write_text((self.b/"project.json").read_text())
        with self.assertRaises(ValueError):
            ops.workspace("test-a")

    def test_disabled_and_scoped(self):
        with patch("providers.post") as post:
            with self.assertRaises(ValueError):
                ops.main(["pull", "test-a", "volume", "--allow-paid"])
            os.environ["OP_TEST_B_GSC_TOKEN"] = "other"
            with self.assertRaises(ValueError):
                providers.credential("test-a", "GSC_TOKEN")
            with self.assertRaises(ValueError):
                providers.volume("test-a", 2840, "en", self.a/"unused", False)
            post.assert_not_called()

    def test_gsc(self):
        (self.a/"project.json").write_text(json.dumps(dict(project="test-a", enabled=["gsc"],
                                                    gsc_site="sc-domain:example.org")))
        os.environ["OP_TEST_A_GSC_TOKEN"] = "test-only"
        data = {"rows":[dict(keys=["q","https://example.org"], clicks=1, impressions=20, position=9)]}
        with patch("providers.post", return_value=data) as post:
            ops.main(["pull", "test-a", "gsc", "--start", "2026-01-01", "--end", "2026-01-31"])
            url, header, payload = post.call_args.args
            self.assertIn("/sc-domain%3Aexample.org/", url)
            self.assertEqual(header, "Bearer test-only")
            self.assertEqual(payload["dimensions"], ["query","page"])
        path = next((self.a/"inputs").glob("*.csv"))
        ops.main(["run", "test-a", "search", "--file", path.name])
        self.assertNotIn(b"test-only", b"".join(p.read_bytes() for p in self.a.rglob("*") if p.is_file()))

    def test_volume(self):
        os.environ.update(OP_TEST_A_DFS_LOGIN="abc", OP_TEST_A_DFS_PASSWORD="def")
        path = self.a/"inputs/keywords.txt"
        path.write_text("example\nexample\n")
        data = {"status_code":20000,"cost":0.01,"tasks":[{"status_code":20000,
                "result":[{"keyword":"example","search_volume":44}]}]}
        with patch("providers.post", return_value=data) as post:
            rows, info = providers.volume("test-a", 2840, "en", path, True)
            self.assertEqual(rows[0]["search_volume"],44)
            self.assertEqual(info["cost_usd"],0.01)
            self.assertEqual(post.call_args.args[2][0]["keywords"],["example"])
            post.return_value = {"status_code":20000,"tasks":[{"status_code":40000}]}
            with self.assertRaises(ValueError):
                providers.volume("test-a", 2840, "en", path, True)

    def test_bad_data_and_escaping(self):
        self.assertNotIn("<script>", reports.dashboard("<script>", [{"<script>": "<script>"}]))
        for x in ("-1","nan","Inf","$4","1,234"):
            with self.assertRaises(ValueError):
                reports.number(x)
        for data in ("campaign,cost\nx,10", "campaign,cost,clicks,conversions\nx,,4,2"):
            path = self.a/"inputs/ads.csv"
            path.write_text(data)
            with self.assertRaises(ValueError):
                reports.report("ads", path)

    def test_media(self):
        speak = runpy.run_path(str(ops.ROOT/"skills/ugc-video/scripts/spoken.py"))["speakable"]
        self.assertEqual(speak("95%"),"ninety-five percent")
        subprocess.run(["node","--input-type=module","-e",
            """import {toWords} from './skills/ai-video-editor/scripts/words.mjs';
            const w=toWords({segments:[{words:[{word:"Hello",start:0,end:0.5}]}]});
            if(w.words[0][1]!==500) throw Error("timings");"""], cwd=ops.ROOT, check=True)

    def test_package(self):
        paths = list(ops.ROOT.glob("skills/*/SKILL.md"))
        self.assertEqual(len(paths), 22)
        for p in paths:
            self.assertTrue(p.read_text().startswith("---\nname: "+p.parent.name+"\ndescription: "))
            for ref in re.findall(r"\]\((references/[^)]+)\)", p.read_text()):
                self.assertTrue((p.parent/ref).is_file(),ref)
        for p in ops.ROOT.rglob("*"):
            if not p.is_file() or set(p.parts) & {".git","__pycache__",".venv"}:
                continue
            if p.name not in ("LICENSE","README.md"):
                self.assertNotIn("graph"+"ed",p.read_text().lower(),str(p))
            if p.suffix == ".json":
                json.loads(p.read_text())
            if p.suffix == ".py":
                compile(p.read_text(), str(p), "exec")


if __name__ == "__main__":
    unittest.main()
