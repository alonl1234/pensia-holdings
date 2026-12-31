#!/usr/bin/env python3
"""Install once, then it runs by itself: follows your tracks and tells you when something changes.

Once a day, in the background:
1. Asks data.gov.il, the government's open data, for new monthly figures on your tracks.
2. Picks up a quarterly asset list you downloaded, reads it and compares it with the last one.
3. Reminds you, with a link, when a new quarterly list should be out.
It never visits the companies' sites: some of them forbid automated downloads.
"""
import argparse, datetime, html, json, os, plistlib, re, shlex, shutil, subprocess, sys, threading, urllib.parse, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holdings as h  # noqa: E402

API = "https://data.gov.il/api/3/action/datastore_search"
RES = [("a30dcbea-a1d2-482c-ae29-8f781f5025fb", ""), ("6d47d6b5-cb08-488b-b333-f1e717b1e1bd", ""),  # gemel, pension: 2024 onwards
       ("c6c62cc7-fe02-4b18-8f3e-813abfbb4647", "b")]  # insurance policies: numbers overlap with gemel, so they carry a "b"
SHOWN = [("eq", "STOCK_MARKET_EXPOSURE", "מניות"), ("ab", "FOREIGN_EXPOSURE", 'חו"ל'), ("fx", "FOREIGN_CURRENCY_EXPOSURE", 'מט"ח')]
LABEL = "il.pensia-holdings"
MONTH_STEP, STOCK_STEP = 1.0, 0.3  # percentage points worth telling about
DUE_DAYS, NAG_DAYS = 60, 7


def path(*p):
    return os.path.join(h.CACHE, *p)


def read(name, default):
    try:
        with open(path(name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except ValueError:
        raise h.Problem("הקובץ %s פגום. מוחקים אותו ומריצים setup שוב." % path(name))


def write(name, data):
    os.makedirs(h.CACHE, exist_ok=True)
    with open(path(name + ".tmp"), "w", encoding="utf-8") as f:
        f.write(data) if isinstance(data, str) else json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path(name + ".tmp"), path(name))


# ---------- monthly, automatic: the government's open data ----------
def ask(res, **q):
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(dict(q, resource_id=res)), headers={"User-Agent": "pensia-holdings/0.2"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if urllib.parse.urlsplit(r.geturl()).hostname != "data.gov.il":
            raise ValueError("unexpected redirect")
        return json.load(r)["result"]["records"]


def fetch(ids):
    """The last two months of every followed track: at most two requests per dataset."""
    out, cols = {}, ",".join(["FUND_ID", "FUND_NAME", "REPORT_PERIOD", "TOTAL_ASSETS"] + [c for _, c, _ in SHOWN])
    for res, tag in RES:
        mine = [int(i.lstrip("b")) for i in ids if i.startswith("b") == bool(tag)]
        if not mine:
            continue
        if len(mine) <= 100:
            want, limit = {"FUND_ID": mine}, 2 * len(mine)
        else:
            p = int(ask(res, limit=1, sort="REPORT_PERIOD desc", fields="REPORT_PERIOD")[0]["REPORT_PERIOD"])
            want, limit = {"REPORT_PERIOD": [p, p - 1 if p % 100 > 1 else p - 89]}, 9000
        wanted = set(mine)
        for x in ask(res, limit=limit, sort="REPORT_PERIOD desc", filters=json.dumps(want), fields=cols):
            a = h.number(x.get("TOTAL_ASSETS"))
            if a > 0 and x["FUND_ID"] in wanted:
                row = {k: round(h.number(x[c]) / a * 100, 1) for k, c, _ in SHOWN if x.get(c) is not None}
                out.setdefault(tag + str(x["FUND_ID"]), {})[str(x["REPORT_PERIOD"])] = dict(row, name=h.clean(x["FUND_NAME"]))
    return out


def monthly(cfg, state, log):
    try:
        got = fetch(cfg["tracks"])
    except (OSError, ValueError, KeyError) as e:
        log.append("לא הצלחתי להגיע לנתון החודשי של הרשות (%s). אנסה שוב מחר." % type(e).__name__)
        return []
    news, many = [], len(cfg["tracks"]) > 30
    for t in cfg["tracks"]:
        seen = state.setdefault("months", {}).setdefault(t, {})
        if t not in got:
            if not many:
                log.append("מסלול %s לא נמצא בנתון החודשי." % t)
            continue
        fresh = [m for m in sorted(got[t]) if m not in seen]
        seen.update(got[t])
        ms = sorted(seen)
        y, m = int(ms[-1][:4]), int(ms[-1][4:])
        if (datetime.date.today().year - y) * 12 + datetime.date.today().month - m > 3:
            if not any("גרסה חדשה" in x for x in log):
                log.append("הנתון החודשי האחרון למסלול %s הוא מ-%d/%d. ייתכן שהמאגר הוחלף ושצריך גרסה חדשה של הכלי." % (t, m, y))
        if not fresh or len(ms) < 2 or ms[-1] not in fresh:
            continue
        a, b = seen[ms[-2]], seen[ms[-1]]
        moves = [(n, a[k], b[k]) for k, _, n in SHOWN if k in a and k in b and abs(b[k] - a[k]) >= MONTH_STEP]
        if many and not moves:
            continue
        news.append({"kind": "month", "track": t, "title": b["name"], "when": "%s/%s" % (ms[-1][4:], ms[-1][:4]),
                     "lines": ["%s: מ-%s%% ל-%s%%" % (n, x, y) for n, x, y in moves]})
    return news


# ---------- quarterly: a file you downloaded is picked up by itself ----------
def is_list(p):
    try:
        with zipfile.ZipFile(p) as z:
            i = z.getinfo("xl/workbook.xml")
            return i.file_size < 5_000_000 and "סכום נכסים" in z.read(i).decode("utf-8", "ignore")
    except (OSError, KeyError, zipfile.BadZipFile):
        return False


def listing(folder, wait=8):
    """The xlsx files in a folder. macOS holds the call until the user answers its permission prompt, so do not wait forever."""
    got = []

    def look():
        try:
            got.append([(e.path, e.name, e.stat()) for e in os.scandir(folder) if e.name.lower().endswith(".xlsx") and not e.name.startswith("~$") and e.is_file()])
        except OSError as x:
            got.append(x)
    t = threading.Thread(target=look, daemon=True)
    t.start()
    t.join(wait)
    if not got:
        raise PermissionError
    if isinstance(got[0], OSError):
        raise got[0]
    return sorted(got[0], key=lambda e: e[2].st_mtime)


def collect(cfg, state, log):
    seen, news, following = state.setdefault("files", {}), [], set(cfg["tracks"])
    for folder in cfg["folders"]:
        try:
            files = listing(folder)
        except FileNotFoundError:
            continue
        except OSError:
            log.append("אין הרשאה לקרוא את התיקייה %s. מאשרים בחלון של המערכת, או גוררים את הקובץ למסך." % folder)
            continue
        for p, name, st in files:
            mark = "%d-%d" % (st.st_mtime, st.st_size)
            if seen.get(p) == mark or not is_list(p):
                continue
            seen[p] = mark
            try:
                d = h.parse(p)
            except h.Problem as x:
                log.append("%s: %s" % (name, x))
                continue
            gap = h.check(d)
            if gap is None or gap >= 0.5 or d["unread"]:
                log.append("%s: הקריאה לא תואמת לסכום שהחברה מצהירה, ולכן לא נשמר. אפשר לבדוק עם holdings.py add." % name)
                continue
            known = any((s["company_id"], s["fund"], s["quarter"]) == (d["company_id"], d["fund"], d["quarter"]) for s in h.stored())
            h.save(d, name)
            if known:
                continue
            for t in sorted(following & set(d["tracks"]), key=int):
                news.append(quarter_news(t, d))
    return news


def quarter_news(t, d):
    old = [s for s in h.stored() if t in s["tracks"] and s["quarter"] < d["quarter"]]
    base = {"kind": "quarter", "track": t, "title": h.names().get(t, {}).get("n", d["company"]), "when": d["quarter"]}
    if not old:
        top = h.group(d["tracks"][t], h.STOCKS)[:5]
        return dict(base, lines=["המניות הגדולות: " + ", ".join("%s %.1f%%" % (r["name"], r["pct"]) for r in top)] if top else [])
    prev = max(old, key=lambda s: s["quarter"])
    a, b = ({r["id"]: r for r in h.group(x["tracks"][t], h.STOCKS)} for x in (prev, d))
    rows = sorted(((b.get(k) or a[k])["name"], a.get(k, {}).get("pct", 0), b.get(k, {}).get("pct", 0)) for k in set(a) | set(b))
    rows = sorted((r for r in rows if abs(r[2] - r[1]) >= STOCK_STEP), key=lambda r: -abs(r[2] - r[1]))
    word = lambda x, y: "נכנסה" if x <= 0 else "יצאה" if y <= 0 else "עלתה" if y > x else "ירדה"
    lines = ["%s %s: מ-%.1f%% ל-%.1f%%" % (n, word(x, y), x, y) for n, x, y in rows[:10]]
    return dict(base, lines=lines, since=prev["quarter"])


# ---------- a reminder when a new list should be out ----------
def due_quarter(today):
    y, q = today.year, (today.month - 1) // 3
    for _ in range(4):
        if q == 0:
            y, q = y - 1, 4
        end = datetime.date(y + q // 4, q * 3 % 12 + 1, 1)
        if (today - end).days >= DUE_DAYS:
            return "%dQ%d" % (y, q)
        q -= 1


def reminders(cfg, state, today):
    q, out, asked, names = due_quarter(today), [], state.setdefault("asked", {}), h.names()
    have = {(t, d["quarter"]) for d in h.stored() for t in d["tracks"]}
    want = {}
    for t in cfg["tracks"]:
        n = names.get(t)
        if n and n["k"] != "insurance" and not any(a == t and b >= q for a, b in have):
            want.setdefault((n["f"], "pn" if n["k"] in ("pension", "general") else "gm"), []).append(n["n"])
    for (firm, fund), tr in sorted(want.items()):
        key = "%s_%s_%s" % (firm, fund, q)
        if key in asked and (today - datetime.date.fromisoformat(asked[key])).days < NAG_DAYS:
            continue
        try:
            c = h.company(firm)
        except h.Problem:
            continue
        asked[key] = today.isoformat()
        out.append({"kind": "file", "title": firm, "when": q, "link": c.get("open_pn", c["open"]) if fund == "pn" else c["open"],
                    "lines": ["עבור: " + (", ".join(tr) if len(tr) <= 5 else "%d מסלולים" % len(tr)), c["hint"]]})
    return out


# ---------- telling you ----------
HEAD = {"month": "נתון חודשי חדש", "quarter": "רשימת אחזקות חדשה", "file": "יש להוריד קובץ"}


def report(state, log):
    e = html.escape
    parts = []
    for day in reversed(state.get("news", [])):
        parts.append("<h2>%s</h2>" % e(day["date"]))
        for n in day["items"]:
            body = "".join("<li>%s</li>" % e(x) for x in n["lines"]) or "<li>אין שינוי משמעותי.</li>"
            link = '<p><a href="%s">לעמוד ההורדה</a></p>' % e(n["link"], True) if n.get("link", "").startswith("https://") else ""
            since = " (לעומת %s)" % n["since"] if n.get("since") else ""
            parts.append("<section><small>%s, %s%s</small><h3>%s</h3><ul>%s</ul>%s</section>" % (HEAD[n["kind"]], e(n["when"]), e(since), e(n["title"]), body, link))
    notes = "<h2>הערות מהריצה האחרונה</h2><ul>%s</ul>" % "".join("<li>%s</li>" % e(x) for x in log) if log else ""
    return """<!doctype html><html lang="he" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>המסלולים שלי</title>
<style>:root{color-scheme:light dark}body{font:17px/1.6 system-ui,sans-serif;max-width:46em;margin:auto;padding:32px 20px}section{border-top:1px solid #8888;padding:12px 0;margin:16px 0 0}h3{margin:0}ul{margin:6px 0;padding-inline-start:20px}</style>
<h1>המסלולים שלי</h1><p>ריצה אחרונה: %s. מספרים באחוזים מהמסלול. מידע להשוואה בלבד, לא המלצה.</p>%s%s</html>""" % (e(state.get("last_run", "")), "".join(parts) or "<p>עדיין אין עדכונים.</p>", notes)


def notify(text):
    """A desktop message. The text is passed as an argument, never as code."""
    if sys.platform == "darwin":
        cmd = ["osascript", "-e", "on run argv", "-e", "display notification (item 1 of argv) with title (item 2 of argv)", "-e", "end run", text, "סדר בפנסיה"]
    elif shutil.which("notify-send"):
        cmd = ["notify-send", "--", "סדר בפנסיה", text]
    elif os.name == "nt":
        cmd = ["msg", os.environ.get("USERNAME", "*"), text]
    else:
        return
    try:
        subprocess.run(cmd, timeout=20, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def run(quiet=False, today=None):
    cfg = read("auto.json", None)
    if not cfg:
        raise h.Problem('עוד לא הותקן. מתחילים כך: python3 scripts/auto.py setup "מור השתלמות מניות"')
    today, state, log = today or datetime.date.today(), read("state.json", {}), []
    os.makedirs(path("inbox"), exist_ok=True)
    items = monthly(cfg, state, log) + collect(cfg, state, log) + reminders(cfg, state, today)
    state["last_run"] = today.isoformat()
    if items:
        state["news"] = (state.get("news", []) + [{"date": today.isoformat(), "items": items}])[-60:]
    write("report.html", report(state, log))
    write("state.json", state)
    if items and not quiet:
        first = items[0]
        notify("%s: %s%s. הפירוט: report.html" % (HEAD[first["kind"]], first["title"], " ועוד %d" % (len(items) - 1) if len(items) > 1 else ""))
    return items, log


def say(items, log):
    for n in items:
        print("\n%s, %s: %s" % (HEAD[n["kind"]], n["when"], n["title"]))
        for x in n["lines"] or ["אין שינוי משמעותי."]:
            print("  " + x)
        if n.get("link"):
            print("  " + n["link"])
    if not items:
        print("אין חדש.")
    for x in log:
        print("הערה: " + x)


# ---------- the daily schedule ----------
def plist():
    return os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", LABEL + ".plist")


def job():
    return [sys.executable, path("app", "scripts", "auto.py"), "run"]


def cron(keep):
    old = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    lines = [x for x in old.stdout.splitlines() if LABEL not in x] if old.returncode == 0 else []
    if keep:
        env = "PENSIA_HOLDINGS_DIR=" + shlex.quote(h.CACHE)
        lines.append("17 10 * * * %s %s >/dev/null 2>&1 # %s" % (env, " ".join(map(shlex.quote, job())).replace("%", r"\%"), LABEL))
    subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=True)


def schedule(on):
    try:
        if sys.platform == "darwin":
            dom = "gui/%d" % os.getuid()
            subprocess.run(["launchctl", "bootout", dom + "/" + LABEL], capture_output=True)
            if on:
                os.makedirs(os.path.dirname(plist()), exist_ok=True)
                with open(plist(), "wb") as f:
                    plistlib.dump({"Label": LABEL, "ProgramArguments": job(), "StartCalendarInterval": {"Hour": 10, "Minute": 17},
                                   "EnvironmentVariables": {"PENSIA_HOLDINGS_DIR": h.CACHE}, "ProcessType": "Background"}, f)
                subprocess.run(["launchctl", "bootstrap", dom, plist()], check=True, capture_output=True)
            elif os.path.exists(plist()):
                os.remove(plist())
        elif os.name == "nt":
            if on:
                subprocess.run(["schtasks", "/Create", "/F", "/SC", "DAILY", "/ST", "10:17", "/TN", LABEL, "/TR", subprocess.list2cmdline(job())], check=True, capture_output=True)
            else:
                subprocess.run(["schtasks", "/Delete", "/F", "/TN", LABEL], capture_output=True)
        else:
            cron(on)
    except (OSError, subprocess.SubprocessError) as e:
        raise h.Problem("לא הצלחתי לקבוע ריצה יומית (%s). אפשר להריץ ידנית: python3 scripts/auto.py run" % type(e).__name__)


def resolve(text):
    n, q = h.names(), h.clean(text)
    if re.fullmatch(r"b?\d+", q.lower()):
        return q.lower()
    hit = [t for t, x in n.items() if all(w in x["n"] + " " + x["f"] for w in q.split())]
    exact = [t for t in hit if n[t]["n"] == q]
    if len(exact or hit) == 1:
        return (exact or hit)[0]
    raise h.Problem("אין מסלול בשם '%s'." % q if not hit else "יש כמה מסלולים כאלה, כותבים את המספר:\n" + "\n".join("  %s  %s" % (t, n[t]["n"]) for t in hit[:20]))


def cmd_setup(a):
    n, tracks = h.names(), [resolve(t) for t in a.tracks]
    for f in a.company or []:
        mine = [t for t in n if n[t]["f"] == f]
        if not mine:
            raise h.Problem("אין חברה בשם '%s'. יש: %s" % (f, ", ".join(sorted({x["f"] for x in n.values()}))))
        tracks += mine
    tracks = list(dict.fromkeys(tracks + (list(n) if a.all else [])))
    if not tracks:
        raise h.Problem("כותבים מסלולים, --company עם שם חברה, או --all לכל המסלולים.")
    app = path("app")
    if os.path.realpath(h.ROOT) != os.path.realpath(app):
        for f in ("scripts/holdings.py", "scripts/auto.py", "scripts/screen.py", "scripts/screen.html", "data/companies.json", "data/tracks.json"):
            os.makedirs(os.path.dirname(os.path.join(app, f)), exist_ok=True)
            shutil.copyfile(os.path.join(h.ROOT, f), os.path.join(app, f))
    folders = [path("inbox")] + [os.path.abspath(os.path.expanduser(f)) for f in (a.folder or ["~/Downloads"])]
    write("auto.json", {"tracks": tracks, "folders": folders})
    if not a.no_schedule:
        schedule(True)
    items, log = run(quiet=True)
    say(items, log)
    print("\n%s עוקב אחרי %d מסלולים.%s\nתיקיות שנסרקות: %s\nהדוח: %s\nלמסך: python3 scripts/screen.py\nלהסרה: python3 scripts/auto.py stop"
          % ("הותקן.", len(tracks), "" if a.no_schedule else " רץ לבד פעם ביום.", ", ".join(folders), path("report.html")))


def cmd_run(a):
    say(*run())


def cmd_status(a):
    cfg, st = read("auto.json", None), read("state.json", {})
    if not cfg:
        return print("לא מותקן.")
    n = h.names()
    print("ריצה אחרונה: %s\nהדוח: %s\n%d מסלולים:" % (st.get("last_run", "עוד לא"), path("report.html"), len(cfg["tracks"])))
    for t in cfg["tracks"][:30]:
        q = max((d["quarter"] for d in h.stored() if t in d["tracks"]), default="אין קובץ")
        m = max(st.get("months", {}).get(t, {}), default="אין")
        print("  %s  %s  [אחזקות: %s, חודשי: %s]" % (t, n.get(t, {}).get("n", ""), q, m))


def cmd_stop(a):
    schedule(False)
    if os.path.exists(path("auto.json")):
        os.remove(path("auto.json"))
    print("הריצה היומית הוסרה. הנתונים ששמרת נשארו ב-%s." % h.CACHE)


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="auto.py", description="מתקינים פעם אחת, והכלי עוקב לבד אחרי המסלולים שלך")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="התקנה, או החלפת רשימת המסלולים"); s.set_defaults(f=cmd_setup)
    s.add_argument("tracks", nargs="*", help="מספר מסלול או שם")
    s.add_argument("--company", action="append", help="כל המסלולים של חברה")
    s.add_argument("--all", action="store_true", help="כל המסלולים של כל החברות")
    s.add_argument("--folder", action="append", help="תיקייה שבה נשמרות ההורדות (ברירת מחדל: Downloads)")
    s.add_argument("--no-schedule", action="store_true", help="בלי ריצה יומית")
    for name, f, t in (("run", cmd_run, "בדיקה עכשיו"), ("status", cmd_status, "מה מותקן"), ("stop", cmd_stop, "הסרת הריצה היומית")):
        sub.add_parser(name, help=t).set_defaults(f=f)
    a = p.parse_args(argv)
    try:
        a.f(a)
    except h.Problem as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
