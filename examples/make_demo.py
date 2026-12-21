"""產生一支「示範影片」＋寫好的 edit.json，讓你不用任何素材就能把整個流程跑一遍。

  python3 examples/make_demo.py

做了什麼：
  1. 用 macOS 內建的語音（say）唸 7 句訪談對話（沒有 macOS 的話就做無聲版，其餘流程照跑）
  2. 用 OpenCV 畫簡單的卡通人物，每一句換一個「鏡頭」（不同背景、不同人）
  3. 寫出 examples/demo/edit.json：字幕、綜藝字、推近、震動、速度線、貼紙、題目字卡、片尾，全部都用上
影片和人物都是程式畫的，沒有任何版權問題，可以隨意改。
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from autoedit.util import find_font, load_font  # noqa: E402

OUT = os.path.join(ROOT, "examples", "demo")
W, H, FPS = 1080, 1920, 30

# (說話的人, 台詞, 標記過的字幕)
LINES = [
    ("host", "請問你玩這款遊戲多久了", "請問你玩這款遊戲{gold:多久}了"),
    ("A", "三年多了", "{gold:三年多}了"),
    ("host", "有沒有什麼經典的口頭禪", "有沒有什麼經典的{gold:口頭禪}"),
    ("B", "我都是打草一個字", "我都是打{red:草}一個字"),
    ("C", "我只負責被打", "我只負責{red:被打}"),
    ("host", "最後想對大家說什麼", "最後想對大家說什麼"),
    ("A", "趕快下載來玩好不好", "趕快{gold:下載}來玩好不好"),
]
LOOK = {  # 背景上色, 衣服顏色, 膚色
    "host": ((250, 190, 205), (214, 76, 120), (240, 205, 180)),
    "A": ((170, 210, 245), (60, 110, 200), (232, 190, 160)),
    "B": ((190, 235, 190), (60, 150, 90), (225, 180, 150)),
    "C": ((250, 215, 170), (225, 130, 40), (210, 165, 135)),
}
VOICES = {"host": "Meijia", "A": "Reed (中文（台灣）)", "B": "Sandy (中文（台灣）)", "C": "Eddy (中文（台灣）)"}


def voices_available():
    if shutil.which("say") is None:
        return None
    r = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
    return r


def make_audio(tmp):
    """回傳 (每句起訖秒數, 總長, 音檔路徑或 None)。"""
    avail = voices_available()
    times, t, files = [], 0.6, []
    for i, (who, text, _) in enumerate(LINES):
        dur = 0.55 + 0.19 * len(text)                         # 沒有語音時的估計長度
        if avail:
            v = VOICES[who] if VOICES[who].split(" ")[0] in avail else "Meijia"
            f = os.path.join(tmp, "line_%d.aiff" % i)
            subprocess.run(["say", "-v", v, "-o", f, text], check=True)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], capture_output=True, text=True).stdout)
            files.append(f)
        times.append((round(t, 2), round(t + dur, 2)))
        t += dur + 0.5
    total = t + 0.3
    if not avail:
        return times, total, None
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for f in files:
        cmd += ["-i", f]
    fc = "".join("[%d]aresample=48000,aformat=channel_layouts=stereo,adelay=%d|%d[a%d];" % (i, int(s * 1000), int(s * 1000), i) for i, (s, _) in enumerate(times))
    fc += "".join("[a%d]" % i for i in range(len(times))) + "amix=inputs=%d:normalize=0,apad=whole_dur=%.2f[a]" % (len(times), total)
    wav = os.path.join(tmp, "demo_audio.wav")
    subprocess.run(cmd + ["-filter_complex", fc, "-map", "[a]", "-ar", "48000", "-c:a", "pcm_s16le", wav], check=True)
    return times, total, wav


def bg(who):
    top = np.array(LOOK[who][0], np.float32)
    g = np.linspace(1.0, 0.72, H)[:, None, None]
    img = (np.ones((H, W, 3), np.float32) * top * g).astype(np.uint8)
    for k in range(6):                                           # 背景幾個圓圈，讓推近時看得出動作
        cv2.circle(img, (int(W * (0.15 + 0.7 * ((k * 37) % 10) / 10)), int(H * (0.12 + 0.12 * k))), 60 + 18 * k, tuple(int(c * 0.93) for c in LOOK[who][0]), -1, cv2.LINE_AA)
    return img


def person(img, who, t, speaking):
    _, cloth, skin = LOOK[who]
    sway = int(14 * math.sin(t * 2.2))
    cx = W // 2 + sway
    cv2.rectangle(img, (cx - 270, 980), (cx + 270, H), cloth[::-1], -1)                       # 身體（OpenCV 是 BGR）
    cv2.ellipse(img, (cx, 1000), (270, 120), 0, 180, 360, cloth[::-1], -1, cv2.LINE_AA)
    cv2.rectangle(img, (cx - 60, 860), (cx + 60, 1010), skin[::-1], -1)
    cv2.circle(img, (cx, 700), 210, skin[::-1], -1, cv2.LINE_AA)                              # 頭
    cv2.ellipse(img, (cx, 640), (215, 190), 0, 180, 360, (60, 40, 30), -1, cv2.LINE_AA)       # 頭髮
    for dx in (-80, 80):
        cv2.circle(img, (cx + dx, 700), 20, (40, 30, 30), -1, cv2.LINE_AA)
    open_ = speaking and math.sin(t * 15) > -0.2
    if open_:
        cv2.ellipse(img, (cx, 800), (52, 34 + int(14 * abs(math.sin(t * 15)))), 0, 0, 360, (60, 40, 120), -1, cv2.LINE_AA)
    else:
        cv2.ellipse(img, (cx, 795), (50, 18), 0, 10, 170, (60, 40, 120), 8, cv2.LINE_AA)
    if who == "host":                                                                          # 主持人手上有麥克風
        cv2.rectangle(img, (cx + 190, 930), (cx + 232, 1090), (50, 50, 50), -1)
        cv2.circle(img, (cx + 211, 915), 38, (90, 90, 90), -1, cv2.LINE_AA)


def make_video(times, total, wav, path):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-"]
    if wav:
        cmd += ["-i", wav, "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-t", "%.3f" % total, path]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    bgs = {w: bg(w) for w in LOOK}
    cuts = [0.0] + [times[i][0] - 0.3 for i in range(1, len(times))]
    for k in range(int(total * FPS)):
        t = k / FPS
        i = max(j for j, c in enumerate(cuts) if t >= c)
        who = LINES[i][0]
        img = bgs[who].copy()
        person(img, who, t, times[i][0] <= t < times[i][1])
        enc.stdin.write(img.tobytes())
    enc.stdin.close()
    enc.wait()


def make_outro(path):
    font = find_font("auto")
    f = load_font(font[0], font[1], 150)
    base = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(base)
    for y in range(H):
        d.line((0, y, W, y), fill=(int(40 + 50 * y / H), int(30 + 40 * y / H), int(90 + 80 * y / H)))
    d.text((W / 2, H * 0.45), "謝謝收看", font=f, fill=(255, 255, 255), anchor="mm", stroke_width=10, stroke_fill=(40, 20, 90))
    f2 = load_font(font[0], font[1], 64)
    d.text((W / 2, H * 0.55), "shorts-autoedit 示範片尾", font=f2, fill=(255, 220, 120), anchor="mm")
    arr = np.asarray(base)[..., ::-1]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
                            "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    for k in range(int(2.4 * FPS)):
        a = min(1.0, k / 12)
        enc.stdin.write((arr * a).astype(np.uint8).tobytes())
    enc.stdin.close()
    enc.wait()


def make_star(path):
    S = 256
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    pts = [(S / 2 + (112 if k % 2 == 0 else 46) * math.cos(k * math.pi / 5 - math.pi / 2), S / 2 + (112 if k % 2 == 0 else 46) * math.sin(k * math.pi / 5 - math.pi / 2)) for k in range(10)]
    ImageDraw.Draw(im).polygon(pts, fill=(255, 205, 40, 255), outline=(255, 255, 255, 255), width=8)
    im.save(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    if shutil.which("ffmpeg") is None:
        raise SystemExit("需要 ffmpeg：brew install ffmpeg")
    print("1/4 錄語音…")
    times, total, wav = make_audio(tmp)
    print("2/4 畫影片…")
    make_video(times, total, wav, os.path.join(OUT, "demo.mp4"))
    print("3/4 畫片尾與貼紙…")
    make_outro(os.path.join(OUT, "outro.mp4"))
    make_star(os.path.join(OUT, "star.png"))
    shutil.rmtree(tmp)
    s = times
    caps = [{"start": round(a - 0.05, 2), "end": round(b + 0.12, 2), "text": LINES[i][2]} for i, (a, b) in enumerate(s)]
    cfg = {
        "source": "demo.mp4", "size": [1080, 1920], "font": "auto",
        "output": {"path": "out/demo_v1.mov", "codec": "prores"},
        "captions": caps,
        "variety": [
            {"start": s[1][0] + 0.25, "end": s[1][1] + 0.1, "text": "資深玩家", "x": 0.5, "y": 0.68, "size": 112, "palette": "yellow", "angle": -6},
            {"start": s[3][0] + 0.9, "end": s[3][1] + 0.15, "text": "惜字如金", "x": 0.5, "y": 0.68, "size": 116, "palette": "cyan", "angle": 6},
            {"start": s[4][0] + 0.3, "end": s[4][1] + 0.15, "text": "自知之明", "x": 0.5, "y": 0.68, "size": 116, "palette": "pink", "angle": -7},
        ],
        "zooms": [{"start": s[3][0] + 0.8, "end": s[3][1] + 0.1, "scale": 1.2, "cx": 0.5, "cy": 0.36}],
        "shakes": [{"t": round(s[3][0] + 0.85, 2), "amp": 16}],
        "speedlines": [{"t": round(s[3][0] + 0.85, 2), "cy": 0.4}],
        "sweat": [{"start": s[2][0] + 0.4, "end": s[2][1], "x": 0.72, "y": 0.3}],
        "stickers": [{"start": s[4][0] + 0.2, "end": s[4][1] + 0.1, "image": "star.png", "x": 0.22, "y": 0.22, "width": 190, "angle": 8}],
        "cards": {"style": "awning", "width": 1000, "items": [
            {"start": 0.0, "end": round(s[2][0] - 0.02, 2), "lines": ["你玩這款遊戲多久了"]},
            {"start": round(s[2][0] - 0.02, 2), "end": round(s[5][0] - 0.02, 2), "lines": ["有哪些經典", "口頭禪"]},
            {"start": round(s[5][0] - 0.02, 2), "end": round(s[6][1] + 0.12, 2), "lines": ["最後想說什麼"]},
        ]},
        "outro": {"video": "outro.mp4", "start": round(s[6][1] + 0.3, 2), "audio": "source"},
    }
    json.dump(cfg, open(os.path.join(OUT, "edit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, "vocab.txt"), "w", encoding="utf-8").write("# 專有名詞（一行一個）\n口頭禪\n被打\n")
    print("4/4 完成 → %s\n\n下一步（在專案根目錄）：\n  ./aedit check   examples/demo/edit.json\n  ./aedit preview examples/demo/edit.json   # 看總覽圖 examples/demo/work/preview.jpg\n  ./aedit render  examples/demo/edit.json   # 輸出 examples/demo/out/demo_v1.mov\n"
          % OUT)
    if wav is None:
        print("（沒有 macOS 的 say，所以示範片是無聲的；字幕時間是估的。流程一樣可以跑。）")


if __name__ == "__main__":
    main()
