#!/bin/sh
# 下載 Noto Sans TC（Google／Adobe，SIL Open Font License，可商用、可散布）到 fonts/。
# 這是可變字重字型，autoedit 會自動開到最粗。
# 想用別的字型（例如源柔ゴシック、源泉圓體）：把 .ttf／.otf 放進 fonts/ 就好，不用跑這支。
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)/fonts"
mkdir -p "$DIR"
URL="https://github.com/google/fonts/raw/main/ofl/notosanstc/NotoSansTC%5Bwght%5D.ttf"
echo "下載 Noto Sans TC（約 12 MB）→ $DIR/NotoSansTC.ttf"
curl -L --fail --progress-bar -o "$DIR/NotoSansTC.ttf" "$URL"
echo "完成。授權：SIL OFL 1.1（https://openfontlicense.org）"
