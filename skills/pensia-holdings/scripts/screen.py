#!/usr/bin/env python3
"""The visual screen: python3 scripts/screen.py [tracks]

Opens a page in your browser, served from this computer only (127.0.0.1), where you
search a track, see what is inside, compare up to four and drop in an asset list.
Goes online only to data.gov.il, through auto.py. Closes by itself when unused.
"""
import argparse, contextlib, datetime, io, json, os, re, secrets, sys, tempfile, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auto  # noqa: E402
import holdings as h  # noqa: E402
import shortcut  # noqa: E402
import tracks as kinds  # noqa: E402

MAX_FILE, IDLE, MOST = 200 * 1024 * 1024, 30 * 60, 4
LOCK = threading.Lock()
# The official file has some thirty sheets. The jar shows six families; the full list is under it. The first match wins.
FAMILIES = [("אחר", "נגזרים|אופצי|חוזים|מובנים"), ("לא סחיר", "^לא סחיר|קרנות השקעה|הלוואות|מקרקעין|מוחזקות|מובטח"), ("מניות", "^מניות"),
            ("קרנות סל ונאמנות", "^קרנות סל|^קרנות נאמנות"), ("אג\"ח", "איגרות חוב|ניירות ערך מסחריים"), ("מזומן", "מזומנים|פיקדונות")]
ORDER = ["מניות", "קרנות סל ונאמנות", "אג\"ח", "לא סחיר", "מזומן", "אחר"]


def months():
    """The last two monthly figures of every track, asked for once a day. Without internet: the last ones there are."""
    kept, today = auto.read("all.json", {}), datetime.date.today().isoformat()
    if kept.get("date") == today:
        return kept["months"], None
    try:
        got = auto.fetch(list(h.names()), True)
        if not got:
            raise ValueError("empty")
    except (OSError, ValueError, KeyError, IndexError):
        old = h.months()
        last = max((p for m in old.values() for p in m), default="")
        return old, "אין כרגע חיבור לאתר הנתונים של הממשלה. מוצגים נתוני %s/%s." % (last[4:], last[:4])
    auto.write("all.json", {"date": today, "months": got})
    return got, None


def layers(tr):
    """What the jar shows: a few families of assets, in percent of the track."""
    base, out = h.total(tr), dict.fromkeys(ORDER, 0.0)
    for sheet, cells in tr.items():
        name = next((n for n, r in FAMILIES if re.search(r, sheet)), "אחר")
        out[name] += sum(c[3] for c in cells.values()) / base * 100
    return [[n, round(v, 1)] for n, v in out.items() if round(v, 1)]


def start():
    ms, trouble = months()
    saved = {}
    for d in h.stored():
        for t in d["tracks"]:
            saved.setdefault(t, []).append(d["quarter"])
    firms = {}
    for c in h.load("companies.json"):
        firms[c["name"]] = {"gm": c["open"], "pn": c.get("open_pn", c["open"]), "hint": c["hint"]}
    cfg, state = auto.read("auto.json", None), auto.read("state.json", {})
    return {"tracks": {t: [x["n"], x["f"], x["k"], x.get("t", "")] for t, x in h.names().items()}, "types": {k: v[0] for k, v in kinds.TYPES.items()},
            "months": ms, "trouble": trouble, "saved": saved, "firms": firms, "following": auto.followed(cfg) if cfg else [], "last_run": state.get("last_run"),
            "news": state.get("news", [])[-6:][::-1], "icon": shortcut.exists()}


def board(tracks):
    """Side by side: what each chosen track holds, from the asset lists saved here."""
    cols, seen = [], {}
    for t in tracks:
        try:
            _, d, tr = h.pick(t)
            s = h.summary(t, 12)
        except h.Problem:
            continue
        news = auto.quarter_news(t, d)
        rows = {r["id"]: r for r in h.group(tr, h.STOCKS)}
        seen[t] = rows
        cols.append({"track": t, "quarter": s["quarter"], "assets_m": s["assets_m"], "mix": {m["name"]: m["pct"] for m in s["mix"]}, "layers": layers(tr), "count": s["stocks_count"],
                     "top": [r["id"] for r in s["stocks"]], "source": s["source"], "gap": h.check(d),
                     "since": news.get("since"), "changes": news["lines"] if news.get("since") else []})
    ids = {i for c in cols for i in c["top"]}
    stocks = [{"name": next(r[i]["name"] for r in seen.values() if i in r), "pct": {t: round(r[i]["pct"], 2) for t, r in seen.items() if i in r}} for i in ids]
    stocks.sort(key=lambda r: -max(r["pct"].values()))
    shared = None
    if len(cols) == 2:
        a, b = seen.values()
        shared = round(sum(min(max(a[i]["pct"], 0), max(b[i]["pct"], 0)) for i in set(a) & set(b)), 1)
    return {"cols": cols, "stocks": stocks[:24], "shared": shared}


def add(body, name):
    fd, p = tempfile.mkstemp(suffix=".xlsx")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(body)
        d = h.parse(p)
    finally:
        os.remove(p)
    gap = h.check(d)
    if gap is None or gap >= 0.5 or d["unread"]:
        raise h.Problem("הקריאה לא תואמת לסכום שהחברה מצהירה בקובץ, ולכן הוא לא נשמר.")
    h.save(d, h.clean(name)[:200])
    return {"company": d["company"], "quarter": d["quarter"], "count": len(d["tracks"]), "gap": round(gap, 3), "tracks": list(d["tracks"])}


def follow(tracks):
    cfg = auto.read("auto.json", None) or {"tracks": [], "folders": []}
    want = list(dict.fromkeys(cfg["tracks"] + tracks))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        auto.cmd_setup(argparse.Namespace(tracks=want, company=cfg.get("companies"), all=cfg.get("all"), folder=cfg["folders"][1:] or None, no_schedule=False))
    return {"following": want, "notes": [x[6:] for x in out.getvalue().splitlines() if x.startswith("הערה: ")]}


def stop():
    with contextlib.redirect_stdout(io.StringIO()):
        auto.cmd_stop(None)
    return {"following": []}


def check():
    items, log = auto.run(quiet=True)
    return {"found": len(items), "notes": log}


def icon(on):
    return {"where": shortcut.add() if on else shortcut.remove()}


def valid(tracks):
    n = h.names()
    out = [t for t in dict.fromkeys(tracks) if re.fullmatch(r"b?\d{1,9}", t) and (t in n or any(t in d["tracks"] for d in h.stored()))]
    if not out or len(out) > MOST:
        raise h.Problem("בוחרים בין מסלול אחד לארבעה.")
    return out


class Page(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json; charset=utf-8", nonce=""):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                     ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"),
                     ("Content-Security-Policy", "default-src 'none'; script-src 'nonce-%s'; style-src 'nonce-%s'; img-src data:; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" % (nonce, nonce))):
            self.send_header(k, v)
        if code >= 400:
            self.close_connection = True
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def route(self, method):
        s = self.server
        u = urlsplit(self.path)
        # Only this computer, only the page we opened: another site cannot guess the key or pass the host check.
        if self.headers.get("Host") != "127.0.0.1:%d" % s.server_port or not u.path.startswith("/%s/" % s.key):
            return self.reply(403, {"error": "אין גישה."})
        s.used = time.monotonic()
        what, q = u.path[len(s.key) + 2:], parse_qs(u.query)
        if method == "GET" and what == "":
            nonce = secrets.token_urlsafe(16)
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "screen.html"), encoding="utf-8") as f:
                return self.reply(200, f.read().replace("{{NONCE}}", nonce).encode("utf-8"), "text/html; charset=utf-8", nonce)
        if method == "GET" and re.fullmatch(r"plex-(hebrew|latin)-[467]00\.woff2", what):
            with open(os.path.join(h.ROOT, "assets", "fonts", what), "rb") as f:
                return self.reply(200, f.read(), "font/woff2")
        if self.headers.get("X-Pensia") != "1":
            return self.reply(403, {"error": "אין גישה."})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= MAX_FILE:
                raise h.Problem("הקובץ גדול מדי.")
            body = self.rfile.read(size)
            tr = [x for x in q.get("t", [""])[0].split(",") if x]
            with LOCK:
                do = {("GET", "ping"): lambda: {}, ("GET", "start"): start, ("GET", "board"): lambda: board(valid(tr)),
                      ("GET", "find"): lambda: h.holders(q.get("q", [""])[0])[:30], ("POST", "add"): lambda: add(body, q.get("name", ["file.xlsx"])[0]),
                      ("POST", "follow"): lambda: follow(valid(tr)), ("POST", "stop"): stop,
                      ("POST", "check"): check, ("POST", "icon"): lambda: icon(True), ("POST", "noicon"): lambda: icon(False)}.get((method, what))
                if not do:
                    return self.reply(404, {"error": "לא נמצא."})
                out = do()
        except h.Problem as e:
            return self.reply(400, {"error": str(e)})
        except Exception as e:  # a broken file must not end the screen
            return self.reply(500, {"error": "משהו השתבש (%s)." % type(e).__name__})
        self.reply(200, out)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")


def serve():
    s = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    s.daemon_threads, s.key, s.used = True, secrets.token_urlsafe(24), time.monotonic()
    return s, "http://127.0.0.1:%d/%s/" % (s.server_port, s.key)


def main(argv=None):
    for x in (sys.stdout, sys.stderr):
        if hasattr(x, "reconfigure"):
            x.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog=h.PROGRAM or "screen.py", description="המסך: רואים מה יש במסלול ומשווים, בדפדפן")
    p.add_argument("tracks", nargs="*", help="מסלולים שייפתחו מיד, מספר או שם")
    p.add_argument("--no-browser", action="store_true", help="רק להדפיס את הכתובת")
    a = p.parse_args(argv)
    try:
        first = valid([auto.resolve(t) for t in a.tracks]) if a.tracks else []
    except h.Problem as e:
        print(str(e), file=sys.stderr)
        return 1
    if os.path.isdir(auto.path("app")):
        try:
            auto.install()  # a newer download brings the installed copy up to date
        except OSError:
            pass
    s, url = serve()
    url += "#" + ",".join(first) if first else ""
    print("המסך פתוח: %s\nהוא רץ רק במחשב הזה, ונסגר לבד אחרי חצי שעה בלי שימוש. לסגירה עכשיו: Ctrl+C" % url, flush=True)
    if not a.no_browser:
        webbrowser.open(url)

    def watch():
        while time.monotonic() - s.used < IDLE:
            time.sleep(20)
        s.shutdown()
    threading.Thread(target=watch, daemon=True).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    s.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
