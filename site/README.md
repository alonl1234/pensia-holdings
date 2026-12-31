<div dir="rtl">

# דף הנחיתה

הדף נבנה מהנתונים הרשמיים, עם אותה רשימת מסלולים של הכלי. התוצאה היא תיקייה סטטית, `site/dist`, שאפשר לשים בכל אחסון.

</div>

```bash
python3 site/data.py      # המספרים של החודש, מ-data.gov.il. נעצר אם התשואות לא תואמות לנתון הרשמי
python3 site/build.py     # הדף
python3 site/docs.py      # האקסל וה-PDF. צריך openpyxl ו-Chrome
python3 site/shots.py     # צילומי המסך, רק כשהמסך משתנה. צריך playwright ו-Pillow
```

<div dir="rtl">

| קובץ | מה הוא |
|---|---|
| `template.html`, `app.js`, `access.html` | העיצוב, הקוד ותפריט הנגישות |
| `prompt.template.md` | ההוראות שמועתקות לצ׳אט |
| `logos/` | לא חובה: קובץ רשמי בשם `claude.svg`, `chatgpt.svg`, `gemini.svg` או `grok.svg` יופיע ליד השם |

## לפני שהדף עולה לאוויר

1. ממלאים ב-`build.py` את `CONTACT`: שם, מייל וטלפון לפניות נגישות. בלי זה הבנייה לכתובת ציבורית נעצרת.
2. בגיטהאב: Settings, ואז Pages, ובוחרים GitHub Actions כמקור.
3. בגיטהאב: Settings, ואז Secrets and variables, ואז Actions, ובלשונית Variables מוסיפים `SITE_URL` עם הכתובת של הדף.

מכאן הדף נבנה לבד בכל שינוי ובכל חודש חדש. כל עוד `SITE_URL` ריק, שום דבר לא עולה.

הגופן: IBM Plex Sans Hebrew, ברישיון OFL.

</div>
