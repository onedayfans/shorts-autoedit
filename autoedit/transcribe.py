"""語音辨識：呼叫本機的 whisper.cpp（指令 whisper-cli），結果存成 work/transcript.json。

為什麼用本機 whisper.cpp：免費、不上傳影片、Apple Silicon 很快。
提高準確度的關鍵是 --prompt：把這支影片會出現的專有名詞（遊戲名、角色名、口頭禪）寫進 vocab.txt，一行一個，辨識會準很多。
"""
from __future__ import annotations

import json
import os
import subprocess

from . import config as C
from .util import need, probe


def extract_wav(src, wav):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)


def run(cfg, model=None, lang="zh", max_len=16, threads=None):
    need("whisper-cli", "請先安裝 whisper.cpp（macOS：brew install whisper-cpp），並下載模型（scripts/download_whisper_model.sh）")
    model = model or os.environ.get("AUTOEDIT_WHISPER_MODEL")
    if not model or not os.path.exists(os.path.expanduser(model)):
        raise SystemExit("找不到 whisper 模型檔。請用 --model 指定，或設定環境變數 AUTOEDIT_WHISPER_MODEL。\n下載：scripts/download_whisper_model.sh")
    src = C.resolve(cfg, cfg["source"])
    if not probe(src)["has_audio"]:
        raise SystemExit("這支影片沒有聲音，沒辦法辨識。")
    wd = C.workdir(cfg)
    wav = os.path.join(wd, "audio16k.wav")
    extract_wav(src, wav)
    vocab_path = os.path.join(cfg["_dir"], "vocab.txt")
    prompt = ""
    if os.path.exists(vocab_path):
        words = [w.strip() for w in open(vocab_path, encoding="utf-8").read().splitlines() if w.strip() and not w.startswith("#")]
        prompt = "以下是台灣口語訪談。詞彙：" + "、".join(words) + "。"
    base = os.path.join(wd, "whisper_raw")
    cmd = ["whisper-cli", "-m", os.path.expanduser(model), "-l", lang, "-ml", str(max_len), "-ojf", "-of", base, "-f", wav]
    if prompt:
        cmd += ["--prompt", prompt]
    if threads:
        cmd += ["-t", str(threads)]
    print("辨識中…（長影片會花幾分鐘）")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(base + ".json"):
        raise SystemExit("whisper 執行失敗：\n" + r.stderr[-800:])
    raw = json.load(open(base + ".json", encoding="utf-8", errors="replace"))
    segs = []
    for s in raw.get("transcription", []):
        text = s.get("text", "").strip()
        if not text or text.startswith("[") or text.startswith("("):
            continue
        segs.append({"start": round(s["offsets"]["from"] / 1000, 3), "end": round(s["offsets"]["to"] / 1000, 3), "text": text})
    out = os.path.join(wd, "transcript.json")
    json.dump({"model": os.path.basename(model), "language": lang, "segments": segs}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(wd, "transcript.txt"), "w", encoding="utf-8") as f:
        for s in segs:
            f.write("%7.2f  %7.2f  %s\n" % (s["start"], s["end"], s["text"]))
    print("完成：%d 句 → %s（也有人看得懂的 transcript.txt）" % (len(segs), out))
    return out
