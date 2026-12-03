"""本机 Python 离线翻译：在本机 CPU 运行 opus-mt 模型（CTranslate2 int8），
不联网、不消耗流量、没有任何额度限制。
  zh-en  中文→英文  models/opus-mt-zh-en
  en-zh  英文→中文  models/opus-mt-en-zh
模型每个约 150MB，打包时放在 models/ 下（build.ps1 自动下载）。
"""
import os
import re
import sys
import threading

HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
MODELS = {"zh-en": "opus-mt-zh-en", "en-zh": "opus-mt-en-zh"}
PREFIX = {"en-zh": [">>cmn_Hans<<"]}   # 英译中模型需要指定输出简体中文

_lock = threading.Lock()
_loaded = {}
SPLIT = re.compile(r"(\s*[/|｜、·•]+\s*)")  # 「刷毛浓密/结实耐用」这类并列短语分开译，效果更好
END_PUNCT = re.compile(r"[。！？.!?]$")


def model_dir(direction):
    return os.path.join(HERE, "models", MODELS[direction])


def available(direction="zh-en"):
    return os.path.exists(os.path.join(model_dir(direction), "model.bin"))


def _load(direction):
    if direction not in _loaded:
        import ctranslate2
        import sentencepiece as spm
        d = model_dir(direction)
        if not available(direction):
            raise RuntimeError(f"没有找到离线翻译模型：{d}")
        tr = ctranslate2.Translator(d, device="cpu", compute_type="int8",
                                    inter_threads=1, intra_threads=max(2, (os.cpu_count() or 4) // 2))
        src = spm.SentencePieceProcessor(model_file=os.path.join(d, "source.spm"))
        tgt = spm.SentencePieceProcessor(model_file=os.path.join(d, "target.spm"))
        _loaded[direction] = (tr, src, tgt)
    return _loaded[direction]


def _clean(src_text, out, direction):
    out = out.strip()
    if not END_PUNCT.search(src_text.strip()):  # 原文是短标题（没有句号）→ 去掉模型自动加的句号
        out = out.rstrip(".。")
    if direction == "zh-en" and out:
        out = out[:1].upper() + out[1:]
    return out


def translate(texts, direction="zh-en"):
    with _lock:
        tr, src, tgt = _load(direction)
        pieces, layout = [], []   # 每条原文拆成若干段，记录怎么拼回去
        for t in texts:
            segs = []
            for p in SPLIT.split(t.strip()):
                if SPLIT.fullmatch(p):
                    sep = "/" if re.search(r"[/|｜]", p) else ("、" if direction == "en-zh" else ", ")
                    segs.append(("sep", sep))
                elif p.strip():
                    segs.append(("txt", len(pieces)))
                    pieces.append(p.strip())
            layout.append(segs)
        if not pieces:
            return ["" for _ in texts]
        prefix = PREFIX.get(direction, [])
        toks = [prefix + src.encode(p, out_type=str) + ["</s>"] for p in pieces]
        res = tr.translate_batch(toks, beam_size=4, max_decoding_length=96,
                                 repetition_penalty=1.2, no_repeat_ngram_size=3)
        outs = [_clean(p, tgt.decode_pieces([x for x in r.hypotheses[0] if x != "</s>"]), direction)
                for p, r in zip(pieces, res)]
    return ["".join(outs[v] if k == "txt" else v for k, v in segs) for segs in layout]


def warmup(direction="zh-en"):
    if available(direction):
        translate(["测试" if direction == "zh-en" else "test"], direction)
