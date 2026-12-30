import base64, json, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paper_trail as pt

HTML = "<html><body style='font:28px Arial'><p>Dear Robin, your leave is approved through March 3.</p><p>Dana\u2019s office \u2014 \u201cHR\u201d</p></body></html>"


def ask(**request):
    done = subprocess.run([sys.executable, "-I", str(HERE / "paper_trail.py")], input=json.dumps(request), capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


class PaperTrail(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name).resolve()
        self.root, self.data = self.top / "case [1]", self.top / "data"
        (self.root / "work" / "deep").mkdir(parents=True)
        (self.root / "paper-trail.json").write_text('{"folders": ["work", "medical"]}')

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, source, title="HR letter", **more):
        return ask(op="save", data=str(self.data), cwd=str(self.root / "work" / "deep"), source=source, folder="work", title=title, about="about", **more)

    def stash(self, *items):
        return ask(op="stash", data=str(self.data), items=list(items))["found"]

    def test_ascii(self):
        text, named = pt.to_ascii("Dana\u2019s \u201cfinal\u201d \u2014 caf\u00e9\u00a0\u2022 \ufb01ne \u2610 \U0001f600\u200b\r\nx")
        self.assertEqual(text, "Dana's \"final\" -- cafe * fine [ ] [grinning face]\nx\n")
        self.assertEqual(named, ["grinning face"])

    def test_paste_is_exact_and_listed(self):
        body = "Hi Robin,\r\n\r\nYour leave\u2019s approved | through 3/3.\n"
        item = self.stash({"text": body})[0]
        got = self.save(item["source"], date="2026-02-20", **{"from": "Sam"})
        self.assertEqual(got["status"], "saved")
        self.assertEqual((self.root / got["file"]).read_bytes(), body.encode())
        copy = (self.root / got["ascii"]).read_bytes()
        self.assertTrue(copy.isascii() and b"leave's approved" in copy)
        self.assertIn("HR letter 2026-02-20", (self.root / "DOCUMENTS.md").read_text())
        self.assertEqual(self.save(item["source"], title="Other")["status"], "already saved")

    def test_never_overwrites(self):
        one, two = self.stash({"text": "first letter"}, {"text": "second letter"})
        first = self.save(one["source"])
        self.assertIn("already exists", self.save(two["source"])["error"])
        self.assertEqual((self.root / first["file"]).read_text(), "first letter")

    def test_refusals(self):
        item = self.stash({"text": "a letter"})[0]["source"]
        self.assertIn("date", self.save(item, date="Feb 20")["error"])
        self.assertIn("no file", self.save("/nope/x.pdf")["error"])
        self.assertIn("title", self.save(item, title="///")["error"])
        got = self.save(item, title="../../escape")
        self.assertTrue(got["file"].startswith("work/"))
        self.assertIsNone(ask(op="root", cwd=str(self.top))["root"])

    def test_pdf_scan_image_and_email(self):
        page = self.top / "a.html"
        page.write_text(HTML)
        pdf = self.top / "my letter.pdf"
        (self.top / "a.txt").write_text("Dear Robin, your leave is approved through March 3.\n")
        pdf.write_bytes(subprocess.run(["/usr/sbin/cupsfilter", "-m", "application/pdf", str(self.top / "a.txt")], capture_output=True).stdout)
        before = pdf.read_bytes()
        got = self.save(str(pdf), title="Typed")
        self.assertIn("approved through March 3", (self.root / got["ascii"]).read_text())
        self.assertEqual(before, pdf.read_bytes())
        self.assertEqual(before, (self.root / got["file"]).read_bytes())
        subprocess.run([pt.tool_path("pdftoppm"), "-r", "150", "-png", "-singlefile", str(pdf), str(self.top / "shot")], check=True)
        shot = base64.b64encode((self.top / "shot.png").read_bytes()).decode()
        item = self.stash({"base64": [shot], "name": "image 1.png"})[0]
        got = self.save(item["source"], title="Screenshot")
        self.assertIn("approved through March 3", (self.root / got["ascii"]).read_text())
        subprocess.run(["/usr/bin/sips", "-s", "format", "pdf", str(self.top / "shot.png"), "--out", str(self.top / "scan.pdf")], check=True, capture_output=True)
        got = self.save(str(self.top / "scan.pdf"), title="Scanned")
        self.assertIn("text recognition", got["how"])
        self.assertIn("approved through March 3", (self.root / got["ascii"]).read_text())
        mail = self.top / "m.eml"
        mail.write_bytes("From: hr@example.com\nSubject: Leave\nContent-Type: text/html; charset=utf-8\n\n<p>It\u2019s approved &amp; done</p>".encode())
        got = self.save(str(mail), title="Mail")
        self.assertIn("It's approved & done", (self.root / got["ascii"]).read_text())
        page_got = self.save(str(page), title="Page")
        self.assertIn('Dana\'s office -- "HR"', (self.root / page_got["ascii"]).read_text())


if __name__ == "__main__":
    unittest.main()
