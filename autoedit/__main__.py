"""命令列：python3 -m autoedit <指令> ...

  doctor                          檢查環境
  prep   影片 -o 輸出              把手機影片（變動幀率）轉成固定幀率，之後才不會對不準
  init   影片 -d 資料夾            建立專案資料夾與 edit.json 範本
  transcribe edit.json            語音辨識（whisper.cpp）
  scan   edit.json                鏡頭切點、說話區段、總覽圖
  draft  edit.json                字幕草稿＋給 AI 的簡報
  check  edit.json                檢查 edit.json 有沒有寫錯
  stills edit.json 1.5,8,21       只出幾個時間點的畫面（檢查版面用）
  preview edit.json               每句字幕挑一格，拼成一張總覽
  render edit.json [-o 檔名]       整支輸出
  patch  edit.json --prev 上一版 --from 12 --to 15
                                  只重算 12～15 秒，其餘原封接回
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

from . import config as C


def _load(path):
    cfg = C.load(path)
    return cfg


def _check(cfg, strict=True):
    from .util import probe
    dur = None
    try:
        dur = probe(C.resolve(cfg, cfg["source"]))["duration"]
    except SystemExit:
        pass
    msgs = C.validate(cfg, dur)
    for lv, m in msgs:
        print(("❌ " if lv == "error" else "⚠️  ") + m)
    errs = [m for lv, m in msgs if lv == "error"]
    if errs and strict:
        raise SystemExit("edit.json 有 %d 個錯誤，先修好再繼續。" % len(errs))
    if not msgs:
        print("✅ edit.json 沒問題")
    return msgs


def main(argv=None):
    ap = argparse.ArgumentParser(prog="autoedit", description="短影音字幕＋綜藝字＋特效", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("doctor")
    p = sub.add_parser("prep"); p.add_argument("video"); p.add_argument("-o", "--out", required=True); p.add_argument("--fps", default="30")
    p = sub.add_parser("init"); p.add_argument("video"); p.add_argument("-d", "--dir", required=True); p.add_argument("--name", default="")
    for c in ("transcribe", "scan", "draft", "check", "preview"):
        p = sub.add_parser(c); p.add_argument("edit")
        if c == "transcribe":
            p.add_argument("--model"); p.add_argument("--lang", default="zh"); p.add_argument("--max-len", type=int, default=16)
    p = sub.add_parser("stills"); p.add_argument("edit"); p.add_argument("times"); p.add_argument("-o", "--out")
    p = sub.add_parser("render"); p.add_argument("edit"); p.add_argument("-o", "--out")
    p = sub.add_parser("patch"); p.add_argument("edit"); p.add_argument("--prev", required=True); p.add_argument("--from", dest="t0", type=float, required=True)
    p.add_argument("--to", dest="t1", type=float, required=True); p.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 0

    if a.cmd == "doctor":
        from .doctor import run
        return run()
    if a.cmd == "prep":
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vf", "fps=" + a.fps, "-c:v", "libx264", "-crf", "14", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", a.out], check=True)
        print("完成（固定幀率 %s fps）：%s" % (a.fps, a.out))
        return 0
    if a.cmd == "init":
        from .util import probe
        info = probe(a.video)
        os.makedirs(a.dir, exist_ok=True)
        dst = os.path.join(a.dir, "edit.json")
        if os.path.exists(dst):
            raise SystemExit("已經有 %s，不覆蓋。" % dst)
        link = os.path.join(a.dir, os.path.basename(a.video))
        if not os.path.exists(link):
            os.symlink(os.path.abspath(a.video), link)
        name = a.name or os.path.splitext(os.path.basename(a.video))[0]
        skel = {"source": os.path.basename(a.video), "size": [1080, 1920], "font": "auto", "output": {"path": "out/%s_v1.mov" % name, "codec": "prores"},
                "captions": [], "variety": [], "zooms": [], "shakes": [], "speedlines": [], "stickers": [], "cards": None, "outro": None}
        json.dump(skel, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        open(os.path.join(a.dir, "vocab.txt"), "w", encoding="utf-8").write("# 這支影片會出現的專有名詞，一行一個（遊戲名、角色名、口頭禪…），辨識會準很多\n")
        print("建立完成：%s\n影片 %dx%d %.2ffps %.1f 秒%s\n下一步：寫 %s/vocab.txt，再執行 ./aedit transcribe %s" % (dst, info["width"], info["height"], info["fps"], info["duration"], "" if info["has_audio"] else "（沒有聲音）", a.dir, dst))
        return 0

    cfg = _load(a.edit)
    if a.cmd == "transcribe":
        from . import transcribe
        transcribe.run(cfg, a.model, a.lang, a.max_len)
    elif a.cmd == "scan":
        from . import scenes
        scenes.run(cfg)
    elif a.cmd == "draft":
        from . import draft
        draft.run(cfg)
    elif a.cmd == "check":
        _check(cfg, strict=False)
    else:
        _check(cfg)
        from .render import Engine
        eng = Engine(cfg)
        if a.cmd == "stills":
            out = a.out or os.path.join(C.workdir(cfg), "stills")
            for pth in eng.stills([float(x) for x in a.times.split(",")], out):
                print(pth)
        elif a.cmd == "preview":
            print(eng.preview(os.path.join(C.workdir(cfg), "preview.jpg")))
        elif a.cmd == "render":
            eng.render(a.out)
        elif a.cmd == "patch":
            eng.patch(a.prev, a.t0, a.t1, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
