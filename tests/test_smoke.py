"""冒煙測試：python3 -m unittest discover -s tests -v
需要 ffmpeg 和一支中文字型（沒有就會略過需要它們的測試）。"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from autoedit import config as C  # noqa: E402
from autoedit.markup import parse_markup, plain  # noqa: E402
from autoedit.util import find_font  # noqa: E402

try:
    FONT = find_font("auto")
except SystemExit:
    FONT = None
HAS_FFMPEG = shutil.which("ffmpeg") is not None


class MarkupTest(unittest.TestCase):
    def test_keyword_and_lines(self):
        self.assertEqual(parse_markup("請問玩{gold:手遊}幾年了"), [[("請問玩", None), ("手遊", "gold"), ("幾年了", None)]])
        self.assertEqual(len(parse_markup("第一行\n第二行")), 2)

    def test_punctuation_removed(self):
        self.assertEqual(plain("你好，世界！真的嗎？"), "你好 世界 真的嗎")

    def test_alias_and_bad_color(self):
        self.assertEqual(parse_markup("{r:草}")[0][0][1], "red")
        with self.assertRaises(ValueError):
            parse_markup("{purple:草}")


class ConfigTest(unittest.TestCase):
    def test_validate_catches_mistakes(self):
        cfg = C._merge(C.DEFAULTS, {"source": "x.mp4", "_dir": "/tmp", "captions": [{"start": 2, "end": 1, "text": "壞"}], "variety": [{"start": 0, "end": 1, "text": "字", "y": 0.05}]})
        msgs = C.validate(cfg)
        self.assertTrue(any("結束時間" in m for lv, m in msgs if lv == "error"))
        self.assertTrue(any("IG" in m for lv, m in msgs if lv == "warn"))


@unittest.skipIf(FONT is None, "沒有中文字型")
class StyleTest(unittest.TestCase):
    def test_caption_and_variety_cards(self):
        from autoedit.textstyle import caption_card, variety_card
        a = caption_card([("請問玩", None), ("手遊", "gold")], FONT, 92)
        self.assertEqual(a.shape[2], 4)
        self.assertGreater(a.shape[1], 300)
        b = variety_card("資深玩家", FONT, 110, "pink")
        self.assertEqual(b.shape[2], 4)

    def test_cards_all_styles(self):
        from autoedit.cards import STYLES, make_card
        for st in STYLES:
            for lines in (["一行題目"], ["第一行", "第二行"]):
                c = make_card(st, lines, "Q1", FONT, 1000)
                self.assertEqual(c.shape[2], 4)
                self.assertLessEqual(c.shape[1], 1080)


@unittest.skipIf(FONT is None or not HAS_FFMPEG, "需要字型與 ffmpeg")
class RenderTest(unittest.TestCase):
    def test_stills_and_render(self):
        from autoedit.render import Engine
        d = tempfile.mkdtemp(prefix="autoedit_test_")
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=3", "-f", "lavfi", "-i", "sine=f=440:d=3", "-shortest", "-pix_fmt", "yuv420p", os.path.join(d, "t.mp4")], check=True)
            cfg = {"source": "t.mp4", "size": [540, 960], "output": {"path": "out/t.mp4", "codec": "h264"},
                   "captions": [{"start": 0.2, "end": 1.5, "text": "測試{gold:字幕}"}],
                   "variety": [{"start": 0.5, "end": 1.5, "text": "綜藝字", "y": 0.6}],
                   "zooms": [{"start": 1.0, "end": 2.0, "scale": 1.2}], "shakes": [{"t": 1.0, "amp": 10}],
                   "cards": {"style": "ticket", "items": [{"start": 0, "end": 3, "lines": ["題目"]}]}}
            import json
            json.dump(cfg, open(os.path.join(d, "edit.json"), "w", encoding="utf-8"), ensure_ascii=False)
            eng = Engine(C.load(os.path.join(d, "edit.json")))
            self.assertEqual(len(eng.stills([0.5, 1.2], os.path.join(d, "s"))), 2)
            out = eng.render()
            self.assertTrue(os.path.exists(out))
            n = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip())
            self.assertEqual(n, 90)
            with self.assertRaises(SystemExit):                       # 不允許覆蓋同名成品
                eng.render()
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
