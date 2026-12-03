"""可缩放、可拖动的图片查看画布：滚轮放大/缩小（以鼠标位置为中心），按住左键拖动，
双击或按「适应窗口」恢复整张显示。只缩放可见区域，大图也流畅。"""
import tkinter as tk

from PIL import Image, ImageTk


class ZoomView(tk.Canvas):
    MAX_SCALE = 8.0

    def __init__(self, master, on_double=None, **kw):
        kw.setdefault("bg", "#e9ebef")
        kw.setdefault("highlightthickness", 0)
        super().__init__(master, **kw)
        self.img = None
        self.boxes = []          # [(x1, y1, x2, y2, color)]
        self.auto = True         # True = 自动适应窗口
        self.s = 1.0
        self.ox = self.oy = 0.0  # 图片左上角在画布中的位置
        self._drag = None
        self._moved = False
        self._photo = None
        self.on_double = on_double
        self.config(cursor="fleur")
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.bind("<Double-1>", self._double)
        self.bind("<Button-3>", lambda e: self.fit())

    # ---------- 外部接口 ----------
    def set_image(self, img, boxes=(), keep_view=False):
        self.img = img
        self.boxes = list(boxes)
        if not keep_view:
            self.auto = True
        self.draw()

    def fit(self):
        self.auto = True
        self.draw()

    def zoom_by(self, factor, cx=None, cy=None):
        if self.img is None:
            return
        cw, ch = self.winfo_width(), self.winfo_height()
        cx = cw / 2 if cx is None else cx
        cy = ch / 2 if cy is None else cy
        fit = self._fit_scale()
        new = min(max(self.s * factor, fit * 0.5), max(self.MAX_SCALE, fit))
        ix, iy = (cx - self.ox) / self.s, (cy - self.oy) / self.s   # 鼠标下的图片坐标保持不动
        self.s = new
        self.ox, self.oy = cx - ix * new, cy - iy * new
        self.auto = False
        self.draw()

    def on_wheel(self, e):
        self.zoom_by(1.2 if e.delta > 0 else 1 / 1.2, e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty())

    # ---------- 内部 ----------
    def _fit_scale(self):
        cw, ch = max(self.winfo_width(), 50), max(self.winfo_height(), 50)
        return min((cw - 16) / self.img.width, (ch - 16) / self.img.height)

    def _press(self, e):
        self._drag = (e.x, e.y, self.ox, self.oy)

    def _motion(self, e):
        if self._drag is None or self.img is None:
            return
        x0, y0, ox0, oy0 = self._drag
        self.ox, self.oy = ox0 + e.x - x0, oy0 + e.y - y0
        self.auto = False
        self.draw()

    def _double(self, e):
        if self.on_double:
            self.on_double()
        else:
            self.fit()

    def draw(self):
        self.delete("all")
        if self.img is None:
            return
        cw, ch = max(self.winfo_width(), 50), max(self.winfo_height(), 50)
        W, H = self.img.size
        if self.auto:
            self.s = self._fit_scale()
            self.ox, self.oy = (cw - W * self.s) / 2, (ch - H * self.s) / 2
        else:  # 不让图片被拖得完全看不见
            dw, dh = W * self.s, H * self.s
            self.ox = min(max(self.ox, 60 - dw), cw - 60)
            self.oy = min(max(self.oy, 60 - dh), ch - 60)
        s = self.s
        # 只裁出可见部分再缩放
        x0, y0 = max(0.0, -self.ox / s), max(0.0, -self.oy / s)
        x1, y1 = min(W, (cw - self.ox) / s), min(H, (ch - self.oy) / s)
        if x1 > x0 and y1 > y0:
            crop = self.img.crop((int(x0), int(y0), int(x1 + 1), int(y1 + 1)))
            dw, dh = max(1, round(crop.width * s)), max(1, round(crop.height * s))
            method = Image.LANCZOS if s < 1 else (Image.NEAREST if s >= 3 else Image.BICUBIC)
            self._photo = ImageTk.PhotoImage(crop.resize((dw, dh), method))
            self.create_image(self.ox + int(x0) * s, self.oy + int(y0) * s, anchor="nw", image=self._photo)
        for x1b, y1b, x2b, y2b, color in self.boxes:
            self.create_rectangle(self.ox + x1b * s, self.oy + y1b * s, self.ox + x2b * s, self.oy + y2b * s,
                                  outline=color, width=2)
        pct = f"{s * 100:.0f}%"
        t = self.create_text(cw - 12, ch - 10, anchor="se", text=f"{pct}  ·  滚轮缩放 · 按住拖动 · 右键适应窗口",
                             fill="white", font=("Microsoft YaHei UI", 9))
        bx1, by1, bx2, by2 = self.bbox(t)
        r = self.create_rectangle(bx1 - 8, by1 - 4, bx2 + 8, by2 + 4, fill="#333333", outline="")
        self.tag_lower(r, t)
