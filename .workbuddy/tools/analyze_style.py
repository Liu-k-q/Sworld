#!/usr/bin/env python3
"""对候选参考游戏做客观的画面分析，并输出对比板。

比「我觉得 Valheim 更好看」有用的是：
  - 平均明度 / 明度标准差（对比度）
  - 暗部占比 / 亮部占比（画面重心偏暗还是偏亮）
  - 平均饱和度
  - 色相分布（12 个扇区）
  - 8 色主色板

用法: analyze_style.py [游戏slug ...]
"""
import colorsys
import io
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = r"F:\AIproject\myproject\game\Sworld"
REF = os.path.join(ROOT, ".workbuddy", "reference")
SHOTS = os.path.join(REF, "shots")
OUT_JSON = os.path.join(REF, "style_analysis.json")
OUT_IMG = os.path.join(REF, "style_compare.jpg")

# 每个游戏选一张最有代表性的**实际游玩画面**（不是宣传用的低角度英雄镜头）
REP = {"valheim": "02", "lens_island": "01", "dysmantle": "01"}

CN = {"valheim": "Valheim", "lens_island": "Len's Island", "dysmantle": "DYSMANTLE",
      "our_sworld": "本项目当前（Sworld）"}

BG = (18, 20, 24)
PANEL_BG = (34, 38, 45)
FG = (238, 242, 247)
SUB = (146, 158, 174)
ACCENT = (94, 168, 255)


def load_font(size, bold=False):
    for p in ([r"C:\Windows\Fonts\msyhbd.ttc"] if bold else []) + [
            r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def analyze(path):
    with Image.open(path) as im:
        im = im.convert("RGB")
        small = im.resize((320, 180), Image.Resampling.LANCZOS)
        pal_src = im.resize((480, 270), Image.Resampling.LANCZOS)

    px = list(small.getdata())
    n = len(px)

    lum = []
    sat = []
    hue_bins = [0] * 12
    for r, g, b in px:
        h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
        lum.append(l)
        sat.append(s)
        if s > 0.12 and 0.06 < l < 0.94:          # 只统计有颜色的像素
            hue_bins[min(11, int(h * 12))] += 1

    lum_sorted = sorted(lum)
    mean = sum(lum) / n
    var = sum((x - mean) ** 2 for x in lum) / n
    std = var ** 0.5
    p05 = lum_sorted[int(n * 0.05)]
    p95 = lum_sorted[int(n * 0.95)]

    # 主色板：中位切分
    q = pal_src.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = q.getpalette()[:24]
    counts = sorted(q.getcolors(), reverse=True)
    top = []
    for cnt, idx in counts:
        top.append({
            "rgb": palette[idx * 3:idx * 3 + 3],
            "pct": round(cnt / (480 * 270) * 100, 1),
        })

    hue_total = sum(hue_bins) or 1
    return {
        "file": os.path.basename(path),
        "luma_mean": round(mean, 4),
        "luma_std": round(std, 4),
        "luma_p05": round(p05, 4),
        "luma_p95": round(p95, 4),
        "dynamic_range": round(p95 - p05, 4),
        "shadow_ratio": round(sum(1 for x in lum if x < 0.25) / n, 4),
        "highlight_ratio": round(sum(1 for x in lum if x > 0.70) / n, 4),
        "sat_mean": round(sum(sat) / n, 4),
        "hue_hist": [round(b / hue_total, 3) for b in hue_bins],
        "palette": top,
    }


def merge(runs):
    """把同一个游戏的 3 张图汇总成一条统计。"""
    k = len(runs)
    avg = lambda f: round(sum(r[f] for r in runs) / k, 4)
    hue = [round(sum(r["hue_hist"][i] for r in runs) / k, 3) for i in range(12)]
    pal = {}
    for r in runs:
        for p in r["palette"]:
            key = tuple(p["rgb"])
            pal[key] = pal.get(key, 0) + p["pct"]
    top = sorted(({"rgb": list(k2), "pct": round(v / k, 1)} for k2, v in pal.items()),
                 key=lambda d: -d["pct"])[:8]
    return {
        "shots": k,
        "luma_mean": avg("luma_mean"),
        "luma_std": avg("luma_std"),
        "dynamic_range": avg("dynamic_range"),
        "shadow_ratio": avg("shadow_ratio"),
        "highlight_ratio": avg("highlight_ratio"),
        "sat_mean": avg("sat_mean"),
        "hue_hist": hue,
        "palette": top,
    }


def draw_board(games, stats, path):
    PW = 640
    SHOT_H = 360
    PAL_H = 84
    HIST_H = 190
    HDR_H = 76
    GAP = 18
    M = 26

    W = M * 2 + len(games) * PW + (len(games) - 1) * GAP
    H = M * 2 + HDR_H + SHOT_H + PAL_H + HIST_H + 210

    board = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(board)

    f_h = load_font(28, bold=True)
    f_s = load_font(17)
    f_t = load_font(20, bold=True)
    f_n = load_font(17)
    f_m = load_font(15)

    dr.text((M, M), "三种做法的客观差异", font=f_h, fill=FG)
    dr.text((M, M + 38),
            "明度/对比/饱和度取自各游戏 3 张官方截图；色板为 8 色中位切分",
            font=f_s, fill=SUB)

    y0 = M + HDR_H
    for i, g in enumerate(games):
        x = M + i * (PW + GAP)
        st = stats[g]

        dr.text((x, y0 - 34), CN.get(g, g), font=f_t, fill=ACCENT)

        # 1. 代表画面
        rep = REP.get(g, "01")
        src = os.path.join(SHOTS, g, "%s.jpg" % rep)
        if os.path.exists(src):
            with Image.open(src) as im:
                im = im.convert("RGB")
                iw, ih = im.size
                sc = max(PW / iw, SHOT_H / ih)
                im = im.resize((int(iw * sc + .5), int(ih * sc + .5)),
                               Image.Resampling.LANCZOS)
                l = (im.width - PW) // 2
                t = int((im.height - SHOT_H) * 0.45)
                board.paste(im.crop((l, t, l + PW, t + SHOT_H)), (x, y0))

        y = y0 + SHOT_H

        # 2. 主色板
        dr.rectangle([x, y, x + PW, y + PAL_H], fill=PANEL_BG)
        sw = PW / len(st["palette"])
        for j, p in enumerate(st["palette"]):
            r, g2, b = p["rgb"]
            dr.rectangle([x + j * sw, y + 4, x + (j + 1) * sw - 2, y + PAL_H - 26],
                         fill=(r, g2, b))
            txt = "#%02X%02X%02X" % (r, g2, b)
            dr.text((x + j * sw + 3, y + PAL_H - 22), txt, font=f_m,
                    fill=(200, 210, 222))
        y += PAL_H

        # 3. 明度直方图（用色相分布 + 明度指标做成条形）
        dr.rectangle([x, y, x + PW, y + HIST_H], fill=PANEL_BG)
        dr.text((x + 10, y + 8), "色相分布（12 扇区，红→黄→绿→青→蓝→品红）",
                font=f_n, fill=FG)
        hb = st["hue_hist"]
        mx = max(hb) or 1
        bx, by = x + 14, y + 40
        bw = (PW - 28) / 12
        bh = HIST_H - 62
        # 12 个扇区代表色
        sector_colors = [
            (232, 90, 90), (232, 150, 80), (222, 196, 80), (170, 210, 80),
            (96, 200, 120), (80, 200, 176), (80, 180, 220), (96, 140, 232),
            (128, 110, 226), (176, 100, 216), (220, 96, 176), (226, 90, 130)]
        for j, v in enumerate(hb):
            h2 = int(bh * (v / mx))
            dr.rectangle([bx + j * bw, by + bh - h2, bx + (j + 1) * bw - 3, by + bh],
                         fill=sector_colors[j])
            dr.text((bx + j * bw + 2, by + bh + 3), "%d" % round(v * 100),
                    font=f_m, fill=SUB)

        # 4. 数值
        y += HIST_H + 8
        rows = [
            ("平均明度", "%.3f" % st["luma_mean"], st["luma_mean"]),
            ("明度标准差（对比）", "%.3f" % st["luma_std"], st["luma_std"]),
            ("动态范围 p95-p05", "%.3f" % st["dynamic_range"], st["dynamic_range"]),
            ("暗部占比 <0.25", "%.1f%%" % (st["shadow_ratio"] * 100), st["shadow_ratio"]),
            ("亮部占比 >0.70", "%.1f%%" % (st["highlight_ratio"] * 100), st["highlight_ratio"]),
            ("平均饱和度", "%.3f" % st["sat_mean"], st["sat_mean"]),
        ]
        # 三款之间的相对条
        for label, val, raw in rows:
            dr.text((x + 10, y), label, font=f_n, fill=SUB)
            dr.text((x + PW - 96, y), val, font=f_n, fill=FG)
            y += 24

    board.save(path, quality=93)
    print("  写出", os.path.basename(path), "%dx%d" % (W, H))


def main():
    games = sys.argv[1:] or ["valheim", "lens_island", "dysmantle"]
    all_stats, per_shot = {}, {}
    for g in games:
        d = os.path.join(SHOTS, g)
        if not os.path.isdir(d):
            print("  跳过（无截图）", g); continue
        runs = []
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith(".jpg"):
                continue
            runs.append(analyze(os.path.join(d, f)))
        if not runs:
            continue
        per_shot[g] = runs
        all_stats[g] = merge(runs)
        print("  %-14s %d 张汇总完成" % (g, len(runs)))

    json.dump({"merged": all_stats, "per_shot": per_shot},
              io.open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("  写入", OUT_JSON)

    draw_board([g for g in games if g in all_stats], all_stats, OUT_IMG)

    print()
    print("%-14s %8s %8s %8s %8s %8s %8s" %
          ("游戏", "平均明度", "对比", "动态范围", "暗部%", "亮部%", "饱和度"))
    for g in games:
        if g not in all_stats:
            continue
        s = all_stats[g]
        print("%-14s %8.3f %8.3f %8.3f %7.1f%% %7.1f%% %8.3f" %
              (CN.get(g, g), s["luma_mean"], s["luma_std"], s["dynamic_range"],
               s["shadow_ratio"] * 100, s["highlight_ratio"] * 100, s["sat_mean"]))


if __name__ == "__main__":
    main()
