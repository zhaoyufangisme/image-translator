"""把译图上传到 imgbb 图床，输出 {文件名: 公网URL}。
用法: python upload_images.py <图片目录> <输出json> [文件名...]
imgbb API Key 只从本机配置 %USERPROFILE%\\.image-translator\\config.json 的 "imgbb_key" 读取，不打印。
"""
import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (image-uploader)"}


def up_imgbb(path, key):
    with open(path, "rb") as f:
        r = requests.post("https://api.imgbb.com/1/upload", params={"key": key},
                          files={"image": (os.path.basename(path), f, "image/jpeg")}, timeout=120)
    j = r.json()
    if j.get("success"):
        return j["data"]["url"]
    raise RuntimeError(f"imgbb: {r.status_code} {str(j.get('error'))[:160]}")


def main(folder, out_json, names):
    key = config.load().get("imgbb_key", "")
    if not key:
        sys.exit(f"未设置 imgbb_key，请写入 {config.CONFIG_PATH}")
    result = json.load(open(out_json, encoding="utf-8")) if os.path.exists(out_json) else {}
    names = names or sorted(os.listdir(folder))
    for n in names:
        if n in result:
            print(n, "已上传", result[n])
            continue
        try:
            url = up_imgbb(os.path.join(folder, n), key)
            chk = requests.get(url, headers=UA, timeout=60)  # 校验能公开访问
            if not chk.ok or not chk.headers.get("content-type", "").startswith("image"):
                raise RuntimeError(f"访问校验失败 {chk.status_code}")
            result[n] = url
            print(n, url)
        except Exception as e:  # noqa: BLE001
            print(n, "失败:", e)
        json.dump(result, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
