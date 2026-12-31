#!/usr/bin/env python3
"""The list of tracks: company, kind of saving and type of track, from data.gov.il.

The one place that turns an official fund name into "משולב סחיר" or "עוקב S&P 500".
The tool refreshes its own list with it every month, and the site is built with it.
Rebuild the list that ships with the tool: python3 skills/pensia-holdings/scripts/tracks.py
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KINDS = {"קרנות השתלמות": "study", "תגמולים ואישית לפיצויים": "gemel", "קופת גמל להשקעה": "invest", "קופת גמל להשקעה - חסכון לילד": "child",
         "מרכזית לפיצויים": "severance", "קרנות חדשות": "pension", "קרנות כלליות": "general"}

# key: (name, what it means in plain words)
TYPES = {
    "stocks": ("מניות", "מנהל ההשקעות בוחר מניות בארץ ובחו\"ל"), "sp500": ("עוקב S&P 500", "עוקב אחרי 500 חברות גדולות בארה\"ב"),
    "stockidx": ("עוקב מדדי מניות", "עוקב אחרי כמה מדדי מניות"), "flexidx": ("עוקב מדדים גמיש", "עוקב מדדים, והמנהל קובע את התמהיל"),
    "stocksliq": ("מניות סחיר", "רק מניות שנסחרות בבורסה"), "general": ("כללי", "שילוב של מניות, אג\"ח ונכסים אחרים"),
    "mixliq": ("משולב סחיר", "שילוב, רק בנכסים סחירים"), "u50": ("עד גיל 50", "תמהיל שמותאם לגיל"), "a5060": ("גיל 50 עד 60", "תמהיל שמותאם לגיל"),
    "o60": ("גיל 60 ומעלה", "תמהיל שמותאם לגיל"), "halacha": ("הלכה", "לפי כללי ההלכה היהודית"), "sharia": ("שריעה", "לפי כללי ההלכה האסלאמית"),
    "esg": ("קיימות", "השקעות לפי שיקולי סביבה וחברה"), "risklow": ("סיכון מועט", "פחות מניות"), "riskmid": ("סיכון בינוני", "תמהיל ביניים"),
    "riskhigh": ("סיכון מוגבר", "יותר מניות"), "bonds": ("אשראי ואג\"ח", "הלוואות ואיגרות חוב"), "bonds25": ("אג\"ח עד 25% מניות", "בעיקר אג\"ח, עם מעט מניות"),
    "bondsgov": ("אג\"ח ממשלות", "איגרות חוב של ממשלות"), "bondsliq": ("אג\"ח סחיר", "רק אג\"ח שנסחרות בבורסה"), "bondidx": ("עוקב מדדי אג\"ח", "עוקב אחרי מדדי אג\"ח"),
    "bondidx25": ("עוקב אג\"ח עד 25% מניות", "מדדי אג\"ח, עם מעט מניות"), "cash": ("כספי (שקלי)", "פיקדונות ונכסים שקליים קצרים")}

FIRMS = [("הסתדרות המהנדסים", "אומגה"), ("מיטב",), ("הראל",), ("מנורה מבטחים",), ("הפניקס",), ("מגדל",), ("כלל פנסיה", "כלל"), ("כלל חברה", "כלל"), ("מור גמל", "מור"),
         ("אלטשולר", "אלטשולר שחם"), ("אינפיניטי",), ("איילון",), ("אנליסט",), ("ילין לפידות",), ("הכשרה",), ("איי. די. איי", "ביטוח ישיר"), ("צבא הקבע",),
         ("האוניברסיטה העברית", "עובדי האוניברסיטה העברית"), ("עמ\"י", "עמ״י (ענפיות)"), ("גל -", "גל (עובדי הוראה)"), ("הנדסאים", "הנדסאים וטכנאים"),
         ("יחד רופאים", "יחד (רופאים)"), ("מחוג", "מחוג (חברת חשמל)"), ("עגור", "עגור (מורים)"), ("למורים ולגננות", "מורים וגננות"), ("למורים תיכוניים", "מורים תיכוניים"),
         ("לעובדי המדינה", "עובדי המדינה"), ("רעות",), ("ת\"א-יפו", "עובדי עיריית תל אביב"), ("תל - אביב", "עובדי עיריית תל אביב"), ("מחר",),
         ("לאקדמאים", "אקדמאים במדעי החברה"), ("מינהל קרן", "מינהל (פקידים)"), ("רום", "רום (רשויות מקומיות)"), ("אל על", "עובדי אל על"),
         ("התעשיה האוירית", "עובדי התעשייה האווירית"), ("למשפטנים", "משפטנים"), ("שיבולת",), ("ק.ל.ע", "ק.ל.ע (עובדים סוציאליים)"), ("קו הבריאות",), ("עו\"ס", "עו״ס"),
         ("ארם", "ארם (רופאים)"), ("אחים ואחיות", "יהב אחים ואחיות"), ("פ.ר.ח", "יהב פ.ר.ח"), ("חברת החשמל", "עובדי חברת החשמל"), ("בנק לאומי", "עובדי בנק לאומי"),
         ("ביוכימאים",), ("לשופטים", "שופטים"), ("לרוקחים", "רוקחים"), ("עוצ\"מ", "עוצ״מ"), ("עירית חיפה", "עובדי עיריית חיפה"), ("ב'ת", "בל״ד")]


def tidy(v):
    """An official name as people read it. The government files write quotes as ~ and S&P 500 in several broken ways."""
    s = re.sub("[\u200e\u200f\u202a-\u202e]", "", str(v or "")).replace("~", '"')
    s = re.sub(r"500\s*S\s*(?:1;|&)?\s*P", "S&P 500", s, flags=re.I)
    s = re.sub(r"s\s*(?:1;|&)\s*p\s*(?:500)?", "S&P 500 ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def kind(row):
    c = str(row.get("FUND_CLASSIFICATION") or "")
    return KINDS.get(c) or ("insurance" if c.startswith("פוליסות") else "other")


def track_type(name, sub=""):
    """A key of TYPES, or None for what has no equal elsewhere: self-managed accounts, guaranteed yield, pensioners, sick-pay funds."""
    n, s = (re.sub("[\"״”']", "", tidy(x)) for x in (name, sub))
    has = lambda r: re.search(r, n + " | " + s, re.I)
    if has("ניהול אישי|IRA|מקבלי קצבה|קצבה לזכאים|מבטיח|דמי מחלה|לדמי|למחלה|למטר|לתשלום"):
        return None
    index, up25 = has("עוקב|מחקה"), has("עד 25|אגח עם מניות")
    if has("סיכון מועט"):
        return "risklow"
    if has("סיכון בינוני"):
        return "riskmid"
    if has("סיכון (?:מוגבר|גבוה)"):
        return "riskhigh"
    if has("S&P"):
        return "sp500"
    if has("שריעה|איסלאמי|אסלאמי"):
        return "sharia"
    if has("הלכה|הלכת"):
        return "halacha"
    if index and has("אגח"):
        return "bondidx25" if up25 else "bondidx"
    if index and has("מדדי מניות"):
        return "stockidx"
    if index and has("גמיש"):
        return "flexidx"
    for r, t in (("מניות סחיר", "stocksliq"), ("משולב סחיר", "mixliq"), ("אגח ממשל", "bondsgov"), ("אגח סחיר", "bondsliq")):
        if has(r):
            return t
    if up25:
        return "bonds25"
    for r, t in (("אשראי|אגח", "bonds"), ("כספי|שקלי", "cash"), ("קיימות", "esg")):
        if has(r):
            return t
    if has(r"50 ומטה|עד 50(?!\d)") and not has("50 עד 60"):
        return "u50"
    if has("50 ?(?:-|עד) ?60"):
        return "a5060"
    if has("60 ומעלה"):
        return "o60"
    if "מניות" in n or s == "מניות":
        return "stocks"
    if "כללי" in n.replace("פנסיה כללית", "") or s == "כללי":
        return "general"
    return None


def firm(row):
    n = tidy(row.get("MANAGING_CORPORATION") or row.get("PARENT_COMPANY_NAME"))
    for f in FIRMS:
        if f[0] in n:
            return f[-1]
    return re.sub(r" ?-? ?(?:ה?חברה לניהול|חברה מנהלת).*| בע[\"'].*$", "", n).strip() or n


def entry(row):
    """One line of the list: name, company, kind of saving, and type of track when it has one."""
    out = {"n": tidy(row["FUND_NAME"]), "f": firm(row), "k": kind(row)}
    if out["k"] == "insurance":  # drop the legal form, and name the insurer when the policy does not
        n = re.sub(r" ?(?:חברה לביטוח|ביטוח) בע\"מ", " ", out["n"])
        n = re.sub(r"\s+", " ", re.sub(r"אי?י\. ?די\. ?אי?י\.", "ביטוח ישיר ", n)).strip()
        out["n"] = n if out["f"].split()[0] in n else out["f"] + " " + n
    t = track_type(row["FUND_NAME"], row.get("SUB_SPECIALIZATION")) if out["k"] != "other" else None
    return dict(out, t=t) if t else out


def main():
    """Writes data/tracks.json and data/latest.json: the list and the month that ship with the tool."""
    import auto
    import holdings as h
    months, names = auto.everything()
    period = max(p for m in months.values() for p in m)
    old = h.load("tracks.json")
    if len(names) < 0.9 * len(old):
        raise SystemExit("only %d tracks came back, %d are known: nothing was written" % (len(names), len(old)))
    names = {t: names[t] for t in sorted(names, key=lambda t: (t[0] == "b", int(t.lstrip("b"))))}
    latest = {t: [months[t][period].get(k) for k in ("eq", "ab", "fx")] for t in names if period in months.get(t, {})}
    for name, data in (("tracks.json", names), ("latest.json", {"period": period, "tracks": latest})):
        rows = data if name == "tracks.json" else data["tracks"]
        body = ",\n".join("%s:%s" % (json.dumps(t), json.dumps(x, ensure_ascii=False, separators=(",", ":"))) for t, x in rows.items())
        with open(os.path.join(h.ROOT, "data", name), "w", encoding="utf-8", newline="\n") as f:
            f.write("{\n%s\n}\n" % body if name == "tracks.json" else '{"period":"%s","tracks":{\n%s\n}}\n' % (period, body))
    print("%s: %d tracks, %d new, %d gone" % (period, len(names), len(set(names) - set(old)), len(set(old) - set(names))))


if __name__ == "__main__":
    main()
