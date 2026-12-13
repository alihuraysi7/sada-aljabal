"""اختبارات غياب بيانات المطر: لا يظهر None أو null للقارئ، ولا يُستبدل الغائب برقم."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, TOOLS, load_tool

fw = load_tool("fillweather")
NAMES = ["جازان", "فيفاء", "الدائر", "العارضة", "العيدابي", "هروب", "الريث"]
LEAKS = ("None", "null", "nan", "NaN", "inf")


def day(rains, codes=None):
    codes = codes or [1] * len(NAMES)
    out = []
    for i, n in enumerate(NAMES):
        w = {"name": n, "elev": 100, "max": 30 - i, "min": 20 - i, "code": codes[i], "label": "صحو غالباً"}
        if rains[i] != "missing":
            w["rain"] = rains[i]
        out.append(w)
    return out


class RainValueTests(unittest.TestCase):
    def test_missing_values(self):
        for v in (None, float("nan"), float("inf"), True, "50", [50]):
            with self.subTest(v=v):
                self.assertIsNone(fw.rain({"rain": v}))
                self.assertEqual(fw.rain_text({"rain": v}), fw.NO_RAIN)
        self.assertIsNone(fw.rain({}))

    def test_zero_is_real_data_not_missing(self):
        self.assertEqual(fw.rain({"rain": 0}), 0)
        self.assertEqual(fw.rain_text({"rain": 0}), "مطر ٠٪")

    def test_numbers(self):
        self.assertEqual(fw.rain_text({"rain": 96}), "مطر ٩٦٪")
        self.assertEqual(fw.rain_text({"rain": 44.6}), "مطر ٤٥٪")

    def test_icon_uses_weather_code_when_rain_missing(self):
        self.assertEqual(fw.look({"code": 0, "rain": None})[0], "sunny")
        self.assertEqual(fw.look({"code": 3, "rain": None})[0], "mild")
        self.assertEqual(fw.look({"code": 61, "rain": None})[0], "rainy")
        self.assertIs(fw.look({"code": 95})[1], fw.STORM)

    def test_icon_unchanged_when_rain_known(self):
        self.assertEqual(fw.look({"code": 0, "rain": 10})[0], "sunny")
        self.assertEqual(fw.look({"code": 0, "rain": 45})[0], "mild")
        self.assertEqual(fw.look({"code": 2, "rain": 60})[0], "rainy")


class CardsAndNoteTests(unittest.TestCase):
    def assertNoLeak(self, s):
        for bad in LEAKS:
            self.assertNotIn(bad, s)

    def test_some_missing(self):
        W = day([10, None, 55, "missing", 5, 96, 20])
        cards = fw.build_cards(W)
        self.assertNoLeak(cards)
        self.assertEqual(cards.count(fw.NO_RAIN), 2)
        self.assertEqual(cards.count('class="c '), 7)
        note = fw.build_note(W)
        self.assertNoLeak(note)
        self.assertIn("أعلى فرص المطر في هروب، الدائر بني مالك، الريث (٢٠–٩٦٪)", note)

    def test_jazan_missing(self):
        cards = fw.build_cards(day([None, 1, 2, 3, 4, 5, 6]))
        self.assertIn(f"صحو غالباً · {fw.NO_RAIN}", cards)
        self.assertNoLeak(cards)

    def test_all_missing(self):
        W = day([None] * 7)
        note = fw.build_note(W)
        self.assertNoLeak(note)
        self.assertIn("بيانات احتمال المطر غير متاحة اليوم", note)
        self.assertNotIn("أعلى فرص المطر", note)
        self.assertNoLeak(fw.build_cards(W))

    def test_single_known_value_has_no_range(self):
        note = fw.build_note(day([None, None, None, 40, None, None, None]))
        self.assertIn("أعلى فرص المطر في العارضة (٤٠٪)", note)

    def test_equal_values_have_no_range(self):
        note = fw.build_note(day([0, 0, 0, 0, 0, 0, 0]))
        self.assertIn("(٠٪)", note)
        self.assertNotIn("٠–٠", note)

    def test_complete_data_format(self):
        W = day([10, 30, 55, 0, 5, 96, 20])
        self.assertIn("مطر ٩٦٪", fw.build_cards(W))
        self.assertIn("أعلى فرص المطر في هروب، الدائر بني مالك، فيفاء (٣٠–٩٦٪)", fw.build_note(W))


class FillWeatherScriptTests(unittest.TestCase):
    """تشغيل tools/fillweather.py على نسخة من صفحة اليوم الحقيقية."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        for f in ("index.html", "cover.json"):
            shutil.copy(os.path.join(ROOT, f), self.tmp)

    def run_fill(self, W):
        wx = os.path.join(self.tmp, "wx.json")
        with open(wx, "w", encoding="utf-8") as fh:
            json.dump(W, fh, ensure_ascii=False)
        r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "fillweather.py"), wx],
                           cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.tmp, "index.html"), encoding="utf-8") as fh:
            return fh.read()

    def test_null_rain_in_real_page(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as fh:
            before = fh.read()
        after = self.run_fill(day([None, 30, None, 0, "missing", 96, 20]))
        start = after.index('<div class="wx">'); end = after.index('<p class="wx-note">')
        section = after[start:after.index("</p>", end)]
        for bad in LEAKS:
            self.assertNotIn(bad, section)
        self.assertIn(fw.NO_RAIN, section)
        # ما قبل قسم الطقس لم يتغير
        self.assertEqual(after[:start], before[:before.index('<div class="wx">')])
        with open(os.path.join(self.tmp, "cover.json"), encoding="utf-8") as fh:
            cv = json.load(fh)
        self.assertEqual(cv["weather"][0], ["جازان", "٣٠°/٢٠°"])
        self.assertNotIn("None", json.dumps(cv, ensure_ascii=False))

    def test_running_twice_gives_same_page(self):
        W = day([None, 30, 55, 0, 5, 96, 20])
        first = self.run_fill(W)
        self.assertEqual(self.run_fill(W), first)


if __name__ == "__main__":
    unittest.main()
