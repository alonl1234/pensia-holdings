"""Offline tests of the track list and of the answers that need no download. Run: python3 -m unittest discover tests"""
import contextlib, io, json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "pensia-holdings", "scripts"))
import holdings as h  # noqa: E402
import tracks  # noqa: E402


class Tracks(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.object(h, "CACHE", os.path.join(d.name, "store"))
        p.start()
        self.addCleanup(p.stop)

    def cli(self, *a):
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = h.main(list(a))
        return rc, o.getvalue(), e.getvalue()

    def test_types(self):
        for name, sub, want in (("הראל השתלמות משולב סחיר", "", "mixliq"), ("מור השתלמות עוקב מדד S1;P 500", "", "sp500"), ("כלל גמל אשראי ואג~ח עם מניות (עד 25% מניות)", "", "bonds25"),
                                ("מגדל לבני 50 עד 60", "", "a5060"), ("מגדל לבני 50 ומטה", "", "u50"), ("אלטשולר שחם פנסיה כללית מניות", "", "stocks"), ("הפניקס השתלמות בניהול אישי", "", None),
                                ("מנורה מסלול בסיסי למקבלי קצבה", "", None), ("קופה ותיקה", "כללי", "general"), ("עוקב מדדים - אג~ח", "", "bondidx")):
            self.assertEqual(tracks.track_type(name, sub), want, name)

    def test_insurers_are_named(self):
        row = {"FUND_NAME": "אקסלנס אינווסט מניות", "PARENT_COMPANY_NAME": "הפניקס חברה לביטוח בע~מ", "FUND_CLASSIFICATION": "פוליסות שהונפקו החל משנת 2004"}
        self.assertEqual(tracks.entry(row), {"n": "הפניקס אקסלנס אינווסט מניות", "f": "הפניקס", "k": "insurance", "t": "stocks"})

    def test_shipped_list_and_month_agree(self):
        n, d = h.load("tracks.json"), h.load("latest.json")
        self.assertGreater(len(n), 1000)
        self.assertTrue(set(d["tracks"]) <= set(n))
        self.assertGreater(len(d["tracks"]), 0.95 * len(n))
        self.assertRegex(d["period"], r"^20\d\d(0[1-9]|1[0-2])$")
        self.assertTrue({x["t"] for x in n.values() if "t" in x} <= set(tracks.TYPES))
        for x in n.values():
            self.assertTrue(x["n"] and x["f"] and x["k"])

    def test_month_without_internet(self):
        rc, out, _ = self.cli("month", "8779", "--json")
        r = json.loads(out)[0]
        self.assertEqual((rc, r["company"]), (0, "אנליסט"))
        self.assertIsInstance(r["stocks"], float)

    def test_a_newer_month_wins(self):
        os.makedirs(h.CACHE)
        with open(os.path.join(h.CACHE, "all.json"), "w", encoding="utf-8") as f:
            json.dump({"date": "x", "months": {"8779": {"209901": {"eq": 1.0}, "209812": {"eq": 2.0}}}}, f)
        r = json.loads(self.cli("month", "8779", "--json")[1])[0]
        self.assertEqual((r["stocks"], r["month"]), (1.0, "01/2099"))

    def test_same_track_in_other_companies(self):
        rows = json.loads(self.cli("like", "8779", "--json")[1])
        self.assertEqual(rows[0]["track"], "8779")
        self.assertGreater(len({r["company"] for r in rows}), 5)
        no = next(t for t, x in h.names().items() if "t" not in x)
        self.assertEqual(self.cli("like", no)[0], 1)


if __name__ == "__main__":
    unittest.main()
