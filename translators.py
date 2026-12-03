"""机器翻译引擎：
  baidu    百度翻译开放平台（需 APP ID + 密钥，国内最稳，推荐）
  mymemory MyMemory 免费接口（无需 Key，每天有免费额度）
  google   谷歌网页版免费接口（无需 Key，国内常被限流，可配代理）

Key 只保存在本机用户目录的配置文件里（见 config.py），不会写进项目文件夹。
"""
import hashlib
import random

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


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


ENGINES = {"baidu": "百度", "mymemory": "MyMemory", "google": "谷歌"}


def translate(texts, cfg):
    """按配置选择引擎；首选失败自动依次换其他引擎（没填 Key 的百度会跳过）。
    返回 (译文列表, 实际使用的引擎名)。"""
    if not texts:
        return [], ""
    first = cfg.get("engine", "baidu")
    engines = [first] + [e for e in ENGINES if e != first]
    proxy = cfg.get("proxy") or None
    errors = []
    for e in engines:
        try:
            if e == "baidu":
                if not cfg.get("baidu_appid"):
                    errors.append("百度: 未设置 Key")
                    continue
                return baidu(texts, cfg["baidu_appid"], cfg.get("baidu_secret", "")), "百度"
            if e == "mymemory":
                return mymemory(texts, proxy=proxy), "MyMemory"
            return google(texts, proxy=proxy), "谷歌"
        except Exception as ex:  # noqa: BLE001
            errors.append(f"{ENGINES[e]}: {ex}")
    raise TranslateError("；".join(errors))
