"""本地离线翻译：在本机用 CPU 运行 opus-mt-zh-en 模型（CTranslate2 int8），
不联网、不消耗流量、没有额度限制。模型文件约 150MB，打包时放在 models/opus-mt-zh-en/。
"""
import os
import re
import sys
import threading

HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(HERE, "models", "opus-mt-zh-en")

_lock = threading.Lock()
_model = None
SPLIT = re.compile(r"([/|｜、·•]+)")  # 「刷毛浓密/结实耐用」这类并列短语分开译，效果更好
END_PUNCT = re.compile(r"[。！？.!?]$")


def available():
    return os.path.exists(os.path.join(MODEL_DIR, "model.bin"))


def _load():
    global _model
    if _model is None:
        import ctranslate2
        import sentencepiece as spm
        if not available():
            raise RuntimeError(f"没有找到离线翻译模型：{MODEL_DIR}")
        tr = ctranslate2.Translator(MODEL_DIR, device="cpu", compute_type="int8",
                                    inter_threads=1, intra_threads=max(2, (os.cpu_count() or 4) // 2))
        src = spm.SentencePieceProcessor(model_file=os.path.join(MODEL_DIR, "source.spm"))
        tgt = spm.SentencePieceProcessor(model_file=os.path.join(MODEL_DIR, "target.spm"))
        _model = (tr, src, tgt)
    return _model


def _clean(zh, en):
    en = en.strip()
    if not END_PUNCT.search(zh.strip()):  # 原文是短标题（没有句号）→ 去掉模型自动加的句号
        en = en.rstrip(".。")
    return en[:1].upper() + en[1:] if en else en


def translate(texts):
    with _lock:
        tr, src, tgt = _load()
        pieces, layout = [], []   # 每条原文拆成若干段，记录怎么拼回去
        for t in texts:
            parts = SPLIT.split(t.strip())
            segs = []
            for p in parts:
                if SPLIT.fullmatch(p):
                    segs.append(("sep", "/" if "/" in p or "|" in p or "｜" in p else ", "))
                elif p.strip():
                    segs.append(("txt", len(pieces)))
                    pieces.append(p.strip())
            layout.append(segs)
        if not pieces:
            return ["" for _ in texts]
        toks = [src.encode(p, out_type=str) + ["</s>"] for p in pieces]
        res = tr.translate_batch(toks, beam_size=4, max_decoding_length=96,
                                 repetition_penalty=1.2, no_repeat_ngram_size=3)
        outs = [_clean(p, tgt.decode_pieces([x for x in r.hypotheses[0] if x != "</s>"]))
                for p, r in zip(pieces, res)]
    result = []
    for segs in layout:
        s = "".join(outs[v] if k == "txt" else v for k, v in segs)
        result.append(s)
    return result


def warmup():
    if available():
        translate(["测试"])
