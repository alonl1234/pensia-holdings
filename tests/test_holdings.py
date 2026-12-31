"""Offline tests on a small made-up file in the official structure. Run: python3 -m unittest discover tests"""
import contextlib, io, json, os, sys, tempfile, unittest, zipfile
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "pensia-holdings", "scripts"))
import holdings as h  # noqa: E402

V = 'שווי הוגן (באלפי ש"ח)'


def book(path, name="999999999_gm_p_0326.xlsx", q="03", declared=1000):
    head = ["מספר מסלול", "שם מנפיק", "שם נייר ערך", "מספר נייר ערך", "מדינה לפי חשיפה כלכלית", V]
    sheets = {
        "עמוד פתיחה": [["יש לבחור את רבעון הדיווח:", None, q], ["יש לבחור את שנת הדיווח:", None, 2026],
                       ["יש לבחור את הגוף המוסדי:", None, "חברה לדוגמה"], ["ח.פ. הגוף המוסדי:", None, 999999999], ["שם קובץ לשמירה", None, name]],
        "סכום נכסים": [["אפיק", V], ["מזומנים ושווי מזומנים", 300], [h.STOCKS, "700.000"], [h.TOTAL, declared], ["מסגרות אשראי", 50]],
        "מזומנים ושווי מזומנים": [["מספר מסלול", "שם הבנק", V], [1, "בנק", 300]],
        # the same security twice (part of it lent out), a text number, and another track
        h.STOCKS: [head, [1, "א", "מניה א", "IL001", "ישראל", "1,100.0"], [1, "א", "מניה א", "IL001", "ישראל", -900],
                   ["2", "ב", "מניה ב", "US002", 'ארה"ב', 500]],
        "מסגרות אשראי": [["מספר מסלול", "שם הלוואה", V], [1, "הלוואה", 50]],
    }
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>' % (ns, r, "".join(
            '<sheet name="%s" sheetId="%d" r:id="r%d"/>' % (escape(n), i, i) for i, n in enumerate(sheets, 1))))
        z.writestr("xl/_rels/workbook.xml.rels", "<Relationships>%s</Relationships>" % "".join(
            '<Relationship Id="r%d" Target="worksheets/s%d.xml"/>' % (i, i) for i in range(1, len(sheets) + 1)))
        for i, rows in enumerate(sheets.values(), 1):
            x = ""
            for n, row in enumerate(rows, 1):
                x += "<row>" + "".join(
                    ('<c r="%s%d"><v>%s</v></c>' % (chr(65 + k), n, v)) if isinstance(v, (int, float)) else
                    '<c r="%s%d" t="inlineStr"><is><t>%s</t></is></c>' % (chr(65 + k), n, escape(v))
                    for k, v in enumerate(row) if v is not None) + "</row>"
            z.writestr("xl/worksheets/s%d.xml" % i, '<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>' % (ns, x))


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.old, h.CACHE = h.CACHE, os.path.join(self.d.name, "store")
        self.addCleanup(setattr, h, "CACHE", self.old)
        self.x = os.path.join(self.d.name, "a.xlsx")

    def run_cli(self, *a):
        o, e = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
            rc = h.main(list(a))
        return rc, o.getvalue(), e.getvalue()

    def test_reads_everything_once(self):
        book(self.x)
        d = h.parse(self.x)
        self.assertEqual((d["quarter"], d["fund"], sorted(d["tracks"])), ("2026Q3", "gm", ["1", "2"]))
        self.assertAlmostEqual(d["read"], 1000)
        self.assertEqual(h.check(d), 0)

    def test_show_shares(self):
        book(self.x)
        self.run_cli("add", self.x)
        s = json.loads(self.run_cli("show", "1", "--json")[1])
        self.assertEqual((s["stocks"][0]["pct"], s["mix"][0]["pct"]), (40.0, 60.0))

    def test_gap_is_reported(self):
        book(self.x, declared=2000)
        self.assertIn("שימו לב", self.run_cli("add", self.x)[1])

    def test_rejects_other_types_and_junk(self):
        book(self.x, name="999999999_ca_p_0326.xlsx")
        self.assertEqual(self.run_cli("add", self.x)[0], 1)
        with open(self.x, "w") as f:
            f.write("<html>")
        rc, _, e = self.run_cli("add", self.x)
        self.assertEqual(rc, 1)
        self.assertNotIn("Traceback", e)

    def test_quarters(self):
        for q in ("02", "03"):
            book(self.x, q=q)
            self.run_cli("add", self.x)
        self.assertEqual(h.pick("1")[1]["quarter"], "2026Q3")
        self.assertEqual(h.pick("1@2026Q2")[1]["quarter"], "2026Q2")

    def test_every_company_has_a_link(self):
        for c in h.load("companies.json"):
            rc, out, _ = self.run_cli("where", c["name"])
            self.assertEqual(rc, 0)
            self.assertIn("https://", out)

    def test_never_goes_online(self):
        with open(h.__file__, encoding="utf-8") as f:
            self.assertNotRegex(f.read(), r"urllib|socket|requests|subprocess|curl")


if __name__ == "__main__":
    unittest.main()
