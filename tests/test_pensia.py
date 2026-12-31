"""The one command, the earlier address, the plugin files and the README all point to things that exist."""
import contextlib, io, json, os, re, subprocess, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "pensia-holdings")
sys.path[:0] = [ROOT, os.path.join(SKILL, "scripts")]
import auto, holdings as h, pensia, shortcut  # noqa: E401,E402


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pensia.main(list(argv))
    return code, out.getvalue() + err.getvalue()


class Command(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        for x in (mock.patch.object(h, "CACHE", self.dir.name), mock.patch.object(h, "PROGRAM", "")):
            x.start()
            self.addCleanup(x.stop)
        self.addCleanup(self.dir.cleanup)

    def test_offline_answers(self):
        code, out = call("month", "8779")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"\d+\.\d%.*8779")
        self.assertGreater(call("like", "8779")[1].count("משולב סחיר"), 5)

    def test_messages_show_the_command_the_person_knows(self):
        self.assertIn("pensia.py sources", call("where", "אין כזאת")[1])
        self.assertIn("pensia.py setup", call("run")[1])
        h.PROGRAM = ""
        self.assertIn("scripts/holdings.py sources", h.how("holdings", "sources"))

    def test_screen_is_the_default(self):
        import screen
        with mock.patch.object(screen, "main", return_value=0) as m:
            for typed, passed in (([], []), (["8779"], ["8779"]), (["screen", "8779"], ["8779"])):
                call(*typed)
                self.assertEqual(m.call_args[0][0], passed)

    def test_uninstall_keeps_the_saved_data(self):
        os.makedirs(os.path.join(self.dir.name, "app"))
        for f in ("auto.json", "1_gm_2026Q3.json"):
            with open(os.path.join(self.dir.name, f), "w") as x:
                x.write("{}")
        with mock.patch.object(auto, "schedule") as s, mock.patch.object(shortcut, "remove") as r:
            self.assertIn(self.dir.name, call("uninstall")[1])
        s.assert_called_once_with(False)
        r.assert_called_once_with()
        self.assertEqual(os.listdir(self.dir.name), ["1_gm_2026Q3.json"])

    def test_earlier_address_still_works(self):
        env = dict(os.environ, PENSIA_HOLDINGS_DIR=self.dir.name, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "screen.py"), "help"], stdout=subprocess.PIPE, env=env, cwd=self.dir.name)
        self.assertIn("pensia.py setup", r.stdout.decode("utf-8"))


class Papers(unittest.TestCase):
    def test_plugin(self):
        p, m = json.loads(read(".claude-plugin", "plugin.json")), json.loads(read(".claude-plugin", "marketplace.json"))
        self.assertEqual(p["name"], m["plugins"][0]["name"])
        self.assertNotIn("version", p)  # without it people get every update, and the monthly figures with it
        head = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", read("skills", "pensia-holdings", "SKILL.md"))
        self.assertEqual(head[1], os.path.basename(SKILL))
        self.assertLess(len(head[2]), 1024)
        self.assertNotIn(": ", head[2])  # would end the value in YAML

    def test_every_command_in_the_papers_exists(self):
        known = set(pensia.WHERE) | {"icon", "help", "screen"}
        for name in ("README.md", "pensia.py"):
            for word in re.findall(r"pensia\.py +([a-z]+)", read(name)):
                self.assertIn(word, known, name)
        for word in re.findall(r"`([a-z]+)[ `]", read("skills", "pensia-holdings", "SKILL.md")):
            self.assertIn(word, known | {"scripts", "b"})

    def test_installed_copy_is_complete(self):
        for f in auto.FILES:
            self.assertTrue(os.path.exists(os.path.join(SKILL, *f.split("/"))), f)

    def test_links_inside_the_repository(self):
        for link in re.findall(r"(?:\]\(|srcset=\"|src=\"|href=\")(?!https?:|#)([^)\"]+)", read("README.md")):
            self.assertTrue(os.path.exists(os.path.join(ROOT, link)), link)


if __name__ == "__main__":
    unittest.main()
