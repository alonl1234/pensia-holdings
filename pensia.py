#!/usr/bin/env python3
"""סדר בפנסיה: איזה מסלול, ומה יש בפנים?

python3 pensia.py                              פותח את המסך בדפדפן
python3 pensia.py 8779 15355                   פותח אותו עם המסלולים האלה (עד ארבעה)

python3 pensia.py tracks "השתלמות מניות"       חיפוש מספר מסלול לפי שם
python3 pensia.py month 8779 15355             כמה במניות, בחו"ל ובמט"ח, בלי להוריד כלום
python3 pensia.py like 8779                    אותו סוג מסלול בכל החברות

python3 pensia.py where מור                    איפה מורידים את קובץ האחזקות של חברה
python3 pensia.py add ~/Downloads/file.xlsx    הוספת הקובץ שהורדת
python3 pensia.py show 12536                   המניות והנכסים במסלול
python3 pensia.py compare 12536 963            השוואה בין שני מסלולים
python3 pensia.py compare 12536@2026Q2 12536@2026Q3    מה השתנה בין רבעונים
python3 pensia.py find NVIDIA                  אילו מסלולים מחזיקים מניה
python3 pensia.py sources                      הקישורים של כל החברות

python3 pensia.py setup 12536 963              מעקב: בדיקה יומית ברקע והודעה כשמשהו משתנה
python3 pensia.py run | status | stop          בדיקה עכשיו, מה מותקן, הסרת המעקב
python3 pensia.py icon | icon remove           אייקון קבוע במחשב, והסרה שלו
python3 pensia.py uninstall                    הסרת כל מה שהכלי הוסיף למחשב

ב-Windows כותבים py במקום python3. --json מחזיר פלט למחשב. הקוד: skills/pensia-holdings/scripts
"""
import importlib, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills", "pensia-holdings", "scripts"))

WHERE = dict.fromkeys(("tracks", "month", "like", "where", "add", "show", "compare", "find", "sources"), "holdings")
WHERE.update(dict.fromkeys(("setup", "run", "status", "stop", "uninstall"), "auto"))


def main(argv):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    first = argv[0] if argv else ""
    if first in ("help", "-h", "--help"):
        print(__doc__.strip())
        return 0
    importlib.import_module("holdings").PROGRAM = "pensia.py"
    if first == "icon":
        return importlib.import_module("shortcut").main(argv[1:] or ["add"])
    if first in WHERE:
        return importlib.import_module(WHERE[first]).main(argv)
    return importlib.import_module("screen").main(argv[1:] if first == "screen" else argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
