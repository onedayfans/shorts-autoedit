"""字幕標記語法：把 "請問玩{gold:手遊}幾年了" 拆成一行行、一段段（文字, 顏色）。

  {色:關鍵字}  → 該段用指定顏色並放大。色名見 COLOR_NAMES，也可用單字母縮寫。
  \\n          → 換行（兩行字幕）
"""
from __future__ import annotations

import re

COLOR_NAMES = ("gold", "blue", "red", "pink", "cyan", "green")
ALIAS = {"g": "gold", "b": "blue", "r": "red", "p": "pink", "c": "cyan", "n": "green",
         "yellow": "gold", "orange": "gold"}
_TAG = re.compile(r"\{(\w+):([^{}]*)\}")
# 字幕不放標點：全形半形標點一律拿掉（空白保留，當作停頓）
PUNCT = "，。！？、；：「」『』（）《》〈〉…—～~,.!?;:\"'()[]<>·‧﹏"


def strip_punct(s):
    return "".join(" " if ch in PUNCT else ch for ch in s).strip()


def parse_markup(text, strip=True):
    """回傳 [[(文字, 色或None), ...], ...]（外層是行，內層是段）。"""
    lines = []
    for raw in str(text).split("\n"):
        segs, pos = [], 0
        for m in _TAG.finditer(raw):
            if m.start() > pos:
                segs.append((raw[pos:m.start()], None))
            col = ALIAS.get(m.group(1), m.group(1))
            if col not in COLOR_NAMES:
                raise ValueError("不認得的顏色「%s」（可用：%s）" % (m.group(1), "、".join(COLOR_NAMES)))
            segs.append((m.group(2), col))
            pos = m.end()
        if pos < len(raw):
            segs.append((raw[pos:], None))
        if strip:
            segs = [(strip_punct(t) if c is None else strip_punct(t), c) for t, c in segs]
        segs = [(t, c) for t, c in segs if t != ""]
        if segs:
            lines.append(segs)
    return lines


def plain(text):
    return "".join(t for line in parse_markup(text) for t, _ in line)
