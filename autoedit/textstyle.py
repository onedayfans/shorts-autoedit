"""字幕與綜藝字的樣式。

兩種字：
  1. 字幕（caption_card）：白字＋深藍粗描邊＋陰影；只有「關鍵字」上色、放大、帶外光暈。
  2. 綜藝字（variety_card）：粗體、上下漸層、白＋深色雙層描邊、陰影，貼在畫面空白處當情緒標籤。
全部用 PIL／OpenCV 逐字畫，不依賴任何剪輯軟體。字型由 edit.json 的 font 指定（建議免費可商用的 Noto Sans TC）。
"""
from __future__ import annotations

import numpy as np
import cv2
from PIL import Image, ImageDraw

from .util import load_font

# 關鍵字配色：(漸層上, 漸層下, 外光)。None 是一般字（白偏灰）
COLORS = {
    None: ((255, 255, 255), (214, 214, 222), (40, 40, 60)),
    "gold": ((255, 255, 240), (255, 200, 40), (255, 190, 60)),
    "blue": ((255, 255, 255), (78, 184, 255), (90, 170, 255)),
    "red": ((255, 255, 255), (255, 70, 60), (255, 110, 90)),
    "pink": ((255, 255, 255), (255, 92, 168), (255, 120, 190)),
    "cyan": ((255, 255, 255), (60, 205, 255), (90, 210, 255)),
    "green": ((255, 255, 255), (70, 220, 90), (90, 230, 120)),
}
DARK = (20, 18, 40)

# 綜藝字配色：(上, 下, 深色外框)
VARIETY_PALETTES = {
    "yellow": ((255, 244, 120), (255, 168, 20), (130, 30, 10)),
    "pink": ((255, 190, 215), (255, 70, 140), (95, 10, 60)),
    "cyan": ((190, 250, 255), (30, 185, 255), (10, 40, 105)),
    "red": ((255, 170, 120), (235, 35, 35), (80, 0, 0)),
    "green": ((220, 255, 150), (60, 200, 70), (0, 70, 30)),
}


def crop_alpha(a, thr=6):
    ys, xs = np.where(a[..., 3] > thr)
    if not len(xs):
        return a[:4, :4]
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _glyph(ch, size, font):
    """畫一個字的遮罩。垂直位置用「國」字的外框置中（避免描邊底部被切掉），英數字照字寬排。"""
    path, idx = font
    f = load_font(path, idx, size)
    S = int(size * 1.5)
    if ch == " ":
        return np.zeros((S, S), np.uint8), size * 0.30
    im = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(im)
    bb = d.textbbox((0, 0), ch, font=f)
    ref = d.textbbox((0, 0), "國", font=f)
    d.text(((S - (bb[2] - bb[0])) / 2 - bb[0], (S - (ref[3] - ref[1])) / 2 - ref[1]), ch, font=f, fill=255)
    adv = f.getlength(ch) * 1.03 if ord(ch) < 128 else size * 0.96
    return np.asarray(im), adv


def caption_card(segs, font, size=92, key_scale=1.2):
    """一行字幕 → RGBA（已裁掉多餘透明邊）。segs = [(文字, 色或None), ...]"""
    chars = []
    for txt, col in segs:
        sz = int(size * (key_scale if col else 1.0))
        for ch in txt:
            chars.append((ch, col, sz))
    if not chars:
        return np.zeros((4, 4, 4), np.uint8)
    pad = int(size * 0.5)
    H = int(max(c[2] for c in chars) * 1.5)
    x, layers = pad, []
    for ch, col, sz in chars:
        m, adv = _glyph(ch, sz, font)
        layers.append((m, x, col, sz, adv))
        x += adv * 0.98
    W = int(x + pad)
    max_sz = max(l[3] for l in layers)
    fill_rgb = np.zeros((H, W, 3), np.float32)
    fill_a = np.zeros((H, W), np.float32)
    stroke = np.zeros((H, W), np.float32)
    glow = np.zeros((H, W, 3), np.float32)
    glow_a = np.zeros((H, W), np.float32)
    for m, x0, col, sz, adv in layers:
        h, w = m.shape
        yy = (H - h) // 2 + int((max_sz - sz) * 0.45)
        xx = int(x0 + adv / 2 - w / 2)
        ys, xs = slice(max(0, yy), min(H, yy + h)), slice(max(0, xx), min(W, xx + w))
        mm = m[ys.start - yy:ys.stop - yy, xs.start - xx:xs.stop - xx].astype(np.float32) / 255
        top, bot, gl = COLORS[col]
        t = np.linspace(0, 1, h)[ys.start - yy:ys.stop - yy][:, None, None]
        tt = np.clip((t - 0.22) / 0.62, 0, 1)                         # 上段偏白、下段上色
        grad = np.array(top, np.float32) * (1 - tt) + np.array(bot, np.float32) * tt
        fill_rgb[ys, xs] = fill_rgb[ys, xs] * (1 - mm[..., None]) + grad * mm[..., None]
        fill_a[ys, xs] = np.maximum(fill_a[ys, xs], mm)
        k1 = max(2, int(sz * 0.085))
        stroke[ys, xs] = np.maximum(stroke[ys, xs], cv2.dilate(mm, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k1 + 1, 2 * k1 + 1))))
        k2 = max(3, int(sz * 0.16))                                    # 外光：一般字是深色柔邊（增加可讀性），關鍵字是彩色光暈
        g2 = cv2.dilate(mm, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k2 + 1, 2 * k2 + 1)))
        ga = glow_a[ys, xs]
        glow[ys, xs] = np.where((g2 > ga)[..., None], np.array(gl, np.float32), glow[ys, xs])
        glow_a[ys, xs] = np.maximum(ga, g2)
    glow_a = cv2.GaussianBlur(glow_a, (0, 0), size * 0.025)
    sb = cv2.GaussianBlur(np.maximum(stroke, glow_a), (0, 0), size * 0.03)
    dy, dx = int(size * 0.05), int(size * 0.04)
    shadow = np.zeros_like(sb)
    shadow[dy:, dx:] = sb[:H - dy, :W - dx]
    shadow *= 0.6
    out = np.zeros((H, W, 4), np.float32)

    def over(rgb, a):
        out[..., :3] = out[..., :3] * (1 - a[..., None]) + rgb * a[..., None]
        out[..., 3] = out[..., 3] + a * (1 - out[..., 3])

    over(np.zeros((H, W, 3), np.float32), shadow)
    over(glow, glow_a)
    over(np.broadcast_to(np.array(DARK, np.float32), (H, W, 3)), stroke)
    over(fill_rgb, fill_a)
    al = np.clip(out[..., 3:4], 0, 1)
    rgba = np.dstack([out[..., :3] / np.maximum(al, 1e-4), al * 255])
    return crop_alpha(np.clip(rgba, 0, 255).astype(np.uint8))


def variety_card(text, font, size=110, palette="yellow", max_width=960):
    """綜藝字：上下漸層＋白色內框＋深色外框＋陰影。"""
    path, idx = font
    top, bot, dark = VARIETY_PALETTES[palette]
    f = load_font(path, idx, size)
    st1, st2 = max(6, size // 13), max(14, size // 6)
    bb = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=f, stroke_width=st2)
    w, h = bb[2] - bb[0] + 40, bb[3] - bb[1] + 40
    org = (20 - bb[0], 20 - bb[1])

    def mask(sw):
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).text(org, text, font=f, fill=255, stroke_width=sw, stroke_fill=255)
        return np.asarray(m, np.float32) / 255

    m2, m1, m0 = mask(st2), mask(st1), mask(0)
    rgb = np.zeros((h, w, 3), np.float32)
    alpha = np.zeros((h, w), np.float32)

    def lay(col, m):
        nonlocal rgb, alpha
        rgb = rgb * (1 - m[..., None]) + col * m[..., None]
        alpha = m + alpha * (1 - m)

    lay(np.zeros(3), cv2.GaussianBlur(np.roll(np.roll(m2, 9, 0), 7, 1), (0, 0), 5) * 0.55)
    lay(np.array(dark, np.float32), m2)
    lay(np.array((255, 255, 255), np.float32), m1)
    ys = np.where(m0.any(1))[0]
    g = np.clip((np.arange(h) - ys[0]) / max(1, ys[-1] - ys[0]), 0, 1)[:, None, None]
    lay(np.array(top, np.float32) * (1 - g) + np.array(bot, np.float32) * g, m0)
    a = crop_alpha(np.dstack([rgb, alpha * 255]).astype(np.uint8))
    if a.shape[1] > max_width:
        a = cv2.resize(a, None, fx=max_width / a.shape[1], fy=max_width / a.shape[1], interpolation=cv2.INTER_AREA)
    return a


def label_tag(text, font, size=54, bg=(30, 150, 90)):
    """小標籤（例如「台語」「字幕組」）：圓角色塊＋白字＋白邊。"""
    path, idx = font
    f = load_font(path, idx, size)
    bb = f.getbbox(text)
    w, h = bb[2] - bb[0] + 48, bb[3] - bb[1] + 30
    im = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((2, 2, w + 5, h + 5), 20, fill=tuple(bg) + (255,), outline=(255, 255, 255, 255), width=5)
    d.text((4 + 24 - bb[0], 4 + 15 - bb[1]), text, font=f, fill=(255, 255, 255, 255))
    return np.asarray(im)
