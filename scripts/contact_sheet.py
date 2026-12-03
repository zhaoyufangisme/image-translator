"""把多张图（可带 OCR 框和编号）拼成一张缩略图总览，方便人工检查。
用法: python contact_sheet.py <输出png> <每张缩略宽> <列数> <img1> [<img2> ...]
如果 img 同目录下存在 NN.ocr.json 会画出中文框和块编号。
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont


def main(out, tw, cols, paths):
    tw, cols = int(tw), int(cols)
    thumbs = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        name = os.path.splitext(os.path.basename(p))[0][:2]
        ocr = os.path.join(os.path.dirname(os.path.dirname(p)), f"{name}.ocr.json")
        if os.path.exists(ocr) and "src" in p:
            dr = ImageDraw.Draw(im)
            for i, b in enumerate(json.load(open(ocr, encoding="utf-8"))["blocks"]):
                if b["has_chinese"]:
                    dr.rectangle(b["box"], outline=(255, 0, 0), width=3)
                    dr.text((b["box"][0], b["box"][1] - 22), str(i), fill=(255, 0, 0),
                            font=ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 22))
        s = tw / im.width
        im = im.resize((tw, int(im.height * s)))
        ImageDraw.Draw(im).text((4, 4), name, fill=(0, 0, 255),
                                font=ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 20))
        thumbs.append(im)
    rows = [thumbs[i:i + cols] for i in range(0, len(thumbs), cols)]
    H = sum(max(t.height for t in r) for r in rows) + 6 * len(rows)
    sheet = Image.new("RGB", (cols * (tw + 6), H), "white")
    y = 0
    for r in rows:
        for j, t in enumerate(r):
            sheet.paste(t, (j * (tw + 6), y))
        y += max(t.height for t in r) + 6
    sheet.save(out)
    print(out, sheet.size)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
