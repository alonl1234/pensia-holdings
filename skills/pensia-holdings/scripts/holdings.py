#!/usr/bin/env python3
"""pensia-holdings: what each Israeli pension / gemel / hishtalmut track actually holds.

Reads and compares the public quarterly asset list you downloaded from a company's
site, and answers from the monthly figures saved here. Never goes online.
Python 3.8+, no packages to install. See README.md.
"""
import argparse, collections, datetime, json, os, re, sys, zipfile
import xml.etree.ElementTree as ET

VERSION = "0.9"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM = ""  # pensia.py puts its name here, so that messages show the command the person knows
CACHE = os.environ.get("PENSIA_HOLDINGS_DIR") or os.path.join(os.path.expanduser("~"), ".pensia-holdings")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_XML = 1500 * 1024 * 1024
TOTAL = "סך הכל נכסים"
# Commitments are promises, not assets: the official total leaves them out.
NOT_ASSETS = {"מסגרות אשראי", "יתרות התחייבות להשקעה"}
STOCKS = "מניות מבכ ויהש"
VALUE = ['שווי הוגן (באלפי ש"ח)', 'שווי הוגן (נטו באלפי ש"ח)', 'שווי הנכסים באפיק (באלפי ש"ח)']
NAME = ["שם נייר ערך", "שם קרן השקעה", "שם הלוואה", "שם הנכס", "שם הנכס האחר", "שם הבנק", "שם מנפיק"]
LABEL = {
    STOCKS: "מניות סחירות", "מזומנים ושווי מזומנים": "מזומנים", "קרנות סל": "קרנות סל (תעודות)",
    "לא סחיר מניות מבכ ויהש": "מניות לא סחירות", "חוזים עתידיים": "חוזים עתידיים (שווי, לא חשיפה)",
    "לא סחיר נגזרים אחרים": "נגזרים אחרים (שווי, לא חשיפה)",
}


class Problem(Exception):
    """An error with a message the user can act on."""


def load(name):
    with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
        return json.load(f)


def how(script, rest=""):
    """The command to type, for messages."""
    return "%s %s %s" % ("py" if os.name == "nt" else "python3", PROGRAM or "scripts/%s.py" % script, rest)


def clean(v):
    return re.sub(r"\s+", " ", re.sub("[\u200e\u200f\u202a-\u202e]", "", str(v))).strip() if v is not None else ""


def number(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = clean(v).replace(",", "").replace("−", "-")
    if re.fullmatch(r"\(.*\)", s):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def ident(v):
    s = clean(v)
    return re.sub(r"\.0+$", "", s).lstrip("0") if re.fullmatch(r"\d+(\.0+)?", s) else s


# ---------- xlsx, standard library only ----------
class Book:
    def __init__(self, path):
        self.z = None
        try:
            self.open(path)
        except BaseException:
            self.close()
            raise

    def close(self):
        """Windows does not let anyone delete or move a file that is still open."""
        if self.z:
            self.z.close()

    def open(self, path):
        try:
            self.z = zipfile.ZipFile(path)
            if sum(i.file_size for i in self.z.infolist()) > MAX_XML:
                raise Problem("הקובץ גדול מדי אחרי פתיחה, ולא נקרא.")
            wb = ET.fromstring(self._read("xl/workbook.xml"))
            rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(self._read("xl/_rels/workbook.xml.rels"))}
        except (zipfile.BadZipFile, KeyError, ET.ParseError):
            raise Problem("זה לא קובץ Excel תקין (xlsx).")
        self.sheets = {}
        for s in wb.iter(NS + "sheet"):
            t = rels.get(s.get(REL), "")
            self.sheets[clean(s.get("name"))] = t.lstrip("/") if t.startswith("/") else "xl/" + t
        self.shared = []
        if "xl/sharedStrings.xml" in self.z.namelist():
            self._no_dtd("xl/sharedStrings.xml")
            with self.z.open("xl/sharedStrings.xml") as f:
                for _, e in ET.iterparse(f):
                    if e.tag == NS + "si":
                        self.shared.append("".join(t.text or "" for t in self._texts(e)))
                        e.clear()

    @staticmethod
    def _texts(e):
        for c in e:
            if c.tag == NS + "t":
                yield c
            elif c.tag == NS + "r":
                for t in c.iter(NS + "t"):
                    yield t

    def _no_dtd(self, name):
        with self.z.open(name) as f:
            if b"<!DOCTYPE" in f.read(4096):
                raise Problem("הקובץ מכיל הגדרות XML לא צפויות, ולא נקרא.")

    def _read(self, name):
        self._no_dtd(name)
        return self.z.read(name)

    def rows(self, sheet, limit=None):
        path = self.sheets[sheet]
        self._no_dtd(path)
        n = 0
        with self.z.open(path) as f:
            for _, e in ET.iterparse(f):
                if e.tag != NS + "row":
                    continue
                out = {}
                pos = -1
                for c in e:
                    if c.tag != NS + "c":
                        continue
                    ref = re.match(r"[A-Z]+", c.get("r") or "")
                    if ref:
                        pos = 0
                        for ch in ref.group():
                            pos = pos * 26 + ord(ch) - 64
                        pos -= 1
                    else:
                        pos += 1
                    kind, v = c.get("t"), c.find(NS + "v")
                    if kind == "inlineStr":
                        i = c.find(NS + "is")
                        val = "".join(t.text or "" for t in self._texts(i)) if i is not None else None
                    elif v is None or v.text is None:
                        val = None
                    elif kind == "s":
                        val = self.shared[int(v.text)]
                    elif kind in ("str", "e", "b", "d"):
                        val = v.text
                    else:
                        val = float(v.text)
                    if val is not None:
                        out[pos] = val
                e.clear()
                yield out
                n += 1
                if limit and n >= limit:
                    return


# ---------- reading one official file ----------
def parse(path):
    b = Book(path)
    try:
        return read(b)
    finally:
        b.close()


def read(b):
    if "עמוד פתיחה" not in b.sheets or "סכום נכסים" not in b.sheets:
        raise Problem("זה לא קובץ רשימת הנכסים הרבעונית במבנה הרשמי.")
    head = {}
    for r in b.rows("עמוד פתיחה", 40):
        vals = [clean(r[k]) for k in sorted(r) if clean(r[k]) not in ("", "ריק במקור")]
        if len(vals) >= 2:
            head[vals[0].rstrip(":")] = vals[1]
    try:
        q = int(re.search(r"[1-4]", head["יש לבחור את רבעון הדיווח"].replace(".0", "")).group())
        y = int(float(head["יש לבחור את שנת הדיווח"]))
    except (KeyError, AttributeError, ValueError):
        raise Problem("לא נמצאו בקובץ הרבעון והשנה של הדיווח.")
    scope = head.get("יש לבחור תחום", "")
    # The official file name carries the type; some companies leave the scope cell empty.
    code = re.match(r"\d{9}_([a-z]{2})_", head.get("שם קובץ לשמירה", ""), re.I)
    fund = code.group(1).lower() if code else "pn" if "פנסיה" in scope else "gm" if "גמל" in scope else None
    if fund not in ("gm", "pn"):
        raise Problem("סוג הקובץ (%s) לא נתמך. הכלי קורא קופות גמל, השתלמות וקרנות פנסיה." % (scope or fund or "לא ידוע"))
    declared, by_class = None, {}
    for r in b.rows("סכום נכסים", 60):
        k = clean(r.get(0))
        if k == TOTAL:
            declared = number(r.get(1))
        elif k in b.sheets:
            by_class[k] = number(r.get(1))
    tracks, missing = {}, []
    for s in b.sheets:
        if s in NOT_ASSETS or s not in by_class:
            continue
        col = None
        for r in b.rows(s):
            if col is None:
                h = {clean(v): i for i, v in sorted(r.items(), reverse=True)}
                if "מספר מסלול" not in h:
                    continue
                val = next((h[v] for v in VALUE if v in h), None)
                if val is None:
                    break
                col = {"t": h["מספר מסלול"], "v": val, "sid": h.get("מספר נייר ערך"),
                       "iss": h.get("שם מנפיק"), "c": h.get("מדינה לפי חשיפה כלכלית"),
                       "n": [h[x] for x in NAME if x in h]}
                continue
            t, v = ident(r.get(col["t"])), number(r.get(col["v"]))
            if not re.fullmatch(r"\d+", t) or not v:
                continue
            name = next((clean(r[i]) for i in col["n"] if clean(r.get(i))), "")
            sid = ident(r.get(col["sid"])) if col["sid"] is not None else ""
            tr = tracks.setdefault(t, {})
            cell = tr.setdefault(s, {}).setdefault(sid or name, [name, clean(r.get(col["iss"])), clean(r.get(col["c"])), 0.0])
            cell[3] += v
        if col is None and by_class[s]:
            missing.append(s)
    got = sum(c[3] for t in tracks.values() for s in t.values() for c in s.values())
    return {"company_id": ident(head.get("ח.פ. הגוף המוסדי", "")), "company": head.get("יש לבחור את הגוף המוסדי", ""),
            "fund": fund, "quarter": "%dQ%d" % (y, q), "declared": declared, "read": got,
            "unread": missing, "tracks": tracks}


def check(d):
    """Compare what we read with the total the company declares in the same file."""
    if not d["declared"]:
        return None
    return abs(d["read"] - d["declared"]) / abs(d["declared"]) * 100


# ---------- local store ----------
def save(d, source):
    d = dict(d, source=source, added=datetime.date.today().isoformat())
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, "%s_%s_%s.json" % (d["company_id"], d["fund"], d["quarter"]))
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)
    return d


KEPT = {}


def kept(p):
    """A JSON file of ours, read again only when it changed."""
    st = os.stat(p)
    if KEPT.get(p, (None,))[0] != (st.st_mtime_ns, st.st_size):
        with open(p, encoding="utf-8") as f:
            KEPT[p] = ((st.st_mtime_ns, st.st_size), json.load(f))
    return KEPT[p][1]


def stored():
    out = []
    if os.path.isdir(CACHE):
        for n in sorted(os.listdir(CACHE)):
            if re.fullmatch(r"\d+_(gm|pn)_\d{4}Q[1-4]\.json", n):
                out.append(kept(os.path.join(CACHE, n)))
    return out


def latest(files):
    best = {}
    for d in files:
        k = (d["company_id"], d["fund"])
        if k not in best or d["quarter"] > best[k]["quarter"]:
            best[k] = d
    return list(best.values())


# ---------- where to get the file ----------
def company(text):
    q = clean(text).lower()
    hit = [c for c in load("companies.json") if q in ([c["name"].lower(), c["key"]] + c.get("aliases", []))]
    if not hit:
        raise Problem("לא מוכרת חברה בשם '%s'. הרשימה: %s" % (text, how("holdings", "sources")))
    return hit[0]


def cmd_where(a):
    c = company(a.company)
    link = c.get("open_pn", c["open"]) if a.fund == "pn" else c["open"]
    if a.json:
        return print(json.dumps({"company": c["name"], "link": link, "hint": c["hint"]}, ensure_ascii=False, indent=1))
    print("%s\n1. פותחים בדפדפן: %s\n2. %s\n3. %s <הקובץ שירד>" % (c["name"], link, c["hint"], how("holdings", "add")))


def report_added(d, a, verb):
    gap = check(d)
    info = {"company": d["company"], "fund": d["fund"], "quarter": d["quarter"], "tracks": len(d["tracks"]),
            "gap_from_declared_total_pct": None if gap is None else round(gap, 4), "unread_sheets": d["unread"], "source": d["source"]}
    if a.json:
        return print(json.dumps(info, ensure_ascii=False, indent=1))
    print("%s: %s, רבעון %s, %d מסלולים." % (verb, d["company"], d["quarter"], len(d["tracks"])))
    if gap is None:
        print("בקובץ אין סכום כולל, ולכן לא ניתן לאמת את הקריאה.")
    else:
        print("%s: סכום הנכסים שנקרא שונה מהסכום שהחברה מצהירה ב-%.3f%%." % ("תקין" if gap < 0.5 else "שימו לב", gap))
    if d["unread"]:
        print("גיליונות שלא נקראו: " + ", ".join(d["unread"]))


def cmd_add(a):
    if not os.path.isfile(a.file):
        raise Problem("לא נמצא קובץ: " + a.file)
    report_added(save(parse(a.file), os.path.basename(a.file)), a, "נשמר")


def cmd_sources(a):
    cs = load("companies.json")
    if a.json:
        return print(json.dumps(cs, ensure_ascii=False, indent=1))
    for c in cs:
        print("%-14s %s" % (c["name"], c["open"]))


# ---------- questions ----------
def names():
    """The list that ships with the tool, and over it the newer one the tool fetched by itself."""
    out = dict(kept(os.path.join(ROOT, "data", "tracks.json")))
    try:
        out.update(kept(os.path.join(CACHE, "tracks.json")))
    except (OSError, ValueError):
        pass
    return out


def months():
    """The official monthly shares: what was fetched here, or else the month that ships with the tool. No internet needed."""
    try:
        got = kept(os.path.join(CACHE, "all.json"))["months"]
        if got:
            return got
    except (OSError, ValueError, KeyError):
        pass
    d = kept(os.path.join(ROOT, "data", "latest.json"))
    return {t: {d["period"]: {k: v for k, v in zip(("eq", "ab", "fx"), x) if v is not None}} for t, x in d["tracks"].items()}


def month_rows(ids):
    ms, n, out = months(), names(), []
    for t in ids:
        m = ms.get(t) or {}
        p = max(m, default=None)
        x = m.get(p, {})
        out.append({"track": t, "name": n.get(t, {}).get("n", ""), "company": n.get(t, {}).get("f", ""), "month": "%s/%s" % (p[4:], p[:4]) if p else None,
                    "stocks": x.get("eq"), "abroad": x.get("ab"), "currency": x.get("fx")})
    return out


def total(t):
    return sum(c[3] for s in t.values() for c in s.values())


def pick(spec):
    if re.fullmatch(r"b\d+", spec.strip().lower()):
        raise Problem("זה מסלול של ביטוח מנהלים או פוליסה. הכלי עוקב אחריו כל חודש (auto.py), ועוד לא קורא את רשימת הנכסים שלו.")
    m = re.fullmatch(r"(\d+)(?:@(\d{4}Q[1-4]))?", spec.strip().upper())
    if not m:
        raise Problem("מסלול כותבים כמספר, למשל 1377 או 1377@2026Q2.")
    t, q = m.groups()
    fs = [d for d in stored() if t in d["tracks"] and (not q or d["quarter"] == q)]
    if not fs:
        n = names().get(t)
        raise Problem("אין אצלך נתונים למסלול %s%s%s." % (t, " (%s)" % n["n"] if n else "", " ברבעון " + q if q else "")
                      + (" קודם: " + how("holdings", "where %s" % n["f"]) if n else ""))
    d = max(fs, key=lambda d: d["quarter"])
    return t, d, d["tracks"][t]


def title(t, d):
    return "%s (מסלול %s), סוף רבעון %s" % (names().get(t, {}).get("n", d["company"]), t, d["quarter"])


def group(tr, sheet):
    base = total(tr)
    rows = [{"id": k, "name": c[0], "issuer": c[1], "country": c[2], "value_k": round(c[3], 1), "pct": round(c[3] / base * 100, 3)}
            for k, c in tr.get(sheet, {}).items()]
    return sorted(rows, key=lambda r: -r["value_k"])


def summary(spec, top):
    t, d, tr = pick(spec)
    base = total(tr)
    if base <= 0:
        raise Problem("סך הנכסים במסלול %s אינו חיובי, ולכן אין אחוזים." % t)
    cls = sorted(((LABEL.get(s, s), sum(c[3] for c in v.values()) / base * 100) for s, v in tr.items()), key=lambda x: -x[1])
    geo = collections.Counter()
    for c in tr.get(STOCKS, {}).values():
        geo[c[2] or "לא צוין"] += c[3] / base * 100
    st = group(tr, STOCKS)
    return {"track": t, "title": title(t, d), "quarter": d["quarter"], "company": d["company"], "assets_m": round(base / 1000, 1),
            "mix": [{"name": n, "pct": round(p, 2)} for n, p in cls], "stocks_count": sum(r["value_k"] > 0 for r in st),
            "stocks": st[:top], "stocks_by_country": [{"name": n, "pct": round(p, 2)} for n, p in geo.most_common(8)],
            "etfs": group(tr, "קרנות סל")[:5], "source": d["source"],
            "note": "אחוזים מתוך כל המסלול. חוזים עתידיים מופיעים לפי שווי ולא לפי החשיפה שהם יוצרים, ולכן החשיפה האמיתית למניות יכולה להיות גבוהה יותר."}


def cmd_show(a):
    s = summary(a.track, a.top)
    if a.json:
        return print(json.dumps(s, ensure_ascii=False, indent=1))
    print("%s\nסך נכסים: %s מיליון ש\"ח\n\nבמה הכסף מושקע:" % (s["title"], format(s["assets_m"], ",.0f")))
    for m in s["mix"]:
        if abs(m["pct"]) >= 0.05:
            print("  %6.2f%%  %s" % (m["pct"], m["name"]))
    print("\nהמניות הגדולות (%d מניות סחירות):" % s["stocks_count"])
    for r in s["stocks"]:
        print("  %6.2f%%  %s (%s)" % (r["pct"], r["name"], r["country"]))
    if s["etfs"]:
        print("\nקרנות סל גדולות:")
        for r in s["etfs"]:
            print("  %6.2f%%  %s" % (r["pct"], r["name"]))
    print("\n%s\nמקור: %s" % (s["note"], s["source"]))


def cmd_compare(a):
    (ta, da, xa), (tb, db, xb) = pick(a.a), pick(a.b)
    ga, gb = ({r["id"]: r for r in group(x, STOCKS)} for x in (xa, xb))
    rows = []
    for k in set(ga) | set(gb):
        pa, pb = ga.get(k, {}).get("pct", 0), gb.get(k, {}).get("pct", 0)
        rows.append({"id": k, "name": (ga.get(k) or gb.get(k))["name"], "a": pa, "b": pb, "diff": round(pb - pa, 3)})
    rows.sort(key=lambda r: -abs(r["diff"]))
    ba, bb = total(xa), total(xb)
    mix = [{"name": LABEL.get(s, s), "a": round(sum(c[3] for c in xa.get(s, {}).values()) / ba * 100, 2),
            "b": round(sum(c[3] for c in xb.get(s, {}).values()) / bb * 100, 2)} for s in dict.fromkeys(list(xa) + list(xb))]
    mix.sort(key=lambda m: -max(m["a"], m["b"]))
    out = {"a": title(ta, da), "b": title(tb, db), "same_quarter": da["quarter"] == db["quarter"],
           "stocks_in_both": len(set(ga) & set(gb)), "stocks_a": len(ga), "stocks_b": len(gb),
           "overlap_pct": round(sum(min(max(r["a"], 0), max(r["b"], 0)) for r in rows), 2), "mix": mix, "biggest_gaps": rows[:a.top],
           "source_a": da["source"], "source_b": db["source"]}
    if a.json:
        return print(json.dumps(out, ensure_ascii=False, indent=1))
    print("א: %s\nב: %s" % (out["a"], out["b"]))
    if not out["same_quarter"] and ta != tb:
        print("שימו לב: הרבעונים שונים.")
    print("\n     א       ב    במה הכסף מושקע")
    for m in mix:
        if max(abs(m["a"]), abs(m["b"])) >= 0.05:
            print("%6.2f%% %6.2f%%  %s" % (m["a"], m["b"], m["name"]))
    print("\nניירות משותפים: %d (א: %d, ב: %d). חופפים ב-%.1f%% מהמסלול.\n\n     א       ב    ההבדלים הגדולים במניות"
          % (out["stocks_in_both"], len(ga), len(gb), out["overlap_pct"]))
    for r in out["biggest_gaps"]:
        print("%6.2f%% %6.2f%%  %s" % (r["a"], r["b"], r["name"]))
    print("\nמקורות: %s | %s" % (da["source"], db["source"]))


def holders(text):
    q = clean(text).lower()
    if len(q) < 2:
        raise Problem("כותבים לפחות שתי אותיות.")
    out = []
    for d in latest(stored()):
        for t, tr in d["tracks"].items():
            base = total(tr)
            v = sum(c[3] for k, c in tr.get(STOCKS, {}).items() if q == k.lower() or q in c[0].lower() or q in c[1].lower())
            if v > 0 and base > 0:
                out.append({"track": t, "title": title(t, d), "pct": round(v / base * 100, 3), "value_m": round(v / 1000, 1)})
    return sorted(out, key=lambda r: -r["pct"])


def cmd_find(a):
    out = holders(a.text)
    if a.json:
        return print(json.dumps(out[:a.top], ensure_ascii=False, indent=1))
    if not out:
        print("לא נמצא בקבצים ששמורים אצלך. החיפוש הוא לפי השם שכתוב בקובץ (עברית או אנגלית) או ISIN.")
    for r in out[:a.top]:
        print("%6.2f%%  %8s מ' ש\"ח  %s" % (r["pct"], format(r["value_m"], ",.1f"), r["title"]))


def print_months(rows, as_json):
    if as_json:
        return print(json.dumps(rows, ensure_ascii=False, indent=1))
    show = lambda v: "   אין" if v is None else "%5.1f%%" % v
    print('מניות   חו"ל    מט"ח    מסלול')
    for r in rows:
        print("%s  %s  %s  %s (%s)" % (show(r["stocks"]), show(r["abroad"]), show(r["currency"]), r["name"] or "לא מוכר", r["track"]))
    print("\nחשיפה באחוזים מהמסלול, %s. מקור: רשות שוק ההון, data.gov.il. החלקים חופפים, ויכולים לעבור 100%% כשמשתמשים בחוזים."
          % ", ".join(sorted({r["month"] for r in rows if r["month"]})))


def cmd_month(a):
    print_months(month_rows([t.lower() for t in a.tracks]), a.json)


def alike(t):
    """The same kind of saving and the same type of track, in every company."""
    n = names()
    me = n.get(t)
    if not me:
        raise Problem("המסלול %s לא מוכר." % t)
    if not me.get("t"):
        raise Problem("ל-%s אין מסלול מקביל בחברות אחרות." % me["n"])
    return sorted((x for x in n if n[x]["k"] == me["k"] and n[x].get("t") == me["t"]), key=lambda x: (x != t, n[x]["f"], x))


def cmd_like(a):
    print_months(month_rows(alike(a.track.lower())), a.json)


def cmd_tracks(a):
    n, q = names(), clean(a.text or "")
    fs = {t: d["quarter"] for d in latest(stored()) for t in d["tracks"]}
    out = [{"track": t, "name": n.get(t, {}).get("n", ""), "company": n.get(t, {}).get("f", ""), "saved_quarter": fs.get(t)}
           for t in sorted(set(n) | set(fs), key=lambda t: (t[0] == "b", int(t.lstrip("b")))) if all(w in n.get(t, {}).get("n", "") + " " + n.get(t, {}).get("f", "") for w in q.split())]
    if a.json:
        return print(json.dumps(out, ensure_ascii=False, indent=1))
    for r in out:
        print("%6s  %s%s" % (r["track"], r["name"] or "(אין שם ברשימה)", "  [שמור: %s]" % r["saved_quarter"] if r["saved_quarter"] else ""))


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog=PROGRAM or "holdings.py", description="מה כל מסלול פנסיה, גמל והשתלמות מחזיק, מתוך הקבצים הרשמיים של החברות")
    j = argparse.ArgumentParser(add_help=False)
    j.add_argument("--json", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sources", parents=[j], help="הקישורים של כל החברות"); s.set_defaults(f=cmd_sources)
    s = sub.add_parser("where", parents=[j], help="איפה מורידים את הקובץ של חברה"); s.set_defaults(f=cmd_where)
    s.add_argument("company"); s.add_argument("--fund", choices=["gm", "pn"], default="gm", help="gm = גמל והשתלמות, pn = פנסיה")
    s = sub.add_parser("add", parents=[j], help="הוספת קובץ שהורדת בעצמך"); s.set_defaults(f=cmd_add); s.add_argument("file")
    s = sub.add_parser("tracks", parents=[j], help="חיפוש מספר מסלול לפי שם"); s.set_defaults(f=cmd_tracks); s.add_argument("text", nargs="?")
    s = sub.add_parser("month", parents=[j], help='כמה במניות, בחו"ל ובמט"ח, בלי להוריד כלום'); s.set_defaults(f=cmd_month); s.add_argument("tracks", nargs="+")
    s = sub.add_parser("like", parents=[j], help="אותו סוג מסלול בכל החברות"); s.set_defaults(f=cmd_like); s.add_argument("track")
    for name, f, args, h in (("show", cmd_show, ["track"], "מה מסלול מחזיק"), ("compare", cmd_compare, ["a", "b"], "השוואת שני מסלולים או שני רבעונים"),
                             ("find", cmd_find, ["text"], "אילו מסלולים מחזיקים מניה")):
        s = sub.add_parser(name, parents=[j], help=h); s.set_defaults(f=f)
        for x in args:
            s.add_argument(x)
        s.add_argument("--top", type=int, default=15)
    a = p.parse_args(argv)
    try:
        a.f(a)
        sys.stdout.flush()
    except Problem as e:
        print(str(e), file=sys.stderr)
        return 1
    except BrokenPipeError:  # the reader, such as head, had enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


if __name__ == "__main__":
    sys.exit(main())
