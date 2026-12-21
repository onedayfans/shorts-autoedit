"""edit.json 的讀取、預設值與檢查。欄位說明見 docs/04-edit.json說明.md。"""
from __future__ import annotations

import copy
import json
import os

from .markup import COLOR_NAMES, parse_markup

PALETTES = ("yellow", "pink", "cyan", "red", "green")
CARD_STYLES = ("awning", "ticket", "wood")

DEFAULTS = {
    "source": "",
    "size": [1080, 1920],
    "font": "auto",
    "color_matrix": "bt709",
    "crop_x": 0.5,
    "crop_y": 0.5,
    "strip_punct": True,
    "output": {"path": "out/final.mov", "codec": "prores"},
    "layout": {"caption_y": 0.845, "caption_size": 92, "caption_big_size": 118, "key_scale": 1.2,
               "caption_max_width": 1010, "card_y": 0.905, "variety_lift": 0.085},
    "captions": [], "variety": [], "zooms": [], "shakes": [], "speedlines": [],
    "sweat": [], "swirl": [], "sparkles": [], "notes": [], "stickers": [], "tags": [],
    "cards": None, "wb": [], "outro": None,
}


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path):
    path = os.path.abspath(path)
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    cfg = _merge(DEFAULTS, raw)
    cfg["_dir"] = os.path.dirname(path)
    cfg["_path"] = path
    return cfg


def resolve(cfg, p):
    """edit.json 裡的相對路徑，以 edit.json 所在資料夾為基準。"""
    p = os.path.expanduser(str(p))
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(cfg["_dir"], p))


def workdir(cfg):
    d = os.path.join(cfg["_dir"], "work")
    os.makedirs(d, exist_ok=True)
    return d


def validate(cfg, duration=None):
    """回傳 [(等級, 訊息)]，等級是 'error' 或 'warn'。error 會讓 render 停下來。"""
    msgs = []

    def err(m): msgs.append(("error", m))
    def warn(m): msgs.append(("warn", m))

    if not cfg.get("source"):
        err("source 沒填（要處理的影片檔）")
    elif not os.path.exists(resolve(cfg, cfg["source"])):
        err("找不到影片：%s" % cfg["source"])

    def span(kind, items, a="start", b="end"):
        for i, it in enumerate(items):
            if a not in it or b not in it:
                err("%s[%d] 缺少 %s／%s" % (kind, i, a, b))
                continue
            if it[b] <= it[a]:
                err("%s[%d] 結束時間要大於開始時間（%s～%s）" % (kind, i, it[a], it[b]))
            if duration and it[a] > duration + 0.05:
                warn("%s[%d] 開始時間 %.2f 超過影片長度 %.2f" % (kind, i, it[a], duration))

    for kind in ("captions", "variety", "zooms", "sweat", "swirl", "sparkles", "notes", "stickers", "tags", "wb"):
        span(kind, cfg[kind])
    if cfg["cards"]:
        if cfg["cards"].get("style", "awning") not in CARD_STYLES:
            err("cards.style 只能是：%s" % "、".join(CARD_STYLES))
        span("cards.items", cfg["cards"].get("items", []))

    caps = sorted([c for c in cfg["captions"] if "start" in c and "end" in c], key=lambda c: c["start"])
    for a, b in zip(caps, caps[1:]):
        if b["start"] < a["end"] - 0.001:
            warn("字幕重疊：%.2f～%.2f「%s」與 %.2f 開始的下一句" % (a["start"], a["end"], str(a.get("text", ""))[:10], b["start"]))
    for i, c in enumerate(cfg["captions"]):
        try:
            if not parse_markup(c.get("text", ""), cfg["strip_punct"]):
                err("captions[%d] 沒有文字" % i)
        except ValueError as e:
            err("captions[%d]：%s" % (i, e))
    for i, v in enumerate(cfg["variety"]):
        if v.get("palette", "yellow") not in PALETTES:
            err("variety[%d].palette 只能是：%s" % (i, "、".join(PALETTES)))
        if v.get("y", 0.68) < 0.12:
            warn("variety[%d] 放得太上面（y=%.2f），IG／Reels 介面會擋住，建議 y ≥ 0.15" % (i, v.get("y")))
    for i, s in enumerate(cfg["stickers"]):
        if "image" in s and not os.path.exists(resolve(cfg, s["image"])):
            err("stickers[%d] 找不到圖檔：%s" % (i, s["image"]))
    for i, t in enumerate(cfg["tags"]):
        if "text" not in t:
            err("tags[%d] 缺少 text" % i)
    if cfg["outro"]:
        o = cfg["outro"]
        if not o.get("video") or not os.path.exists(resolve(cfg, o["video"])):
            err("outro.video 找不到：%s" % o.get("video"))
        if o.get("audio", "source") not in ("source", "outro", "none"):
            err("outro.audio 只能是 source／outro／none")
    codec = cfg["output"].get("codec", "prores")
    if codec not in ("prores", "h264"):
        err("output.codec 只能是 prores 或 h264")
    return msgs
