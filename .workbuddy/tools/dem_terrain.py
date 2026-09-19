"""从**公有领域的真实高程数据**取地形高度图，替换程序化噪声。

## 为什么必须换成真实数据
程序化噪声（fbm / 值噪声 / 梯度噪声）能做出「起伏」，但做不出真实地貌的**结构**：
  - 排水网络（支流按分形汇入主河道，越往下越宽）
  - 山脊的分支与鞍部
  - 河谷两侧的阶地与冲积平坝
  - 坡度的统计分布（真实地形绝大部分是缓坡，陡坡只占很小一块）
这些是「一眼看出是设计过的地形」和「一眼看出是数学函数」的分界。
噪声的坡度分布是均匀的、各向同性的，所以看起来「哪儿都一样」。

## 数据源（均为公有领域 / 开放授权）
  1. **USGS 3DEP**（美国，10 米 / 1 米）—— 公有领域。
     通过 ArcGIS REST 的 `exportImage` 按 **bbox + 想要的像素数** 直接取 GeoTIFF，
     采样密度完全可控，是本工具的首选。
  2. **AWS Terrain Tiles / terrarium**（全球，缩放级决定分辨率）
     —— 拼自 SRTM/NED 等，各国条款不同，商用前需逐个核对。
  3. Copernicus DEM GLO-30（全球 30 米，ESA，免费）

## 不靠主观挑地方
`search` 子命令在给定的大范围里**滑窗扫描**，按客观指标给每个候选窗口打分：
起伏幅度、缓坡占比（可建造面积）、坡度分布是否接近真实地形、
是否含河谷（用 D8 流向 + 汇流累积量算出来的真实水系，不是随便挖一条沟）。
输出得分最高的若干个窗口供人工复核。

用法:
    python dem_terrain.py probe  <lat> <lon> [span_km]      # 取一块看统计与预览
    python dem_terrain.py search <lat> <lon> [span_km]      # 滑窗挑最佳窗口
    python dem_terrain.py export <lat> <lon> <span_km> <out_km> <size> <out.png>
"""

import io
import json
import math
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image

CTX = ssl.create_default_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUTDIR = os.path.join(ROOT, ".workbuddy", "tmp", "dem")

USGS = ("https://elevation.nationalmap.gov/arcgis/rest/services/"
        "3DEPElevation/ImageServer/exportImage")
TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def _get(url, timeout=90, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
                return r.read()
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise last


# ---------------------------------------------------------------- 数据源

def fetch_usgs(lat, lon, span_km, size):
    """取一块以 (lat,lon) 为中心的方形区域，重采样到 size×size 像素。

    返回 (elevations[float32, 米], 每像素地面米数)。
    纬度方向 1 度 ≈ 111.32 km，经度方向要乘 cos(lat)。
    """
    half_lat = (span_km / 2.0) / 111.32
    half_lon = (span_km / 2.0) / (111.32 * math.cos(math.radians(lat)))
    bbox = "%.6f,%.6f,%.6f,%.6f" % (lon - half_lon, lat - half_lat,
                                    lon + half_lon, lat + half_lat)
    q = urllib.parse.urlencode({
        "bbox": bbox, "bboxSR": 4326, "imageSR": 4326,
        "size": "%d,%d" % (size, size), "format": "tiff",
        "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation",
        "f": "image",
    })
    raw = _get(USGS + "?" + q)
    img = Image.open(io.BytesIO(raw))
    a = np.asarray(img, dtype=np.float64)
    if a.ndim == 3:
        a = a[..., 0]
    # 3DEP 的 NoData 是一个很大的负数
    a = np.where(a < -1e5, np.nan, a).astype(np.float32)
    m_per_px = (span_km * 1000.0) / size
    return a, m_per_px


def deg2tile(lat, lon, z):
    n = 2.0 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def fetch_terrarium(lat, lon, z, size):
    """全球备用源：terrarium 编码 PNG（elevation = R*256 + G + B/256 - 32768）。"""
    n = int(math.ceil(size / 256.0))
    x0, y0 = deg2tile(lat, lon, z)
    x0 -= n // 2
    y0 -= n // 2
    big = np.zeros((n * 256, n * 256), dtype=np.float32)
    for dy in range(n):
        for dx in range(n):
            raw = _get(TERRARIUM.format(z=z, x=x0 + dx, y=y0 + dy))
            im = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"),
                            dtype=np.float32)
            e = im[..., 0] * 256.0 + im[..., 1] + im[..., 2] / 256.0 - 32768.0
            big[dy * 256:(dy + 1) * 256, dx * 256:(dx + 1) * 256] = e
    c = big.shape[0] // 2
    h = size // 2
    win = big[c - h:c + h, c - h:c + h]
    # Web Mercator 在纬度 lat 处的地面分辨率
    world = 40075016.686 / (2 ** z)
    m_per_px = world / 256.0 * math.cos(math.radians(lat))
    return win.astype(np.float32), m_per_px


# ---------------------------------------------------------------- 地形统计

def stats(a, m_per_px=1.0):
    """一组描述地形「像不像真实地貌」的客观指标。

    ⚠️ `np.gradient` 给的是**每像素**的梯度，必须除以每像素的地面米数才是真实坡度。
       忘了除会把 21.5 米/像素的地形坡度算成 79°（几乎全是悬崖），
       完全失真 —— 这个错不会报任何异常，只会让所有判断反着来。
    """
    v = a[~np.isnan(a)]
    if v.size == 0:
        return None
    gy, gx = np.gradient(a)
    slope = np.degrees(np.arctan(np.hypot(gx, gy) / max(1e-6, m_per_px)))
    flat = float((slope < 5.0).mean())
    mid = float(((slope >= 5.0) & (slope < 20.0)).mean())
    steep = float((slope >= 20.0).mean())
    return {
        "min": float(v.min()), "max": float(v.max()),
        "relief": float(v.max() - v.min()),
        "mean": float(v.mean()), "std": float(v.std()),
        "slope_mean": float(slope.mean()), "slope_p95": float(np.percentile(slope, 95)),
        "flat": flat, "mid": mid, "steep": steep,
    }


def flow_accum(a):
    """D8 流向 + 汇流累积量 —— 真实的水系就是这样从高程数据里算出来的。

    汇流累积量大的格子就是河道。用它来判断窗口里有没有真正的溪谷，
    而不是「我觉得这里应该有水」。
    """
    h = a.copy()
    h[np.isnan(h)] = np.inf
    rows, cols = h.shape
    # 出水口排前面：按高程从高到低处理（降水从高处往低处汇）
    order = np.argsort(h, axis=None)[::-1]
    acc = np.ones_like(h)
    offs = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    r, c = np.unravel_index(order, h.shape)
    for i in range(order.size):
        y, x = r[i], c[i]
        best, by, bx = h[y, x], -1, -1
        for dy, dx in offs:
            ny, nx = y + dy, x + dx
            if 0 <= ny < rows and 0 <= nx < cols and h[ny, nx] < best:
                best, by, bx = h[ny, nx], ny, nx
        if by >= 0:
            acc[by, bx] += acc[y, x]
    return acc


# ---------------------------------------------------------------- 预览

def preview(a, path, title=""):
    v = a.copy()
    lo, hi = np.nanmin(v), np.nanmax(v)
    n = (v - lo) / max(1e-6, hi - lo)
    # 山体阴影：真实地形看阴影一眼就能判断山脊走向
    gy, gx = np.gradient(np.nan_to_num(v, nan=lo))
    az, alt = math.radians(315), math.radians(45)
    sl = np.arctan(np.hypot(gx, gy))
    asp = np.arctan2(-gx, gy)
    shade = (np.sin(alt) * np.cos(sl) +
             np.cos(alt) * np.sin(sl) * np.cos(az - asp))
    shade = np.clip(shade, 0, 1)
    rgb = (np.dstack([n * 0.55 + shade * 0.5] * 3) * 255).astype(np.uint8)
    img = Image.fromarray(rgb).resize((512, 512), Image.NEAREST)
    img.save(path)
    return path


# ---------------------------------------------------------------- 子命令

def cmd_probe(lat, lon, span_km=11.0):
    os.makedirs(OUTDIR, exist_ok=True)
    size = 512
    print("取 (%.3f, %.3f) 周围 %.1f km，%d×%d 像素（地面 %.1f 米/像素）"
          % (lat, lon, span_km, size, size, span_km * 1000 / size))
    a, mpp = fetch_usgs(lat, lon, span_km, size)
    s = stats(a, mpp)
    print(json.dumps(s, indent=2, ensure_ascii=False))
    acc = flow_accum(a)
    rivers = float((acc > 0.002 * acc.max()).mean())
    print("汇流累积量 > 最大值 0.2%% 的格子占比（河道粗估）: %.2f%%" % (rivers * 100))
    p = preview(a, os.path.join(OUTDIR, "probe_%.3f_%.3f.png" % (lat, lon)))
    print("预览(山体阴影):", p)
    return a, mpp, s


def cmd_export(lat, lon, span_km, out_km, size, out_png):
    """取一块真实地貌，**对准其中最大的平地块重新居中**，导出成 Godot 用的高度图。

    为什么要重新居中：
      游戏里玩家在原点出生，需要一块能安家的平地。老做法是把出生点周围
      「人工压平」出一个圆盘 —— 那会在真实地貌上切出一个突兀的环状边界
      （实测就是这样：整张图长成一个火山口）。既然窗口是挑出来的，
      就直接把窗口对准**本来就在那块平地上**，人工压平这一步整个可以去掉。

    编码：RGB 三通道存 16 位（R=高字节 G=低字节）。
      8 位灰度只有 256 级，20 米高度下每级 7.8 厘米，
      与 5° 缓坡每格的坡降（8.7 厘米）同量级，会在缓坡上踩出可见台阶。
    """
    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    # 先取大一圈，留出重新居中的余地。
    # ⚠️ 必须**同时放大像素数**：fetch_usgs 的 size 是输出像素数，
    #    只放大 span 而不放大 size 等于把同样的分辨率摊到更大范围上，
    #    数组还是 size×size，根本没有平移的余地（clip 上界会变成 0）。
    # 倍率取 3：平地块的中心可能落在取景框边上，2 倍时裁剪会把窗口顶回边界，
    # 结果「裁剪后中心」并不是平地块中心（实测残差能到 12° 坡）。
    # 放大像素数（而不是放大 span）可以保持每像素地面米数不变，不牺牲精度。
    MARGIN_F = 3
    big_n = size * MARGIN_F
    a, mpp = fetch_usgs(lat, lon, out_km * MARGIN_F, big_n)
    s = stats(a, mpp)
    gy, gx = np.gradient(a)
    slope = np.degrees(np.arctan(np.hypot(gx, gy) / max(1e-6, mpp)))
    half = size // 2
    win, cx, cy = a, half, half
    try:
        from scipy import ndimage
        from scipy.ndimage import uniform_filter
        lab, n = ndimage.label(slope < 6.0)
        if n:
            sizes = np.bincount(lab.ravel())
            sizes[0] = 0
            big = int(sizes.argmax())
            mask = lab == big
            dist = ndimage.distance_transform_edt(mask)
            # ⚠️ 不用**形心**：不规则形状（C 形、环形、细长条）的形心会落到地块
            #    外面 —— 实测按形心居中后窗口中心还有 5~15° 坡。
            # ⚠️ 也不用「距边界最远点」：那是内切圆意义下的中心，但地块内部本身
            #    可能就是 5.9° 的缓坡，取到的点照样是斜的（实测 11.8°）。
            # 正解：先缩到地块内部（距边界 ≥ 最大距离的 60%），
            #       再在这些点里挑**局部坡度最小**的那个 —— 直接优化「站得住」。
            inner = dist >= 0.6 * dist.max()
            sm = uniform_filter(slope, 5)
            sm = np.where(inner, sm, np.inf)
            cy, cx = (int(v) for v in np.unravel_index(int(sm.argmin()), sm.shape))

            # 两段式：以上一步找到的点为**新中心重新取景**，而不是在原数组里裁剪。
            # ⚠️ 裁剪法有个治不好的毛病：平地块可能贴着取景区边缘，clip 会把窗口
            #    顶回边界，于是「窗口中心」根本不是那块平地（实测残留 11.8° 坡）。
            #    重新取景一次就没有这个问题，而且取景范围不必为了留余地而放大。
            span_full = out_km * MARGIN_F
            plat = lat + (span_full / 2.0) / 111.32 - cy / float(big_n) * span_full / 111.32
            plon = lon - (span_full / 2.0) / (111.32 * math.cos(math.radians(lat))) \
                + cx / float(big_n) * span_full / (111.32 * math.cos(math.radians(lat)))
            print("  最大平地块：%.0f 像素²（≈%.0f×%.0f 米），内部最平点 (%d,%d)，"
                  "局部坡度 %.2f°，重取景于 (%.5f, %.5f)"
                  % (sizes[big], math.sqrt(sizes[big]) * mpp, math.sqrt(sizes[big]) * mpp,
                     cx, cy, float(sm[cy, cx]), plat, plon))
            win, mpp = fetch_usgs(plat, plon, out_km, size)
            wgy, wgx = np.gradient(win)
            cs = float(np.degrees(np.arctan(np.hypot(wgx[half, half],
                                                     wgy[half, half]) / mpp)))
            print("  重取景后中心坡度 %.2f°（应接近 0）；新窗口高程 %.1f ~ %.1f 米"
                  % (cs, float(np.nanmin(win)), float(np.nanmax(win))))
            lat, lon = plat, plon
    except Exception as e:
        print("  ! 平地块居中失败（用原窗口）:", e)

    lo, hi = float(np.nanmin(win)), float(np.nanmax(win))
    center_h = float(win[size // 2, size // 2])
    print("  高程 %.1f ~ %.1f 米（起伏 %.1f），地面 %.2f 米/像素；"
          "窗口中心高程 %.1f 米" % (lo, hi, hi - lo, mpp, center_h))
    print("  坡度：均值 %.1f° / 95 分位 %.1f°；缓坡(<5°) %.0f%% 陡坡(>20°) %.1f%%"
          % (s["slope_mean"], s["slope_p95"], s["flat"] * 100, s["steep"] * 100))

    t = np.clip((win - lo) / max(1e-6, hi - lo), 0.0, 1.0)
    u16 = np.round(t * 65535.0).astype(np.uint16)
    rgb = np.dstack([(u16 >> 8).astype(np.uint8),
                     (u16 & 0xFF).astype(np.uint8),
                     np.zeros_like(u16, dtype=np.uint8)])
    Image.fromarray(rgb, mode="RGB").save(out_png)
    meta = {"lat": lat, "lon": lon, "span_km": out_km, "size": size,
            "elev_min_m": lo, "elev_max_m": hi, "relief_m": hi - lo,
            "center_elev_m": center_h, "m_per_px": mpp, "stats": s,
            "encoding": "RGB8, height = min + (R*256+G)/65535 * (max-min)",
            "source": "USGS 3DEP (public domain) via ArcGIS exportImage"}
    with io.open(out_png + ".json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("  写出", out_png, "与", out_png + ".json")
    preview(win, out_png.replace(".png", "_hillshade.png"))
    return meta


def largest_flat_patch(slope, thr=8.0):
    """最大的连通缓坡块（像素数）。

    这是「能不能安家」的硬指标：地图整体平不平不重要，
    重要的是**有没有一整块连续的平地**可以放营地。
    用连通域而不是取 flat 占比 —— 占比高但碎成一片片是没用的。

    ⚠️ 别自己写 BFS：滑窗扫描要对几百个窗口各算一次，
       纯 Python 的逐像素洪水填充会把整体耗时推到分钟级。
       `scipy.ndimage.label` 是 C 实现，同一件事快两个数量级。
    """
    from scipy import ndimage
    lab, n = ndimage.label(slope < thr)
    if n == 0:
        return 0
    return int(np.bincount(lab.ravel())[1:].max())


def score_window(a, m_per_px, win_km, gscale):
    """给一个候选窗口打分（只用便宜指标，水系留到精算阶段）。"""
    s = stats(a, m_per_px)
    if s is None:
        return None
    gy, gx = np.gradient(a)
    slope = np.degrees(np.arctan(np.hypot(gx, gy) / max(1e-6, m_per_px)))
    flat_px = largest_flat_patch(slope, 8.0)
    game_flat_m = math.sqrt(flat_px) * m_per_px * gscale   # 折算成游戏米的边长
    relief_game = s["relief"] * gscale

    sc = 0.0
    detail = []
    # 1) 坡度要「有起伏但不陡」
    if 3.5 <= s["slope_mean"] <= 11.0:
        sc += 30
        detail.append("坡度合适 %.1f°" % s["slope_mean"])
    else:
        sc -= abs(s["slope_mean"] - 7.0) * 4
        detail.append("坡度 %.1f° 偏离" % s["slope_mean"])
    # 2) 陡坡不能多
    if s["steep"] <= 0.15:
        sc += 20
        detail.append("陡坡少 %.0f%%" % (s["steep"] * 100))
    else:
        sc -= s["steep"] * 80
        detail.append("陡坡多 %.0f%%" % (s["steep"] * 100))
    # 3) 要有一整块连续平地安家（≥40 游戏米见方）
    if game_flat_m >= 40.0:
        sc += 30
        detail.append("有连续平地 %.0f m" % game_flat_m)
    else:
        sc -= (40.0 - game_flat_m) * 1.2
        detail.append("平地块仅 %.0f m" % game_flat_m)
    # 4) 起伏要有内容但不能太夸张
    if 18.0 <= relief_game <= 55.0:
        sc += 15
        detail.append("起伏 %.0f m" % relief_game)
    else:
        sc -= abs(relief_game - 32.0) * 0.5
        detail.append("起伏 %.0f m 偏离" % relief_game)
    return {"score": round(sc, 1), "flat_m": round(game_flat_m, 1),
            "relief_game": round(relief_game, 1), "stats": s,
            "why": "；".join(detail)}


def cmd_search(lat, lon, span_km=11.0, win_km=2.56, gscale=0.1, top=5,
               res=512, out_prefix=""):
    """在大范围里滑窗扫描，按客观指标挑出最适合当游戏地图的窗口。"""
    os.makedirs(OUTDIR, exist_ok=True)
    a, mpp = fetch_usgs(lat, lon, span_km, res)
    w = max(8, int(round(win_km * 1000.0 / mpp)))
    step = max(4, w // 6)
    print("扫描 (%.3f, %.3f) 周围 %.1f km：%d×%d 像素 @ %.1f 米/像素"
          % (lat, lon, span_km, res, res, mpp))
    print("窗口 %d km = %d 像素，步长 %d，缩放 %.3f（等比，坡度不变）"
          % (win_km, w, step, gscale))
    # ⚠️ 这里必须用**角度**做换算。曾经把「半跨度的公里数」直接加到纬度上，
    #    于是报出来的中心点飘到了 700 公里外（43.55 → 49.00）而毫无提示 ——
    #    分数是对的，只有坐标是错的，这种错最难发现。
    half_lat = (span_km / 2.0) / 111.32
    half_lon = (span_km / 2.0) / (111.32 * math.cos(math.radians(lat)))
    lat_per_px = span_km / res / 111.32
    lon_per_px = span_km / res / (111.32 * math.cos(math.radians(lat)))
    rows = []
    for y in range(0, res - w + 1, step):
        for x in range(0, res - w + 1, step):
            sub = a[y:y + w, x:x + w]
            if np.isnan(sub).mean() > 0.02:
                continue
            r = score_window(sub, mpp, win_km, gscale)
            if r is None:
                continue
            # 窗口中心的经纬度：从左上角往右下推。
            # 行号 y 增大 = 往南，所以纬度是减；列号 x 增大 = 往东，经度是加。
            clat = lat + half_lat - (y + w / 2.0) * lat_per_px
            clon = lon - half_lon + (x + w / 2.0) * lon_per_px
            r.update({"lat": round(clat, 5), "lon": round(clon, 5),
                      "px": [x, y], "local_relief": round(r["stats"]["relief"], 1)})
            rows.append(r)
    rows.sort(key=lambda r: -r["score"])
    # 只对前 20 名精算水系 —— 汇流累积是逐格迭代，成本比其它指标高一个量级，
    # 对几百个窗口全算纯属浪费（而且低分窗口本来就要被丢掉）。
    print("\n对前 20 名精算汇流累积量（真实水系）…")
    for r in rows[:20]:
        x, y = r["px"]
        sub = a[y:y + w, x:x + w]
        acc = flow_accum(sub)
        rr = float(acc.max() / max(1.0, acc.sum()))
        r["river_ratio"] = round(rr, 4)
        if rr > 0.02:
            r["score"] = round(r["score"] + 12, 1)
            r["why"] += "；有溪谷"
    rows.sort(key=lambda r: -r["score"])

    print("\n共评 %d 个窗口，前 %d：" % (len(rows), top))
    for i, r in enumerate(rows[:top]):
        print("  #%d  得分 %6.1f  (%.5f, %.5f)  平地块 %.0f m  起伏 %.0f m  "
              "真实起伏 %.0f m  溪谷 %.3f"
              % (i + 1, r["score"], r["lat"], r["lon"], r["flat_m"],
                 r["relief_game"], r["local_relief"], r.get("river_ratio", 0)))
        print("        %s" % r["why"])
    if rows:
        with io.open(os.path.join(OUTDIR, "search%s.json" % out_prefix), "w",
                     encoding="utf-8") as f:
            json.dump(rows[:30], f, ensure_ascii=False, indent=1)
        # 前几名都出山体阴影预览 —— 分数只是筛掉退化地形（全崖/全平），
        # 最终好不好看必须眼睛看，不能只看分数。
        for i, r in enumerate(rows[:6]):
            x, y = r["px"]
            preview(a[y:y + w, x:x + w],
                    os.path.join(OUTDIR, "cand%s_%d.png" % (out_prefix, i)),
                    "cand%d" % i)
        print("\n山体阴影预览（前 6）: %s/cand%s_*.png" % (OUTDIR, out_prefix))
    return rows


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if c == "probe":
        cmd_probe(float(sys.argv[2]), float(sys.argv[3]),
                  float(sys.argv[4]) if len(sys.argv) > 4 else 11.0)
    elif c == "search":
        cmd_search(float(sys.argv[2]), float(sys.argv[3]),
                   float(sys.argv[4]) if len(sys.argv) > 4 else 11.0,
                   float(sys.argv[5]) if len(sys.argv) > 5 else 2.56,
                   float(sys.argv[6]) if len(sys.argv) > 6 else 0.1,
                   int(sys.argv[7]) if len(sys.argv) > 7 else 5)
    elif c == "export":
        cmd_export(float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]),
                   float(sys.argv[5]), int(sys.argv[6]), sys.argv[7])
    else:
        print(__doc__)
