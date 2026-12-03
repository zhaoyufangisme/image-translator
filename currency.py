"""汇率：免费、不要 Key 的公开接口，带本机缓存（没网时用上次的汇率）。
主：open.er-api.com（每天更新）；备：fawazahmed0 currency-api（jsDelivr CDN）。
"""
import time

import requests

# 常用币种（代码, 中文名）—— 东南亚 TikTok 站点 + 常见货币
CURRENCIES = [
    ("CNY", "人民币"), ("MYR", "马来西亚林吉特"), ("PHP", "菲律宾比索"), ("USD", "美元"),
    ("THB", "泰铢"), ("VND", "越南盾"), ("IDR", "印尼盾"), ("SGD", "新加坡元"),
    ("HKD", "港币"), ("TWD", "新台币"), ("JPY", "日元"), ("KRW", "韩元"),
    ("EUR", "欧元"), ("GBP", "英镑"), ("AUD", "澳元"), ("CAD", "加元"),
    ("MXN", "墨西哥比索"), ("BRL", "巴西雷亚尔"), ("SAR", "沙特里亚尔"), ("AED", "阿联酋迪拉姆"),
]
NAMES = dict(CURRENCIES)
REFRESH_SECONDS = 30 * 60


def label(code):
    return f"{code} {NAMES.get(code, '')}".strip()


def fetch_rates(timeout=8):
    """返回 ({币种: 1 USD 兑多少}, 汇率日期说明)。"""
    errors = []
    try:
        j = requests.get("https://open.er-api.com/v6/latest/USD", timeout=timeout).json()
        if j.get("result") == "success":
            return {k.upper(): float(v) for k, v in j["rates"].items()}, \
                time.strftime("%Y-%m-%d", time.gmtime(j.get("time_last_update_unix", time.time())))
        errors.append(str(j.get("error-type")))
    except Exception as ex:  # noqa: BLE001
        errors.append(str(ex))
    try:
        j = requests.get("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json",
                         timeout=timeout).json()
        return {k.upper(): float(v) for k, v in j["usd"].items() if isinstance(v, (int, float))}, j.get("date", "")
    except Exception as ex:  # noqa: BLE001
        errors.append(str(ex))
    raise RuntimeError("；".join(errors))


def convert(amount, src, dst, rates):
    """rates 以 USD 为基准。"""
    return amount / rates[src] * rates[dst]


def fmt(value, code):
    if code in ("VND", "IDR", "KRW", "JPY"):
        return f"{value:,.0f}"
    return f"{value:,.4f}" if abs(value) < 1 else f"{value:,.2f}"
