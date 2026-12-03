"""第1步：识别图片中的中文文字及位置，输出 JSON（供翻译后回填）。
用法: python ocr_detect.py <图片路径> <输出json路径>
"""
import json
import re
import sys

from rapidocr_onnxruntime import RapidOCR

CJK = re.compile(r"[一-鿿]")


def main(img_path: str, out_path: str) -> None:
    engine = RapidOCR()
    result, _ = engine(img_path)
    blocks = []
    for box, text, score in result or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        blocks.append({
            "text": text,
            "score": round(float(score), 3),
            "has_chinese": bool(CJK.search(text)),
            "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
            "en": "",
        })
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"image": img_path, "blocks": blocks}, f, ensure_ascii=False, indent=2)
    for i, b in enumerate(blocks):
        flag = "中" if b["has_chinese"] else "  "
        print(f"[{i}] {flag} {b['box']} {b['score']} {b['text']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
