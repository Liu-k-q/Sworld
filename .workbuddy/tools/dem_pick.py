"""在若干候选区域里各挑出最佳的地图窗口，拼成一张对比图供人工裁定。

为什么要有这一步：
  `dem_terrain.py search` 的分数只能**筛掉退化地形**（全崖、全平、碎成一地），
  它没法判断「好不好看、适不适合当营地」。所以最后一步必须眼睛看。
  本脚本把各区域的最佳候选并排渲染出来，一次看完。

为什么要做非极大值抑制：
  滑窗的相邻窗口会高度重叠，前几名常常是同一块地的不同偏移 ——
  并排一看全一样，等于只提供了一个选项。按像素距离抑制后，
  前几名才是**真正不同的地方**。

用法:
    python dem_pick.py            # 用内置的候选区域
    python dem_pick.py --export   # 顺便把总冠军导出成最终高度图
"""

import io
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dem_terrain as D          # noqa: E402

OUT = os.path.join(D.ROOT, ".workbuddy", "tmp", "dem")
PICKS = os.path.join(OUT, "picks")

## 候选区域：都是「缓丘 + 谷地」的大地貌，不是高山。
## 每个区域扫 11 km × 11 km，在里面找 2.56 km 见方的最佳窗口。
REGIONS = [
    ("va_foothills", 38.20, -78.70, "弗吉尼亚山麓"),
    ("pa_allegheny", 41.50, -79.50, "阿勒格尼高原（宾州）"),
    ("wi_driftless", 43.55, -90.90, "无冰碛区（威斯康星）"),
    ("mo_ozarks", 36.70, -92.90, "欧扎克（密苏里）"),
    ("nc_piedmont", 35.95, -79.00, "北卡皮德蒙特"),
]

WIN_KM = 2.56      # 真实窗口边长
GSCALE = 0.1       # 真实米 -> 游戏米（256 m 世界 / 2560 m 真实）
PER_REGION = 3     # 每个区域保留几个候选


def nms(rows, min_px):
    """按像素距离抑制重叠窗口，保留真正不同的候选。"""
    keep = []
    for r in rows:
        x, y = r["px"]
        if all((x - k["px"][0]) ** 2 + (y - k["px"][1]) ** 2 >= min_px ** 2
               for k in keep):
            keep.append(r)
    return keep


def main():
    os.makedirs(PICKS, exist_ok=True)
    picked = []
    for tag, lat, lon, name in REGIONS:
        try:
            rows = D.cmd_search(lat, lon, 11.0, WIN_KM, GSCALE, 40, 512, "_%s" % tag)
        except Exception as e:
            print("  %s 扫描失败: %s %s" % (name, type(e).__name__, str(e)[:60]))
            continue
        if not rows:
            continue
        keep = nms(rows, 30)[:PER_REGION]
        print("  %s -> 抑制后候选 %d 个" % (name, len(keep)))
        for i, r in enumerate(keep):
            picked.append({"region": tag, "region_name": name, "rank": i, **r})

    if not picked:
        print("没有候选")
        return

    picked.sort(key=lambda r: -r["score"])
    print("\n===== 全局排序 =====")
    for i, r in enumerate(picked):
        print("  [%2d] %-14s 得分 %6.1f  (%.5f, %.5f)  平地 %.0f m  起伏 %.0f m  "
              "坡度 %.1f°  陡 %.0f%%"
              % (i, r["region_name"], r["score"], r["lat"], r["lon"], r["flat_m"],
                 r["relief_game"], r["stats"]["slope_mean"], r["stats"]["steep"] * 100))

    # ---- 拼图：每格是山体阴影 + 标注 ----
    def font(s):
        for p in [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"]:
            if os.path.exists(p):
                return ImageFont.truetype(p, s)
        return ImageFont.load_default()

    CELL, PAD, LBL, TITLE = 300, 10, 40, 86
    cols = 5
    rows_n = (len(picked) + cols - 1) // cols
    W = PAD * 2 + cols * (CELL + PAD)
    H = TITLE + PAD * 2 + rows_n * (CELL + LBL + PAD)
    sheet = Image.new("RGB", (W, H), (16, 18, 22))
    dr = ImageDraw.Draw(sheet)
    dr.text((PAD + 6, 16), "真实高程数据 · 候选地图窗口（山体阴影）",
            font=font(30), fill=(240, 244, 250))
    dr.text((PAD + 6, 54),
            "从公有领域 DEM 里滑窗挑出，按客观指标排序；坡度是等比缩放到游戏尺度后的真实值",
            font=font(17), fill=(150, 162, 178))
    f_num, f_txt = font(20), font(15)

    for i, r in enumerate(picked):
        rc, cc = divmod(i, cols)
        x = PAD + cc * (CELL + PAD)
        y = TITLE + PAD + rc * (CELL + LBL + PAD)
        # 重新取这块窗口渲一次阴影图（search 只存了每个区域自己的前几名）
        a, mpp = D.fetch_usgs(r["lat"], r["lon"], WIN_KM, 256)
        p = os.path.join(PICKS, "%02d_%s.png" % (i, r["region"]))
        D.preview(a, p)
        with Image.open(p) as im:
            sheet.paste(im.convert("RGB").resize((CELL, CELL)), (x, y))
        dr.rectangle([x, y, x + CELL - 1, y + CELL - 1], outline=(70, 80, 95))
        dr.text((x + 6, y + 6), "#%d" % i, font=f_num, fill=(255, 220, 120))
        dr.text((x + 4, y + CELL + 4), "%s #%d" % (r["region_name"], r["rank"] + 1),
                font=f_txt, fill=(232, 238, 245))
        dr.text((x + 4, y + CELL + 22),
                "得分%.0f 平地%.0fm 起伏%.0fm 坡%.0f°"
                % (r["score"], r["flat_m"], r["relief_game"], r["stats"]["slope_mean"]),
                font=f_txt, fill=(150, 162, 178))

    out = os.path.join(OUT, "_map_candidates.png")
    sheet.save(out)
    print("\n对比图:", out)
    with io.open(os.path.join(OUT, "picked.json"), "w", encoding="utf-8") as f:
        json.dump(picked, f, ensure_ascii=False, indent=1)
    if "--export" in sys.argv:
        b = picked[0]
        outp = os.path.join(D.ROOT, "assets", "terrain", "heightmap.png")
        os.makedirs(os.path.dirname(outp), exist_ok=True)
        D.cmd_export(b["lat"], b["lon"], WIN_KM, WIN_KM, 257, outp)
        print("冠军窗口已导出:", outp)


if __name__ == "__main__":
    main()
