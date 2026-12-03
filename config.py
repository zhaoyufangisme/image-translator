"""本机配置：保存在 %APPDATA%\\译图\\config.json，项目和安装目录里都没有任何 Key。"""
import json
import os

_base = os.environ.get("APPDATA") or os.path.expanduser("~")
CONFIG_DIR = os.path.join(_base, "译图")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
_LEGACY = os.path.join(os.path.expanduser("~"), ".image-translator", "config.json")

DEFAULTS = {
    "engine": "google",         # offline（本机Python离线）/ google / mymemory / baidu
    "direction": "zh-en",       # zh-en 中→英 / en-zh 英→中
    "fx_from": "CNY",           # 汇率换算：上次选的币种（不改就一直用这个）
    "fx_to": "MYR",
    "fx_amount": "100",
    "baidu_appid": "",
    "baidu_secret": "",
    "proxy": "",                # 谷歌翻译代理，例如 http://127.0.0.1:10809
    "save_dir": "",             # 上次「全部保存」的位置
    "width_scale": 1.35,        # 左对齐英文最多可比原中文宽多少倍
    "imgbb_key": "",            # 可选：scripts/upload_images.py 上传图床用
}


def load():
    cfg = dict(DEFAULTS)
    for p in (_LEGACY, CONFIG_PATH):
        if os.path.exists(p):
            try:
                cfg.update(json.load(open(p, encoding="utf-8")))
            except Exception:  # noqa: BLE001
                pass
    return cfg


def save(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def data_dir(*sub):
    """可写的数据目录（粘贴的图片等），位于 %LOCALAPPDATA%\\译图。"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "译图", *sub)
    os.makedirs(d, exist_ok=True)
    return d
