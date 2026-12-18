import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ops
import providers
import reports


class AcquisitionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, {"OP_VAULT":"env", "OP_HOME": tmp.name, "OP_ONE_GA4_TOKEN": "fixture"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.one, self.settings = ops.workspace("one", True)
        self.two, _ = ops.workspace("two", True)
        self.pull = ["pull", "one", "ga4", "--start", "2026-01-01", "--end", "2026-01-31"]

    @patch("providers.post")
    def test_no_implicit_access(self, post):
        with self.assertRaises(ValueError):
            ops.main(self.pull)
        for prop, start, end in [("1/extra", "2026-01-01", "2026-01-31"),
                                 (123, "2026-02-01", "2026-01-31")]:
            with self.assertRaises(ValueError):
                providers.ga4("one", prop, start, end)
        with self.assertRaisesRegex(ValueError, "OP_TWO_GA4_TOKEN"):
            providers.ga4("two", 123, *self.pull[4::2])
        post.assert_not_called()

    @patch("providers.post")
    def test_export_report_round_trip(self, post):
        self.settings.update(enabled=["ga4"], ga4_property="123")
        (self.one / "project.json").write_text(json.dumps(self.settings))
        post.return_value = {
            "dimensionHeaders": [{"name": "sessionDefaultChannelGroup"}],
            "metricHeaders": [{"name": n} for n in ["sessions", "engagedSessions", "keyEvents"]],
            "rowCount": 1, "metadata": {"subjectToThresholding": True},
            "rows": [{"dimensionValues": [{"value": "Search <example>"}],
                      "metricValues": [{"value": s} for s in ("10", "4", "13")]}],
        }
        with contextlib.redirect_stdout(io.StringIO()):
            ops.main(self.pull)
            path, = (self.one / "inputs").glob("channels-*.csv")
            ops.main(["run", "one", "channels", "--file", path.name])
        url, auth, payload = post.call_args.args
        self.assertEqual(url, "https://analyticsdata.googleapis.com/v1beta/properties/123:runReport")
        self.assertEqual(auth, "Bearer fixture")
        self.assertEqual(payload["dateRanges"][0]["startDate"], "2026-01-01")
        self.assertTrue(json.loads(path.with_suffix(".json").read_text())["thresholding"])
        out, = (self.one / "outputs").iterdir()
        self.assertIn("Search &lt;example&gt;", (out / "report.html").read_text())
        self.assertFalse(list((self.two / "inputs").iterdir()))
        self.assertFalse(list((self.two / "outputs").iterdir()))
        row, = json.loads((out / "report.json").read_text())
        self.assertEqual(float(row["engagement_pct"]), 40)
        self.assertEqual(float(row["events_per_100_sessions"]), 130)
        post.return_value["rowCount"] = 2
        with self.assertRaises(ValueError):
            ops.main(self.pull)

    def test_offline(self):
        def row(name, sessions, engaged):
            return dict(channel=name, sessions=str(sessions), engaged_sessions=str(engaged), key_events="0")
        a, b = reports.channels([row("A", 15, 5), row("A", 5, 5), row("B", 0, 0)])
        self.assertEqual(a["engagement_pct"], 50)
        self.assertIsNone(b["engagement_pct"])
        with self.assertRaises(ValueError):
            reports.channels([row("C", 2, 3)])
