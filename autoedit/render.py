"""合成與輸出。

  Engine.compose(frame, t)  一格畫面 + 時間 → 疊好字幕、綜藝字、特效的一格
  Engine.stills(...)        只出指定秒數的幾張 JPG，用來檢查版面（很快）
  Engine.preview(...)       自動挑每句字幕中間的畫面，拼成一張總覽圖
  Engine.render(...)        整支輸出（ProRes 或 H.264），先寫暫存檔，寫完才改成正式檔名
  Engine.patch(...)         只重算改過的那一小段，其餘畫面原封接回（只支援 ProRes）
"""
from __future__ import annotations

import math
import os
import subprocess
import tempfile
import time

import cv2
import numpy as np
from PIL import Image

from . import config as C
from .cards import make_card
from .effects import (drop_sprite, note_sprite, notes_float, over, sparkles, speedlines, swirl)
from .markup import parse_markup
from .textstyle import caption_card, crop_alpha, label_tag, variety_card
from .util import back, ease_out, encoders, find_font, need, probe


class Engine:
    def __init__(self, cfg):
        need("ffmpeg", "請先安裝 ffmpeg（macOS：brew install ffmpeg）")
        self.cfg = cfg
        self.L = cfg["layout"]
        self.src = C.resolve(cfg, cfg["source"])
        self.info = probe(self.src)
        self.fps = self.info["fps"]
        self.FW, self.FH = self.info["width"], self.info["height"]
        self.W, self.H = int(cfg["size"][0]), int(cfg["size"][1])
        self.sf = self.W / 1080.0                       # 版面尺寸都以 1080 寬設計，其他尺寸自動等比例
        self.font = find_font(cfg["font"])
        self._cap, self._var, self._stk, self._tag, self._card = {}, {}, {}, {}, {}
        self.drop = drop_sprite(int(46 * self.sf))
        self.notes = [note_sprite(0, int(150 * self.sf)), note_sprite(1, int(150 * self.sf))]
        cd = cfg["cards"] or {}
        self.card_items = cd.get("items", [])
        self.card_style = cd.get("style", "awning")
        self.card_width = int(cd.get("width", 1000) * self.sf)

    # ───────────────────────── 素材快取 ─────────────────────────
    def caption_cards(self, i):
        if i not in self._cap:
            c, L, out = self.cfg["captions"][i], self.L, []
            for line in parse_markup(c["text"], self.cfg["strip_punct"]):
                big = len(line) == 1 and line[0][1] is not None
                a = caption_card(line, self.font, int((L["caption_big_size"] if big else L["caption_size"]) * self.sf), L["key_scale"])
                mw = L["caption_max_width"] * self.sf
                if a.shape[1] > mw:
                    a = cv2.resize(a, None, fx=mw / a.shape[1], fy=mw / a.shape[1], interpolation=cv2.INTER_AREA)
                out.append(a)
            self._cap[i] = out
        return self._cap[i]

    def variety(self, i):
        if i not in self._var:
            v = self.cfg["variety"][i]
            self._var[i] = variety_card(v["text"], self.font, int(v.get("size", 110) * self.sf), v.get("palette", "yellow"), int(960 * self.sf))
        return self._var[i]

    def sticker(self, i):
        if i not in self._stk:
            s = self.cfg["stickers"][i]
            a = crop_alpha(np.asarray(Image.open(C.resolve(self.cfg, s["image"])).convert("RGBA")))
            w = s.get("width", 200) * self.sf
            self._stk[i] = cv2.resize(a, None, fx=w / a.shape[1], fy=w / a.shape[1], interpolation=cv2.INTER_LANCZOS4 if w > a.shape[1] else cv2.INTER_AREA)
        return self._stk[i]

    def tag(self, i):
        if i not in self._tag:
            g = self.cfg["tags"][i]
            self._tag[i] = label_tag(g["text"], self.font, int(g.get("size", 54) * self.sf), tuple(g.get("color", (30, 150, 90))))
        return self._tag[i]

    def card(self, i):
        if i not in self._card:
            it = self.card_items[i]
            prefix = (self.cfg["cards"] or {}).get("label_prefix", "Q")
            self._card[i] = make_card(self.card_style, it["lines"], it.get("label", "%s%d" % (prefix, i + 1)), self.font, self.card_width)
        return self._card[i]

    def card_at(self, t):
        for i, it in enumerate(self.card_items):
            if it["start"] <= t < it["end"]:
                return i
        return None

    # ───────────────────────── 取景（推近、震動）─────────────────────────
    def window(self, full, z, zx, zy, dx, dy):
        FH, FW = full.shape[:2]
        ta = self.W / self.H
        if FW / FH > ta:                                    # 來源比較寬 → 左右裁掉
            bw, bh = FH * ta, float(FH)
            bx, by = (FW - bw) * self.cfg["crop_x"], 0.0
        else:                                               # 來源比較高 → 上下裁掉
            bw, bh = float(FW), FW / ta
            bx, by = 0.0, (FH - bh) * self.cfg["crop_y"]
        cw, ch = bw / z, bh / z
        x0 = bx + zx * bw - cw * zx - dx * cw / self.W
        y0 = by + zy * bh - ch * zy - dy * ch / self.H
        x0, y0 = min(max(x0, bx), bx + bw - cw), min(max(y0, by), by + bh - ch)
        cwi, chi = max(2, int(round(cw))), max(2, int(round(ch)))
        xi, yi = max(0, min(int(round(x0)), FW - cwi)), max(0, min(int(round(y0)), FH - chi))
        crop = full[yi:yi + chi, xi:xi + cwi]
        return cv2.resize(crop, (self.W, self.H), interpolation=cv2.INTER_AREA if cwi > self.W else cv2.INTER_CUBIC)

    # ───────────────────────── 一格畫面 ─────────────────────────
    def compose(self, full, t):
        cfg, L, W, H, sf = self.cfg, self.L, self.W, self.H, self.sf
        z, zx, zy = 1.0, 0.5, 0.5
        for zm in cfg["zooms"]:
            if zm["start"] <= t < zm["end"]:
                z = 1 + (zm.get("scale", 1.2) - 1) * ease_out((t - zm["start"]) / 0.10)
                zx, zy = zm.get("cx", 0.5), zm.get("cy", 0.4)
        dx = dy = 0.0
        for sh in cfg["shakes"]:
            u, amp = t - sh["t"], sh.get("amp", 14) * sf
            if 0 <= u < 0.30:
                e = amp * (1 - u / 0.30) ** 2
                rg = np.random.default_rng(int(t * 1000))
                dx, dy = rg.uniform(-e, e), rg.uniform(-e, e)
                z = max(z, 1 + 2.4 * amp / W)               # 震動時稍微放大，才不會露邊
        f = self.window(full, z, zx, zy, dx, dy)

        for w in cfg["wb"]:                                  # 只調底片（讓偏色的鏡頭跟前後一致），字和貼紙不受影響
            if w["start"] <= t < w["end"]:
                f = np.clip(f.astype(np.float32) * np.array(w.get("gain", (1, 1, 1)), np.float32) + 0.5, 0, 255).astype(np.uint8)

        for s in cfg["speedlines"]:
            speedlines(f, t - s["t"], s.get("cy", 0.45))
        for s in cfg["swirl"]:
            if s["start"] <= t < s["end"]:
                swirl(f, s.get("x", 0.5) * W, s.get("y", 0.25) * H, t - s["start"])
        for s in cfg["sweat"]:
            u = t - s["start"]
            if 0 <= u and t < s["end"]:
                over(f, self.drop, s.get("x", 0.75) * W, s.get("y", 0.22) * H + 70 * sf * min(1, u / 0.7), min(1.0, 0.5 + u * 5), min(1.0, u / 0.08))
        for s in cfg["sparkles"]:
            if s["start"] <= t < s["end"]:
                sparkles(f, t, s["start"])
        for s in cfg["notes"]:
            if s["start"] <= t < s["end"]:
                notes_float(f, t, s["start"], self.notes)
        for i, s in enumerate(cfg["stickers"]):
            if s["start"] <= t < s["end"]:
                u = t - s["start"]
                over(f, self.sticker(i), s.get("x", 0.2) * W, s.get("y", 0.2) * H + 8 * sf * math.sin(u * 5), 0.3 + 0.7 * back(u / 0.24),
                     min(1.0, u / 0.05) * min(1.0, (s["end"] - t) / 0.07), -s.get("angle", 0) - 5 * math.sin(u * 7))

        qi = self.card_at(t)                                # 有字卡時，綜藝字和字幕都往上讓位
        for i, v in enumerate(cfg["variety"]):
            if v["start"] <= t < v["end"]:
                u = t - v["start"]
                y = v.get("y", 0.68) - (L["variety_lift"] if (qi is not None and v.get("y", 0.68) > 0.5) else 0)
                wob = 2.2 * math.sin(u * 9) * max(0.0, 1 - u / 0.9)
                over(f, self.variety(i), v.get("x", 0.5) * W, y * H, 0.35 + 0.65 * back(u / 0.22),
                     min(1.0, u / 0.05) * min(1.0, (v["end"] - t) / 0.07), -v.get("angle", 0) + wob)

        tagpos = None
        for i, c in enumerate(cfg["captions"]):
            if c["start"] <= t < c["end"]:
                u = t - c["start"]
                sc = 1 + 0.30 * (1 - ease_out(u / 0.12))
                cards, gap = self.caption_cards(i), -4 * sf
                total = sum(a.shape[0] for a in cards) + gap * (len(cards) - 1)
                y = L["caption_y"] * H - total / 2
                if qi is not None:                           # 字幕底緣貼在字卡上方
                    y = L["card_y"] * H - self.card(qi).shape[0] - 8 * sf - total
                jx = jy = 0.0
                first = parse_markup(c["text"], cfg["strip_punct"])[0]
                if u < 0.14 and len(first) == 1 and first[0][1] is not None:      # 單一關鍵字句：彈出時抖一下
                    rg = np.random.default_rng(int(t * 997))
                    jx, jy = rg.uniform(-7, 7) * sf, rg.uniform(-7, 7) * sf
                tagpos = (W / 2 - cards[0].shape[1] / 2, y)
                for a in cards:
                    over(f, a, W / 2 + jx, y + a.shape[0] / 2 + jy, sc, min(1.0, u / 0.04))
                    y += a.shape[0] + gap
        for i, g in enumerate(cfg["tags"]):                  # 小標籤（例如「台語」）貼在字幕左上角
            if g["start"] <= t < g["end"] and tagpos:
                u, a = t - g["start"], self.tag(i)
                over(f, a, tagpos[0] + a.shape[1] / 2 + 4, tagpos[1] - a.shape[0] / 2 - 14 * sf, 0.4 + 0.6 * back(u / 0.2), min(1.0, u / 0.05))

        if qi is not None:                                   # 題目字卡：每題開頭由下滑入，之後停住
            c, u = self.card(qi), t - self.card_items[qi]["start"]
            over(f, c, W / 2, L["card_y"] * H - c.shape[0] / 2 + (1 - ease_out(u / 0.28)) * 140 * sf, 1.0, min(1.0, u / 0.12))
        return f

    # ───────────────────────── 讀取、編碼 ─────────────────────────
    def reader(self, ss=None, n=None):
        cmd = ["ffmpeg", "-v", "error"]
        if ss is not None:
            cmd += ["-ss", "%.5f" % max(0.0, ss)]
        cmd += ["-i", self.src, "-map", "0:v:0"]
        if n:
            cmd += ["-frames:v", str(n)]
        cmd += ["-vf", "fps=%s,scale=in_color_matrix=%s:flags=accurate_rnd+full_chroma_int,format=rgb24" % (self.info["fps_str"], self.cfg["color_matrix"]),
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        return subprocess.Popen(cmd, stdout=subprocess.PIPE)

    def read_frame(self, t):
        n = int(round(t * self.fps))
        p = self.reader((n - 0.5) / self.fps, 1)
        b = p.stdout.read(self.FW * self.FH * 3)
        p.stdout.close()
        p.wait()
        if len(b) < self.FW * self.FH * 3:
            raise SystemExit("讀不到 %.2f 秒的畫面（影片長度 %.2f 秒）" % (t, self.info["duration"]))
        return np.frombuffer(b, np.uint8).reshape(self.FH, self.FW, 3), n / self.fps

    def video_args(self):
        tags = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
        if self.cfg["output"].get("codec", "prores") == "prores":
            vf = "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv422p10le"
            if "prores_videotoolbox" in encoders():
                enc = ["-c:v", "prores_videotoolbox", "-profile:v", "hq"]
            else:
                enc = ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0"]
        else:
            vf = "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p"
            enc = ["-c:v", "libx264", "-crf", "16", "-preset", "medium", "-movflags", "+faststart"]
        return vf, enc + tags

    def out_path(self, override=None):
        p = override or self.cfg["output"].get("path", "out/final.mov")
        p = p if os.path.isabs(os.path.expanduser(p)) else C.resolve(self.cfg, p)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    @staticmethod
    def partial(path):
        d, b = os.path.split(path)
        s, e = os.path.splitext(b)
        return os.path.join(d, ".%s.partial%s" % (s, e))

    def outro_plan(self):
        o = self.cfg["outro"]
        if not o:
            return None
        path = C.resolve(self.cfg, o["video"])
        oi = probe(path)
        start = float(o.get("start", self.info["duration"]))
        L0 = min(int(round(start * self.fps)), self.info["frames"])
        return dict(path=path, info=oi, L0=L0, n_out=int(round(oi["duration"] * self.fps)), audio=o.get("audio", "source"))

    def build_audio(self, wav, plan):
        """有片尾才需要：把聲音接成跟影片一樣長。source＝原片聲音一路用到結尾；outro＝片尾自己的聲音；none＝片尾無聲。"""
        fps, L0, n_out = self.fps, plan["L0"], plan["n_out"]
        start, end = L0 / fps, (L0 + n_out) / fps
        mode = plan["audio"]
        if mode == "outro" and plan["info"]["has_audio"]:
            fc = ("[0:a]atrim=0:%.6f,asetpts=N/SR/TB,afade=t=out:st=%.6f:d=0.02[a0];[1:a]apad,atrim=0:%.6f,asetpts=N/SR/TB[a1];[a0][a1]concat=n=2:v=0:a=1[a]"
                  % (start, max(0.0, start - 0.02), n_out / fps))
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", self.src, "-i", plan["path"], "-filter_complex", fc, "-map", "[a]"]
        else:
            keep = end if mode == "source" else start
            fc = "atrim=0:%.6f,asetpts=N/SR/TB,apad=whole_dur=%.6f,afade=t=out:st=%.6f:d=0.2" % (keep, end, max(0.0, keep - 0.2))
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", self.src, "-map", "0:a:0", "-af", fc]
        subprocess.run(cmd + ["-ar", "48000", "-c:a", "pcm_s24le", wav], check=True)

    def mux_audio_args(self, plan, wav):
        """回傳 (額外輸入, 聲音編碼參數)。"""
        pcm = self.out_ext() == ".mov"
        codec = ["-c:a", "pcm_s24le"] if pcm else ["-c:a", "aac", "-b:a", "256k"]
        if plan and (self.info["has_audio"] or plan["audio"] == "outro"):
            return ["-i", wav], ["-map", "1:a:0"] + codec + ["-shortest"]
        if self.info["has_audio"]:
            return ["-i", self.src], ["-map", "1:a:0"] + codec
        return [], []

    def out_ext(self):
        return os.path.splitext(self.cfg["output"].get("path", "out/final.mov"))[1].lower()

    # ───────────────────────── 檢查用 ─────────────────────────
    def stills(self, times, out_dir):
        os.makedirs(out_dir, exist_ok=True)
        paths = []
        for t in times:
            full, tt = self.read_frame(t)
            p = os.path.join(out_dir, "t%05d.jpg" % int(round(t * 100)))
            cv2.imwrite(p, self.compose(full, tt)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
            paths.append(p)
        return paths

    def preview(self, out_path, max_cells=36, cols=6):
        """每句字幕中間挑一格拼成總覽：改完字幕表先看這張，比跑整支快得多。"""
        mids = sorted(set([(c["start"] + c["end"]) / 2 for c in self.cfg["captions"]] + [(v["start"] + v["end"]) / 2 for v in self.cfg["variety"]]))
        if len(mids) > max_cells:
            mids = [mids[int(i * len(mids) / max_cells)] for i in range(max_cells)]
        cells = []
        for t in mids:
            full, tt = self.read_frame(min(t, max(0.0, self.info["duration"] - 0.05)))
            im = cv2.resize(self.compose(full, tt), (270, int(270 * self.H / self.W)), interpolation=cv2.INTER_AREA)[..., ::-1].copy()
            cv2.rectangle(im, (0, 0), (72, 20), (0, 0, 0), -1)
            cv2.putText(im, "%.1f" % t, (3, 15), 0, 0.5, (0, 255, 255), 1)
            cells.append(im)
        while len(cells) % cols:
            cells.append(np.zeros_like(cells[0]))
        rows = [np.concatenate(cells[i:i + cols], 1) for i in range(0, len(cells), cols)]
        cv2.imwrite(out_path, np.concatenate(rows, 0), [cv2.IMWRITE_JPEG_QUALITY, 88])
        return out_path

    # ───────────────────────── 整支輸出 ─────────────────────────
    def render(self, out=None):
        out = self.out_path(out)
        if os.path.exists(out):
            raise SystemExit("成品檔名已存在：%s\n改版請換新檔名（例如 final_v2.mov），不要覆蓋；剪輯軟體會記住舊檔，覆蓋會出現黑畫面。" % out)
        tmp = self.partial(out)
        plan = self.outro_plan()
        total_main = plan["L0"] if plan else self.info["frames"]
        wav = None
        if plan and (self.info["has_audio"] or plan["audio"] == "outro"):
            wav = tempfile.mktemp(suffix=".wav", prefix="autoedit_")
            self.build_audio(wav, plan)
        vf, venc = self.video_args()
        ain, aenc = self.mux_audio_args(plan, wav)
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (self.W, self.H), "-r", self.info["fps_str"], "-i", "-"] + ain
        cmd += ["-map", "0:v:0"] + aenc + ["-vf", vf] + venc + [tmp]
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        p, i, t0 = self.reader(n=total_main), 0, time.time()
        while True:
            b = p.stdout.read(self.FW * self.FH * 3)
            if len(b) < self.FW * self.FH * 3:
                break
            enc.stdin.write(self.compose(np.frombuffer(b, np.uint8).reshape(self.FH, self.FW, 3), i / self.fps).tobytes())
            i += 1
            if i % 300 == 0:
                print("  已完成 %d／%d 格（%.0f%%），約剩 %.0f 秒" % (i, total_main, 100.0 * i / total_main, (time.time() - t0) / i * (total_main - i)), flush=True)
        p.wait()
        if plan:
            o = subprocess.Popen(["ffmpeg", "-v", "error", "-i", plan["path"], "-map", "0:v:0", "-vf",
                                  "fps=%s,scale=%d:%d:force_original_aspect_ratio=decrease:flags=lanczos,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black,format=rgb24" % (self.info["fps_str"], self.W, self.H, self.W, self.H),
                                  "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
            while True:
                b = o.stdout.read(self.W * self.H * 3)
                if len(b) < self.W * self.H * 3:
                    break
                enc.stdin.write(b)
                i += 1
            o.wait()
        enc.stdin.close()
        if enc.wait() != 0:
            raise SystemExit("ffmpeg 編碼失敗（上面有錯誤訊息）")
        if wav and os.path.exists(wav):
            os.remove(wav)
        os.rename(tmp, out)
        print("完成：%s（%d 格，%.1f 秒）" % (out, i, i / self.fps))
        return out

    # ───────────────────────── 只重算一小段 ─────────────────────────
    def patch(self, prev, t0, t1, out=None):
        """只重算 t0～t1 秒的畫面，其餘從上一版逐格複製（ProRes 每格獨立，所以接得起來）。
        聲音、字幕以外的設定不要在 patch 時改動，否則上一版沒重算的地方會跟新設定不一致。"""
        prev = os.path.expanduser(prev)
        codec = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", prev], capture_output=True, text=True).stdout.strip()
        if codec != "prores":
            raise SystemExit("patch 只支援上一版是 ProRes（每格獨立）。H.264 請整支重出。")
        out = self.out_path(out)
        if os.path.exists(out):
            raise SystemExit("成品檔名已存在：%s，請換新檔名。" % out)
        plan = self.outro_plan()
        fd = 1.0 / self.fps
        na, nb = int(t0 * self.fps) - 1, int(t1 * self.fps) + 2
        if plan and nb > plan["L0"]:
            raise SystemExit("patch 範圍不能跨進片尾（片尾從第 %d 格開始，你的範圍到第 %d 格）。" % (plan["L0"], nb))
        na = max(0, na)
        td = tempfile.mkdtemp(prefix="autoedit_patch_")

        def ff(*a):
            subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)

        ff("-i", prev, "-map", "0:v:0", "-c", "copy", "-frames:v", str(na), td + "/a.mov")
        ff("-ss", "%.6f" % (nb * fd + 2e-6), "-i", prev, "-map", "0:v:0", "-c", "copy", "-avoid_negative_ts", "make_zero", td + "/c.mov")
        vf, venc = self.video_args()
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (self.W, self.H), "-r", self.info["fps_str"], "-i", "-",
                                "-vf", vf] + venc + [td + "/b.mov"], stdin=subprocess.PIPE)
        p, i = self.reader(na / self.fps - 0.5 * fd if na else 0.0, nb - na), na
        while True:
            b = p.stdout.read(self.FW * self.FH * 3)
            if len(b) < self.FW * self.FH * 3:
                break
            enc.stdin.write(self.compose(np.frombuffer(b, np.uint8).reshape(self.FH, self.FW, 3), i / self.fps).tobytes())
            i += 1
        p.wait()
        enc.stdin.close()
        if enc.wait() != 0 or i != nb:
            raise SystemExit("重算那段失敗（讀到第 %d 格，應該是 %d）" % (i, nb))
        open(td + "/list.txt", "w").write("".join("file '%s/%s.mov'\n" % (td, n) for n in "abc"))
        tmp = self.partial(out)
        wav = td + "/a.wav"
        pcm = self.out_ext() == ".mov"
        if plan and (self.info["has_audio"] or plan["audio"] == "outro"):
            self.build_audio(wav, plan)
            ain, aargs = ["-i", wav], ["-map", "1:a:0", "-c:a", "copy"]                 # 已經是 pcm，直接放進去
        elif self.info["has_audio"]:
            ain, aargs = ["-i", self.src], ["-map", "1:a:0"] + (["-c:a", "pcm_s24le"] if pcm else ["-c:a", "aac", "-b:a", "256k"])
        else:
            ain, aargs = [], []
        ff("-f", "concat", "-safe", "0", "-i", td + "/list.txt", *ain, "-map", "0:v:0", "-c:v", "copy", *aargs, "-shortest", tmp)

        def count(path):
            return int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip().strip(","))

        def md5(path, n):
            return subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.6f" % ((n - 0.5) * fd), "-i", path, "-map", "0:v:0", "-frames:v", "1", "-f", "md5", "-"], capture_output=True, text=True, check=True).stdout.strip()

        total = count(prev)
        if count(tmp) != total:
            raise SystemExit("接完格數不對（%d，應該是 %d），已保留暫存檔 %s" % (count(tmp), total, tmp))
        pts = [float(v.strip(",")) for v in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", tmp], capture_output=True, text=True).stdout.split()]
        if max(abs(v - k * fd) for k, v in enumerate(pts)) > 0.002:
            raise SystemExit("接完時間戳不連續，已保留暫存檔 %s" % tmp)
        for n in (0, max(0, na - 1), nb, nb + 1, total // 3, total - 1):
            if n < total and md5(tmp, n) != md5(prev, n):
                raise SystemExit("接點或沒改的畫面和上一版不一致（第 %d 格），已保留暫存檔 %s" % (n, tmp))
        os.rename(tmp, out)
        for n in os.listdir(td):
            os.remove(os.path.join(td, n))
        os.rmdir(td)
        print("完成（只重算第 %d～%d 格）：%s" % (na, nb, out))
        return out
