"""The figures of the site, all from data.gov.il: python3 site/data.py writes site/data.json.

Uses the tool's own list and classification, so the site and the tool always agree.
"""
import json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "skills", "pensia-holdings", "scripts"))
import auto  # noqa: E402
import holdings as h  # noqa: E402
import tracks  # noqa: E402

G, P = auto.RES[0][0], auto.RES[1][0]
# Monthly yields are kept in three files each: until 2022, 2023, and 2024 onwards.
PARTS = {G: [(202212, "91c849ed-ddc4-472b-bd09-0f5486cea35c"), (202312, "2016d770-f094-4a2e-983e-797c26479720"), (999999, G)],
         P: [(202212, "a66926f3-e396-4984-a4db-75486751c2f7"), (202312, "4694d5a7-5284-4f3d-a2cb-5887f43fb55e"), (999999, P)]}
MONTHS = "ינואר פברואר מרץ אפריל מאי יוני יולי אוגוסט ספטמבר אוקטובר נובמבר דצמבר".split()
DRAWN = ["study", "gemel", "invest", "pension"]  # kinds with a chart
MIN = 5  # a type of track is shown when at least this many of the ten companies have a year of it


def ask(res, tries=4, **q):
    """A few large requests with pauses: the public server refuses many small ones."""
    for i in range(tries):
        try:
            return auto.ask(res, **q)
        except (OSError, ValueError, KeyError):
            if i == tries - 1:
                raise
            time.sleep(15)


def back(period, n):
    """n months that end at period, oldest first."""
    last = period // 100 * 12 + period % 100 - 1
    return [m // 12 * 100 + m % 12 + 1 for m in range(last - n + 1, last + 1)]


def num(v):
    return None if v in (None, "") else float(v)


def whole(v):
    """Percent of assets, rounded the way people round."""
    return int(v + 0.5) if v >= 0 else -int(-v + 0.5)


def current(period=None):
    """Every open track of a month that has a type, for gemel and pension. Without a month: the last one."""
    period = period or min(int(ask(r, limit=1, sort="REPORT_PERIOD desc", fields="REPORT_PERIOD")[0]["REPORT_PERIOD"]) for r in (G, P))
    rows, raw = [], []
    for res in (G, P):
        for x in ask(res, limit=5000, filters=json.dumps({"REPORT_PERIOD": period})):
            e, a = tracks.entry(x), num(x["TOTAL_ASSETS"]) or 0
            pub = x.get("TARGET_POPULATION") in (None, "", "כלל האוכלוסיה")
            part = lambda c: None if num(x[c]) is None or a <= 0 else round(num(x[c]) / a * 100, 2)  # as in the tool
            row = dict(e, id=x["FUND_ID"], res=res, a=a, pub=pub, born=str(x.get("INCEPTION_DATE") or ""), ytd=num(x["YEAR_TO_DATE_YIELD"]) or None, y3=num(x["YIELD_TRAILING_3_YRS"]) or None, y5=num(x["YIELD_TRAILING_5_YRS"]) or None,
                       eq=part("STOCK_MARKET_EXPOSURE"), ab=part("FOREIGN_EXPOSURE"), fx=part("FOREIGN_CURRENCY_EXPOSURE"))
            raw.append(row)
            if a > 0 and e.get("t") and e["k"] in tracks.KINDS.values() and e["k"] != "severance":
                rows.append(row)
    return period, rows, raw


def odd(rows):
    """Marks a 3- or 5-year yield far from its peers: such a track may have changed its mandate."""
    med = lambda v: (sorted(v)[(len(v) - 1) // 2] + sorted(v)[len(v) // 2]) / 2
    for k in {r["k"] for r in rows}:
        for t in tracks.TYPES:
            for y in ("y3", "y5"):
                g = [r for r in rows if r["k"] == k and r["t"] == t and r[y] is not None]
                if len(g) >= 5:
                    m = med([r[y] for r in g])
                    d = med([abs(r[y] - m) for r in g])
                    for r in g:
                        if abs(r[y] - m) > max(20, 5 * d):
                            r["odd"] = True


def yields(months):
    """Monthly yield of every track: {(dataset, fund): {month: yield}}."""
    out = {}
    for res, parts in PARTS.items():
        low = 0
        for high, part in parts:
            mine = [m for m in months if low < m <= high]
            low = high
            for i in range(0, len(mine), 24):
                time.sleep(3)
                for x in ask(part, limit=32000, filters=json.dumps({"REPORT_PERIOD": mine[i:i + 24]}), fields="FUND_ID,REPORT_PERIOD,MONTHLY_YIELD"):
                    out.setdefault((res, x["FUND_ID"]), {})[int(x["REPORT_PERIOD"])] = num(x["MONTHLY_YIELD"])
    return out


def months_old(born, period):
    """Whole months between the opening of a track and the reported month; a track without a date is old."""
    m = re.match(r"(\d{4})-(\d\d)", born)
    return 999 if not m else period // 100 * 12 + period % 100 - int(m[1]) * 12 - int(m[2])


def history(rows, firms, period):
    """For every type of track, one track in each company: what it holds, and its monthly yields."""
    months, data, checked, off = back(period, 60), {}, 0, []
    Y = yields(months)
    for k in DRAWN:
        for t in tracks.TYPES:
            found = []
            for i, f in enumerate(firms):
                own = sorted((r for r in rows if r["k"] == k and r["t"] == t and r["f"] == f and r["pub"]), key=lambda r: -r["a"])
                if not own:
                    continue
                r = own[0]
                x = {"i": i, "id": r["id"], "x": [None if r[c] is None else whole(r[c]) for c in ("eq", "ab", "fx")]}
                if None in x["x"]:
                    continue
                if months_old(r["born"], period) < 3:  # still filling up, its numbers say little
                    x["new"] = True
                s = [Y.get((r["res"], r["id"]), {}).get(m) for m in months]
                start = 60
                while start > 0 and s[start - 1] is not None:  # the unbroken run back from today
                    start -= 1
                while start < 60 and s[start] == 0:  # months before the track really started are reported as zero
                    start += 1
                if 60 - start >= 12:
                    x.update({"from": start, "y": [round(q * 100) for q in s[start:]]})
                    if r.get("odd"):
                        x["odd"] = True
                for n, official in ((36, r["y3"]), (60, r["y5"])):  # our own chain against the official figure
                    if 60 - start >= n and official is not None:
                        v = 1.0
                        for q in s[-n:]:
                            v *= 1 + q / 100
                        checked += 1
                        if abs((v - 1) * 100 - official) > 0.25:
                            off.append("%s/%s %s %d: %.2f, official %.2f" % (k, t, f, n, (v - 1) * 100, official))
                found.append(x)
            if sum("y" in x for x in found) >= MIN:
                data.setdefault(k, {})[t] = found
    print("yields: %d checked against the official 3 and 5 years, %d differ" % (checked, len(off)))
    for x in off:
        print("  " + x)
    if checked < 100 or len(off) > checked * 0.05:
        raise SystemExit("the yields do not match the official figures")
    return data


def main():
    period, rows, raw = current()
    odd(rows)
    size = {}
    for r in raw:  # everything the company manages here, also what has no equal elsewhere
        size[r["f"]] = size.get(r["f"], 0) + r["a"]
    firms = sorted(size, key=lambda f: -size[f])[:10]
    year = period // 100
    open_ = [r for r in raw if r["a"] > 0 and r["pub"]]
    out = {
        "period": period, "label": "%s %d" % (MONTHS[period % 100 - 1], year), "year": year, "firms": firms,
        "tracks": history(rows, firms, period),
        "shelf": [{"self": any(re.search("ניהול אישי|IRA", r["n"]) for r in open_ if r["f"] == f),
                   "n": {k: sum(r["k"] == k and r["f"] == f and r["pub"] for r in rows) for k in tracks.KINDS.values() if k != "severance"},
                   "new": sorted({"חיסכון לכל ילד" if r["k"] == "child" else tracks.TYPES[r["t"]][0] for r in rows if r["f"] == f and r["pub"] and r["born"].startswith(str(year))})} for f in firms],
        "all": len(h.names()),
    }
    with open(os.path.join(HERE, "data.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(out["label"], firms, {k: len(v) for k, v in out["tracks"].items()})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
