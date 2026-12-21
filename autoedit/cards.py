"""題目字卡（街訪、問答類影片，每一段開頭告訴觀眾「現在在問什麼」）。

三款復古童趣風格，全部用程式畫（遮雨棚、紙板、木招牌、花邊圓牌），沒有使用任何品牌素材：
  awning  遮雨棚招牌：紅黃藍遮雨棚＋米色紙板
  ticket  米色橫條：雙框線的票券／標籤
  wood    木招牌：木紋＋螺絲＋星星

make_card(style, lines, number, font, width) → RGBA ndarray（已裁邊）。
想要自己的設計：把這個檔案當範本，照樣回傳 RGBA 陣列即可。
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image, ImageDraw

from .util import load_font

CREAM, BROWN, RED = (255, 245, 218), (92, 48, 24), (222, 62, 52)
AWNING_COLORS = [(236, 86, 80), (250, 205, 70), (86, 160, 220)]


def _crop(a):
    ys, xs = np.where(a[..., 3] > 6)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _paste(base, top, cx, cy):
    base.alpha_composite(top, (int(cx - top.width / 2), int(cy - top.height / 2)))


def _panel(w, h, r, fill, border, bw, pad=26):
    """圓角板子＋柔陰影。"""
    S = 3
    im = Image.new("RGBA", ((w + 2 * pad) * S, (h + 2 * pad) * S), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((pad * S, (pad + 10) * S, (pad + w) * S, (pad + h + 10) * S), r * S, fill=(40, 20, 10, 120))
    sh = np.asarray(im).copy()
    sh[..., 3] = cv2.GaussianBlur(sh[..., 3], (0, 0), 9 * S)
    im = Image.fromarray(sh)
    ImageDraw.Draw(im).rounded_rectangle((pad * S, pad * S, (pad + w) * S, (pad + h) * S), r * S, fill=tuple(fill) + (255,), outline=tuple(border) + (255,), width=bw * S)
    return im.resize((w + 2 * pad, h + 2 * pad), Image.LANCZOS)


def badge(label, font, size=128):
    """花邊圓牌（尪仔標／獎牌的感覺），中間放題號。"""
    S = 4
    D = size * S
    im = Image.new("RGBA", (D, D), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = D / 2
    R = D / 2 - 4 * S

    def scallop(r, col):
        for k in range(18):
            a = k * 2 * math.pi / 18
            rr = r * 0.17
            d.ellipse((c + (r - rr) * math.cos(a) - rr, c + (r - rr) * math.sin(a) - rr, c + (r - rr) * math.cos(a) + rr, c + (r - rr) * math.sin(a) + rr), fill=col)
        d.ellipse((c - r * 0.84, c - r * 0.84, c + r * 0.84, c + r * 0.84), fill=col)

    scallop(R, (255, 255, 255, 255))
    scallop(R * 0.9, RED + (255,))
    d.ellipse((c - R * 0.64, c - R * 0.64, c + R * 0.64, c + R * 0.64), outline=(255, 232, 150, 255), width=3 * S)
    f = load_font(font[0], font[1], int(size * 0.40) * S)
    bb = d.textbbox((0, 0), label, font=f)
    d.text((c - (bb[2] - bb[0]) / 2 - bb[0], c - (bb[3] - bb[1]) / 2 - bb[1]), label, font=f, fill=(255, 255, 255, 255))
    return im.resize((size, size), Image.LANCZOS)


def _text(lines, font, maxw, size, fill, stroke=None, sw=0):
    f = load_font(font[0], font[1], size)
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    w = max(d.textlength(s, font=f) for s in lines)
    if w > maxw:
        size = int(size * maxw / w)
        f = load_font(font[0], font[1], size)
        w = max(d.textlength(s, font=f) for s in lines)
    lh = int(size * 1.24)
    im = Image.new("RGBA", (int(w) + 2 * sw + 8, lh * len(lines) + 2 * sw + 6), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, s in enumerate(lines):
        d.text((im.width / 2, sw + 3 + lh * i + lh / 2), s, font=f, fill=tuple(fill) + (255,), anchor="mm", stroke_width=sw, stroke_fill=tuple(stroke or fill) + (255,))
    return im


def _awning(width, height=62):
    S = 3
    im = Image.new("RGBA", (width * S, height * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    n = max(8, width // 44)
    sw = width / n
    for i in range(n):
        col = AWNING_COLORS[i % len(AWNING_COLORS)] + (255,)
        x0, x1 = i * sw * S, (i + 1) * sw * S
        d.rectangle((x0, 0, x1, (height - sw / 2) * S), fill=col)
        d.pieslice((x0, (height - sw) * S, x1, height * S), 0, 180, fill=col)
        d.line((x0, 0, x0, (height - sw / 2) * S), fill=(255, 255, 255, 70), width=S)
    d.rectangle((0, 0, width * S, 7 * S), fill=(0, 0, 0, 40))
    return im.resize((width, height), Image.LANCZOS)


def _lines_h(lines):
    return 1 if len(lines) == 1 else 2


def awning_card(lines, number, font, width):
    h = 150 if _lines_h(lines) == 1 else 218
    im = Image.new("RGBA", (width + 60, h + 130), (0, 0, 0, 0))
    _paste(im, _panel(width - 40, h, 26, CREAM, (196, 120, 64), 6), im.width / 2, 72 + h / 2)
    _paste(im, _awning(width, 62), im.width / 2, 72)
    _paste(im, _text(lines, font, width - 196, 78, BROWN), im.width / 2 + 62, 72 + h / 2 + 14)
    _paste(im, badge(number, font, 134), 90, 72 + h / 2 + 12)
    return im


def ticket_card(lines, number, font, width):
    h = 150 if _lines_h(lines) == 1 else 206
    im = Image.new("RGBA", (width + 60, h + 60), (0, 0, 0, 0))
    S = 3
    bn = Image.new("RGBA", (width * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(bn)
    d.rounded_rectangle((0, 0, width * S - 1, h * S - 1), 34 * S, fill=(255, 250, 235, 255), outline=(222, 62, 52, 255), width=7 * S)
    d.rounded_rectangle((12 * S, 12 * S, width * S - 13 * S, h * S - 13 * S), 26 * S, outline=(70, 140, 205, 255), width=3 * S)
    for x in range(40 * S, width * S - 40 * S, 18 * S):                       # 內側虛線
        d.line((x, 22 * S, x + 8 * S, 22 * S), fill=(222, 62, 52, 160), width=2 * S)
        d.line((x, h * S - 23 * S, x + 8 * S, h * S - 23 * S), fill=(222, 62, 52, 160), width=2 * S)
    bn = bn.resize((width, h), Image.LANCZOS)
    sh = np.asarray(bn).copy()
    sh[..., :3] = (40, 20, 10)
    sh[..., 3] = (cv2.GaussianBlur(sh[..., 3], (0, 0), 7) * 0.45).astype(np.uint8)
    _paste(im, Image.fromarray(sh), im.width / 2, 30 + h / 2 + 9)
    _paste(im, bn, im.width / 2, 30 + h / 2)
    _paste(im, _text(lines, font, width - 300, 76, BROWN), im.width / 2 + 40, 30 + h / 2)
    _paste(im, badge(number, font, 122), 104, 30 + h / 2)
    return im


def wood_card(lines, number, font, width):
    h = 150 if _lines_h(lines) == 1 else 206
    im = Image.new("RGBA", (width + 60, h + 150), (0, 0, 0, 0))
    y0 = 100
    plank = _panel(width - 40, h, 30, (170, 104, 52), (92, 48, 24), 8)
    rg = np.random.default_rng(3)
    th, tw = h - 16, width - 56
    g = cv2.GaussianBlur(rg.standard_normal((th, tw)).astype(np.float32), (0, 0), sigmaX=38, sigmaY=1.1)
    g /= g.std() + 1e-6
    tex = np.clip(np.array((140, 86, 42), np.float32) + g[..., None] * np.array((17, 11, 6)), 0, 255)
    tex[th // 2 - 2:th // 2 + 1] *= 0.62                                         # 兩片木板接縫
    tex[th // 2 + 1:th // 2 + 3] = np.clip(tex[th // 2 + 1:th // 2 + 3] * 1.18, 0, 255)
    m = Image.new("L", (tw, th), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, tw - 1, th - 1), 22, fill=255)
    plank.paste(Image.fromarray(tex.astype(np.uint8)), (34, 34), m)
    d = ImageDraw.Draw(plank)
    for sx in (plank.width - 62, 150):
        for sy in (44, plank.height - 46):
            d.ellipse((sx - 7, sy - 7, sx + 7, sy + 7), fill=(214, 190, 150, 255), outline=(80, 44, 20, 255), width=3)
    _paste(im, plank, im.width / 2, y0 + h / 2)
    _paste(im, _text(lines, font, width - 330, 76, (255, 250, 232), (86, 40, 14), 6), im.width / 2 + 5, y0 + h / 2)
    _paste(im, badge(number, font, 134), 100, y0 + h / 2 - 6)
    star = Image.new("RGBA", (120, 120), (0, 0, 0, 0))                              # 右上角的星星
    sd = ImageDraw.Draw(star)
    pts = [(60 + (52 if k % 2 == 0 else 22) * math.cos(k * math.pi / 5 - math.pi / 2), 60 + (52 if k % 2 == 0 else 22) * math.sin(k * math.pi / 5 - math.pi / 2)) for k in range(10)]
    sd.polygon(pts, fill=(255, 215, 60, 255), outline=(255, 255, 255, 255))
    _paste(im, star, im.width - 100, y0 - 6)
    return im


STYLES = {"awning": awning_card, "ticket": ticket_card, "wood": wood_card}


def make_card(style, lines, number, font, width=1000):
    """style：awning／ticket／wood；lines：1～2 行字；number：題號文字（例如 "Q1"）。"""
    return _crop(np.asarray(STYLES[style](lines, number, font, width)))
