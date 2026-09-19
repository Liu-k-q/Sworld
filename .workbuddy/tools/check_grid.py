"""检测画面里有没有周期性的网格（格线 / 棋盘格）。

为什么需要它：
    「网格消除了没有」不能靠肉眼判断。截图缩小、显示器加持下，
    很淡的格线会被忽略，而它在大屏上仍然干扰观感。
    所以把「相位折叠」做成可量化的判据：

    1. 取亮度图在某个方向上的相邻差分 -> 得到每条「缝隙」的强度序列；
    2. 沿该方向按候选周期 P 折叠求均值；
    3. 若存在周期为 P 的格线，被格线命中的那些相位箱会显著高于平均。

    得分 = (最高箱 - 平均箱) / 平均箱。
    无周期结构时各箱接近，得分趋近 0；有格线时得分明显抬升。

用法:
    python check_grid.py <图片路径> [--box x0,y0,x1,y1] [--ppm-x 63.5] [--ppm-y 44.9]

    ppm = 每米多少像素（水平 / 垂直）。45 度俯视下垂直方向被 cos(pitch) 压缩，
    所以两个方向的 ppm 不同。给了 ppm 才会额外对「1 米」这个具体周期下判决。
"""

import argparse
import statistics
import sys

try:
    from PIL import Image
except ImportError:
    print("需要 Pillow")
    sys.exit(1)


def gray_bytes(im):
    """返回 (bytes, w, h)。用 PIL 的 C 实现转灰度，避免 Python 逐像素循环。"""
    g = im.convert("L")
    return g.tobytes(), g.width, g.height


def diff_seq(buf, w, h, axis):
    """axis=0: 竖直格线 -> 沿 x 差分，对 y 求均值（长度 w-1）
       axis=1: 水平格线 -> 沿 y 差分，对 x 求均值（长度 h-1）"""
    out = []
    if axis == 0:
        for x in range(w - 1):
            s = 0
            i = x
            for _ in range(h):
                s += abs(buf[i + 1] - buf[i])
                i += w
            out.append(s / h)
    else:
        row = w
        for y in range(h - 1):
            base = y * w
            nxt = base + w
            s = 0
            for x in range(row):
                s += abs(buf[nxt + x] - buf[base + x])
            out.append(s / row)
    return out


def fold_score(seq, period):
    """按周期折叠，返回 (得分, 峰值相位)。

    ⚠️ 统计量必须用**箱内中位数**，不能用箱内均值。
    |梯度| 序列是重尾分布：石子、草叶、阴影边缘会在个别位置产生很高的尖峰。
    只要用均值，随便什么周期折叠后总会有某个相位箱「捡到」几根尖峰，
    得分就被抬到 1.5 以上 —— 修复后仍被误报成「有格线」。
    中位数对这些尖峰不敏感，而真实格线会让整条相位箱的数值系统性抬高，
    两者一对比就能分开。
    """
    p = max(2, int(round(period)))
    bins = [[] for _ in range(p)]
    for i, v in enumerate(seq):
        bins[i % p].append(v)
    meds = [statistics.median(b) for b in bins if b]
    if not meds:
        return 0.0, 0
    ref = statistics.median(meds)
    if ref <= 1e-9:
        return 0.0, 0
    hi = max(range(len(meds)), key=lambda i: meds[i])
    return (meds[hi] - ref) / ref, hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--box", default=None, help="x0,y0,x1,y1 只分析这一块")
    ap.add_argument("--ppm-x", type=float, default=None)
    ap.add_argument("--ppm-y", type=float, default=None)
    ap.add_argument("--label", default="")
    args = ap.parse_args()

    im = Image.open(args.image).convert("RGB")
    if args.box:
        x0, y0, x1, y1 = [int(v) for v in args.box.split(",")]
        im = im.crop((x0, y0, x1, y1))
    buf, w, h = gray_bytes(im)
    name = args.image.replace("\\", "/").split("/")[-1]
    print("== %s %s  区域 %dx%d" % (name, args.label, w, h))

    seq_x = diff_seq(buf, w, h, 0)
    seq_y = diff_seq(buf, w, h, 1)

    # ⚠️ 周期必须显著小于信号长度，否则每箱只有两三个样本 ——
    # 那点随机波动就能折叠出很高的「得分」，全是伪峰。
    # 实测未加这个约束时，一根平缓的明暗渐变会被报成「513 px 的格线，得分 2.2」；
    # 约束放到 8 之后，仍有「193 px、得分 0.83」这种假阳性（8.3 样本/箱）。
    # 16 是实测下来既不会误报、又不至于把 1 米格线排除掉的位置。
    MIN_SAMPLES_PER_BIN = 16

    def candidates(n):
        return [p for p in range(4, max(8, n // MIN_SAMPLES_PER_BIN))]

    best_x = max(((fold_score(seq_x, p)[0], p) for p in candidates(w)), key=lambda t: t[0])
    best_y = max(((fold_score(seq_y, p)[0], p) for p in candidates(h)), key=lambda t: t[0])

    def fmt(best, ppm, axis_name):
        sc, p = best
        s = "  %s 最佳周期 %3d px  得分 %.3f" % (axis_name, p, sc)
        if ppm:
            s += "  ≈ %.2f 米" % (p / ppm)
        return s

    print(fmt(best_x, args.ppm_x, "竖直格线"))
    print(fmt(best_y, args.ppm_y, "水平格线"))

    targeted = []
    if args.ppm_x:
        sc, _ = fold_score(seq_x, args.ppm_x)
        targeted.append(sc)
        print("  指定周期 %.1f px（= 1 米 竖直）得分 %.3f" % (args.ppm_x, sc))
    if args.ppm_y:
        sc, _ = fold_score(seq_y, args.ppm_y)
        targeted.append(sc)
        print("  指定周期 %.1f px（= 1 米 水平）得分 %.3f" % (args.ppm_y, sc))

    # ⚠️ 判定要看**定向**得分，不能看「全周期扫描的最大值」。
    # 扫描要在几百个周期里取最大，本身就有多重比较偏差，随便什么图都能扫出
    # 一个 0.3~0.8 的峰（校准：纯噪声合成图扫描峰值 0.315，定向只有 0.18）。
    # 只有定向测试是无偏的：它事先假定「就是 1 米这一档」，只报这一个数。
    if targeted:
        peak = max(targeted)
        basis = "定向（1 米）"
    else:
        peak = max(best_x[0], best_y[0])
        basis = "全周期扫描"
    verdict = ("存在明显周期网格" if peak > 0.25
               else "周期结构很弱（可接受）" if peak > 0.12
               else "看不到周期网格")
    print("  => %s峰值 %.3f  %s" % (basis, peak, verdict))


if __name__ == "__main__":
    main()
