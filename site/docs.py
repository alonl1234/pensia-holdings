"""The two files people download from the site: python3 site/docs.py, after site/build.py.

seder-bapensia.xlsx: every track of the month, what it holds and what it returned (needs openpyxl).
seder-bapensia.pdf: the chat instructions, for whoever prefers to attach a file (needs Chrome or Chromium; CHROME points to another one).
"""
import glob, html, json, os, re, shutil, subprocess, sys, tempfile
from openpyxl import Workbook
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL, OUT = os.path.join(os.path.dirname(HERE), "skills", "pensia-holdings"), os.path.join(HERE, "dist")
sys.path[:0] = [HERE, os.path.join(TOOL, "scripts")]
import data  # noqa: E402
import tracks  # noqa: E402

FONT, BLUE = "Arial", "1238C9"
KINDS = [("study", "קרן השתלמות"), ("gemel", "קופת גמל"), ("invest", "גמל להשקעה"), ("child", "חיסכון לכל ילד"), ("pension", "פנסיה"), ("general", "פנסיה משלימה"), ("severance", "פיצויים")]
RIGHT = Alignment(horizontal="right", vertical="top", wrap_text=True, readingOrder=2)
USE = ["מצרפים את הקובץ הזה לשיחה עם Claude, ChatGPT, Gemini או Grok.", 'כותבים: "תעזור לי לפי המסמך".', "הצ׳אט ישאל באיזו חברה ובאיזה מסלול החיסכון, ויסביר איזה קובץ להוריד מאתר החברה."]


def page(wb, title, lines):
    """A sheet of text: (line, size, bold)."""
    w = wb.create_sheet(title)
    w.sheet_view.rightToLeft, w.sheet_view.showGridLines = True, False
    w.column_dimensions["A"].width, w.page_setup.paperSize = 92, 9
    w.page_setup.fitToWidth, w.page_setup.fitToHeight, w.sheet_properties.pageSetUpPr.fitToPage = 1, 0, True
    for i, (t, size, bold) in enumerate(lines, 1):
        c = w.cell(i, 1, t)
        c.font, c.alignment = Font(name=FONT, size=size, bold=bold, color=BLUE if bold else "0A1030"), RIGHT
        if t:
            c.data_type = "s"


def workbook(period, raw, prompt):
    label = "%s %d" % (data.MONTHS[period % 100 - 1], period // 100)
    wb = Workbook()
    wb.remove(wb.active)
    page(wb, "התחל כאן", [("סדר בפנסיה", 20, True), ("מה יש בתוך כל מסלול, %s. מידע להשוואה, לא ייעוץ ולא המלצה." % label, 12, False), (None, 11, False), ("מה יש בקובץ", 14, True),
         ("גיליון לכל סוג חיסכון. אפשר לסנן לפי חברה או לפי סוג מסלול.", 12, False),
         ('מניות, חו"ל ומט"ח: איזה חלק מהכסף חשוף לכל דבר. החלקים חופפים: מניה בחו"ל נספרת גם במניות וגם בחו"ל. מעל 100% קורה כשמשתמשים בחוזים.', 12, False),
         ("תשואה: לפני דמי ניהול ומס, מצטברת. תשואה בעבר לא מבטיחה תשואה בעתיד. תא ריק: אין נתון.", 12, False),
         ("בפנסיה חלק מהכסף מקבל תשואה מובטחת מהמדינה, ולכן גם מסלול מניות לא מגיע ל-100%.", 12, False),
         ("מקור: רשות שוק ההון דרך data.gov.il.", 12, False), (None, 11, False), ("לשאול צ׳אט על המסלול שלך", 14, True)]
         + [("%d. %s" % (i, x), 12, False) for i, x in enumerate(USE, 1)] + [('ההוראות לצ׳אט נמצאות בגיליון "הוראות לצ׳אט", בסוף הקובץ.', 12, False)])
    cols = [("חברה", 19, None), ("סוג מסלול", 22, None), ("שם המסלול", 58, None), ("מספר", 10, "0"), ("צבירה (מיליוני ₪)", 14, "#,##0"), ("מניות", 12, "0.0%"), ('חו"ל', 12, "0.0%"), ('מט"ח', 12, "0.0%"),
            ("תשואה מתחילת השנה", 13, "0.0%"), ("תשואה 3 שנים", 13, "0.0%"), ("תשואה 5 שנים", 13, "0.0%"), ("פתוח לכולם", 10, None)]
    count = {}
    for k, name in KINDS:
        rows = sorted((r for r in raw if r["k"] == k and r["a"] > 0), key=lambda r: (r["f"], tracks.TYPES[r["t"]][0] if r.get("t") else "תת", r["n"]))
        if not rows:
            continue
        s = wb.create_sheet(name)
        s.sheet_view.rightToLeft, s.sheet_view.showGridLines = True, False
        for j, (title, width, _) in enumerate(cols, 1):
            s.column_dimensions[get_column_letter(j)].width = width
            c = s.cell(1, j, title)
            c.font, c.fill, c.alignment = Font(name=FONT, bold=True, color="FFFFFF"), PatternFill("solid", fgColor=BLUE), Alignment(horizontal="right", vertical="center", wrap_text=True, readingOrder=2)
        s.row_dimensions[1].height = 34
        for i, r in enumerate(rows, 2):
            share = [None if r[c] is None else round(r[c] / 100, 4) for c in ("eq", "ab", "fx")]
            back = [None if r[c] is None else round(r[c] / 100, 4) for c in ("ytd", "y3", "y5")]
            for j, v in enumerate([r["f"], tracks.TYPES[r["t"]][0] if r.get("t") else "אחר", r["n"], r["id"], r["a"]] + share + back + ["כן" if r["pub"] else "לא"], 1):
                c = s.cell(i, j, v)
                c.font, c.alignment = Font(name=FONT, size=10), Alignment(horizontal="right", vertical="center", readingOrder=2 if j < 4 else 0)
                if cols[j - 1][2]:
                    c.number_format = cols[j - 1][2]
        for j, color in ((6, "FF7A2B"), (7, "8FB0FF"), (8, "8FDCB8")):
            s.conditional_formatting.add("%s2:%s%d" % (get_column_letter(j), get_column_letter(j), len(rows) + 1), DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color=color))
        s.freeze_panes = "D2"
        s.auto_filter.ref = "A1:%s%d" % (get_column_letter(len(cols)), len(rows) + 1)
        s.page_setup.orientation, s.page_setup.paperSize, s.page_setup.fitToWidth, s.page_setup.fitToHeight = "landscape", 9, 1, 0
        s.sheet_properties.pageSetUpPr.fitToPage = True
        s.print_title_rows = "1:1"
        count[name] = len(rows)
    page(wb, "הוראות לצ׳אט", [(re.sub(r"^## ", "", t) or None, 13 if t.startswith("## ") else 11, t.startswith("## ")) for t in prompt.split("\n")])
    wb.save(os.path.join(OUT, "seder-bapensia.xlsx"))
    print("xlsx:", count, sum(count.values()))


def body(prompt):
    """The few signs the instructions use: headings, bullets, a table and paragraphs."""
    out, table = [], []

    def flush():
        if table:
            rows = [[html.escape(c.strip()) for c in t.strip("|").split("|")] for t in table if not re.match(r"^\|[-|]+$", t)]
            cell = lambda tag, r: "<tr>" + "".join("<%s>%s</%s>" % (tag + (' scope="col"' if tag == "th" else ""), c, tag) for c in r) + "</tr>"
            out.append("<table><thead>" + cell("th", rows[0]) + "</thead><tbody>" + "".join(cell("td", r) for r in rows[1:]) + "</tbody></table>")
            table.clear()
    for t in prompt.split("\n"):
        if t.startswith("|"):
            table.append(t)
            continue
        flush()
        e, step = html.escape(t), re.match(r"^\d+\. (.*)", t)
        if t.startswith("## "):
            out.append("<h2>%s</h2>" % e[3:])
        elif t.startswith("- "):
            out.append("<ul><li>%s</li></ul>" % e[2:])
        elif step:
            out.append("<ol><li>%s</li></ol>" % html.escape(step[1]))
        elif t:
            out.append("<p>%s</p>" % e)
    flush()
    return "".join(out).replace("</ul><ul>", "").replace("</ol><ol>", "")


def chrome():
    found = [os.environ.get("CHROME")] + [shutil.which(x) for x in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")] + sorted(
        glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")) + glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome")) + ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    return next((x for x in found if x and os.path.exists(x)), None) or sys.exit("Chrome was not found: set CHROME to its path")


def pdf(prompt):
    font = "".join("@font-face{font-family:Plex;font-weight:%s;src:url(file://%s/assets/fonts/plex-%s-%s.woff2);unicode-range:%s}" % (w, TOOL, s, w, u)
                   for w in ("400", "600", "700") for s, u in (("hebrew", "U+20,U+2D,U+A0,U+5B0-5F4,U+20AA"), ("latin", "U+21-2C,U+2E-7E,U+2010-2027")))
    text = """<!DOCTYPE html><html lang="he" dir="rtl"><meta charset="utf-8"><title>סדר בפנסיה: הוראות לצ׳אט</title><style>%s
@page{size:A4;margin:17mm 18mm}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}body{font:11.5pt/1.5 Plex,Arial,sans-serif;color:#0a1030;margin:0}h1{font-size:30pt;line-height:1.1;margin:0 0 4pt;letter-spacing:-.03em}h2{font-size:15pt;margin:15pt 0 4pt;break-after:avoid;color:#1238c9}p{margin:0 0 5pt}ul,ol{margin:0 0 6pt;padding-inline-start:18pt}li{margin-bottom:2pt}
.top{background:#1238c9;color:#fff;border-radius:10pt;padding:16pt 18pt;margin-bottom:14pt}.top h1,.top h2{color:#fff}.top h2{margin:10pt 0 2pt;font-size:13pt}.top ol{margin:0}table{border-collapse:collapse;width:100%%;margin:6pt 0 8pt;break-inside:avoid}td,th{border-bottom:.75pt solid #b9c4e4;padding:3.5pt 4pt;text-align:right}th{border-bottom:1.5pt solid #0a1030}</style>
<div class="top"><h1>סדר בפנסיה</h1><p>איזה מסלול, ומה יש בפנים? מידע להשוואה, לא ייעוץ ולא המלצה.</p><h2>איך משתמשים</h2><ol>%s</ol></div>%s</html>""" % (font, "".join("<li>%s</li>" % html.escape(x) for x in USE), body(prompt))
    with tempfile.TemporaryDirectory() as t:
        src = os.path.join(t, "page.html")
        with open(src, "w", encoding="utf-8") as f:
            f.write(text)
        to = os.path.join(OUT, "seder-bapensia.pdf")
        subprocess.run([chrome(), "--headless=new", "--no-sandbox", "--disable-gpu", "--allow-file-access-from-files", "--user-data-dir=" + os.path.join(t, "profile"), "--no-pdf-header-footer",
                        "--export-tagged-pdf", "--generate-pdf-document-outline", "--virtual-time-budget=4000", "--print-to-pdf=" + to, "file://" + src], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    print("pdf:", os.path.getsize(to) // 1024, "KB")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with open(os.path.join(OUT, "prompt.md"), encoding="utf-8") as f:
        text = f.read().strip()
    with open(os.path.join(HERE, "data.json"), encoding="utf-8") as f:
        month, _, everything = data.current(json.load(f)["period"])  # the same month as the page
    workbook(month, everything, text)
    pdf(text)
