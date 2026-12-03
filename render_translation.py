"""第2步：读取 OCR JSON（已填好 en 字段），抹掉中文并原位写入英文。
用法: python render_translation.py <json路径> <输出图片路径>

block 可选字段:
  en         英文译文（为空则该块不处理）
  erase      true = 只抹掉不写字（en 为空时也抹掉）
  align      left / center / auto（默认 auto：框中心接近图片中线则居中，否则左对齐）
  max_w      英文最大宽度 px（默认：left = 框宽*1.35，center = 框宽*1.6，均不超出图片边距）
  max_right  左对齐时允许延伸到的最右 x（优先于 max_w）
  group      同组的块统一字号（取最小）
  bold       true/false（默认：字高 >= 36px 用粗体）
"""
import json
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_REGULAR = r"C:\Windows\Fonts\arial.ttf"
FONT_BOLD = r"C:\Windows\Fonts\arialbd.ttf"
# 写中文（英译中）用微软雅黑
FONTS = {"en": (FONT_REGULAR, FONT_BOLD),
         "zh": (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc")}
MARGIN = 12


def estimate_colors(img, box):
    x1, y1, x2, y2 = box
    region = img[y1:y2, x1:x2].astype(np.int32)
    roi = region.reshape(-1, 3)
    border = np.concatenate([region[0], region[-1], region[:, 0], region[:, -1]])
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(roi - bg, axis=1)
    thr = max(40, np.percentile(dist, 70))
    text_px = roi[dist >= thr]
    if len(text_px) > 20:
        # 只取笔画中心（离背景色最远的那部分像素），避免边缘抗锯齿把颜色冲淡
        d2 = np.linalg.norm(text_px - bg, axis=1)
        text_px = text_px[d2 >= np.percentile(d2, 60)]
    fg = np.median(text_px, axis=0) if len(text_px) else (255 - bg)
    return bg, fg, thr


def build_mask(img, box, bg, thr, pad=4):
    """大字（标题常带描边/阴影）用更低阈值、更大范围，避免残留浅色笔画。"""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    big = (y2 - y1) >= 36
    pad = pad * 3 if big else pad
    x1, y1 = max(0, x1 - pad), max(0, y1 - pad)
    x2, y2 = min(w, x2 + pad), min(h, y2 + pad)
    region = img[y1:y2, x1:x2].astype(np.int32)
    dist = np.linalg.norm(region - bg, axis=2)
    m = (dist >= thr * (0.25 if big else 0.6)).astype(np.uint8) * 255
    m = cv2.dilate(m, np.ones((5, 5), np.uint8), iterations=4 if big else 2)
    mask = np.zeros((h, w), np.uint8)
    mask[y1:y2, x1:x2] = m
    return mask


def font_path(bold, lang="en"):
    return FONTS.get(lang, FONTS["en"])[1 if bold else 0]


def fit_font(text, max_w, max_h, bold, lang="en"):
    path = font_path(bold, lang)
    # 英文小写字母比中文矮，同样框高要给大一点的字号；中文字本身撑满框
    size = int(max_h * (1.3 if lang == "en" else 1.15))
    while size > 8:
        font = ImageFont.truetype(path, size)
        l, t, r, b = font.getbbox(text)
        if r - l <= max_w and b - t <= max_h * (1.12 if lang == "en" else 1.02):
            return font
        size -= 1
    return ImageFont.truetype(path, 8)


def read_image(path):
    """支持中文路径读取（cv2.imread 在 Windows 中文路径下可能失败）。"""
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def auto_groups(blocks, tol=0.18):
    """没有手动指定 group 时，按字高相近（±18%）自动分组，让同级标题/说明字号一致。"""
    # 只把「字高相近 且 位置相邻（上下间距 < 3 倍字高）」的块归为一组，
    # 避免顶部标题和底部说明因为字高接近被强行统一成最小字号
    todo = [b for b in blocks if b.get("en") and "group" not in b]
    parent = list(range(len(todo)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(todo):
        ha = a["box"][3] - a["box"][1]
        for j in range(i + 1, len(todo)):
            c = todo[j]
            hc = c["box"][3] - c["box"][1]
            if max(ha, hc) > min(ha, hc) * (1 + tol):
                continue
            gap = max(a["box"][1], c["box"][1]) - min(a["box"][3], c["box"][3])
            if gap < 3 * max(ha, hc):
                parent[find(i)] = find(j)
    for i, b in enumerate(todo):
        b["group"] = f"auto{find(i)}"


def find_container(img, box, pad=6):
    """从文字框左右两侧沿 上/中/下 三行向外扫描，遇到明显的颜色变化（色条边缘、商品、
    别的文字）就停，得到文字可以占用的左右范围 (left, right)。渐变背景用滑动参考色容忍。"""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    rows = sorted({min(h - 1, max(0, y)) for y in (y1 + 2, (y1 + y2) // 2, y2 - 2)})
    left, right = 0, w - 1
    for y in rows:
        line = img[y].astype(np.float32)
        for direction, start, stop in ((-1, x1 - pad, -1), (1, x2 + pad, w)):
            if not (0 <= start < w):
                continue
            ref = line[start].copy()
            x = start
            while x != stop:
                if np.linalg.norm(line[x] - ref) > 30:
                    break
                ref = ref * 0.9 + line[x] * 0.1
                x += direction
            edge = x - direction
            if direction < 0:
                left = max(left, edge)
            else:
                right = min(right, edge)
    return left, right


def resolve_layout(b, W, width_scale=1.35):
    x1, y1, x2, y2 = b["box"]
    bw = x2 - x1
    cx = (x1 + x2) / 2
    cl, cr = b.get("_container", (0, W - 1))
    align = b.get("align", "auto")
    if align == "auto":
        if b.get("_left_col"):   # 和别的行左边对齐（同一列排版）→ 保持左对齐
            align = "left"
        else:
            align = "center" if abs(cx - W / 2) < W * 0.05 else "left"
    if align == "center":
        room = min(cx - max(cl, MARGIN), min(cr, W - MARGIN) - cx) - MARGIN / 2
        if "max_w" in b:
            max_w = min(b["max_w"], 2 * (min(cx, W - cx) - MARGIN))
        else:
            max_w = max(bw, 2 * room)
    else:
        if "max_right" in b:
            max_w = b["max_right"] - x1
        elif "max_w" in b:
            max_w = b["max_w"]
        else:
            # 一直延伸到右侧遇到障碍为止，但不小于原中文宽度 × 倍数和原宽度中较小者
            max_w = max(min(cr, W - MARGIN) - MARGIN / 2 - x1, bw * min(width_scale, 1.0))
        max_w = min(max_w, W - MARGIN - x1)
        # 同一行右侧还有别的文字：最多写到它前面（框重叠时取两者中点）
        if "_next_x" in b:
            nx = b["_next_x"]
            limit = nx - MARGIN / 2 if nx > x2 else (x2 + nx) / 2
            max_w = min(max_w, max(limit - x1, 20))
    return align, max_w


def merge_row_neighbors(blocks):
    """同一行、几乎挨在一起（间距 < 半个字高，或 OCR 框重叠）的块合并成一行来写，
    英文变长后不会互相压住。只影响写字，抹除仍按原始框。"""
    out = []
    for b in sorted(blocks, key=lambda b: (b["box"][1], b["box"][0])):
        x1, y1, x2, y2 = b["box"]
        h = y2 - y1
        prev = out[-1] if out else None
        if (prev is not None and not b.get("max_w") and not prev.get("max_w")
                and min(y2, prev["box"][3]) - max(y1, prev["box"][1]) > 0.5 * h
                and x1 - prev["box"][2] < 0.5 * h and x1 > prev["box"][0]):
            px1, py1, px2, py2 = prev["box"]
            merged = dict(prev)
            merged["box"] = [px1, min(py1, y1), max(px2, x2), max(py2, y2)]
            merged["en"] = prev["en"] + "   " + b["en"]
            merged["align"] = "center"
            merged["_merged"] = True
            out[-1] = merged
        else:
            out.append(b)
    return out


def mark_neighbors(blocks):
    """记录每个块同一行右侧最近的文字块起点 _next_x。"""
    for a in blocks:
        ax1, ay1, ax2, ay2 = a["box"]
        cand = [c["box"][0] for c in blocks if c is not a
                and c["box"][0] > ax1 + (ax2 - ax1) / 2
                and min(ay2, c["box"][3]) - max(ay1, c["box"][1]) > 0.5 * (ay2 - ay1)]
        if cand:
            a["_next_x"] = min(cand)


def main(json_path, out_path):
    data = json.load(open(json_path, encoding="utf-8"))
    render(data, out_path)


def render(data, out_path, width_scale=1.35, auto_group=False, lang="en"):
    """data = {"image": 原图路径, "blocks": [...]}；把结果存到 out_path，并返回 PIL 图片。
    block["en"] 是要写上去的译文（字段名沿用 en；英译中时里面是中文）；lang = 译文语言 en / zh。"""
    img = read_image(data["image"])
    H, W = img.shape[:2]
    if auto_group:
        auto_groups(data["blocks"])
    todo = [b for b in data["blocks"] if b.get("en") or b.get("erase")]

    full_mask = np.zeros((H, W), np.uint8)
    for b in todo:
        bg, fg, thr = estimate_colors(img, b["box"])
        b["_fg"] = tuple(int(c) for c in fg[::-1])
        b["_container"] = find_container(img, b["box"])
        full_mask |= build_mask(img, b["box"], bg, thr)
    clean = cv2.inpaint(img, full_mask, 7, cv2.INPAINT_TELEA)

    blocks = merge_row_neighbors([b for b in todo if b.get("en")])
    mark_neighbors(blocks)
    for b in blocks:  # 左边缘和其他块对齐（±1.5% 图宽）的，视为左对齐的一列
        b["_left_col"] = any(o is not b and abs(o["box"][0] - b["box"][0]) < W * 0.015
                             and abs((o["box"][0] + o["box"][2]) - (b["box"][0] + b["box"][2])) > W * 0.03
                             for o in blocks)
    for b in blocks:
        x1, y1, x2, y2 = b["box"]
        bh = y2 - y1
        b["_align"], max_w = resolve_layout(b, W, width_scale)
        b["_bold"] = b.get("bold", bh >= 36)
        b["_font"] = fit_font(b["en"], max_w, bh, b["_bold"], lang)
    groups = {}
    for b in blocks:
        if "group" in b:
            groups.setdefault(b["group"], []).append(b)
    for members in groups.values():
        size = min(m["_font"].size for m in members)
        for m in members:
            m["_font"] = ImageFont.truetype(font_path(m["_bold"], lang), size)

    pil = Image.fromarray(cv2.cvtColor(clean, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil)
    for b in blocks:
        x1, y1, x2, y2 = b["box"]
        bw, bh = x2 - x1, y2 - y1
        font = b["_font"]
        l, t, r, bt = font.getbbox(b["en"])
        tw, th = r - l, bt - t
        x = x1 + (bw - tw) / 2 - l if b["_align"] == "center" else x1 - l
        y = y1 + (bh - th) / 2 - t
        draw.text((x, y), b["en"], font=font, fill=b["_fg"])

    for b in data["blocks"]:  # 清掉内部临时字段，方便调用方再次渲染
        for k in [k for k in b if k.startswith("_")]:
            del b[k]
    if out_path:
        pil.save(out_path, quality=95)
        print("saved", out_path)
    return pil


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
