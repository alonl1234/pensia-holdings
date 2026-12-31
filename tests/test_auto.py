"""Offline tests of the background follower. Run: python3 -m unittest discover tests"""
import contextlib, datetime, io, json, os, plistlib, re, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "skills", "pensia-holdings", "scripts"), HERE]
import auto  # noqa: E402
import holdings as h  # noqa: E402
from test_holdings import book  # noqa: E402

DAY = datetime.date(2026, 12, 31)


def months(*eq):
    return {"1": {str(202610 + i): {"eq": e, "ab": 10.0, "fx": 5.0, "name": "<b>מסלול</b>"} for i, e in enumerate(eq)}}


class Auto(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir, self.inbox = os.path.join(t.name, "data"), os.path.join(t.name, "dl")
        os.mkdir(self.inbox)
        for p in (mock.patch.object(h, "CACHE", self.dir), mock.patch.object(auto, "notify"),
                  mock.patch.object(h, "names", lambda: {"1": {"n": "מסלול לדוגמה", "f": "מור", "k": "study", "t": "stocks"}})):
            p.start()
            self.addCleanup(p.stop)
        self.net = mock.patch.object(auto, "fetch", return_value=months(50.0, 50.2)).start()
        self.addCleanup(mock.patch.stopall)
        auto.write("auto.json", {"tracks": ["1"], "folders": [self.inbox]})

    def kinds(self, today=DAY):
        items, self.log = auto.run(today=today)
        return [i["kind"] for i in items], items

    def file(self, q, name):
        p = os.path.join(self.inbox, name)
        book(p, q=q)
        return p

    def test_silent_when_nothing_changed(self):
        self.assertEqual(self.kinds()[0], ["month", "file"])
        self.assertEqual(self.kinds()[0], [])
        self.assertEqual(auto.notify.call_count, 1)

    def test_blocked_folder_does_not_hang(self):
        import time
        with mock.patch.object(auto.os, "scandir", side_effect=lambda p: time.sleep(2) or []):
            with self.assertRaises(PermissionError):
                auto.listing(self.inbox, wait=0.1)

    def test_new_month_is_reported_once(self):
        self.kinds()
        self.net.return_value = months(50.0, 50.2, 47.0)
        k, items = self.kinds()
        self.assertEqual((k, items[0]["lines"], items[0]["when"]), (["month"], ["מניות: מ-50.2% ל-47.0%"], "12/2026"))
        self.assertEqual(self.kinds()[0], [])

    def test_downloaded_file_is_picked_up_and_compared(self):
        self.file("02", "a.xlsx")
        self.assertIn("quarter", self.kinds()[0])
        with mock.patch.object(h, "group", wraps=h.group):
            self.file("03", "any name (1).xlsx")
            k, items = self.kinds()
        self.assertEqual((k, items[0]["when"], items[0]["since"]), (["quarter"], "2026Q3", "2026Q2"))
        self.assertEqual(self.kinds()[0], [])

    def test_no_reminder_once_the_file_is_here(self):
        self.file("03", "a.xlsx")
        self.assertNotIn("file", self.kinds()[0])

    def test_reminder_once_a_week(self):
        self.assertIn("file", self.kinds()[0])
        self.assertNotIn("file", self.kinds(DAY + datetime.timedelta(3))[0])
        self.assertIn("file", self.kinds(DAY + datetime.timedelta(7))[0])

    def test_change_lines(self):
        def d(q, **s):
            return {"company": "x", "quarter": q, "tracks": {"1": {h.STOCKS: {k: [k, "", "", v] for k, v in s.items()}}}}
        with mock.patch.object(h, "stored", return_value=[d("2026Q2", A=50.0, B=50.0)]):
            self.assertEqual(auto.quarter_news("1", d("2026Q3", A=60.0, C=40.0))["lines"],
                             ["B יצאה: מ-50.0% ל-0.0%", "C נכנסה: מ-0.0% ל-40.0%", "A עלתה: מ-50.0% ל-60.0%"])

    def test_other_and_wrong_files(self):
        with open(os.path.join(self.inbox, "x.xlsx"), "w") as f:
            f.write("not a workbook")
        book(os.path.join(self.inbox, "bad.xlsx"), declared=2000)
        self.assertNotIn("quarter", self.kinds()[0])
        self.assertEqual(h.stored(), [])
        self.assertIn("bad.xlsx", " ".join(self.log))

    def test_no_network_is_not_a_crash(self):
        self.net.side_effect = OSError()
        self.file("03", "a.xlsx")
        self.assertEqual(self.kinds()[0], ["quarter"])
        self.assertTrue(self.log)

    def test_report_escapes_what_it_shows(self):
        self.net.return_value = months(50.0, 40.0)
        self.kinds()
        with open(auto.path("report.html"), encoding="utf-8") as f:
            t = f.read()
        self.assertIn("&lt;b&gt;", t)
        self.assertNotIn("<b>", t)

    def test_due_quarter(self):
        for day, q in (("2026-12-31", "2026Q3"), ("2026-11-28", "2026Q2"), ("2026-11-30", "2026Q3"), ("2027-03-02", "2026Q4"), ("2027-01-15", "2026Q3")):
            self.assertEqual(auto.due_quarter(datetime.date.fromisoformat(day)), q, day)

    def test_only_the_government_api(self):
        found = set()
        for name in os.listdir(os.path.dirname(auto.__file__)):
            if name.endswith(".py"):
                with open(os.path.join(os.path.dirname(auto.__file__), name), encoding="utf-8") as f:
                    text = re.sub(r'xmlns(:\w+)?="[^"]+"|"\{http://schemas[^"]+"', "", f.read())  # names of formats, not places the tool goes to
                found |= set(re.findall(r"https?://([\w.-]+)", text))
        self.assertEqual(found, {"data.gov.il", "127.0.0.1"})

    def test_policy_numbers_do_not_mix_with_gemel(self):
        mock.patch.stopall()
        rec = lambda i, e: {"FUND_ID": i, "FUND_NAME": "x", "REPORT_PERIOD": 202611, "TOTAL_ASSETS": 100, "STOCK_MARKET_EXPOSURE": e}
        with mock.patch.object(auto, "ask", side_effect=lambda res, **q: [rec(103, 80 if res == auto.RES[2][0] else 20)] if "103" in q["filters"] else []):
            got = auto.fetch(["103", "b103"])
        self.assertEqual((got["103"]["202611"]["eq"], got["b103"]["202611"]["eq"]), (20.0, 80.0))

    def test_the_list_refreshes_itself(self):
        mock.patch.stopall()
        def ask(res, **q):
            if q["limit"] == 1:
                return [{"REPORT_PERIOD": 202701}]
            self.assertEqual(json.loads(q["filters"])["REPORT_PERIOD"], [202701, 202612])
            return [{"FUND_ID": 77, "FUND_NAME": "הראל השתלמות עוקב מדד s1;p 500", "REPORT_PERIOD": p, "TOTAL_ASSETS": 200, "STOCK_MARKET_EXPOSURE": e, "FOREIGN_EXPOSURE": None,
                     "FUND_CLASSIFICATION": "קרנות השתלמות", "MANAGING_CORPORATION": "הראל פנסיה וגמל בע\"מ"} for p, e in ((202701, 190), (202612, 100))] if res == auto.RES[0][0] else []
        with mock.patch.object(h, "CACHE", self.dir), mock.patch.object(auto, "ask", side_effect=ask):
            got = auto.fetch(["77"], whole=True)
            self.assertEqual({p: x["eq"] for p, x in got["77"].items()}, {"202701": 95.0, "202612": 50.0})
            self.assertEqual(h.names()["77"], {"n": "הראל השתלמות עוקב מדד S&P 500", "f": "הראל", "k": "study", "t": "sp500"})
            self.assertGreater(len(h.names()), 1000)  # and the shipped list is still there
            self.assertIn("77", auto.followed({"tracks": [], "companies": ["הראל"]}))

    def test_daily_run_works_once_a_day(self):
        self.kinds()
        self.net.reset_mock()
        self.assertEqual(auto.run(today=DAY, daily=True), ([], []))
        self.net.assert_not_called()
        auto.run(today=DAY + datetime.timedelta(1), daily=True)
        self.net.assert_called_once()

    def test_python_with_no_certificates_gets_the_system_list(self):
        import ssl
        if not os.path.exists("/etc/ssl/cert.pem"):
            self.skipTest("no system list here")
        with mock.patch.object(ssl, "create_default_context", return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            c = auto.secure()
        self.assertGreater(c.cert_store_stats()["x509_ca"], 0)
        self.assertEqual((c.check_hostname, c.verify_mode), (True, ssl.CERT_REQUIRED))

    def test_setup_whole_company(self):
        with mock.patch.object(auto, "schedule"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(auto.main(["setup", "--company", "מור", "--folder", self.inbox]), 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(auto.main(["setup"]), 1)

    def test_setup_installs_a_copy_and_a_daily_run(self):
        with mock.patch.object(auto, "schedule") as s, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(auto.main(["setup", "1", "--folder", self.inbox]), 0)
        s.assert_called_once_with(True)
        self.assertTrue(os.path.exists(auto.path("app", "scripts", "auto.py")) and os.path.exists(auto.path("app", "data", "tracks.json")))

    @unittest.skipIf(os.name == "nt", "posix")
    def test_schedules(self):
        home = os.path.join(self.dir, "home")
        with mock.patch.dict(os.environ, HOME=home), mock.patch("subprocess.run") as r, mock.patch("sys.platform", "darwin"):
            auto.schedule(True)
            with open(auto.plist(), "rb") as f:
                p = plistlib.load(f)
            self.assertIn("run --daily --home", p["ProgramArguments"][2])
            self.assertIn(sys.executable, p["ProgramArguments"])
            auto.schedule(False)
            self.assertFalse(os.path.exists(auto.plist()))
        with mock.patch("subprocess.run") as r, mock.patch("sys.platform", "linux"):
            r.return_value = mock.Mock(returncode=0, stdout="1 2 * * * other\n0 0 * * * old # %s\n" % auto.LABEL)
            auto.schedule(True)
            new = r.call_args.kwargs["input"].splitlines()
            self.assertEqual((new[0], len(new)), ("1 2 * * * other", 2))
            auto.schedule(False)
            self.assertEqual(r.call_args.kwargs["input"], "1 2 * * * other\n")


if __name__ == "__main__":
    unittest.main()
