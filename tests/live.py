"""What unit tests cannot prove: the real launcher, schedule, icon and government data, on a real system.

For a throwaway machine only (GitHub Actions). It installs and removes the daily run for the current user:
python tests/live.py --really
"""
import datetime, glob, http.client, json, os, re, shlex, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(ROOT, "skills", "pensia-holdings", "scripts"), HERE]
import auto, holdings as h, shortcut  # noqa: E401,E402
from test_holdings import book  # noqa: E402

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8")
WIN, MAC = os.name == "nt", sys.platform == "darwin"
bad = []


def check(name, ok, more=""):
    print("%-4s %s %s" % ("ok" if ok else "FAIL", name, more), flush=True)
    if not ok:
        bad.append(name)
    return ok


def sh(*cmd, **k):
    r = subprocess.run(cmd, capture_output=True, timeout=120, **k)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "ignore")


def wait(f, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        if f():
            return True
        time.sleep(1)
    return False


def running(what):
    """How many Python processes run this script."""
    if WIN:
        out = sh("powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Where-Object {$_.Name -like 'python*'} | ForEach-Object {$_.CommandLine}")[1]
    else:
        out = sh("ps", "-axo", "command")[1]
    return sum(what in x.replace("\\", "/") and "python" in x.lower() and "/bin/sh" not in x[:12] for x in out.splitlines())


def scheduled():
    if WIN:
        return sh("schtasks", "/Query", "/TN", auto.LABEL)[0] == 0
    if MAC:
        return sh("launchctl", "print", "gui/%d/%s" % (os.getuid(), auto.LABEL))[0] == 0
    return auto.LABEL in sh("crontab", "-l")[1]


def trigger():
    if WIN:
        return sh("schtasks", "/Run", "/TN", auto.LABEL)
    if MAC:
        return sh("launchctl", "kickstart", "gui/%d/%s" % (os.getuid(), auto.LABEL))
    line = next(x for x in sh("crontab", "-l")[1].splitlines() if auto.LABEL in x)
    return sh("/bin/sh", "-c", line.split(None, 5)[5].replace(r"\%", "%"), env={"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin"})


def main():
    if "--really" not in sys.argv or os.path.exists(h.CACHE):
        raise SystemExit("This installs and removes things for the current user. Use a throwaway machine, and pass --really.")
    print(sys.platform, sys.version.split()[0], sys.executable)
    try:
        months, names = auto.everything()
        check("government data", len(names) > 1000, "%d tracks" % len(names))
    except Exception as e:  # a blocked network is reported, and the rest still runs on the shipped month
        months = {}
        print("WARN no government data from here: %s %s" % (type(e).__name__, str(e)[:120]))

    # the launcher a person double-clicks
    cmd = ["cmd", "/c", os.path.join(ROOT, "start.bat")] if WIN else [os.path.join(ROOT, "start.command")]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=tempfile.gettempdir())
    first = p.stdout.readline().decode("utf-8", "ignore")
    m = re.search(r"http://127\.0\.0\.1:(\d+)(/[\w-]+/)", first)
    if not check("launcher opens the screen", bool(m), first.strip()[:90]):
        raise SystemExit(1)

    def ask(what, method="GET", body=None):
        c = http.client.HTTPConnection("127.0.0.1", int(m.group(1)), timeout=120)
        c.request(method, m.group(2) + what, body, {"X-Pensia": "1"})
        r = c.getresponse()
        d = r.read()
        return r.status, d if what == "" else json.loads(d)
    code, page = ask("")
    check("page", code == 200 and "סדר בפנסיה".encode() in page)
    code, d = ask("start")
    check("figures in the screen", code == 200 and len(d["months"]) > 1000, d.get("trouble") or "")
    check("live, not shipped", not months or not d["trouble"])
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, "רשימת נכסים.xlsx")
        book(f, q="03")
        with open(f, "rb") as x:
            code, r = ask("add?name=a.xlsx", "POST", x.read())
    check("asset list is read", code == 200 and r.get("quarter") == "2026Q3", str(r)[:100])

    # the daily run: installed from the screen, started by the system itself
    code, r = ask("follow?t=8779,15355", "POST")
    check("follow", code == 200, str(r)[:200])
    check("the system knows the daily run", scheduled())
    st = auto.read("state.json", {})
    check("first run", st.get("last_run") == datetime.date.today().isoformat())
    st["last_run"] = "2000-01-01"
    auto.write("state.json", st)
    print("     trigger:", trigger()[0])
    check("the system runs it", wait(lambda: auto.read("state.json", {}).get("last_run") == datetime.date.today().isoformat()))
    print("     desktop message accepted:", auto.notify("בדיקה"))

    # the icon
    code, r = ask("icon", "POST")
    if check("icon", code == 200, str(r)[:300]) and check("icon exists", shortcut.exists()):
        was = running("app/scripts/screen.py")
        if WIN:
            links = [x for d in (os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs"),) for x in glob.glob(os.path.join(d, "*.lnk")) if shortcut.NAME in x]
            if check("start menu link", bool(links)):
                os.startfile(links[0])
        elif MAC:
            print("     open:", sh("open", shortcut.place()))
        else:
            with open(shortcut.place(), encoding="utf-8") as x:
                line = next(q for q in x if q.startswith("Exec="))[5:].strip()
            subprocess.Popen(shlex.split(line.replace("%%", "%")), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        check("icon opens the screen", wait(lambda: running("app/scripts/screen.py") > was, 40))
    ask("noicon", "POST")
    check("icon removed", not shortcut.exists())
    ask("stop", "POST")
    check("daily run removed", not scheduled())

    # everything again from the command line, and then everything off at once
    pensia = [sys.executable, os.path.join(ROOT, "pensia.py")]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    code, out = sh(*pensia, "month", "8779", "15355", env=env)
    check("month from the command line", code == 0 and "8779" in out, out[-200:] if code else "")
    code, out = sh(*pensia, "setup", "8779", env=env)
    check("setup from the command line", code == 0 and scheduled(), out[-300:] if code else "")
    code, out = sh(*pensia, "icon", env=env)
    check("icon from the command line", code == 0 and shortcut.exists(), out[-300:] if code else "")
    code, out = sh(*pensia, "uninstall", env=env)
    check("uninstall", code == 0 and not scheduled() and not shortcut.exists() and not os.path.exists(auto.path("app")) and os.path.exists(auto.path("state.json")), out[-300:])
    if WIN:
        sh("taskkill", "/F", "/T", "/PID", str(p.pid))
    else:
        p.terminate()
    if bad:
        raise SystemExit("failed: " + ", ".join(bad))


main()
