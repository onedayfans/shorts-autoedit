#!/bin/sh
# 下載 whisper.cpp 語音辨識模型（來源：Hugging Face 上 whisper.cpp 官方倉庫）。
#   ./scripts/download_whisper_model.sh                  # 預設 large-v3-turbo-q5_0（約 570 MB，中文最準）
#   ./scripts/download_whisper_model.sh small-q5_1       # 小一點、快一點（約 180 MB），準確度較低
# 模型放在 ~/.cache/autoedit/models（可用 AUTOEDIT_MODEL_DIR 改位置）。
set -e
NAME="${1:-large-v3-turbo-q5_0}"
DEST="${AUTOEDIT_MODEL_DIR:-$HOME/.cache/autoedit/models}"
mkdir -p "$DEST"
URL="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-$NAME.bin"
echo "下載 $URL"
echo "到   $DEST/ggml-$NAME.bin"
curl -L --fail --progress-bar -o "$DEST/ggml-$NAME.bin" "$URL"
echo
echo "完成。請執行（或寫進 ~/.zshrc）："
echo "  export AUTOEDIT_WHISPER_MODEL=\"$DEST/ggml-$NAME.bin\""
