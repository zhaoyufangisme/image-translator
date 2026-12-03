"""批量：从商品详情 JSON 提取主图+SKU图+描述图，下载原图并逐张 OCR。
用法: python batch_detect.py <detail.json> <工作目录>
输出: <工作目录>/images.json  （每张图: url, 位置, 本地文件, 是否含中文, ocr json 路径）
"""
import json
import os
import re
import sys
import urllib.request

from rapidocr_onnxruntime import RapidOCR

CJK = re.compile(r"[一-鿿]")


def main(detail_path, work):
    d = json.load(open(detail_path, encoding="utf-8"))
    det = d.get("editCommonCollectBoxDetail", d)
    items = []
    seen = {}

    def add(url, where):
        if url in seen:
            seen[url]["where"].append(where)
            return
        rec = {"url": url, "where": [where]}
        seen[url] = rec
        items.append(rec)

    for i, u in enumerate(det.get("imgUrls") or []):
        add(u, f"main[{i}]")
    for color, v in (det.get("colorMap") or {}).items():
        for u in v.get("imgUrls") or []:
            add(u, f"sku[{color}]")
        if v.get("imgUrl"):
            add(v["imgUrl"], f"sku[{color}].imgUrl")
    for i, u in enumerate(re.findall(r'https?://[^"\s<>]+?\.(?:jpg|jpeg|png|webp)', det.get("notes") or "")):
        add(u, f"desc[{i}]")

    os.makedirs(os.path.join(work, "src"), exist_ok=True)
    engine = RapidOCR()
    for n, rec in enumerate(items, 1):
        ext = os.path.splitext(rec["url"])[1] or ".jpg"
        local = os.path.join(work, "src", f"{n:02d}{ext}")
        if not os.path.exists(local):
            req = urllib.request.Request(rec["url"], headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r, open(local, "wb") as f:
                f.write(r.read())
        rec["no"] = n
        rec["local"] = local
        result, _ = engine(local)
        blocks = []
        for box, text, score in result or []:
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            blocks.append({
                "text": text, "score": round(float(score), 3),
                "has_chinese": bool(CJK.search(text)),
                "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
                "en": "",
            })
        rec["has_chinese"] = any(b["has_chinese"] for b in blocks)
        ocr_path = os.path.join(work, f"{n:02d}.ocr.json")
        json.dump({"image": local, "blocks": blocks}, open(ocr_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        rec["ocr"] = ocr_path
        zh = [b["text"] for b in blocks if b["has_chinese"]]
        print(f"#{n:02d} {','.join(rec['where'])} 中文={len(zh)} {' | '.join(zh)[:120]}")
    json.dump(items, open(os.path.join(work, "images.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
