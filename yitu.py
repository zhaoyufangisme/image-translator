"""译图 —— 把商品图片里的中文翻译成英文（原位置替换）。

· Ctrl+V 粘贴图片（截图、网页上复制的图、资源管理器里复制的图片文件都行）
· 拖拽或「添加图片」批量导入，一次翻译多张，一键全部保存
· 单张可修改译文、复制译图、另存为
"""
import datetime
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageGrab, ImageTk

HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import clipboard_win  # noqa: E402
import config  # noqa: E402
import render_translation as rt  # noqa: E402
import translators  # noqa: E402

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    BaseTk = TkinterDnD.Tk
except Exception:  # noqa: BLE001
    DND_FILES, BaseTk = None, tk.Tk

APP = "译图"
VERSION = "1.0.0"
CJK = re.compile(r"[一-鿿]")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif")
ALIGN_LABEL = {"auto": "自动", "left": "左对齐", "center": "居中"}
STATUS = {  # 文字, 颜色
    "new": ("待翻译", "#8a8a8a"), "busy": ("翻译中…", "#e67e22"), "nozh": ("无中文", "#3498db"),
    "ready": ("已翻译", "#27ae60"), "saved": ("已保存", "#16a085"), "error": ("出错", "#e74c3c"),
}
ACCENT = "#ec4a5f"
BG = "#f5f6f8"
THUMB = 132

_ocr_engine = None
_ocr_lock = threading.Lock()


def ocr(path):
    global _ocr_engine
    with _ocr_lock:
        if _ocr_engine is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
        result, _ = _ocr_engine(rt.read_image(path))
    blocks = []
    for box, text, score in result or []:
        if CJK.search(text):
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            blocks.append({"text": text, "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
                           "en": "", "align": "auto", "use": True})
    return blocks


class Item:
    def __init__(self, path, name):
        self.path = path
        self.name = name
        self.blocks = None   # None = 还没识别
        self.result = None   # 译后 PIL 图
        self.status = "new"
        self.error = ""
        self.thumb = None


class YiTu(BaseTk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP} · 图片中文翻译成英文")
        global THUMB
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96)
        THUMB = int(132 * self.scale)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{int(sw * 0.9)}x{int(sh * 0.85)}+{int(sw * 0.05)}+{int(sh * 0.04)}")
        self.minsize(int(1000 * self.scale), int(620 * self.scale))
        try:
            self.state("zoomed")
        except tk.TclError:
            pass
        self.configure(bg=BG)
        try:
            self.iconbitmap(os.path.join(HERE, "assets", "icon.ico"))
        except Exception:  # noqa: BLE001
            pass
        self.cfg = config.load()
        self.items = []
        self.cur = None
        self.paste_count = 0
        self.show_result = tk.BooleanVar(value=True)
        self.q = queue.Queue()
        self.busy = False
        self._photo = None
        self._style()
        self._build()
        self.bind_all("<Control-v>", self.on_paste)
        self.bind_all("<Control-V>", self.on_paste)
        self.bind_all("<Control-s>", lambda e: self.save_all())
        self.after(120, self._poll)
        threading.Thread(target=self._warmup, daemon=True).start()

    # ======================= 外观 =======================
    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("vista" if sys.platform == "win32" else "clam")
        except tk.TclError:
            pass
        f = ("Microsoft YaHei UI", 10)
        st.configure(".", font=f)
        st.configure("Treeview", rowheight=30, font=f)
        st.configure("Treeview.Heading", font=("Microsoft YaHei UI", 10, "bold"))

    def _btn(self, parent, text, cmd, primary=False):
        b = tk.Button(parent, text=text, command=cmd, relief="flat", cursor="hand2",
                      font=("Microsoft YaHei UI", 10, "bold" if primary else "normal"),
                      bg=ACCENT if primary else "white", fg="white" if primary else "#333",
                      activebackground="#d63a4f" if primary else "#eceff3",
                      activeforeground="white" if primary else "#111", padx=14, pady=6, bd=0,
                      highlightthickness=1, highlightbackground=ACCENT if primary else "#dcdfe4")
        return b

    def _build(self):
        bar = tk.Frame(self, bg="white", padx=10, pady=8)
        bar.pack(fill="x")
        try:
            logo = Image.open(os.path.join(HERE, "assets", "icon.png")).resize((34, 34), Image.LANCZOS)
            self._logo = ImageTk.PhotoImage(logo)
            tk.Label(bar, image=self._logo, bg="white").pack(side="left")
        except Exception:  # noqa: BLE001
            pass
        tk.Label(bar, text=APP, bg="white", fg="#222", font=("Microsoft YaHei UI", 15, "bold")).pack(
            side="left", padx=(6, 18))
        self._btn(bar, "📋 粘贴图片  Ctrl+V", self.on_paste).pack(side="left", padx=3)
        self._btn(bar, "＋ 添加图片", self.add_files).pack(side="left", padx=3)
        self._btn(bar, "清空", self.clear).pack(side="left", padx=3)
        tk.Frame(bar, width=18, bg="white").pack(side="left")
        self._btn(bar, "▶ 全部翻译", self.translate_all, primary=True).pack(side="left", padx=3)
        self._btn(bar, "💾 全部保存", self.save_all, primary=True).pack(side="left", padx=3)
        self._btn(bar, "⚙ 设置", self.settings).pack(side="right", padx=3)
        self.engine_var = tk.StringVar(value=self.cfg.get("engine", "mymemory"))
        eng = ttk.Combobox(bar, textvariable=self.engine_var, values=list(translators.ENGINES),
                           width=10, state="readonly")
        eng.pack(side="right", padx=4)
        eng.bind("<<ComboboxSelected>>", lambda e: self._save_cfg(engine=self.engine_var.get()))
        tk.Label(bar, text="翻译引擎", bg="white", fg="#666").pack(side="right")

        foot = tk.Frame(self, bg="white", padx=10, pady=5)
        foot.pack(fill="x", side="bottom")
        self.status_lbl = tk.Label(foot, text="正在准备识别模型…", bg="white", fg="#555", anchor="w")
        self.status_lbl.pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(foot, length=260, mode="determinate")
        self.progress.pack(side="right")

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=8)

        # ---- 左：缩略图网格 ----
        left = tk.Frame(body, bg=BG)
        self.grid_canvas = tk.Canvas(left, bg=BG, highlightthickness=0, width=2 * (THUMB + int(30 * self.scale)))
        sb = ttk.Scrollbar(left, orient="vertical", command=self.grid_canvas.yview)
        self.grid_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.grid_canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = tk.Frame(self.grid_canvas, bg=BG)
        self.grid_canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda e: self.grid_canvas.configure(
            scrollregion=self.grid_canvas.bbox("all")))
        self.grid_canvas.bind_all("<MouseWheel>", self._wheel)
        body.add(left, weight=0)

        # ---- 中：预览 ----
        mid = tk.Frame(body, bg="white")
        top = tk.Frame(mid, bg="white", padx=8, pady=6)
        top.pack(fill="x")
        for txt, val in (("原图", False), ("译图", True)):
            tk.Radiobutton(top, text=txt, variable=self.show_result, value=val, command=self.redraw,
                           indicatoron=False, width=6, relief="flat", bg="#eef0f3", selectcolor=ACCENT,
                           font=("Microsoft YaHei UI", 10), cursor="hand2").pack(side="left", padx=2)
        self.info = tk.Label(top, text="", bg="white", fg="#666")
        self.info.pack(side="left", padx=12)
        self.preview = tk.Canvas(mid, bg="#e9ebef", highlightthickness=0)
        self.preview.pack(fill="both", expand=True)
        self.preview.bind("<Configure>", lambda e: self.redraw())
        act = tk.Frame(mid, bg="white", padx=8, pady=8)
        act.pack(fill="x")
        self._btn(act, "💾 保存这张", self.save_current, primary=True).pack(side="left", padx=3)
        self._btn(act, "复制译图", self.copy_current).pack(side="left", padx=3)
        self._btn(act, "重新翻译这张", self.retranslate_current).pack(side="left", padx=3)
        self._btn(act, "移除这张", self.remove_current).pack(side="right", padx=3)
        body.add(mid, weight=3)

        # ---- 右：文字表格 ----
        right = tk.Frame(body, bg="white", padx=8, pady=8)
        tk.Label(right, text="识别到的中文", bg="white", fg="#222",
                 font=("Microsoft YaHei UI", 11, "bold")).pack(anchor="w")
        tk.Label(right, text="双击「英文」修改译文 · 双击「✔」关闭/开启 · 双击「对齐」切换",
                 bg="white", fg="#888").pack(anchor="w", pady=(0, 6))
        self.table = ttk.Treeview(right, columns=("use", "zh", "en", "align"), show="headings")
        for col, txt, w in (("use", "✔", 34), ("zh", "中文", 140), ("en", "英文", 230), ("align", "对齐", 62)):
            self.table.heading(col, text=txt)
            self.table.column(col, width=w, anchor="center" if col in ("use", "align") else "w",
                              stretch=col in ("zh", "en"))
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-1>", self.on_table_dclick)
        self.table.bind("<<TreeviewSelect>>", lambda e: self.redraw())
        self.detail_msg = tk.Label(right, text="", bg="white", fg="#e74c3c", wraplength=420, justify="left")
        self.detail_msg.pack(fill="x", pady=4)
        body.add(right, weight=2)

        if DND_FILES:
            for w in (self, self.grid_canvas, self.preview):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self.on_drop)
        self.refresh_grid()

    def _wheel(self, e):
        w = self.winfo_containing(e.x_root, e.y_root)
        while w is not None:
            if w is self.grid_canvas:
                self.grid_canvas.yview_scroll(int(-e.delta / 120), "units")
                return
            w = getattr(w, "master", None)

    # ======================= 导入 =======================
    def _warmup(self):
        try:
            ocr_dummy = Image.new("RGB", (64, 64), "white")
            p = os.path.join(config.data_dir("tmp"), "warmup.png")
            ocr_dummy.save(p)
            ocr(p)
            self.q.put(("msg", "就绪：按 Ctrl+V 粘贴图片，或拖入 / 添加图片"))
        except Exception as ex:  # noqa: BLE001
            self.q.put(("msg", f"识别模型加载失败：{ex}"))

    def add_files(self):
        paths = filedialog.askopenfilenames(title="选择图片", filetypes=[("图片", "*.jpg *.jpeg *.png *.webp *.bmp *.gif")])
        self._add_paths(paths)

    def on_drop(self, e):
        paths = []
        for p in self.tk.splitlist(e.data):
            if os.path.isdir(p):
                paths += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(IMG_EXT))
            elif p.lower().endswith(IMG_EXT):
                paths.append(p)
        self._add_paths(paths)

    def on_paste(self, e=None):
        if e is not None and isinstance(self.focus_get(), (tk.Entry, ttk.Entry)):
            return None  # 正在编辑文字时，走正常粘贴
        try:
            data = ImageGrab.grabclipboard()
        except Exception as ex:  # noqa: BLE001
            self.set_status(f"读取剪贴板失败：{ex}")
            return "break"
        if isinstance(data, Image.Image):
            self.paste_count += 1
            stamp = datetime.datetime.now().strftime("%m%d_%H%M%S")
            p = os.path.join(config.data_dir("pasted"), f"粘贴_{stamp}_{self.paste_count}.png")
            data.convert("RGB").save(p)
            self._add_paths([p], names=[f"粘贴图片{self.paste_count}"])
        elif isinstance(data, list):
            self._add_paths([p for p in data if str(p).lower().endswith(IMG_EXT)])
        else:
            self.set_status("剪贴板里没有图片：先在网页/聊天里右键「复制图片」，或截图后再按 Ctrl+V")
        return "break"

    def _add_paths(self, paths, names=None):
        known = {it.path for it in self.items}
        added = 0
        for i, p in enumerate(paths):
            if p in known:
                continue
            it = Item(p, names[i] if names else os.path.splitext(os.path.basename(p))[0])
            self.items.append(it)
            added += 1
        if added:
            self.refresh_grid()
            if self.cur is None:
                self.select(0)
            self.set_status(f"已添加 {added} 张，共 {len(self.items)} 张 —— 点「全部翻译」开始")

    # ======================= 缩略图网格 =======================
    def _thumb(self, it):
        img = it.result if it.result is not None else Image.open(it.path)
        img = img.convert("RGB")
        img.thumbnail((THUMB, THUMB))
        canvas = Image.new("RGB", (THUMB, THUMB), "white")
        canvas.paste(img, ((THUMB - img.width) // 2, (THUMB - img.height) // 2))
        it.thumb = ImageTk.PhotoImage(canvas)

    def refresh_grid(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()
        if not self.items:
            tk.Label(self.grid_frame, bg=BG, fg="#999", justify="center", font=("Microsoft YaHei UI", 11),
                     text="\n\n按 Ctrl+V 粘贴图片\n\n或把图片拖到这里\n\n或点上方「添加图片」\n\n可一次放多张批量翻译",
                     width=30).pack(padx=10, pady=40)
            return
        for idx, it in enumerate(self.items):
            self._card(idx, it)

    def _card(self, idx, it):
        sel = idx == self.cur
        card = tk.Frame(self.grid_frame, bg="white", padx=6, pady=6, cursor="hand2",
                        highlightthickness=2, highlightbackground=ACCENT if sel else "#e3e5e9")
        card.grid(row=idx // 2, column=idx % 2, padx=6, pady=6, sticky="n")
        if it.thumb is None:
            try:
                self._thumb(it)
            except Exception:  # noqa: BLE001
                pass
        img = tk.Label(card, image=it.thumb, bg="white")
        img.pack()
        text, color = STATUS[it.status]
        tk.Label(card, text=f"{idx + 1}. {it.name[:14]}", bg="white", fg="#333", width=17, anchor="w").pack()
        tk.Label(card, text=text, bg="white", fg=color, font=("Microsoft YaHei UI", 9, "bold")).pack()
        for w in (card, img, *card.winfo_children()):
            w.bind("<Button-1>", lambda e, i=idx: self.select(i))

    def update_card(self, idx):
        it = self.items[idx]
        it.thumb = None
        self.refresh_grid()

    def select(self, idx):
        if not (0 <= idx < len(self.items)):
            return
        prev, self.cur = self.cur, idx
        if prev != idx:
            self.refresh_grid()
        self.fill_table()
        self.redraw()

    # ======================= 表格编辑 =======================
    def fill_table(self):
        self.table.delete(*self.table.get_children())
        self.detail_msg.config(text="")
        if self.cur is None:
            return
        it = self.items[self.cur]
        for i, b in enumerate(it.blocks or []):
            self.table.insert("", "end", iid=str(i),
                              values=("✔" if b["use"] else "", b["text"], b["en"], ALIGN_LABEL[b["align"]]))
        if it.status == "nozh":
            self.detail_msg.config(text="这张图没有识别到中文，保存时会原样保存。", fg="#3498db")
        elif it.status == "error":
            self.detail_msg.config(text=it.error, fg="#e74c3c")
        elif it.blocks is None:
            self.detail_msg.config(text="还没翻译，点「全部翻译」或「重新翻译这张」。", fg="#888")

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
        else:
            self._edit_cell(row, b)
            return
        self.fill_table()
        self.rerender_current()

    def _edit_cell(self, row, b):
        x, y, w, h = self.table.bbox(row, "#3")
        ent = ttk.Entry(self.table, font=("Microsoft YaHei UI", 10))
        ent.insert(0, b["en"])
        ent.select_range(0, "end")
        ent.place(x=x, y=y, width=max(w, 280), height=h)
        ent.focus_set()
        state = {"done": False}

        def done(_e=None):
            if state["done"]:
                return
            state["done"] = True
            b["en"] = ent.get().strip()
            ent.destroy()
            self.fill_table()
            self.rerender_current()
        ent.bind("<Return>", done)
        ent.bind("<FocusOut>", done)
        ent.bind("<Escape>", lambda _e: (state.update(done=True), ent.destroy()))

    # ======================= 预览 =======================
    def redraw(self):
        c = self.preview
        c.delete("all")
        if self.cur is None or self.cur >= len(self.items):
            self.info.config(text="")
            return
        it = self.items[self.cur]
        use_result = self.show_result.get() and it.result is not None
        img = it.result if use_result else Image.open(it.path).convert("RGB")
        cw, ch = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        s = min((cw - 16) / img.width, (ch - 16) / img.height)
        disp = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(disp)
        ox, oy = (cw - disp.width) // 2, (ch - disp.height) // 2
        c.create_image(ox, oy, anchor="nw", image=self._photo)
        if not use_result:
            sel = {int(r) for r in self.table.selection()}
            for i, b in enumerate(it.blocks or []):
                x1, y1, x2, y2 = (v * s for v in b["box"])
                color = "#e53935" if i in sel else ("#1e88e5" if b["use"] else "#9e9e9e")
                c.create_rectangle(ox + x1, oy + y1, ox + x2, oy + y2, outline=color, width=2)
        self.info.config(text=f"第 {self.cur + 1}/{len(self.items)} 张 · {it.name} · {img.width}×{img.height}"
                              f" · {'译图' if use_result else '原图'}")

    # ======================= 翻译 =======================
    def _process(self, idx, force=False):
        it = self.items[idx]
        try:
            it.status = "busy"
            self.q.put(("card", idx))
            if it.blocks is None or force:
                it.blocks = ocr(it.path)
                it.result = None
            if not it.blocks:
                it.status = "nozh"
            else:
                todo = [b for b in it.blocks if not b["en"]]
                if todo:
                    out, used = translators.translate([b["text"] for b in todo], self.cfg)
                    for b, en in zip(todo, out):
                        b["en"] = en
                it.result = self._render(it)
                it.status = "ready"
        except Exception as ex:  # noqa: BLE001
            it.status, it.error = "error", f"出错：{ex}"
        self.q.put(("card", idx))

    def _render(self, it):
        blocks = [dict(b) for b in it.blocks if b["use"] and b["en"]]
        for b in blocks:
            if b.get("align") == "auto":
                b.pop("align")
        return rt.render({"image": it.path, "blocks": blocks}, None,
                         width_scale=float(self.cfg.get("width_scale", 1.35)), auto_group=True)

    def translate_all(self):
        if self.busy:
            return
        todo = [i for i, it in enumerate(self.items) if it.status in ("new", "error")]
        if not todo:
            self.set_status("没有需要翻译的图片" if self.items else "先粘贴或添加图片")
            return
        self.busy = True

        def job():
            from concurrent.futures import ThreadPoolExecutor
            done = [0]
            lock = threading.Lock()
            self.q.put(("progress", (0, len(todo), f"正在翻译 0/{len(todo)} 张…")))

            def one(i):
                self._process(i)
                with lock:
                    done[0] += 1
                    self.q.put(("progress", (done[0], len(todo), f"正在翻译 {done[0]}/{len(todo)} 张…")))
            with ThreadPoolExecutor(max_workers=3) as ex:
                list(ex.map(one, todo))
            fail = sum(1 for i in todo if self.items[i].status == "error")
            self.q.put(("progress", (len(todo), len(todo),
                                     f"翻译完成 {len(todo) - fail}/{len(todo)} 张" + (f"，{fail} 张出错" if fail else "")
                                     + " —— 检查无误后点「全部保存」")))
            self.q.put(("done", None))
        threading.Thread(target=job, daemon=True).start()

    def retranslate_current(self):
        if self.cur is None or self.busy:
            return
        self.busy = True
        idx = self.cur

        def job():
            self._process(idx, force=True)
            self.q.put(("done", None))
        threading.Thread(target=job, daemon=True).start()

    def rerender_current(self):
        if self.cur is None:
            return
        it = self.items[self.cur]
        if not it.blocks:
            return
        try:
            it.result = self._render(it)
            it.status = "ready"
        except Exception as ex:  # noqa: BLE001
            it.status, it.error = "error", f"出错：{ex}"
        self.show_result.set(True)
        self.update_card(self.cur)
        self.redraw()

    # ======================= 保存 =======================
    def _output_image(self, it):
        return (it.result if it.result is not None else Image.open(it.path)).convert("RGB")

    def _file_name(self, idx, it):
        safe = re.sub(r'[\\/:*?"<>|]', "_", it.name)
        return f"{idx + 1:02d}_{safe}_EN.jpg"

    def save_current(self):
        if self.cur is None:
            return
        it = self.items[self.cur]
        if it.status in ("new", "busy"):
            messagebox.showinfo(APP, "这张还没翻译完成")
            return
        p = filedialog.asksaveasfilename(title="保存译图", defaultextension=".jpg",
                                         initialdir=self.cfg.get("save_dir") or os.path.expanduser("~\\Desktop"),
                                         initialfile=self._file_name(self.cur, it),
                                         filetypes=[("JPG 图片", "*.jpg"), ("PNG 图片", "*.png")])
        if not p:
            return
        img = self._output_image(it)
        img.save(p, quality=95) if p.lower().endswith((".jpg", ".jpeg")) else img.save(p)
        it.status = "saved" if it.status == "ready" else it.status
        self._save_cfg(save_dir=os.path.dirname(p))
        self.update_card(self.cur)
        self.set_status(f"已保存：{p}")

    def save_all(self):
        if not self.items:
            return
        pending = [it for it in self.items if it.status in ("new", "busy", "error")]
        if pending and not messagebox.askyesno(APP, f"还有 {len(pending)} 张没有翻译成功，这些会按原图保存。继续吗？"):
            return
        base = filedialog.askdirectory(title="选择保存位置（会在里面新建一个文件夹）",
                                       initialdir=self.cfg.get("save_dir") or os.path.expanduser("~\\Desktop"))
        if not base:
            return
        folder = os.path.join(base, "译图_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
        os.makedirs(folder, exist_ok=True)
        for i, it in enumerate(self.items):
            self._output_image(it).save(os.path.join(folder, self._file_name(i, it)), quality=95)
            if it.status == "ready":
                it.status = "saved"
        self._save_cfg(save_dir=base)
        self.refresh_grid()
        self.set_status(f"已保存 {len(self.items)} 张到：{folder}")
        subprocess.Popen(["explorer", os.path.normpath(folder)])

    def copy_current(self):
        if self.cur is None:
            return
        try:
            clipboard_win.copy_image(self._output_image(self.items[self.cur]))
            self.set_status("译图已复制，可以直接 Ctrl+V 粘贴到网页后台或聊天里")
        except Exception as ex:  # noqa: BLE001
            self.set_status(f"复制失败：{ex}")

    def remove_current(self):
        if self.cur is None:
            return
        del self.items[self.cur]
        self.cur = min(self.cur, len(self.items) - 1) if self.items else None
        self.refresh_grid()
        self.fill_table()
        self.redraw()

    def clear(self):
        if self.busy:
            return
        self.items.clear()
        self.cur = None
        self.refresh_grid()
        self.fill_table()
        self.redraw()
        self.progress["value"] = 0
        self.set_status("已清空")

    # ======================= 其他 =======================
    def set_status(self, text):
        self.status_lbl.config(text=text)

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "card":
                    self.update_card(val)
                    if val == self.cur:
                        self.fill_table()
                        self.redraw()
                elif kind == "progress":
                    n, total, text = val
                    self.progress["maximum"] = max(total, 1)
                    self.progress["value"] = n
                    self.set_status(text)
                elif kind == "msg":
                    self.set_status(val)
                elif kind == "done":
                    self.busy = False
        except queue.Empty:
            pass
        self.after(120, self._poll)

    def _save_cfg(self, **kw):
        self.cfg.update(kw)
        config.save(self.cfg)

    def settings(self):
        win = tk.Toplevel(self)
        win.title("设置")
        win.transient(self)
        win.configure(bg="white", padx=12, pady=10)
        fields = [("baidu_appid", "百度翻译 APP ID（可选）"), ("baidu_secret", "百度翻译 密钥（可选）"),
                  ("proxy", "谷歌翻译代理（可选，如 http://127.0.0.1:10809）"),
                  ("width_scale", "英文最大宽度倍数（默认 1.35）")]
        vars_ = {}
        for r, (k, label) in enumerate(fields):
            tk.Label(win, text=label, bg="white").grid(row=r, column=0, sticky="w", pady=5)
            v = tk.StringVar(value=str(self.cfg.get(k, "")))
            ttk.Entry(win, textvariable=v, width=46, show="*" if k == "baidu_secret" else "").grid(
                row=r, column=1, padx=8, pady=5)
            vars_[k] = v
        tk.Label(win, text=f"设置只保存在本机：{config.CONFIG_PATH}\n译图 {VERSION}", bg="white", fg="#888",
                 justify="left").grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(8, 0))

        def ok():
            vals = {k: v.get().strip() for k, v in vars_.items()}
            try:
                vals["width_scale"] = float(vals["width_scale"] or 1.35)
            except ValueError:
                vals["width_scale"] = 1.35
            self._save_cfg(**vals)
            win.destroy()
        self._btn(win, "保存", ok, primary=True).grid(row=len(fields) + 1, column=1, sticky="e", pady=10)


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("YiTu.ImageTranslator")
        except Exception:  # noqa: BLE001
            pass
    YiTu().mainloop()


if __name__ == "__main__":
    main()
