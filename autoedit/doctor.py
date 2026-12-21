"""環境檢查：autoedit doctor"""
from __future__ import annotations

import importlib
import os
import shutil
import sys

from .util import encoders, find_font


def run():
    ok = True

    def line(good, name, note=""):
        nonlocal ok
        print("%s %-22s %s" % ("✅" if good else "❌", name, note))
        ok = ok and good

    print("Python %s" % sys.version.split()[0])
    line(sys.version_info >= (3, 9), "Python ≥ 3.9")
    for mod, pipname in (("numpy", "numpy"), ("cv2", "opencv-python"), ("PIL", "Pillow")):
        try:
            m = importlib.import_module(mod)
            line(True, pipname, getattr(m, "__version__", ""))
        except Exception:
            line(False, pipname, "pip install %s" % pipname)
    for exe, hint in (("ffmpeg", "brew install ffmpeg"), ("ffprobe", "（跟 ffmpeg 一起裝）")):
        line(shutil.which(exe) is not None, exe, shutil.which(exe) or hint)
    enc = encoders()
    pr = "prores_videotoolbox" in enc or "prores_ks" in enc
    line(pr, "ProRes 編碼器", "videotoolbox" if "prores_videotoolbox" in enc else ("prores_ks（較慢但到處能用）" if pr else "ffmpeg 沒有 ProRes，輸出請改 h264"))
    line("libx264" in enc, "H.264 編碼器（libx264）")
    try:
        p, i = find_font("auto")
        line(True, "中文粗體字型", "%s [%d]" % (p, i))
    except SystemExit as e:
        line(False, "中文粗體字型", "scripts/download_font.sh 或放進 fonts/")
    w = shutil.which("whisper-cli")
    print("%s %-22s %s" % ("✅" if w else "⚠️ ", "whisper-cli（選用）", w or "要自動辨識才需要：brew install whisper-cpp"))
    m = os.environ.get("AUTOEDIT_WHISPER_MODEL")
    print("%s %-22s %s" % ("✅" if m and os.path.exists(os.path.expanduser(m)) else "⚠️ ", "AUTOEDIT_WHISPER_MODEL", m or "要自動辨識才需要：scripts/download_whisper_model.sh"))
    print("\n" + ("環境 OK，可以開始。" if ok else "有 ❌ 的項目要先處理。⚠️ 是選用功能。"))
    return 0 if ok else 1
