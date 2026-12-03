"""批量：把 translations.json 填进各图 OCR JSON，再逐张渲染英文图。
用法: python batch_render.py <工作目录>
translations.json 格式: {"图号": {"块号": {"en": "...", 其他 render 参数...}}}
输出: <工作目录>/out/NN.jpg ；对未翻译的中文块或填到非中文块的译文给出警告。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import render_translation  # noqa: E402


def main(work):
    spec = json.load(open(os.path.join(work, "translations.json"), encoding="utf-8"))
    os.makedirs(os.path.join(work, "out"), exist_ok=True)
    for no, blocks_spec in sorted(spec.items()):
        ocr_path = os.path.join(work, f"{no}.ocr.json")
        data = json.load(open(ocr_path, encoding="utf-8"))
        data["image"] = os.path.join(work, "src", os.path.basename(data["image"]))
        for i, b in enumerate(data["blocks"]):
            for k in [k for k in b if k not in ("text", "score", "has_chinese", "box")]:
                del b[k]
            s = blocks_spec.get(str(i))
            if s:
                b.update(s)
                if not b["has_chinese"]:
                    print(f"  ! #{no} 块{i} 不含中文却填了译文: {b['text']}")
            elif b["has_chinese"]:
                print(f"  ! #{no} 块{i} 中文未翻译: {b['text']}")
        json.dump(data, open(ocr_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        render_translation.main(ocr_path, os.path.join(work, "out", f"{no}.jpg"))


if __name__ == "__main__":
    main(sys.argv[1])
