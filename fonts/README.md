# 字型放這裡

autoedit 會自動使用這個資料夾裡的第一支 `.ttf` / `.otf` / `.ttc`，也可以在 `edit.json` 的 `font` 欄位指定路徑。

要求：要有繁體中文字，而且最好是**粗體／黑體**（字幕才有綜藝感）。

免費可商用的選擇（都是 SIL Open Font License）：

| 字型 | 取得 |
|---|---|
| Noto Sans TC（Google／Adobe） | 執行 `scripts/download_font.sh` |
| 源柔ゴシック GenJyuuGothic（日系圓潤粗黑，字形圓潤，很適合綜藝風字幕） | 搜尋「源柔ゴシック」下載（OFL 授權） |
| 源泉圓體 GenSenRounded | https://github.com/ButTaiwan/gensen-font |
| 思源黑體 | https://github.com/adobe-fonts/source-han-sans |

**不要把字型檔 commit 進 repo**（已在 `.gitignore`）。系統內建的字型（蘋方、微軟正黑體…）授權不允許散布。
