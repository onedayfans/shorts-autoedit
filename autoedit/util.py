"""共用小工具：呼叫 ffmpeg、讀影片資訊、找字型、動畫曲線。"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd, check=True):
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def need(cmd, hint=""):
    if shutil.which(cmd) is None:
        raise SystemExit("找不到指令「%s」。%s" % (cmd, hint))


def parse_rate(s):
    s = str(s)
    if "/" in s:
        a, b = s.split("/")
        b = float(b)
        return float(a) / b if b else 0.0
    return float(s)


def probe(path):
    """回傳影片的寬高、幀率、長度、有沒有聲音。會處理手機直拍的旋轉標記。"""
    need("ffprobe", "請先安裝 ffmpeg（macOS：brew install ffmpeg）")
    j = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]).stdout)
    vs = [s for s in j["streams"] if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
    if not vs:
        raise SystemExit("這個檔案裡找不到影像：%s" % path)
    v = vs[0]
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    rot = rot or int((v.get("tags") or {}).get("rotate", 0) or 0)
    if abs(rot) % 180 == 90:
        w, h = h, w
    fps_s = v.get("r_frame_rate") or "30/1"
    if parse_rate(fps_s) <= 0:
        fps_s = v.get("avg_frame_rate") or "30/1"
    fps = parse_rate(fps_s)
    dur = float(j["format"].get("duration") or v.get("duration") or 0)
    return dict(width=w, height=h, fps=fps, fps_str=fps_s, duration=dur,
                has_audio=any(s.get("codec_type") == "audio" for s in j["streams"]),
                frames=int(round(dur * fps)))


def encoders():
    try:
        return run(["ffmpeg", "-hide_banner", "-encoders"]).stdout
    except Exception:
        return ""


# ---------- 動畫曲線 ----------
def ease_out(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def back(u):
    """彈出時稍微過衝再回彈的曲線（0→1）。"""
    c = 1.70158
    u = min(1.0, max(0.0, u)) - 1
    return 1 + (c + 1) * u ** 3 + c * u ** 2


# ---------- 字型 ----------
_WEIGHT_PREF = ("Heavy", "Black", "ExtraBold", "Bold", "Semibold", "Medium")


def _pick_ttc_index(path):
    """字型集合檔（.ttc）裡挑一個「粗、繁體」的。"""
    from PIL import ImageFont
    best, score = 0, -1
    for i in range(40):
        try:
            f = ImageFont.truetype(path, 40, index=i)
        except Exception:
            break
        fam, style = f.getname()
        s = 0
        if any(k in fam for k in ("TC", "HK", "Traditional", "繁")):
            s += 10
        for rank, k in enumerate(_WEIGHT_PREF):
            if k.lower() in style.lower():
                s += 8 - rank
                break
        if s > score:
            best, score = i, s
    return best


def find_font(spec="auto"):
    """回傳 (字型檔路徑, ttc 序號)。spec 可以是路徑，或 'auto'（自動找一支粗體中文字型）。
    想換字型：把 .ttf/.otf 放進專案的 fonts/ 資料夾，或在 edit.json 的 font 填路徑。"""
    if spec and spec != "auto":
        p, idx = os.path.expanduser(spec), None
        if ":" in p and p.rsplit(":", 1)[1].isdigit() and not os.path.exists(p):
            p, idx = p.rsplit(":", 1)[0], int(p.rsplit(":", 1)[1])
        if not os.path.exists(p):
            raise SystemExit("找不到字型檔：%s" % spec)
        return p, (idx if idx is not None else (_pick_ttc_index(p) if p.lower().endswith(".ttc") else 0))
    home = os.path.expanduser("~")
    pats = [
        ROOT + "/fonts/*.otf", ROOT + "/fonts/*.ttf", ROOT + "/fonts/*.ttc",
        home + "/Library/Fonts/GenJyuuGothicL-P-Heavy.ttf", home + "/Library/Fonts/GenJyuuGothic-P-Heavy.ttf",
        home + "/Library/Fonts/GenSenRounded-H.ttc", home + "/Library/Fonts/NotoSansTC*.otf", home + "/Library/Fonts/NotoSansTC*.ttf",
        home + "/Library/Fonts/NotoSansCJK*.ttc", home + "/Library/Fonts/SourceHanSans*Heavy*.otf",
        home + "/.fonts/NotoSansTC*", "/usr/share/fonts/**/NotoSansCJK-Black.ttc", "/usr/share/fonts/**/NotoSansCJK-Bold.ttc",
        "C:/Windows/Fonts/msjhbd.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*/AssetData/PingFang.ttc",
    ]
    for pat in pats:
        for p in sorted(glob.glob(pat, recursive=True)):
            return p, (_pick_ttc_index(p) if p.lower().endswith(".ttc") else 0)
    raise SystemExit("找不到中文粗體字型。請把字型檔（建議 Noto Sans TC，免費可商用）放進 fonts/ 資料夾，"
                     "或執行 scripts/download_font.sh；也可以在 edit.json 的 font 填完整路徑。")


@lru_cache(None)
def load_font(path, index, size):
    from PIL import ImageFont
    f = ImageFont.truetype(path, int(size), index=index)
    try:                                    # 可變字重字型（例如 Noto Sans TC）：開到最粗
        axes = f.get_variation_axes()
        f.set_variation_by_axes([max(a["minimum"], min(a["maximum"], 900)) if "eight" in str(a.get("name", b"")) else a["default"] for a in axes])
    except Exception:
        pass
    return f
