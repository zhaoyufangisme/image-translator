"""本机配置：保存在 %USERPROFILE%\\.image-translator\\config.json，项目文件夹里没有任何 Key。"""
import json
import os

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".image-translator")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")

DEFAULTS = {
    "engine": "baidu",          # baidu / google
    "baidu_appid": "",
    "baidu_secret": "",
    "proxy": "",                # 谷歌翻译用，例如 http://127.0.0.1:10809（v2rayN 默认 HTTP 端口）
    "output_dir": "",           # 为空 = 原图所在文件夹下的 translated 子文件夹
    "width_scale": 1.35,        # 左对齐英文最多可比原中文宽多少倍
    "imgbb_key": "",            # 可选：上传图床用
}


def load():
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG_PATH):
        try:
            cfg.update(json.load(open(CONFIG_PATH, encoding="utf-8")))
        except Exception:  # noqa: BLE001
            pass
    return cfg


def save(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
