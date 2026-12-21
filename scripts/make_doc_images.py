#!/usr/bin/env python3
"""重新產生文件用的圖：docs/img/card-styles.jpg（三款字卡）。示範總覽圖請用 ./aedit preview examples/demo/edit.json 產生再複製。"""
import os, sys
import cv2, numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.cards import make_card
from autoedit.util import find_font
font = find_font("auto")
rows = []
for st, name in (("awning", "awning"), ("ticket", "ticket"), ("wood", "wood")):
    for lines in (["你玩這款遊戲多久了"], ["有哪些經典", "口頭禪"]):
        c = make_card(st, lines, "Q1", font, 1000)
        bg = np.full((c.shape[0] + 40, 1080, 3), (200, 214, 226), np.uint8)
        x, y = (1080 - c.shape[1]) // 2, 20
        a = c[..., 3:4] / 255.0
        bg[y:y + c.shape[0], x:x + c.shape[1]] = bg[y:y + c.shape[0], x:x + c.shape[1]] * (1 - a) + c[..., :3] * a
        cv2.putText(bg, name, (14, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (60, 60, 60), 2)
        rows.append(bg)
out = os.path.join(ROOT, "docs", "img", "card-styles.jpg")
cv2.imwrite(out, cv2.resize(np.concatenate(rows, 0)[..., ::-1], None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 88])
print(out)
