"""程式畫出來的小特效：全部是向量／數學畫的，沒有任何外部素材，可以放心公開。

  over()        把一張 RGBA 貼到畫面上（可縮放、旋轉、淡入）
  speedlines()  兩側速度線（強調、衝擊）
  swirl()       暈眩／聽不懂的螺旋
  drop_sprite() 汗滴
  sparkle()     四角星芒閃爍
  note_sprite() 音符（唱歌時飄上去）
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image, ImageDraw


def over(dst, rgba, cx, cy, sc=1.0, al=1.0, ang=0.0):
    """rgba 是 HxWx4 uint8。(cx, cy) 是貼上去的中心（像素）。"""
    H, W = dst.shape[:2]
    g = rgba
    if abs(sc - 1) > 1e-3 or abs(ang) > 1e-3:
        if ang:
            h, w = g.shape[:2]
            M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, sc)
            cs, sn = abs(M[0, 0]), abs(M[0, 1])
            nw, nh = int(h * sn + w * cs) + 2, int(h * cs + w * sn) + 2
            M[0, 2] += nw / 2 - w / 2
            M[1, 2] += nh / 2 - h / 2
            g = cv2.warpAffine(g, M, (nw, nh), flags=cv2.INTER_LINEAR)
        else:
            g = cv2.resize(g, None, fx=sc, fy=sc, interpolation=cv2.INTER_LINEAR if sc > 1 else cv2.INTER_AREA)
    h, w = g.shape[:2]
    x, y = int(round(cx - w / 2)), int(round(cy - h / 2))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or al <= 0:
        return
    s = g[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    a = s[..., 3:4] / 255 * min(1.0, al)
    dst[y0:y1, x0:x1] = np.clip(dst[y0:y1, x0:x1] * (1 - a) + s[..., :3] * a, 0, 255).astype(np.uint8)


_EDGE = {}


def speedlines(f, u, cyf, life=0.45):
    """放射狀速度線，只留左右兩側（不蓋臉）。u＝觸發後經過的秒數，cyf＝放射中心的高度比例。"""
    if not (0 <= u < life):
        return
    H, W = f.shape[:2]
    if W not in _EDGE:
        xs = np.arange(W, dtype=np.float32)
        _EDGE[W] = np.clip(1 - np.minimum(xs, W - 1 - xs) / (0.17 * W), 0, 1)[None, :] ** 0.8
    rg = np.random.default_rng(int(u * 30) + 3)
    m = np.zeros((H // 2, W // 2), np.uint8)
    cx, cy, R = W / 4, H * cyf / 2, math.hypot(W, H) / 2
    for _ in range(70):
        a = rg.uniform(0, 2 * math.pi)
        r0 = 0.42 * W / 2 + rg.uniform(0, 0.2) * W / 2
        wd = rg.uniform(2, 5)
        n = (-math.sin(a), math.cos(a))
        p1 = (cx + R * math.cos(a), cy + R * math.sin(a))
        cv2.fillConvexPoly(m, np.int32([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)),
                                        (p1[0] + n[0] * wd, p1[1] + n[1] * wd), (p1[0] - n[0] * wd, p1[1] - n[1] * wd)]), 255, cv2.LINE_AA)
    a = (cv2.resize(m, (W, H)).astype(np.float32) / 255 * _EDGE[W])[..., None] * 0.7 * (1 - u / life)
    f[:] = np.clip(f * (1 - a) + 235 * a, 0, 255).astype(np.uint8)


def swirl(f, cx, cy, u):
    ov = f.copy()
    pts = []
    for i in range(160):
        th = i / 160 * 3.2 * 2 * math.pi + u * 9
        r = 6 + 70 * i / 160
        pts.append((cx + r * math.cos(th), cy + r * math.sin(th) * 0.85))
    p = np.int32(pts)
    cv2.polylines(ov, [p], False, (255, 255, 255), 20, cv2.LINE_AA)
    cv2.polylines(ov, [p], False, (125, 60, 200), 10, cv2.LINE_AA)
    a = min(1.0, u / 0.1)
    f[:] = (f * (1 - a) + ov * a).astype(np.uint8)


def sparkle(f, x, y, r, al):
    if al <= 0.03 or r < 3:
        return
    ov = f.copy()
    pts = [(x + (r if k % 2 == 0 else r * 0.2) * math.cos(k * math.pi / 4 - math.pi / 2),
            y + (r if k % 2 == 0 else r * 0.2) * math.sin(k * math.pi / 4 - math.pi / 2)) for k in range(8)]
    cv2.fillPoly(ov, [np.int32(pts)], (255, 238, 150), cv2.LINE_AA)
    f[:] = (f * (1 - al) + ov * al).astype(np.uint8)


SPARKLE_SPOTS = ((.08, .20, .9), (.92, .24, 1.1), (.10, .60, 1.3), (.91, .56, 1.0), (.14, .76, 0.8), (.88, .75, 1.2))


def sparkles(f, t, start):
    """畫面兩側輪流閃的星芒。"""
    H, W = f.shape[:2]
    for k, (x, y, per) in enumerate(SPARKLE_SPOTS):
        p = max(0.0, math.sin((t + k * 0.37) * 2 * math.pi / per)) ** 3
        sparkle(f, x * W, y * H, 38 * p, p)


def drop_sprite(r=46):
    s = np.zeros((r * 4, r * 3, 4), np.uint8)
    cx, cy = int(r * 1.5), int(r * 2.5)
    for col, g in (((255, 255, 255, 255), 7), ((90, 180, 245, 255), 0)):
        cv2.circle(s, (cx, cy), r + g, col, -1, cv2.LINE_AA)
        cv2.fillConvexPoly(s, np.int32([(cx - r * 0.9 - g, cy - r * 0.45), (cx + r * 0.9 + g, cy - r * 0.45), (cx, cy - r * 2.1 - g)]), col, cv2.LINE_AA)
    cv2.ellipse(s, (cx - r // 3, cy + r // 5), (r // 5, r // 3), 25, 0, 360, (255, 255, 255, 255), -1, cv2.LINE_AA)
    return s


def note_sprite(kind=0, size=150):
    """音符貼紙（程式畫的，不靠任何字型）。kind 0＝單音符、1＝連音符。"""
    S = 4
    D = size * S
    m = np.zeros((D, D), np.uint8)

    def head(cx, cy):
        cv2.ellipse(m, (int(cx * D), int(cy * D)), (int(0.16 * D), int(0.115 * D)), -20, 0, 360, 255, -1, cv2.LINE_AA)

    def stem(x, y0, y1):
        cv2.line(m, (int(x * D), int(y0 * D)), (int(x * D), int(y1 * D)), 255, int(0.05 * D), cv2.LINE_AA)

    if kind == 0:
        head(0.34, 0.78)
        stem(0.47, 0.76, 0.14)
        cv2.fillPoly(m, [np.int32([(0.47 * D, 0.14 * D), (0.80 * D, 0.40 * D), (0.78 * D, 0.52 * D), (0.47 * D, 0.30 * D)])], 255, cv2.LINE_AA)
    else:
        head(0.26, 0.80)
        head(0.66, 0.72)
        stem(0.39, 0.78, 0.22)
        stem(0.79, 0.70, 0.14)
        cv2.fillPoly(m, [np.int32([(0.39 * D, 0.22 * D), (0.79 * D, 0.14 * D), (0.79 * D, 0.26 * D), (0.39 * D, 0.34 * D)])], 255, cv2.LINE_AA)
    edge = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(0.07 * D) | 1, int(0.07 * D) | 1)))
    fill = (255, 215, 60) if kind == 0 else (110, 210, 255)
    rim = (90, 40, 0) if kind == 0 else (10, 40, 90)
    rgba = np.zeros((D, D, 4), np.uint8)
    rgba[..., :3] = np.where(m[..., None] > 0, np.array(fill, np.uint8), np.array(rim, np.uint8))
    rgba[..., 3] = edge
    return cv2.resize(rgba, (size, size), interpolation=cv2.INTER_AREA)


def notes_float(f, t, t0, sprites):
    """幾個音符從兩側慢慢飄上去。"""
    H, W = f.shape[:2]
    for k, (x, ph) in enumerate(((.13, 0.0), (.87, 0.35), (.17, 0.7), (.84, 1.05), (.10, 1.4))):
        u = t - t0 - ph * 0.5
        if u < 0:
            continue
        v = (u % 1.5) / 1.5
        over(f, sprites[k % len(sprites)], x * W + 34 * math.sin(u * 6 + k), (0.52 - 0.34 * v) * H,
             0.85 + 0.25 * v, min(1.0, v / 0.12) * min(1.0, (1 - v) / 0.25))
