#!/usr/bin/env python3
"""公開到 GitHub 之前，先掃一遍這個資料夾有沒有不該放的東西。

  python3 scripts/check_public.py                      # 掃整個專案
  python3 scripts/check_public.py --blocklist 私人詞.txt  # 另外攔截你自己的詞（品牌、人名、公司、NAS 名稱…）

私人詞清單請放在專案資料夾「外面」或 .gitignore 裡，不要跟著上傳（清單本身就是機密）。
有任何 ❌ 就不要 push。
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", "out", "work", "node_modules", ".venv", "venv"}
BAD_EXT = {".mov", ".mp4", ".m4v", ".mkv", ".avi", ".wav", ".mp3", ".aac", ".aiff", ".psb", ".psd", ".ai", ".bin", ".gguf", ".ttc", ".otf"}
OK_FILES = {os.path.join("examples", "demo", "demo.mp4"), os.path.join("examples", "demo", "outro.mp4")}   # 程式產生的示範，可用 .gitignore 排除
PATTERNS = [
    (r"/Users/[A-Za-z0-9._-]+", "個人電腦路徑（含使用者名稱）"),
    (r"/home/[A-Za-z0-9._-]+", "個人電腦路徑（含使用者名稱）"),
    (r"[A-Za-z]:\\Users\\[A-Za-z0-9._ -]+", "個人電腦路徑（含使用者名稱）"),
    (r"\b(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b", "內網 IP"),
    (r"(?i)(api[_-]?key|secret|token|passwd|password)\s*[:=]\s*['\"][^'\"]{6,}['\"]", "疑似金鑰或密碼"),
    (r"sk-[A-Za-z0-9]{20,}", "疑似 API 金鑰"),
    (r"(?i)smb://|afp://", "網路磁碟位址"),
    (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "電子郵件"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocklist", help="一行一個詞的檔案（會做不分大小寫的比對）")
    a = ap.parse_args()
    block = []
    if a.blocklist:
        block = [w.strip() for w in open(a.blocklist, encoding="utf-8").read().splitlines() if w.strip() and not w.startswith("#")]
    bad = 0
    gi = os.path.join(ROOT, ".gitignore")
    ignored = open(gi, encoding="utf-8").read() if os.path.exists(gi) else ""
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            p = os.path.join(d, fn)
            rel = os.path.relpath(p, ROOT)
            if rel.startswith("scripts" + os.sep + "check_public"):
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext in BAD_EXT and rel not in OK_FILES and os.path.basename(rel) not in ignored:
                print("❌ 不該上傳的檔案類型：%s" % rel)
                bad += 1
            if os.path.getsize(p) > 3_000_000 and ext not in BAD_EXT:
                print("❌ 檔案超過 3 MB：%s（%.1f MB）" % (rel, os.path.getsize(p) / 1e6))
                bad += 1
            if ext in (".py", ".md", ".json", ".sh", ".txt", ".toml", ".yml", ".yaml", ".cfg", ""):
                try:
                    text = open(p, encoding="utf-8").read()
                except Exception:
                    continue
                for pat, why in PATTERNS:
                    m = re.search(pat, text)
                    if m and not (why == "電子郵件" and m.group(0).endswith(("@example.com", "@users.noreply.github.com"))):
                        print("❌ %s：%s → %s" % (rel, why, m.group(0)[:40]))
                        bad += 1
                low = text.lower()
                for w in block:
                    if w.lower() in low:
                        print("❌ %s：含有你列的私人詞「%s」" % (rel, w))
                        bad += 1
    print("\n%s" % ("✅ 沒發現問題（這不代表一定安全，push 前請自己再看一次檔案清單）" if not bad else "共 %d 個問題，請先處理。" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
