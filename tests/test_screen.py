"""Offline tests of the visual screen. Run: python3 -m unittest discover tests"""
import http.client, json, os, sys, tempfile, threading, unittest
from unittest import mock
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "skills", "pensia-holdings", "scripts"), HERE]
import auto, holdings as h, screen  # noqa: E401,E402
from test_holdings import book  # noqa: E402


class Screen(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = t.name
        self.net = mock.Mock(return_value={"1": {"202611": {"eq": 50.0, "name": "x"}}})
        for p in (mock.patch.object(h, "CACHE", os.path.join(t.name, "data")), mock.patch.object(auto, "fetch", self.net), mock.patch.object(auto, "schedule"),
                  mock.patch.dict(os.environ, HOME=t.name, USERPROFILE=t.name)):
            p.start()
            self.addCleanup(p.stop)
        self.s, url = screen.serve()
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        self.base = "/" + self.s.key + "/"

    def ask(self, what, method="GET", body=None, base=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        c.request(method, (self.base if base is None else base) + what, body, {"X-Pensia": "1", **head})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data if what == "" else json.loads(data), r

    def add(self, **k):
        p = os.path.join(self.tmp, "f.xlsx")
        book(p, **k)
        with open(p, "rb") as f:
            return self.ask("add?name=" + quote("קובץ.xlsx"), "POST", f.read())

    def test_page_and_figures(self):
        code, page, r = self.ask("")
        self.assertEqual(code, 200)
        nonce = r.getheader("Content-Security-Policy").split("nonce-")[1].split("'")[0]
        self.assertIn(nonce.encode(), page)
        self.assertNotIn(b"{{NONCE}}", page)
        code, d, _ = self.ask("start")
        self.assertEqual((code, d["months"]["1"]["202611"]["eq"], d["trouble"]), (200, 50.0, None))
        self.ask("start")
        self.assertEqual(self.net.call_count, 1)

    def test_strangers_are_refused(self):
        self.assertEqual(self.ask("start", base="/wrong/")[0], 403)
        self.assertEqual(self.ask("start", Host="evil.example:80")[0], 403)
        self.assertEqual(self.ask("stop", "POST", **{"X-Pensia": "0"})[0], 403)
        self.assertEqual(self.ask("nothing")[0], 404)

    def test_no_internet_keeps_the_screen_alive(self):
        self.net.side_effect = OSError
        code, d, _ = self.ask("start")
        shipped = h.load("latest.json")
        self.assertEqual((code, len(d["months"])), (200, len(shipped["tracks"])))
        self.assertIn(shipped["period"][:4], d["trouble"])

    def test_file_is_added_and_compared(self):
        code, d, _ = self.add(q="02")
        self.assertEqual((code, d["quarter"]), (200, "2026Q2"))
        self.assertEqual(self.add(q="03")[0], 200)
        ts = d["tracks"][:2]
        code, b, _ = self.ask("board?t=" + ",".join(ts))
        self.assertEqual((code, [c["track"] for c in b["cols"]]), (200, ts))
        self.assertEqual((b["cols"][0]["quarter"], b["cols"][0]["since"]), ("2026Q3", "2026Q2"))
        self.assertTrue(b["stocks"])
        self.assertEqual(b["cols"][0]["layers"], [["מניות", 40.0], ["מזומן", 60.0]])

    def test_every_official_sheet_has_a_layer(self):
        for sheet, want in (("מניות מבכ ויהש", "מניות"), ("לא סחיר מניות מבכ ויהש", "לא סחיר"), ("קרנות סל", "קרנות סל ונאמנות"), ("איגרות חוב ממשלתיות", 'אג"ח'),
                            ("ניירות ערך מסחריים", 'אג"ח'), ("קרנות השקעה", "לא סחיר"), ("הלוואות", "לא סחיר"), ("חוזים עתידיים", "אחר"), ("לא סחיר נגזרים אחרים", "אחר"),
                            ("מזומנים ושווי מזומנים", "מזומן"), ("פיקדונות מעל 3 חודשים", "מזומן"), ("כתבי אופציה", "אחר")):
            self.assertEqual(screen.layers({sheet: {"a": ["", "", "", 5.0]}}), [[want, 100.0]], sheet)

    def test_font_and_icon(self):
        code, d, r = self.ask("start")
        self.assertIn("icon", d)
        c = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=10)
        c.request("GET", self.base + "plex-hebrew-400.woff2")
        r = c.getresponse()
        self.assertEqual((r.status, r.read()[:4]), (200, b"wOF2"))
        c.request("GET", self.base + "..%2f..%2fREADME.md")
        self.assertEqual(c.getresponse().status, 403)

    def test_bad_files_are_refused(self):
        self.assertEqual(self.ask("add?name=a.xlsx", "POST", b"not excel")[0], 400)
        self.assertEqual(self.add(declared=5000)[0], 400)
        self.assertEqual(h.stored(), [])

    def test_follow_and_stop(self):
        t = next(iter(h.names()))
        self.assertEqual(self.ask("follow?t=" + t, "POST")[1]["following"], [t])
        auto.schedule.assert_called_with(True)
        self.assertTrue(os.path.exists(os.path.join(h.CACHE, "app", "scripts", "screen.html")))
        self.assertEqual(self.ask("stop", "POST")[0], 200)
        self.assertIsNone(auto.read("auto.json", None))


if __name__ == "__main__":
    unittest.main()
