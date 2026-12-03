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
    m = (dist >= thr * (0.35 if big else 0.6)).astype(np.uint8) * 255
    m = cv2.dilate(m, np.ones((5, 5), np.uint8), iterations=3 if big else 2)
    mask = np.zeros((h, w), np.uint8)
    mask[y1:y2, x1:x2] = m
    return mask


def fit_font(text, max_w, max_h, bold):
    path = FONT_BOLD if bold else FONT_REGULAR
    size = int(max_h * 1.05)
    while size > 8:
        font = ImageFont.truetype(path, size)
        l, t, r, b = font.getbbox(text)
        if r - l <= max_w and b - t <= max_h * 1.05:
            return font
        size -= 1
    return ImageFont.truetype(path, 8)


def read_image(path):
    """支持中文路径读取（cv2.imread 在 Windows 中文路径下可能失败）。"""
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def auto_groups(blocks, tol=0.18):
    """没有手动指定 group 时，按字高相近（±18%）自动分组，让同级标题/说明字号一致。"""
    todo = sorted([b for b in blocks if b.get("en") and "group" not in b],
                  key=lambda b: b["box"][3] - b["box"][1])
    gid, last_h = 0, None
    for b in todo:
        h = b["box"][3] - b["box"][1]
        if last_h is None or h > last_h * (1 + tol):
            gid += 1
            last_h = h
        b["group"] = f"auto{gid}"


def resolve_layout(b, W, width_scale=1.35):
    x1, y1, x2, y2 = b["box"]
    bw = x2 - x1
    cx = (x1 + x2) / 2
    align = b.get("align", "auto")
    if align == "auto":
        align = "center" if abs(cx - W / 2) < W * 0.05 else "left"
    if align == "center":
        half_room = min(cx - MARGIN, W - MARGIN - cx)
        max_w = min(b.get("max_w", bw * 1.6), half_room * 2)
    else:
        if "max_right" in b:
            max_w = b["max_right"] - x1
        else:
            max_w = b.get("max_w", bw * width_scale)
        max_w = min(max_w, W - MARGIN - x1)
    return align, max_w


def main(json_path, out_path):
    data = json.load(open(json_path, encoding="utf-8"))
    render(data, out_path)


def render(data, out_path, width_scale=1.35, auto_group=False):
    """data = {"image": 原图路径, "blocks": [...]}；把结果存到 out_path，并返回 PIL 图片。"""
    img = read_image(data["image"])
    H, W = img.shape[:2]
    if auto_group:
        auto_groups(data["blocks"])
    todo = [b for b in data["blocks"] if b.get("en") or b.get("erase")]

    full_mask = np.zeros((H, W), np.uint8)
    for b in todo:
        bg, fg, thr = estimate_colors(img, b["box"])
        b["_fg"] = tuple(int(c) for c in fg[::-1])
        full_mask |= build_mask(img, b["box"], bg, thr)
    clean = cv2.inpaint(img, full_mask, 7, cv2.INPAINT_TELEA)

    blocks = [b for b in todo if b.get("en")]
    for b in blocks:
        x1, y1, x2, y2 = b["box"]
        bh = y2 - y1
        b["_align"], max_w = resolve_layout(b, W, width_scale)
        b["_bold"] = b.get("bold", bh >= 36)
        b["_font"] = fit_font(b["en"], max_w, bh, b["_bold"])
    groups = {}
    for b in blocks:
        if "group" in b:
            groups.setdefault(b["group"], []).append(b)
    for members in groups.values():
        size = min(m["_font"].size for m in members)
        for m in members:
            m["_font"] = ImageFont.truetype(FONT_BOLD if m["_bold"] else FONT_REGULAR, size)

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
