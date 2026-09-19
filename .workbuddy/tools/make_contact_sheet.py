#!/usr/bin/env python3
"""把抓到的参考截图拼成对照表（contact sheet）。

每个面板 = 一张游戏截图 + 编号 + 游戏名 + 「该看什么」。
用户可以直接按编号点单，不需要描述风格。

用法: make_contact_sheet.py
"""
import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = r"F:\AIproject\myproject\game\Sworld"
REF = os.path.join(ROOT, ".workbuddy", "reference")
SHOTS = os.path.join(REF, "shots")
MANIFEST = os.path.join(REF, "manifest.json")

# ---- 版面 ----
COLS = 3
PANEL_W, PANEL_H = 560, 315          # 16:9
LABEL_H = 62
GAP_X, GAP_Y = 16, 22
MARGIN = 26
TITLE_H = 86

BG = (18, 20, 24)
PANEL_BG = (35, 39, 46)
NAME_FG = (238, 242, 247)
NOTE_FG = (150, 162, 178)
ACCENT = (94, 168, 255)
TITLE_FG = (245, 248, 252)
SUB_FG = (140, 154, 172)

# ---- 分表 ----
SHEETS = [
    ("01_同类型同视角_第一梯队",
     "45 度俯视 3D 生存建造 — 和你这个项目最贴近的一批，优先从这里挑",
     ["Valheim", "Len's Island", "Dysmantle",
      "Dinkum", "My Time at Sandrock", "Aloft",
      "Towers of Aghasba", "Wildmender", "Lightyear Frontier",
      "Grounded 2", "Astroneer", "Raft"]),
    ("02_同类型同视角_第二梯队_含植被专项",
     "同为生存建造，或植被/地形处理有专门参考价值",
     ["Outpath", "ASKA", "Bellwright",
      "Smalland", "The Planet Crafter", "Core Keeper",
      "Yonder The Cloud Catcher Chronicles", "Grow Song of the Evertree",
      "Coral Island", "Kynseed", "Necesse"]),
    ("03_剪影_色阶_氛围_学方法",
     "题材和视角不必相同 — 看的是形体语言、色彩分层、明暗控制的手法",
     ["Sable", "Tunic", "Death's Door",
      "Townscaper", "Dorfromantik", "Islets",
      "Cult of the Lamb", "Eastshade", "GRIS",
      "Moonlighter", "Hades II", "Monument Valley"]),
]


def load_font(size, bold=False):
    cands = [
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
    ]
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def slug_of(term):
    return term.lower().replace(" ", "_").replace("'", "").replace(":", "")


def pick_shot(slug):
    d = os.path.join(SHOTS, slug)
    if not os.path.isdir(d):
        return None
    files = sorted(f for f in os.listdir(d) if f.lower().endswith(".jpg"))
    if not files:
        return None
    # 第 1 张常是标题画面/主菜单，第 2 张更常是实际游玩画面；没有第 2 张就退回第 1 张
    return os.path.join(d, files[1] if len(files) > 1 else files[0])


def fit_cover(img, w, h):
    """等比裁切填满 w×h（居中）。"""
    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = max(w, int(iw * scale + 0.5)), max(h, int(ih * scale + 0.5))
    img = img.convert("RGB").resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - w) // 2
    top = int((nh - h) * 0.42)          # 略偏上，避免裁掉地面/天空比例失衡
    return img.crop((left, top, left + w, top + h))


def build_sheet(index, entries, title, subtitle, out_path):
    n = len(entries)
    rows = (n + COLS - 1) // COLS
    W = MARGIN * 2 + COLS * PANEL_W + (COLS - 1) * GAP_X
    H = MARGIN * 2 + TITLE_H + rows * (PANEL_H + LABEL_H) + (rows - 1) * GAP_Y

    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)

    f_title = load_font(34, bold=True)
    f_sub = load_font(19)
    f_name = load_font(23, bold=True)
    f_note = load_font(17)
    f_num = load_font(26, bold=True)

    dr.text((MARGIN, MARGIN + 6), title, font=f_title, fill=TITLE_FG)
    dr.text((MARGIN, MARGIN + 52), subtitle, font=f_sub, fill=SUB_FG)

    y0 = MARGIN + TITLE_H
    for i, e in enumerate(entries):
        r, c = divmod(i, COLS)
        x = MARGIN + c * (PANEL_W + GAP_X)
        y = y0 + r * (PANEL_H + LABEL_H + GAP_Y)

        dr.rectangle([x, y, x + PANEL_W, y + PANEL_H + LABEL_H], fill=PANEL_BG)

        src = pick_shot(slug_of(e["term"]))
        if src and os.path.exists(src):
            try:
                with Image.open(src) as im:
                    sheet.paste(fit_cover(im, PANEL_W, PANEL_H), (x, y))
            except Exception as ex:
                dr.text((x + 12, y + 12), "载入失败 %s" % ex, font=f_note, fill=(255, 120, 120))
        else:
            dr.text((x + 12, y + 12), "缺图", font=f_note, fill=(255, 120, 120))

        # 编号徽章
        bx, by = x + 12, y + 12
        dr.ellipse([bx, by, bx + 44, by + 44], fill=ACCENT)
        num = str(i + 1)
        tw = dr.textlength(num, font=f_num)
        dr.text((bx + 22 - tw / 2, by + 6), num, font=f_num, fill=(10, 14, 20))

        ly = y + PANEL_H + 8
        name = e.get("name") or e["term"]
        dr.text((x + 14, ly), name[:34], font=f_name, fill=NAME_FG)
        dr.text((x + 14, ly + 30), (e.get("why") or "")[:46], font=f_note, fill=NOTE_FG)

    sheet.save(out_path, quality=92)
    print("  写出 %s  (%dx%d, %d 格)" % (os.path.basename(out_path), W, H, n))
    return out_path


def main():
    with io.open(MANIFEST, encoding="utf-8") as f:
        manifest = json.load(f)
    by_term = {m["term"]: m for m in manifest}

    outs = []
    for idx, (fname, subtitle, terms) in enumerate(SHEETS, 1):
        entries = [by_term[t] for t in terms if t in by_term]
        missing = [t for t in terms if t not in by_term]
        if missing:
            print("  ! 未命中:", missing)
        # 同一张表里 term 重复（如 TUNIC 大小写）时只保留第一次
        seen, uniq = set(), []
        for e in entries:
            if e["term"] in seen:
                continue
            seen.add(e["term"])
            uniq.append(e)
        if not uniq:
            print("  跳过空表", fname)
            continue
        out = os.path.join(REF, "sheet_%s.jpg" % fname)
        outs.append(build_sheet(idx, uniq, fname.replace("_", " "), subtitle, out))
    print()
    print("共生成", len(outs), "张对照表 ->", REF)


if __name__ == "__main__":
    main()
