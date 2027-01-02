"""اختبارات مشاركة الأعداد المؤرشفة: كل عدد في issues/ يشارك رابطه وغلافه، لا عدد اليوم."""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

from helpers import ROOT, TOOLS, load_tool

archive = load_tool("archive")
SITE = "https://alihuraysi7.github.io/sada-aljabal/"


def page(wa_url_part, extra=""):
    """صفحة مصغّرة بنفس شكل وسوم المشاركة في index.html."""
    return (
        '<head>\n'
        f'<meta property="og:url" content="{SITE}">\n'
        f'<meta property="og:image" content="{SITE}cover.jpg?v=2026-12-12">\n'
        f'<meta name="twitter:image" content="{SITE}cover.jpg?v=2026-12-12">\n'
        '</head><body>\n'
        f'<a class="btn" id="wa" href="https://wa.me/?text=%D8%B5%D8%AF%D9%89%0A{wa_url_part}">واتساب</a>\n'
        f'{extra}</body>'
    )


def wa_target(s):
    href = re.search(r'id="wa" href="([^"]+)"', s).group(1)
    return urllib.parse.unquote(href).splitlines()[-1]


class FixShareTests(unittest.TestCase):
    def test_encoded_link_points_to_issue(self):
        s = archive.fix_share(page("https%3A%2F%2Falihuraysi7.github.io%2Fsada-aljabal%2F%3Fd%3D20261212%26utm_source%3Dwhatsapp"), "2026-12-12")
        url = f"{SITE}issues/2026-12-12/"
        self.assertIn(f'<meta property="og:url" content="{url}">', s)
        self.assertIn(f'<meta property="og:image" content="{url}cover.jpg">', s)
        self.assertIn(f'<meta name="twitter:image" content="{url}cover.jpg">', s)
        self.assertEqual(wa_target(s), f"{url}?d=20261212&utm_source=whatsapp")

    def test_partially_encoded_link(self):
        # شكل العدد الأول: الشرطات غير مرمّزة
        s = archive.fix_share(page("https%3A//alihuraysi7.github.io/sada-aljabal/%3Fd%3D20261113d%26utm_source%3Dwhatsapp"), "2026-11-13")
        self.assertEqual(wa_target(s), f"{SITE}issues/2026-11-13/?d=20261113d&utm_source=whatsapp")

    def test_link_without_query(self):
        s = archive.fix_share(page("https%3A%2F%2Falihuraysi7.github.io%2Fsada-aljabal%2F"), "2026-12-01")
        self.assertEqual(wa_target(s), f"{SITE}issues/2026-12-01/")

    def test_og_image_without_version(self):
        s = page("x").replace("cover.jpg?v=2026-12-12", "cover.jpg")
        out = archive.fix_share(s, "2026-12-02")
        self.assertIn(f'og:image" content="{SITE}issues/2026-12-02/cover.jpg"', out)
        self.assertIn(f'twitter:image" content="{SITE}issues/2026-12-02/cover.jpg"', out)

    def test_idempotent(self):
        once = archive.fix_share(page("https%3A%2F%2Falihuraysi7.github.io%2Fsada-aljabal%2F%3Fd%3D1"), "2026-12-12")
        self.assertEqual(archive.fix_share(once, "2026-12-12"), once)

    def test_other_content_untouched(self):
        extra = (f'<a href="{SITE}">الموقع</a>\n'
                 '<script>no_onload:location.hostname!=="alihuraysi7.github.io"</script>\n')
        s = archive.fix_share(page("https%3A%2F%2Falihuraysi7.github.io%2Fsada-aljabal%2F", extra), "2026-12-12")
        self.assertIn(extra, s)

    def test_page_without_share_tags_is_unchanged(self):
        s = "<html><body><p>لا وسوم مشاركة</p></body></html>"
        self.assertEqual(archive.fix_share(s, "2026-12-12"), s)


class ArchiveScriptTests(unittest.TestCase):
    """تشغيل tools/archive.py كما في النشر اليومي، على نسخة مؤقتة."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        shutil.copy(os.path.join(ROOT, "index.html"), self.tmp)
        for f in ("cover.jpg", "issue.pdf"):
            with open(os.path.join(self.tmp, f), "wb") as fh:
                fh.write(f"today-{f}".encode())
        # عدد قديم بروابط المشاركة القديمة الخاطئة
        old = os.path.join(self.tmp, "issues", "2026-11-20")
        os.makedirs(old)
        with open(os.path.join(old, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page("https%3A%2F%2Falihuraysi7.github.io%2Fsada-aljabal%2F%3Fd%3D20261120")
                     .replace("<head>", '<head><meta property="og:title" content="عدد قديم">'))

    def run_archive(self, day):
        r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "archive.py"), day],
                           cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def read(self, *p):
        with open(os.path.join(self.tmp, *p), encoding="utf-8") as fh:
            return fh.read()

    def test_new_issue_shares_itself(self):
        root_before = self.read("index.html")
        self.assertIn("2 issues", self.run_archive("2026-12-14"))
        s = self.read("issues", "2026-12-14", "index.html")
        url = f"{SITE}issues/2026-12-14/"
        self.assertIn(f'og:url" content="{url}"', s)
        self.assertIn(f'og:image" content="{url}cover.jpg"', s)
        self.assertTrue(wa_target(s).startswith(url))
        # الصفحة الرئيسية تبقى تشير إلى عدد اليوم
        self.assertEqual(self.read("index.html"), root_before)
        with open(os.path.join(self.tmp, "issues", "2026-12-14", "cover.jpg"), "rb") as fh:
            self.assertEqual(fh.read(), b"today-cover.jpg")

    def test_old_issue_is_repaired_and_listed(self):
        self.run_archive("2026-12-14")
        s = self.read("issues", "2026-11-20", "index.html")
        self.assertIn(f'og:url" content="{SITE}issues/2026-11-20/"', s)
        self.assertEqual(wa_target(s), f"{SITE}issues/2026-11-20/?d=20261120")
        a = self.read("archive.html")
        self.assertIn('href="issues/2026-11-20/"', a)
        self.assertIn('href="issues/2026-12-14/"', a)
        self.assertLess(a.index("issues/2026-12-14/"), a.index("issues/2026-11-20/"))

    def test_running_twice_changes_nothing(self):
        self.run_archive("2026-12-14")
        first = {p: self.read(p) for p in ("archive.html", "issues/2026-12-14/index.html", "issues/2026-11-20/index.html")}
        self.run_archive("2026-12-14")
        for p, s in first.items():
            self.assertEqual(self.read(p), s, p)


class RepositoryArchiveTests(unittest.TestCase):
    def test_every_archived_issue_shares_itself(self):
        pages = sorted(glob.glob(os.path.join(ROOT, "issues", "*", "index.html")))
        self.assertTrue(pages)
        for p in pages:
            day = os.path.basename(os.path.dirname(p))
            with open(p, encoding="utf-8") as fh:
                s = fh.read()
            url = f"{SITE}issues/{day}/"
            with self.subTest(day=day):
                self.assertIn(f'<meta property="og:url" content="{url}">', s)
                self.assertIn(f'<meta property="og:image" content="{url}cover.jpg">', s)
                self.assertIn(f'<meta name="twitter:image" content="{url}cover.jpg">', s)
                self.assertTrue(wa_target(s).startswith(url))
                self.assertTrue(os.path.exists(os.path.join(os.path.dirname(p), "cover.jpg")))


if __name__ == "__main__":
    unittest.main()
