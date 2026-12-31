"""Builds the site into site/dist: python3 site/build.py [--url https://the.address/]

Needs only Python. Run site/data.py first for this month's figures, and site/docs.py for the PDF and the Excel file.
"""
import html, json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), "skills", "pensia-holdings")
OUT = os.path.join(HERE, "dist")
sys.path.insert(0, os.path.join(TOOL, "scripts"))
import auto  # noqa: E402
import tracks  # noqa: E402

REPO = "https://github.com/alonl1234/pensia-holdings"
CONTACT = ""  # name, email and phone for accessibility requests: the law asks for them once the site is public
FIRST = "mixliq"  # the label that opens the page
WORDS = {5: "חמש", 6: "שש", 7: "שבע", 8: "שמונה", 9: "תשע"}
CHATS = [("Claude", "https://claude.ai/new"), ("ChatGPT", "https://chatgpt.com/"), ("Gemini", "https://gemini.google.com/app"), ("Grok", "https://grok.com/")]
# From each company's own logo, then lightened or darkened to stay readable: light page, dark page.
COLORS = {
    "מנורה מבטחים": ("#7a22b8", "#c08cf0"), "הראל": ("#b98500", "#f8b808"), "כלל": ("#2f66f2", "#6f97ff"), "מגדל": ("#08084a", "#c3c9f7"), "הפניקס": ("#f0431a", "#ff7550"),
    "מיטב": ("#07a862", "#22dc8e"), "מור": ("#14a0a6", "#58c5c7"), "אלטשולר שחם": ("#00663f", "#2f9c6c"), "אנליסט": ("#4f93cf", "#8cc0ee"), "ילין לפידות": ("#085898", "#3f8fd0"),
}
SHELF = [("study", "השתלמות"), ("gemel", "גמל"), ("invest", "גמל להשקעה"), ("child", "לכל ילד"), ("pension", "פנסיה"), ("general", "פנסיה משלימה")]
JAR = "M24 31H96C96 37 114 38 114 56V182A16 16 0 0 1 98 198H22A16 16 0 0 1 6 182V56C6 38 24 37 24 31Z"
esc = html.escape


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def fill(text, values):
    def one(m):
        if m[1] not in values:
            raise SystemExit("missing value: " + m[1])
        return str(values[m[1]])
    return re.sub(r"\{\{(\w+)\}\}", one, text)


def span(v):
    return "%d%%" % v[0] if min(v) == max(v) else "%d%% עד %d%%" % (min(v), max(v))


def jars(firms, rows, name):
    """One jar for each company, always in the same place, filled to the share of stocks."""
    out = []
    for i, f in enumerate(firms):
        r = next((r for r in rows if r["i"] == i and not r.get("new")), None)
        v = min(100, r["x"][0]) / 100 if r else 0
        out.append('<li style="--c:var(--c%d)"><button type="button" data-i="%d"%s><span class="pot"><svg viewBox="0 0 120 200" aria-hidden="true"><rect class="lid" x="24" y="6" width="72" height="22" rx="5" fill="var(--lid)"/>'
                   '<path class="glass" d="%s" fill="var(--glass)"/><g clip-path="url(#jar)"><rect class="liq" style="--v:%s" y="46" width="120" height="152" fill="var(--c)"/></g></svg><span class="tag" aria-hidden="true">%s</span></span>'
                   '<span class="foot"><b>%s</b><span class="vh"> במניות, </span><i>%s</i></span></button></li>'
                   % (i, i, "" if r else " disabled", JAR, v, esc(name) if r else "אין מסלול כזה", "%d%%" % r["x"][0] if r else "", esc(f)))
    return "".join(out)


def shelf(firms, rows, drawn):
    out = []
    for i, (f, r) in enumerate(zip(firms, rows)):
        cells = []
        for k, label in SHELF:
            n = r["n"].get(k, 0)
            unit = '<b>%d</b><i style="--k:%d" aria-hidden="true"></i>' % (n, n)
            if not n:
                cells.append('<td class="no" data-l="%s">אין</td>' % label)
            elif k in drawn:
                cells.append('<td data-l="%s"><button type="button" data-k="%s" data-i="%d">%s</button></td>' % (label, k, i, unit))
            else:
                cells.append('<td data-l="%s"><div>%s</div></td>' % (label, unit))
        out.append('<tr style="--c:var(--c%d)"><th scope="row">%s%s</th>%s</tr>' % (i, esc(f), "<small>גם ניהול אישי</small>" if r["self"] else "", "".join(cells)))
    return "".join(out)


def twin(firms, data):
    """Two companies, one label, the same percentages, and still a different year."""
    best = None
    rows = [r for r in data if "y" in r and not r.get("odd")]
    year = lambda r: 1e5 * __import__("math").prod(1 + q / 1e4 for q in r["y"][-12:])
    for a in rows:
        for b in rows:
            if a["i"] < b["i"] and a["x"][:2] == b["x"][:2]:
                gap = abs(year(a) - year(b))
                if not best or gap > best[2]:
                    best = (a["x"][0], a["x"][1], gap)
    return best if best and best[2] >= 3000 else None


def chat(name, url):
    """The chat's name, with its official logo when site/logos holds one."""
    logo = next((x for x in ("logos/%s.svg" % name.lower(), "logos/%s.png" % name.lower()) if os.path.exists(os.path.join(HERE, x))), None)
    return '<a href="%s" lang="en">%s%s</a>' % (url, '<img src="%s" alt="" height="20"> ' % logo if logo else "", name)


def size(path):
    """Width and height of a WebP picture."""
    with open(path, "rb") as f:
        b = f.read(40)
    if b[12:16] == b"VP8X":
        return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
    if b[12:16] == b"VP8L":
        n = int.from_bytes(b[21:25], "little")
        return 1 + (n & 0x3FFF), 1 + (n >> 14 & 0x3FFF)
    return int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF


def older(page):
    """Browsers from before light-dark() (spring 2024) get the light page, with the chart on its dark ground."""
    pair, test = r"light-dark\((#\w+),(#\w+)\)", "(color:light-dark(#fff,#000))"
    rule = re.search(r":root\{color-scheme:light dark;(.*?)\}", page)
    light = re.sub(pair, r"\1", rule[1])
    dark = ";".join(x for x in re.sub(pair, r"\2", rule[1]).split(";") if x.startswith("--") and not x.startswith(("--bg:", "--card:", "--f:")))
    return page.replace(rule[0], ":root{%s}\n@supports %s{%s}\n@supports not %s{html #worth{%s}}" % (light, test, rule[0], test, dark))


def main(args):
    url = args[args.index("--url") + 1].rstrip("/") + "/" if "--url" in args else ""
    if url and not CONTACT:
        raise SystemExit("before the site is public, fill CONTACT in site/build.py: name, email and phone for accessibility requests")
    d = json.loads(read(HERE, "data.json"))
    firms, study = d["firms"], d["tracks"]["study"]
    names = {t: tracks.TYPES[t] for t in tracks.TYPES if any(t in d["tracks"][k] for k in d["tracks"])}
    first = [r for r in study[FIRST] if not r.get("new")]
    eq = [r["x"][0] for r in first]
    if len(eq) < 5 or max(eq) - min(eq) < 25:
        raise SystemExit("the opening example no longer holds: choose another label for FIRST")
    pair = twin(firms, study[FIRST])
    fresh = ["<b>%s:</b> %s" % (esc(f), esc(", ".join(r["new"]))) for f, r in zip(firms, d["shelf"]) if r["new"]]
    v = {
        "PERIOD": d["label"], "REPO": REPO, "N": len(firms), "ALL": "{:,}".format(d["all"]),
        "GEMEL": auto.RES[0][0], "PENSION": auto.RES[1][0],
        "TABLE": "\n".join("| %s | %s | %s |" % (names[t][0], *(span([r["x"][j] for r in study[t] if not r.get("new")]) for j in (0, 1))) for t in names if t in study),
    }
    prompt = fill(read(HERE, "prompt.template.md"), v).strip()
    if "<" in prompt:
        raise SystemExit("unexpected markup in the chat instructions")
    chats = [chat(*c) for c in CHATS]
    page = {k: {t: [{x: r[x] for x in ("i", "x", "from", "y", "odd", "new") if x in r} for r in rows] for t, rows in kinds.items()} for k, kinds in d["tracks"].items()}
    dw, dh = size(os.path.join(HERE, "screen-light.webp"))
    mw, mh = size(os.path.join(HERE, "screen-m-light.webp"))
    v.update({
        "COLORS": ";".join("--c%d:light-dark(%s,%s)" % ((i,) + COLORS[f]) for i, f in enumerate(firms)),
        "MARK": '<svg viewBox="0 0 120 200" aria-hidden="true"><rect x="24" y="6" width="72" height="22" rx="5" fill="var(--lid)"/><path d="%s" fill="var(--glass)"/><g clip-path="url(#jar)"><rect y="104" width="120" height="94" fill="#ff7a2b"/></g></svg>' % JAR,
        "HOOK": '%s החברות הגדולות מציעות קרן השתלמות בשם "%s". באחת %d%% מהכסף חשוף למניות, באחרת %d%%. הכלי החינמי הזה מראה מה יש בפנים.' % (WORDS[len(eq)] + " מעשר" if len(eq) in WORDS else "כל עשר", names[FIRST][0], min(eq), max(eq)),
        "RANGE": '"%s": %d%% עד %d%% במניות.' % (names[FIRST][0], min(eq), max(eq)),
        "JARS": jars(firms, study[FIRST], names[FIRST][0]),
        "SHELF": shelf(firms, d["shelf"], d["tracks"]), "MOST": max(max(r["n"].values()) for r in d["shelf"]) + 1,
        "NEW": '<div class="new"><h3>חדש ב-%d</h3><p>%s</p></div>' % (d["year"], ". ".join(fresh) + ".") if fresh else "",
        "TWIN": '<p class="lead">שתי חברות, אותו שם מסלול ואותם אחוזים: %d%% במניות ו-%d%% בחו"ל. ועדיין, בשנה האחרונה, הפרש של %s ₪ על כל 100,000 ₪. כדי להבין למה, צריך לראות את המניות.</p>' % (pair[0], pair[1], "{:,}".format(int(pair[2] / 100) * 100)) if pair else '<p class="lead">האחוזים מראים כמה. הכלי מראה באילו מניות.</p>',
        "CHATS": ", ".join(chats[:-1]) + " או " + chats[-1],
        "CONTACT": esc(CONTACT) or 'אפשר <a href="%s/issues/new/choose">לכתוב לנו בגיטהאב</a>. שם, מייל וטלפון לפניות נגישות יתווספו לפני שהדף נפתח לציבור.' % REPO,
        "DW": dw, "DH": dh, "MW": mw, "MH": mh,
        "ALT": "המסך של הכלי במחשב: צנצנות של כמה מסלולים זו לצד זו, ומתחתיהן טבלה עם אחוז המניות, חו\"ל ומט\"ח ומה השתנה מהחודש הקודם.".replace('"', "&quot;"),
        "SOCIAL": '<link rel="canonical" href="%s">\n<meta property="og:title" content="איזה מסלול? ומה יש בפנים?">\n<meta property="og:description" content="השוואה חינמית של מסלולי גמל והשתלמות, מנתוני רשות שוק ההון.">\n<meta property="og:type" content="website">\n<meta property="og:locale" content="he_IL">\n<meta property="og:url" content="%s">\n<meta property="og:image" content="%sshare.png">\n<meta name="twitter:card" content="summary_large_image">\n' % (url, url, url) if url else "",
        "DATA": json.dumps({"period": d["period"], "label": d["label"], "firms": firms, "names": names, "tracks": page}, ensure_ascii=False, separators=(",", ":")),
        "PROMPT": prompt,
        "SCRIPT": read(HERE, "app.js").strip(),
    })
    if "</" in v["DATA"] or "</script" in v["SCRIPT"]:
        raise SystemExit("unexpected markup in the data or in the script")
    v["ACCESS"] = fill(read(HERE, "access.html"), v)
    done = older(fill(read(HERE, "template.html"), v))
    os.makedirs(os.path.join(OUT, "fonts"), exist_ok=True)
    for name, text in (("index.html", done), ("prompt.md", prompt + "\n")):
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    for f in os.listdir(os.path.join(TOOL, "assets", "fonts")):
        shutil.copyfile(os.path.join(TOOL, "assets", "fonts", f), os.path.join(OUT, "fonts", f))
    shutil.copyfile(os.path.join(TOOL, "assets", "icon.svg"), os.path.join(OUT, "icon.svg"))
    for f in ("screen-light.webp", "screen-dark.webp", "screen-m-light.webp", "screen-m-dark.webp", "share.png"):
        if os.path.exists(os.path.join(HERE, f)):
            shutil.copyfile(os.path.join(HERE, f), os.path.join(OUT, f))
    if os.path.isdir(os.path.join(HERE, "logos")):
        shutil.copytree(os.path.join(HERE, "logos"), os.path.join(OUT, "logos"), dirs_exist_ok=True)
    print("%s: %d KB, instructions %d characters" % (d["label"], len(done.encode()) // 1024, len(prompt)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
