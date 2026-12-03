"""图片翻译工具（桌面版）：识别商品图里的中文 → 机器翻译成英文 → 抹掉中文并在原位置写英文。

运行: pythonw app.py   （或双击「启动图片翻译.bat」）
"""
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import render_translation as rt  # noqa: E402
import translators  # noqa: E402

CJK = re.compile(r"[一-鿿]")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
ALIGN_LABEL = {"auto": "自动", "left": "左对齐", "center": "居中"}
STATUS_LABEL = {"new": "待处理", "busy": "处理中…", "nozh": "无中文", "ready": "待保存", "saved": "已保存",
                "error": "出错"}

_ocr_engine = None
_ocr_lock = threading.Lock()


def ocr(path):
    global _ocr_engine
    with _ocr_lock:
        if _ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
        img = rt.read_image(path)
        result, _ = _ocr_engine(img)
    blocks = []
    for box, text, score in result or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        if CJK.search(text):
            blocks.append({"text": text, "score": round(float(score), 3),
                           "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
                           "en": "", "align": "auto", "use": True})
    return blocks


class Item:
    def __init__(self, path):
        self.path = path
        self.blocks = []
        self.result = None   # 译后 PIL 图
        self.status = "new"
        self.error = ""


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("图片翻译工具 · 中文 → 英文")
        self.geometry("1360x820")
        self.minsize(1100, 680)
        self.cfg = config.load()
        self.items = []
        self.cur = None
        self.show_result = tk.BooleanVar(value=True)
        self.q = queue.Queue()
        self._photo = None
        self._build()
        self.after(100, self._poll)

    # ---------------- 界面 ----------------
    def _build(self):
        bar = ttk.Frame(self, padding=6)
        bar.pack(fill="x")
        ttk.Button(bar, text="添加图片", command=self.add_files).pack(side="left")
        ttk.Button(bar, text="添加文件夹", command=self.add_folder).pack(side="left", padx=4)
        ttk.Button(bar, text="清空列表", command=self.clear).pack(side="left")
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Button(bar, text="▶ 全部自动处理并保存", command=self.run_all).pack(side="left")
        ttk.Button(bar, text="打开输出文件夹", command=self.open_output).pack(side="left", padx=4)
        ttk.Button(bar, text="设置", command=self.settings).pack(side="right")
        self.engine_var = tk.StringVar(value=self.cfg.get("engine", "baidu"))
        eng = ttk.Combobox(bar, textvariable=self.engine_var, values=list(translators.ENGINES), width=9, state="readonly")
        eng.pack(side="right", padx=4)
        eng.bind("<<ComboboxSelected>>", lambda e: self._save_cfg(engine=self.engine_var.get()))
        ttk.Label(bar, text="翻译引擎:").pack(side="right")

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        left = ttk.Frame(body)
        self.listbox = ttk.Treeview(left, columns=("st",), show="tree headings", selectmode="browse")
        self.listbox.heading("#0", text="图片")
        self.listbox.heading("st", text="状态")
        self.listbox.column("#0", width=190)
        self.listbox.column("st", width=70, anchor="center")
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<TreeviewSelect>>", self.on_select)
        body.add(left, weight=1)

        mid = ttk.Frame(body)
        top = ttk.Frame(mid)
        top.pack(fill="x")
        ttk.Radiobutton(top, text="原图", variable=self.show_result, value=False, command=self.redraw).pack(side="left")
        ttk.Radiobutton(top, text="译图", variable=self.show_result, value=True, command=self.redraw).pack(side="left")
        self.info = ttk.Label(top, text="先添加图片")
        self.info.pack(side="left", padx=12)
        self.canvas = tk.Canvas(mid, bg="#e9e9e9", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        body.add(mid, weight=3)

        right = ttk.Frame(body)
        ttk.Label(right, text="识别到的中文（双击「英文」可修改，双击「处理」可开关，双击「对齐」切换）").pack(anchor="w")
        self.table = ttk.Treeview(right, columns=("use", "zh", "en", "align"), show="headings", height=18)
        for col, txt, w in (("use", "处理", 40), ("zh", "中文", 150), ("en", "英文", 230), ("align", "对齐", 60)):
            self.table.heading(col, text=txt)
            self.table.column(col, width=w, anchor="center" if col in ("use", "align") else "w")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-1>", self.on_table_dclick)
        self.table.bind("<<TreeviewSelect>>", lambda e: self.redraw())
        btns = ttk.Frame(right, padding=(0, 6))
        btns.pack(fill="x")
        ttk.Button(btns, text="识别并翻译当前图", command=self.process_current).pack(fill="x")
        ttk.Button(btns, text="重新生成预览", command=self.rerender_current).pack(fill="x", pady=3)
        ttk.Button(btns, text="保存当前图", command=self.save_current).pack(fill="x")
        self.status = ttk.Label(right, text="", foreground="#555", wraplength=460)
        self.status.pack(fill="x", pady=4)
        body.add(right, weight=2)

    # ---------------- 列表 ----------------
    def add_files(self):
        paths = filedialog.askopenfilenames(filetypes=[("图片", "*.jpg *.jpeg *.png *.webp *.bmp")])
        self._add(paths)

    def add_folder(self):
        d = filedialog.askdirectory()
        if d:
            self._add(sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(IMG_EXT)))

    def _add(self, paths):
        known = {it.path for it in self.items}
        for p in paths:
            if p not in known:
                it = Item(p)
                self.items.append(it)
                self.listbox.insert("", "end", iid=str(len(self.items) - 1), text=os.path.basename(p),
                                    values=(STATUS_LABEL["new"],))
        if self.items and self.cur is None:
            self.listbox.selection_set("0")

    def clear(self):
        self.items.clear()
        self.cur = None
        self.listbox.delete(*self.listbox.get_children())
        self.table.delete(*self.table.get_children())
        self.canvas.delete("all")

    def _refresh_row(self, idx):
        it = self.items[idx]
        self.listbox.item(str(idx), values=(STATUS_LABEL[it.status],))

    def on_select(self, _e=None):
        sel = self.listbox.selection()
        if not sel:
            return
        self.cur = int(sel[0])
        self.fill_table()
        self.redraw()

    # ---------------- 表格 ----------------
    def fill_table(self):
        self.table.delete(*self.table.get_children())
        if self.cur is None:
            return
        it = self.items[self.cur]
        for i, b in enumerate(it.blocks):
            self.table.insert("", "end", iid=str(i),
                              values=("✔" if b["use"] else "", b["text"], b["en"], ALIGN_LABEL[b["align"]]))
        msg = {"nozh": "这张图没有识别到中文", "error": it.error}.get(it.status, "")
        self.status.config(text=msg)

    def on_table_dclick(self, e):
        row, col = self.table.identify_row(e.y), self.table.identify_column(e.x)
        if not row or self.cur is None:
            return
        b = self.items[self.cur].blocks[int(row)]
        if col == "#1":
            b["use"] = not b["use"]
        elif col == "#4":
            order = ["auto", "left", "center"]
            b["align"] = order[(order.index(b["align"]) + 1) % 3]
        elif col in ("#2", "#3"):
            self._edit_cell(row, b)
            return
        self.fill_table()
        self.rerender_current()

    def _edit_cell(self, row, b):
        x, y, w, h = self.table.bbox(row, "#3")
        ent = ttk.Entry(self.table)
        ent.insert(0, b["en"])
        ent.place(x=x, y=y, width=max(w, 260), height=h)
        ent.focus_set()

        def done(_e=None):
            b["en"] = ent.get().strip()
            ent.destroy()
            self.fill_table()
            self.rerender_current()
        ent.bind("<Return>", done)
        ent.bind("<FocusOut>", done)
        ent.bind("<Escape>", lambda _e: ent.destroy())

    # ---------------- 预览 ----------------
    def redraw(self):
        self.canvas.delete("all")
        if self.cur is None or self.cur >= len(self.items):
            return
        it = self.items[self.cur]
        img = it.result if (self.show_result.get() and it.result is not None) else Image.open(it.path).convert("RGB")
        cw, ch = max(self.canvas.winfo_width(), 50), max(self.canvas.winfo_height(), 50)
        s = min(cw / img.width, ch / img.height)
        disp = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))))
        self._photo = ImageTk.PhotoImage(disp)
        ox, oy = (cw - disp.width) // 2, (ch - disp.height) // 2
        self.canvas.create_image(ox, oy, anchor="nw", image=self._photo)
        sel = {int(r) for r in self.table.selection()}
        if not self.show_result.get() or it.result is None:
            for i, b in enumerate(it.blocks):
                x1, y1, x2, y2 = (v * s for v in b["box"])
                color = "#e53935" if i in sel else ("#1e88e5" if b["use"] else "#9e9e9e")
                self.canvas.create_rectangle(ox + x1, oy + y1, ox + x2, oy + y2, outline=color, width=2)
        shown = "译图" if (self.show_result.get() and it.result is not None) else "原图"
        self.info.config(text=f"{os.path.basename(it.path)}  {img.width}×{img.height}  ·  {shown}")

    # ---------------- 处理 ----------------
    def _work(self, idx, save=False):
        """后台线程：识别 → 翻译 → 渲染（→ 保存）。"""
        it = self.items[idx]
        try:
            it.status = "busy"
            self.q.put(("row", idx))
            if not it.blocks:
                it.blocks = ocr(it.path)
            if not it.blocks:
                it.status = "nozh"
            else:
                todo = [b for b in it.blocks if not b["en"]]
                if todo:
                    out, used = translators.translate([b["text"] for b in todo], self.cfg)
                    for b, en in zip(todo, out):
                        b["en"] = en
                    self.q.put(("msg", f"已用{used}翻译 {len(todo)} 处"))
                it.result = self._render(it)
                it.status = "ready"
                if save:
                    self._save(it)
        except Exception as ex:  # noqa: BLE001
            it.status, it.error = "error", f"出错：{ex}"
        self.q.put(("row", idx))

    def _render(self, it):
        blocks = [dict(b) for b in it.blocks if b["use"] and b["en"]]
        for b in blocks:
            if b.get("align") == "auto":
                b.pop("align")
        return rt.render({"image": it.path, "blocks": blocks}, None,
                         width_scale=float(self.cfg.get("width_scale", 1.35)), auto_group=True)

    def _out_dir(self, it):
        d = self.cfg.get("output_dir") or os.path.join(os.path.dirname(it.path), "translated")
        os.makedirs(d, exist_ok=True)
        return d

    def _save(self, it):
        name = os.path.splitext(os.path.basename(it.path))[0] + ".jpg"
        it.result.convert("RGB").save(os.path.join(self._out_dir(it), name), quality=95)
        it.status = "saved"

    def process_current(self):
        if self.cur is not None:
            threading.Thread(target=self._work, args=(self.cur,), daemon=True).start()

    def rerender_current(self):
        if self.cur is None or not self.items[self.cur].blocks:
            return
        it = self.items[self.cur]
        try:
            it.result = self._render(it)
            it.status = "ready"
        except Exception as ex:  # noqa: BLE001
            it.status, it.error = "error", f"出错：{ex}"
        self._refresh_row(self.cur)
        self.show_result.set(True)
        self.redraw()

    def save_current(self):
        if self.cur is None:
            return
        it = self.items[self.cur]
        if it.result is None:
            messagebox.showinfo("提示", "这张图还没有译图，请先点「识别并翻译当前图」")
            return
        self._save(it)
        self._refresh_row(self.cur)
        self.status.config(text=f"已保存到 {self._out_dir(it)}")

    def run_all(self):
        if not self.items:
            return

        def job():
            for i, it in enumerate(self.items):
                if it.status not in ("saved", "nozh"):
                    self._work(i, save=True)
            self.q.put(("msg", "全部处理完成"))
        threading.Thread(target=job, daemon=True).start()

    def open_output(self):
        if self.cur is None and not self.cfg.get("output_dir"):
            return
        d = self.cfg.get("output_dir") or self._out_dir(self.items[self.cur or 0])
        subprocess.Popen(["explorer", os.path.normpath(d)])

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "row":
                    self._refresh_row(val)
                    if val == self.cur:
                        self.fill_table()
                        self.redraw()
                elif kind == "msg":
                    self.status.config(text=val)
        except queue.Empty:
            pass
        self.after(150, self._poll)

    # ---------------- 设置 ----------------
    def _save_cfg(self, **kw):
        self.cfg.update(kw)
        config.save(self.cfg)

    def settings(self):
        win = tk.Toplevel(self)
        win.title("设置")
        win.transient(self)
        fields = [("baidu_appid", "百度翻译 APP ID"), ("baidu_secret", "百度翻译 密钥"),
                  ("proxy", "谷歌翻译代理（如 http://127.0.0.1:10809）"),
                  ("output_dir", "输出文件夹（留空=原图旁的 translated）"),
                  ("width_scale", "英文最大宽度倍数（默认 1.35）")]
        vars_ = {}
        for r, (k, label) in enumerate(fields):
            ttk.Label(win, text=label).grid(row=r, column=0, sticky="w", padx=8, pady=4)
            v = tk.StringVar(value=str(self.cfg.get(k, "")))
            ttk.Entry(win, textvariable=v, width=48, show="*" if k == "baidu_secret" else "").grid(
                row=r, column=1, padx=8, pady=4)
            vars_[k] = v
        ttk.Label(win, text=f"设置只保存在本机：{config.CONFIG_PATH}", foreground="#777").grid(
            row=len(fields), column=0, columnspan=2, padx=8, sticky="w")

        def ok():
            vals = {k: v.get().strip() for k, v in vars_.items()}
            try:
                vals["width_scale"] = float(vals["width_scale"] or 1.35)
            except ValueError:
                vals["width_scale"] = 1.35
            self._save_cfg(**vals)
            win.destroy()
        ttk.Button(win, text="保存", command=ok).grid(row=len(fields) + 1, column=1, sticky="e", padx=8, pady=8)


if __name__ == "__main__":
    App().mainloop()
