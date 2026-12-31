#!/usr/bin/env python3
"""An icon that opens the screen: python3 scripts/shortcut.py add | remove

macOS: an app in your own Applications folder. Windows: desktop and Start menu. Linux: the applications menu.
Made only when you ask for it. Needs no administrator, and starts nothing by itself.
"""
import os, plistlib, shlex, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auto  # noqa: E402
import holdings as h  # noqa: E402

NAME = "סדר בפנסיה"
HOME = os.path.expanduser
WINDOWS = """$dirs=[Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs')
$shell=New-Object -ComObject Shell.Application
foreach($d in $dirs){
  $p=Join-Path $d ($env:PH_NAME+'.lnk')
  if($env:PH_DO -eq 'remove'){ if(Test-Path -LiteralPath $p){ Remove-Item -LiteralPath $p }; continue }
  if($env:PH_DO -eq 'look'){ if(Test-Path -LiteralPath $p){ exit 0 }; continue }
  if(-not (Test-Path -LiteralPath $p)){ [IO.File]::WriteAllBytes($p,[byte[]]@()) }
  $l=$shell.NameSpace($d).ParseName([IO.Path]::GetFileName($p)).GetLink
  $l.Path=$env:PH_EXE; $l.Arguments=$env:PH_ARGS; $l.WorkingDirectory=$env:PH_DIR; $l.SetIconLocation($env:PH_ICON,0); $l.Save()
}
if($env:PH_DO -eq 'look'){ exit 3 }"""


def windows(do, **env):
    r = auto.powershell(WINDOWS, PH_DO=do, PH_NAME=NAME, **env)
    if r.returncode not in (0, 3):
        raise h.Problem("Windows לא אפשר את הפעולה: %s" % r.stderr.decode("utf-8", "ignore")[:300])
    return r.returncode == 0


def place():
    if sys.platform == "darwin":
        return os.path.join(HOME("~"), "Applications", NAME + ".app")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or HOME("~/.local/share"), "applications", auto.LABEL + ".desktop")


def exists():
    try:
        return windows("look") if os.name == "nt" else os.path.exists(place())
    except (OSError, h.Problem, auto.subprocess.SubprocessError):
        return False


def add():
    """Returns where the icon is, in words."""
    app = auto.install()
    cmd = auto.python(os.path.join(app, "scripts", "screen.py"))
    try:
        if os.name == "nt":
            windows("add", PH_EXE=cmd[0], PH_ARGS=auto.subprocess.list2cmdline(cmd[1:]), PH_DIR=HOME("~"), PH_ICON=os.path.join(app, "assets", "icon.ico"))
            return "בשולחן העבודה ובתפריט התחל"
        p = place()
        if sys.platform == "darwin":
            os.makedirs(os.path.join(p, "Contents", "MacOS"), exist_ok=True)
            os.makedirs(os.path.join(p, "Contents", "Resources"), exist_ok=True)
            with open(os.path.join(p, "Contents", "Info.plist"), "wb") as f:
                plistlib.dump({"CFBundleName": NAME, "CFBundleDisplayName": NAME, "CFBundleIdentifier": auto.LABEL + ".screen", "CFBundleExecutable": "start",
                               "CFBundleIconFile": "icon", "CFBundlePackageType": "APPL", "CFBundleShortVersionString": h.VERSION, "LSUIElement": True,
                               "LSRequiresNativeExecution": True, "LSArchitecturePriority": ["arm64", "x86_64"]}, f)
            shutil.copyfile(os.path.join(app, "assets", "icon.icns"), os.path.join(p, "Contents", "Resources", "icon.icns"))
            start = os.path.join(p, "Contents", "MacOS", "start")
            with open(start, "w", encoding="utf-8") as f:  # leaves at once, so the next click opens the screen again
                f.write("#!/bin/sh\nnohup %s >/dev/null 2>&1 &\n" % " ".join(map(shlex.quote, cmd)))
            os.chmod(start, 0o755)
            return "בתיקיית Applications שלך, ובחיפוש של המק"
        start = os.path.join(app, "open.sh")
        with open(start, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nexec %s\n" % " ".join(map(shlex.quote, cmd)))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write('[Desktop Entry]\nType=Application\nName=%s\nExec=/bin/sh "%s"\nIcon=%s\nTerminal=false\n' % (NAME, start.replace("%", "%%"), os.path.join(app, "assets", "icon.png")))
        return "בתפריט היישומים"
    except OSError as e:
        raise h.Problem("לא הצלחתי ליצור אייקון (%s)." % type(e).__name__)


def remove():
    if os.name == "nt":
        return windows("remove")
    p = place()
    if os.path.isdir(p):
        shutil.rmtree(p)
    elif os.path.exists(p):
        os.remove(p)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    try:
        if argv == ["add"]:
            print('נוסף אייקון בשם "%s" %s.' % (NAME, add()))
        elif argv == ["remove"]:
            remove()
            print("האייקון הוסר.")
        else:
            print(__doc__)
    except h.Problem as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
