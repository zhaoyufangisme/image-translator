"""翻译引擎（两种方式可选）：
  ① 本机 Python 离线   offline   在本机 CPU 运行翻译模型：不联网、不耗流量、没有额度限制
  ② 联网翻译引擎       google    谷歌网页版免费接口（不要 Key、没有额度；翻得太频繁会被临时限流）
                       mymemory  MyMemory（不要 Key；每天约 5000 字免费额度）
                       baidu     百度翻译开放平台（需 APP ID + 密钥；每月有免费额度）
联网引擎失败（没网 / 被限流 / 额度用完）时，自动改用本机 Python 离线翻译，不会去用别的有额度的引擎。

方向 direction: "zh-en" 中文→英文，"en-zh" 英文→中文。
Key 只保存在本机用户目录的配置文件里（见 config.py），不会写进项目文件夹。
"""
import hashlib
import random

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

ENGINES = {"offline": "本机Python离线（免流量·无额度）", "google": "谷歌联网（免费·无额度）",
           "mymemory": "MyMemory联网（每天有额度）", "baidu": "百度联网（需Key·有额度）"}
DIRECTIONS = {"zh-en": "中文 → 英文", "en-zh": "英文 → 中文"}
# 各引擎的语言代码：方向 -> (源, 目标)
CODES = {
    "google": {"zh-en": ("zh-CN", "en"), "en-zh": ("en", "zh-CN")},
    "mymemory": {"zh-en": ("zh-CN", "en"), "en-zh": ("en", "zh-CN")},
    "baidu": {"zh-en": ("zh", "en"), "en-zh": ("en", "zh")},
}


class TranslateError(Exception):
    pass


def _proxies(proxy):
    return {"http": proxy, "https": proxy} if proxy else None


def baidu(texts, appid, secret, src="zh", dst="en", timeout=20):
    """百度通用翻译 API。多行一次请求，按行返回。"""
    if not appid or not secret:
        raise TranslateError("未设置百度翻译 APP ID / 密钥（在「设置」里填写）")
    q = "\n".join(t.replace("\n", " ") for t in texts)
    salt = str(random.randint(10000, 99999))
    sign = hashlib.md5((appid + q + salt + secret).encode("utf-8")).hexdigest()
    r = requests.post("https://fanyi-api.baidu.com/api/trans/vip/translate",
                      data={"q": q, "from": src, "to": dst, "appid": appid, "salt": salt, "sign": sign},
                      timeout=timeout)
    j = r.json()
    if "error_code" in j:
        raise TranslateError(f"百度翻译出错 {j.get('error_code')}: {j.get('error_msg')}")
    out = [x["dst"] for x in j.get("trans_result", [])]
    if len(out) != len(texts):
        raise TranslateError("百度翻译返回行数不一致")
    return out


def _parallel(fn, texts, workers=6):
    """逐行接口并发请求，保持顺序。"""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(workers, max(1, len(texts)))) as ex:
        return list(ex.map(fn, texts))


def mymemory(texts, src="zh-CN", dst="en", timeout=20, proxy=None):
    def one(t):
        r = requests.get("https://api.mymemory.translated.net/get",
                         params={"q": t, "langpair": f"{src}|{dst}"},
                         headers=UA, timeout=timeout, proxies=_proxies(proxy))
        j = r.json() if r.ok else {}
        if j.get("responseStatus") not in (200, "200"):
            raise TranslateError(f"MyMemory 出错: {j.get('responseDetails') or r.status_code}")
        return j["responseData"]["translatedText"]
    return _parallel(one, texts)


def google(texts, src="zh-CN", dst="en", timeout=20, proxy=None):
    def one(t):
        r = requests.get("https://translate.googleapis.com/translate_a/single",
                         params={"client": "gtx", "sl": src, "tl": dst, "dt": "t", "q": t},
                         headers=UA, timeout=timeout, proxies=_proxies(proxy))
        if not r.ok:
            raise TranslateError(f"谷歌翻译出错 HTTP {r.status_code}")
        return "".join(seg[0] for seg in r.json()[0] if seg and seg[0])
    return _parallel(one, texts)


def _online(engine, texts, cfg, direction):
    src, dst = CODES[engine][direction]
    proxy = cfg.get("proxy") or None
    if engine == "google":
        return google(texts, src, dst, timeout=8, proxy=proxy)
    if engine == "mymemory":
        return mymemory(texts, src, dst, timeout=8, proxy=proxy)
    return baidu(texts, cfg.get("baidu_appid", ""), cfg.get("baidu_secret", ""), src, dst, timeout=8)


def translate(texts, cfg, direction=None):
    """返回 (译文列表, 实际使用的方式)。
    · 选「本机Python离线」：只用本机模型，完全不联网。
    · 选联网引擎：先用它；失败就直接改用本机Python离线（不换别的有额度的引擎）。"""
    import offline
    if not texts:
        return [], ""
    direction = direction or cfg.get("direction", "zh-en")
    engine = cfg.get("engine", "google")
    if engine not in ENGINES:
        engine = "google"
    if engine != "offline":
        try:
            return _online(engine, texts, cfg, direction), ENGINES[engine]
        except Exception as ex:  # noqa: BLE001
            err = f"{ENGINES[engine]} 失败（{str(ex)[:80]}），已自动改用本机Python离线翻译"
            try:
                return offline.translate(texts, direction), err
            except Exception as ex2:  # noqa: BLE001
                raise TranslateError(f"{err}；离线翻译也失败：{ex2}") from ex2
    return offline.translate(texts, direction), ENGINES["offline"]
