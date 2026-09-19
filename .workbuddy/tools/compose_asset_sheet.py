"""给 Godot 渲染出的素材对比图加标题栏、来源色例与**名称图例**。

分工：
  Godot（scripts/tools/asset_compare.gd）负责摆模型、打光、把**编号**投影到模型头上。
  本脚本负责所有说明性文字 —— 标题、来源统计、以及图下方按列排开的名称图例。
  这么分是因为在 3D 场景里排长文本必然和模型/相邻标签打架，
  而用 PIL 排版可以精确控制字号、列宽和换行；改文案也不用重跑渲染。

用法:
    python compose_asset_sheet.py
"""

import io
import json
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = r"F:\AIproject\myproject\game\Sworld"
USER = os.path.join(os.environ["APPDATA"], "Godot", "app_userdata", "Sworld")
OUT_DIR = os.path.join(ROOT, "docs", "screenshots")

# 与 scripts/tools/asset_compare.gd 的 TAG_COLORS 保持一致
TAG_COLORS = {
    "own": (158, 179, 204),
    "kn": (107, 217, 140),
    "kmed": (255, 199, 82),
    "kcity": (255, 140, 199),
    "kproto": (179, 140, 255),
    "qtsurv": (89, 204, 255),
    "qtnat": (140, 242, 217),
}
TAG_LABEL = {
    "own": "自建（基线）",
    "kn": "Kenney Nature（现用）",
    "kmed": "KayKit 中世纪",
    "kcity": "KayKit 城市建造件",
    "kproto": "KayKit 原型件",
    "qtsurv": "Quaternius 生存包",
    "qtnat": "Quaternius 自然包",
}

SHEETS = [
    ("A_buildings", "A · 建筑与建造件",
     "M2 家园建造的核心。0 号是我们现在的地基件，其余全是候选。"),
    ("B_survival", "B · 生存道具",
     "篝火、帐篷、工具、容器。这批决定「采集与制作」有没有东西可摆。"),
    ("C_nature", "C · 自然植被",
     "0~3 自建、4~8 现用 Kenney、9~15 KayKit、16~27 Quaternius。决定要不要换掉现在的树。"),
]

BG = (16, 18, 22)
FG = (238, 242, 247)
SUB = (150, 162, 178)
BAND = (26, 30, 37)
DIM = (188, 198, 212)

HEAD = 104
LEG_COLS = 4
LEG_ROW = 25


def font(size, bold=False):
    for p in ([r"C:\Windows\Fonts\msyhbd.ttc"] if bold else []) + \
             [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def load_manifest(key):
    p = os.path.join(USER, "cmp_%s.json" % key)
    if not os.path.exists(p):
        return None
    with io.open(p, encoding="utf-8") as f:
        return json.load(f)


def compose(key, title, subtitle):
    src = os.path.join(USER, "cmp_%s.png" % key)
    doc = load_manifest(key)
    if not os.path.exists(src) or doc is None:
        print("  ! 缺渲染图或清单:", key)
        return None

    with Image.open(src) as im:
        shot = im.convert("RGB")

    items = doc["items"]
    counts = {}
    for it in items:
        counts[it["tag"]] = counts.get(it["tag"], 0) + 1
    order = [t for t in TAG_LABEL if t in counts]

    leg_rows = (len(items) + LEG_COLS - 1) // LEG_COLS
    # 底部说明文字占 22+ 像素，图例区必须多留一截，
    # 否则最后一排名称会被压在说明文字上（实测踩过）。
    LEG_H = leg_rows * LEG_ROW + 78

    W = shot.width
    H = HEAD + shot.height + LEG_H

    sheet = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(sheet)

    f_title = font(34, bold=True)
    f_sub = font(18)
    f_leg = font(19, bold=True)
    f_item = font(18)
    f_foot = font(17)

    dr.text((30, 20), title, font=f_title, fill=FG)
    dr.text((30, 62), subtitle, font=f_sub, fill=SUB)

    # 右上角：来源色例（色点 + 名称 + 格数）
    tw = dr.textlength("共 %d 格" % len(items), font=f_leg)
    dr.text((W - 30 - tw, 24), "共 %d 格" % len(items), font=f_leg, fill=SUB)
    x = W - 30
    for t in reversed(order):
        txt = "%s ×%d" % (TAG_LABEL[t], counts[t])
        t_w = dr.textlength(txt, font=f_leg)
        x -= t_w
        dr.text((x, 58), txt, font=f_leg, fill=TAG_COLORS[t])
        x -= 14
        dr.ellipse([x - 15, 62, x, 77], fill=TAG_COLORS[t])
        x -= 12

    sheet.paste(shot, (0, HEAD))

    # 名称图例：按列排，每项「编号 名称」用来源色
    dr.rectangle([0, HEAD + shot.height, W, H], fill=BAND)
    col_w = (W - 60) // LEG_COLS
    for i, it in enumerate(items):
        c, r = divmod(i, leg_rows)
        lx = 30 + c * col_w
        ly = HEAD + shot.height + 34 + r * LEG_ROW
        col = TAG_COLORS.get(it["tag"], FG)
        num = "%2d" % it["i"]
        dr.text((lx, ly), num, font=f_item, fill=col)
        dr.text((lx + 30, ly), it["name"][:26], font=f_item, fill=DIM)

    dr.text((30, H - 22),
            "所有模型已按最大边长归一化到同一尺寸 —— 此图用于比风格，不能判断真实大小；"
            "模型取自各自素材包，未做任何换色。",
            font=f_foot, fill=SUB)

    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, "assets_%s.png" % key)
    sheet.save(out, quality=95)
    print("  写出 %s  (%dx%d, %d 格)" % (os.path.basename(out), W, H, len(items)))
    return out


def main():
    outs = []
    for key, title, sub in SHEETS:
        r = compose(key, title, sub)
        if r:
            outs.append(r)
    print("\n共 %d 张 -> %s" % (len(outs), OUT_DIR))


if __name__ == "__main__":
    main()
