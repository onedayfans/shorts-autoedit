# shorts-autoedit

把一支**已經剪好的直式短影片**（訪談、街訪、口播），自動加上：

- **字幕**：白字深色描邊，只有關鍵字上色放大（綜藝風格）
- **綜藝字**：「資深玩家」「雞同鴨講」這種情緒標籤，彈出、歪斜、帶漸層
- **特效**：推近、震動、速度線、汗滴、暈眩、星芒、飄音符、貼紙
- **題目字卡**：每個問題開頭滑進來一張復古童趣的字卡（三款）
- **片尾**：接上你自己的 LOGO 片尾
- **輸出**：ProRes 4K/1080p（給剪輯軟體再調）或 H.264（直接發布）

全部在你自己的電腦上跑，**免費**：Python + ffmpeg + 本機語音辨識（whisper.cpp）。不上傳影片，不需要剪輯軟體，不需要 After Effects。

![示範總覽](docs/img/demo-preview.jpg)

> 上圖是 `examples/make_demo.py` 自己畫出來的示範片（卡通人物＋電腦語音），沒有任何真人或品牌素材。

---

## 它怎麼做事（先看這個）

```
剪好的影片
   │  ① prep         手機影片轉成固定幀率（避免時間對不準）
   │  ② transcribe   語音辨識 → 逐字稿
   │  ③ scan         找鏡頭切點、說話區段、做總覽圖
   │  ④ draft        字幕草稿（斷句、去標點、貼著聲音）＋ 給 AI 的簡報
   ▼
 ⑤ 寫 edit.json     ← 「哪裡好笑、哪個字上色、哪裡推近」是判斷，不是演算法
   │                    你自己寫，或把簡報貼給 AI（Claude／ChatGPT）請它寫
   │  ⑥ check / preview   檢查、看總覽圖（幾秒鐘），不滿意就改 edit.json 重來
   ▼
 ⑦ render           整支輸出
   │  ⑧ patch        之後只改幾個字？只重算那一小段，其餘原封接回
   ▼
成品（再丟進剪輯軟體加音樂、音效）
```

**程式負責**：辨識、對時間、畫字幕和特效、輸出、改版接回。
**你（或 AI）負責**：決定哪句好笑、哪個字要強調、字卡寫什麼、校對辨識錯字。這部分的做法寫在 [`docs/05-判斷準則.md`](docs/05-判斷準則.md)，AI 提示詞在 [`docs/06-請AI幫你寫字幕表.md`](docs/06-請AI幫你寫字幕表.md)。

## 5 分鐘跑起來

```bash
git clone https://github.com/onedayfans/shorts-autoedit.git && cd shorts-autoedit
pip3 install -r requirements.txt            # numpy、opencv-python、Pillow
brew install ffmpeg                          # macOS；其他系統見 docs/01-安裝.md
./scripts/download_font.sh                   # 免費可商用的 Noto Sans TC（也可放自己的粗體中文字型到 fonts/）
./aedit doctor                               # 檢查環境，有 ❌ 就照提示處理

python3 examples/make_demo.py                # 產生示範影片和寫好的 edit.json（約 15 秒）
./aedit preview examples/demo/edit.json      # 看總覽圖：examples/demo/work/preview.jpg
./aedit render  examples/demo/edit.json      # 輸出：examples/demo/out/demo_v1.mov（約 40 秒）
```

接著用你自己的影片 → [`docs/03-完整流程.md`](docs/03-完整流程.md)。

> 如果 `python3` 不是你裝了套件的那一個：`PYTHON=/path/to/python ./aedit ...`

## 文件

| 文件 | 內容 |
|---|---|
| [01-安裝](docs/01-安裝.md) | macOS／Windows／Linux、whisper 模型、字型、疑難排解 |
| [02-五分鐘跑示範](docs/02-五分鐘跑示範.md) | 用示範片認識每個指令和輸出 |
| [03-完整流程](docs/03-完整流程.md) | **拿自己的影片，從頭到尾每一步** |
| [04-edit.json 說明](docs/04-edit.json說明.md) | 每個欄位的意思、單位、範例 |
| [05-判斷準則](docs/05-判斷準則.md) | **怎麼抓重點、好笑的點、怎麼決定特效**（這是方法的核心） |
| [06-請 AI 幫你寫字幕表](docs/06-請AI幫你寫字幕表.md) | 提示詞範本、要附什麼、怎麼來回修改 |
| [07-改稿與只重算一小段](docs/07-改稿與只重算一小段.md) | 客戶改字不用重跑整支 |
| [08-交付前檢查清單](docs/08-交付前檢查清單.md) | 常見錯誤與對策 |
| [09-案例：一支街訪短片](docs/09-案例一支街訪短片怎麼做出來.md) | 真實專案的流程、修改回合、學到什麼（已去識別化） |
| [10-公開與授權](docs/10-公開與授權.md) | 哪些素材不能公開、字型／音效授權、公開前檢查 |

## 三款字卡

![字卡](docs/img/card-styles.jpg)

## 需要的東西

- Python 3.9+、numpy、opencv-python、Pillow
- ffmpeg（含 ffprobe）
- 一支中文粗體字型（免費可商用，見 `fonts/README.md`）
- 想要自動辨識：whisper.cpp（`whisper-cli`）＋模型檔

**已測試環境**：macOS 26（Apple Silicon）、Python 3.9、ffmpeg 8.1、whisper.cpp 1.9。Windows／Linux 理論上可用（輸出會自動改用 `prores_ks`），但**沒有實測過**，遇到問題歡迎回報。

## 這個專案不做什麼

- 不剪片（不選段落、不剪掉 NG）：假設你已經剪好，只負責「包裝」。
- 不加音樂、不合成音效：只保留原聲。音樂和音效請在剪輯軟體裡自己加（比較好調，也沒有版權問題）。
- 不調色：只提供「讓某一個偏色的鏡頭跟前後一致」的小工具（`wb`）。
- 不會自己判斷好笑：它需要一份字幕表。

## 授權

本專案與任何遊戲公司或品牌無關。

程式碼：MIT（見 [LICENSE](LICENSE)）。示範影片、字卡圖形都是程式產生的。
**字型、音樂、LOGO、品牌素材不在這個授權裡**，請用你自己有權使用的，細節見 [`docs/10-公開與授權.md`](docs/10-公開與授權.md)。
