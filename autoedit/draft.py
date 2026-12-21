"""從辨識結果＋聲音區段＋鏡頭切點，產生「字幕草稿」與「給 AI 的簡報」。

草稿只做機械的部分：斷句、去標點、把時間貼到實際有聲音的地方。
「哪裡好笑、哪個字要上色、哪裡推近」是判斷，不是演算法 —— 那是 BRIEF.md 要交給 AI（或你自己）做的事。
"""
from __future__ import annotations

import json
import os

from . import config as C
from .markup import PUNCT, strip_punct

RULES = """\
【字幕】
- 一句一張，每句 4～14 字；太長就拆兩行（用 \\n）。不放任何標點符號（問號、逗號、驚嘆號都不要）。
- 每句最多 1～2 個「關鍵字」用 {色:字} 標記並上色：gold 一般重點、red 強調／衝突、blue 冷靜／專有名詞、pink／cyan／green 點綴。
- 時間要貼著「聲音」：start 比聽到第一個字早 0.03～0.08 秒，end 在最後一個字結束後 0.05～0.15 秒，不要壓到下一句。
- 辨識文字一定有錯（同音字、台語、專有名詞），把你不確定的句子列在回覆最後面，請使用者確認。
【綜藝字】
- 4～6 個字的情緒標籤，放在人物胸口或空白處，不要蓋住臉，y 不要小於 0.15（IG／Reels 上方會被介面擋住）。
- 只在「有梗」的地方放：反差、誤會、誇張、吐槽、情緒高點。平淡的句子不要硬放，整支 4～8 個就夠。
- 同一時間只出現一個；中間留空，不要連續轟炸。
【特效】
- zooms：只在強調字上推近（1.14～1.24 倍），鏡頭一換就收；shakes／speedlines 用在最重的 2～4 處。
- sweat／swirl／sparkles／notes：依情緒挑（尷尬、聽不懂、讚嘆、唱歌），別一次疊太多。
- 貼紙只用使用者提供的圖，講到什麼貼什麼；沒有那張圖就不要貼，不要自己亂畫。
【題目字卡】（問答、街訪類）
- 每一題一張，從那題的第一個回答開始到下一題開始前；字卡的字要涵蓋這一段所有回答在聊的事，聊的主題變了就要改字卡文字。
【輸出】
- 完整的 edit.json（格式見 docs/04-edit.json說明.md），所有時間單位是秒；不要改 source、output、font 這幾個欄位。
"""


def _split_lines(text, maxc=14):
    t = strip_punct(text).replace("  ", " ")
    if len(t.replace(" ", "")) <= maxc:
        return t
    half = len(t) // 2
    cut = min(range(1, len(t)), key=lambda i: abs(i - half) + (0 if t[i - 1] == " " else 3))
    return (t[:cut].strip() + "\n" + t[cut:].strip()).strip()


def _snap(a, b, voiced):
    """把字幕起迄貼到最近的有聲區段邊界（±0.3 秒內）。"""
    s, e = a, b
    for v0, v1 in voiced:
        if v0 - 0.3 <= a <= v1:
            s = max(v0 - 0.05, 0.0) if abs(v0 - a) <= 0.3 else a
            break
    for v0, v1 in voiced:
        if v0 <= b <= v1 + 0.3:
            e = min(v1 + 0.10, b + 0.3) if abs(v1 - b) <= 0.3 else b
            break
    return round(s, 2), round(max(e, s + 0.4), 2)


def _pieces(a, b, voiced, gap=0.35):
    """這一句辨識文字涵蓋的時間裡，實際有幾段「連續的聲音」（停頓 ≥ gap 秒就分開）。"""
    iv = [[max(v0, a - 0.25), min(v1, b + 0.25)] for v0, v1 in voiced if v1 > a - 0.25 and v0 < b + 0.25]
    out = []
    for v in iv:
        if out and v[0] - out[-1][1] < gap:
            out[-1][1] = max(out[-1][1], v[1])
        else:
            out.append(list(v))
    return out or [[a, b]]


def _split_by_pieces(text, pieces):
    """辨識常把不同人、不同句併成一段。依各段聲音長度的比例，在最近的標點／空白處把文字切開。"""
    if len(pieces) == 1:
        return [text]
    plain = lambda t: sum(1 for ch in t if ch not in PUNCT and ch != " ")
    total_chars, dur = plain(text), [p[1] - p[0] for p in pieces]
    cuts, acc = [], 0.0
    for d in dur[:-1]:
        acc += d
        target = acc / sum(dur) * total_chars
        best = None
        for i in range(1, len(text)):
            if text[i - 1] in PUNCT or text[i - 1] == " ":
                sc = abs(plain(text[:i]) - target)
                if best is None or sc < best[0]:
                    best = (sc, i)
        if best is None or best[0] > max(2.0, 0.35 * total_chars):
            k, i = 0, 0                                     # 找不到合適的標點：照比例硬切
            while i < len(text) and k < round(target):
                k += 0 if (text[i] in PUNCT or text[i] == " ") else 1
                i += 1
            best = (0, i)
        cuts.append(best[1])
    cuts = sorted(set(c for c in cuts if 0 < c < len(text)))
    parts, last = [], 0
    for c in cuts + [len(text)]:
        parts.append(text[last:c])
        last = c
    return parts if len(parts) == len(pieces) else [text]


def run(cfg):
    wd = C.workdir(cfg)
    tp, sp = os.path.join(wd, "transcript.json"), os.path.join(wd, "scenes.json")
    if not os.path.exists(tp):
        raise SystemExit("先執行：./aedit transcribe edit.json")
    tr = json.load(open(tp, encoding="utf-8"))
    sc = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {"shots": [], "voiced": [], "sheets": []}
    caps, last_end = [], 0.0
    for s in tr["segments"]:
        pieces = _pieces(s["start"], s["end"], sc["voiced"])
        parts = _split_by_pieces(s["text"], pieces)
        for k, part in enumerate(parts):
            text = _split_lines(part)
            if not text.strip():
                continue
            if len(parts) > 1:
                a, b = round(max(pieces[k][0] - 0.05, 0.0), 2), round(pieces[k][1] + 0.10, 2)
            else:
                a, b = _snap(s["start"], s["end"], sc["voiced"])
            a = max(a, last_end)
            if b - a < 0.3:
                continue
            caps.append({"start": a, "end": b, "text": text})
            last_end = b
    draft = {k: cfg[k] for k in ("source", "size", "font", "output")}
    draft.update({"captions": caps, "variety": [], "zooms": [], "shakes": [], "speedlines": [], "stickers": [], "cards": None, "outro": None})
    dp = os.path.join(wd, "edit.draft.json")
    json.dump(draft, open(dp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    lines = ["# 給 AI 的簡報（把這整份連同 work/sheets/ 裡的總覽圖一起貼給 AI）\n",
             "你是短影音剪輯助手。我有一支已經剪好的直式影片，請你幫我寫「字幕＋綜藝字＋特效」的設定檔 edit.json。\n",
             "## 規則\n", RULES, "\n## 影片資訊\n",
             "- 長度 %.1f 秒，%d 個鏡頭\n" % (sc.get("duration", 0), len(sc["shots"])),
             "\n## 鏡頭（每一段是同一個畫面／同一個人）\n", "| # | 起 | 迄 |\n|---|---|---|\n"]
    lines += ["| %d | %.2f | %.2f |\n" % (i + 1, s["start"], s["end"]) for i, s in enumerate(sc["shots"])]
    lines += ["\n## 逐字稿（辨識結果，可能有錯）\n", "| 起 | 迄 | 內容 |\n|---|---|---|\n"]
    lines += ["| %.2f | %.2f | %s |\n" % (s["start"], s["end"], s["text"]) for s in tr["segments"]]
    lines += ["\n## 目前的字幕草稿（時間已貼著聲音；請改字、上色、補其他欄位）\n", "```json\n", json.dumps(draft, ensure_ascii=False, indent=1), "\n```\n",
              "\n## 回覆格式\n1. 完整的 edit.json（放在一個 json 程式區塊裡）。\n2. 列出你沒把握的字幕（時間＋你的猜測），讓我確認。\n"]
    bp = os.path.join(wd, "BRIEF.md")
    open(bp, "w", encoding="utf-8").write("".join(lines))
    print("完成：\n  字幕草稿  %s（%d 句）\n  AI 簡報   %s" % (dp, len(caps), bp))
    return dp
