"""看懂影片結構：鏡頭切點、有人說話的區段、每 0.5 秒一格的總覽圖。

這三樣是「判斷哪裡放什麼」的依據：
  - 切點：每個受訪者／每個題目的範圍，字卡、推近都不要跨過切點亂放
  - 有聲段：字幕要貼著聲音出現／消失，不是貼著辨識文字的時間
  - 總覽圖：丟給 AI 看（或自己看），知道誰在講、取景多近、哪裡是空白可以放字
"""
from __future__ import annotations

import json
import os
import subprocess

import cv2
import numpy as np

from . import config as C
from .util import probe


def detect_cuts(src, info, w=90, h=160):
    """把影片縮成小圖，逐格跟上一格比。兩種訊號只要有一種明顯就算換鏡頭：
       1. 色彩直方圖差很多（換背景、換場景；一般晃動／手勢幾乎不會動到它）
       2. 灰階像素整體差很多，而且比附近幾格大得多（同場景換取景、跳剪）
    回傳新鏡頭開始的格號。"""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-map", "0:v:0", "-vf", "fps=%s,scale=%d:%d,format=rgb24" % (info["fps_str"], w, h),
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    prev_px = prev_h = None
    dpx, dh = [], []
    while True:
        b = p.stdout.read(w * h * 3)
        if len(b) < w * h * 3:
            break
        a = np.frombuffer(b, np.uint8).reshape(h, w, 3)
        gray = a.astype(np.float32).mean(2)
        hist = np.concatenate([np.histogram(a[..., k], bins=16, range=(0, 256))[0] for k in range(3)]).astype(np.float32) / (w * h)
        dpx.append(0.0 if prev_px is None else float(np.abs(gray - prev_px).mean()))
        dh.append(0.0 if prev_h is None else float(np.abs(hist - prev_h).sum()))
        prev_px, prev_h = gray, hist
    p.wait()
    dpx, dh = np.array(dpx), np.array(dh)
    cuts = []
    for i in range(1, len(dpx)):
        lo, hi = max(0, i - 15), min(len(dpx), i + 15)
        strong_px = dpx[i] > 18 and dpx[i] > 3 * np.median(dpx[lo:hi]) + 4
        if dh[i] > 0.9 or strong_px:
            if not cuts or i - cuts[-1] > 8:
                cuts.append(i)
    return cuts


def voiced_segments(wav):
    """用音量找出「有人在說話」的區段（不依賴辨識文字）。回傳 [[起, 迄], ...] 秒。"""
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout, np.float32)
    if len(x) < 1600:
        return []
    hop = 320
    n = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-6)
    on = db > np.percentile(db, 30) + 8
    on = np.convolve(on.astype(float), np.ones(5) / 5, "same") > 0.35
    ed = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])).reshape(-1, 2)
    res = []
    for a, b in ed:
        a, b = a * hop / 16000, b * hop / 16000
        if res and a - res[-1][1] < 0.22:
            res[-1][1] = b
        else:
            res.append([a, b])
    return [[round(a, 3), round(b, 3)] for a, b in res if b - a > 0.15]


def contact_sheets(src, info, out_dir, step=0.5, cols=12, rows=4, cell_w=216):
    """每 step 秒抽一格，標上時間，拼成一張張總覽圖。"""
    import shutil
    import tempfile
    os.makedirs(out_dir, exist_ok=True)
    cell_h = int(cell_w * 16 / 9)
    td = tempfile.mkdtemp(prefix="autoedit_sheet_")
    subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-map", "0:v:0", "-vf", "fps=%.6f,scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black" % (1.0 / step, cell_w, cell_h, cell_w, cell_h),
                    "-q:v", "3", os.path.join(td, "f_%05d.jpg")], check=True)
    files = sorted(os.listdir(td))
    per = cols * rows
    paths = []
    for k in range(0, len(files), per):
        cells = []
        for j, fn in enumerate(files[k:k + per]):
            im = cv2.imread(os.path.join(td, fn))
            cv2.rectangle(im, (0, 0), (84, 24), (0, 0, 0), -1)
            cv2.putText(im, "%.1f" % ((k + j) * step), (4, 18), 0, 0.6, (0, 255, 255), 2)
            cells.append(im)
        while len(cells) < per:
            cells.append(np.zeros_like(cells[0]))
        sheet = np.concatenate([np.concatenate(cells[i:i + cols], 1) for i in range(0, per, cols)], 0)
        p = os.path.join(out_dir, "sheet_%02d.jpg" % (k // per))
        cv2.imwrite(p, sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
        paths.append(p)
    shutil.rmtree(td)
    return paths


def run(cfg):
    src = C.resolve(cfg, cfg["source"])
    info = probe(src)
    wd = C.workdir(cfg)
    print("找鏡頭切點…")
    cuts = detect_cuts(src, info)
    voiced = []
    if info["has_audio"]:
        print("找有人說話的區段…")
        wav = os.path.join(wd, "audio16k.wav")
        if not os.path.exists(wav):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
        voiced = voiced_segments(wav)
    print("做總覽圖…")
    sheets = contact_sheets(src, info, os.path.join(wd, "sheets"))
    fps = info["fps"]
    shots, bounds = [], [0] + cuts + [info["frames"]]
    for a, b in zip(bounds, bounds[1:]):
        shots.append({"start": round(a / fps, 3), "end": round(b / fps, 3)})
    out = os.path.join(wd, "scenes.json")
    json.dump({"fps": fps, "duration": info["duration"], "shots": shots, "voiced": voiced, "sheets": [os.path.basename(s) for s in sheets]},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("完成：%d 個鏡頭、%d 段說話、%d 張總覽圖 → %s" % (len(shots), len(voiced), len(sheets), out))
    return out
