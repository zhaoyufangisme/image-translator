"""生成「译图」图标：圆角方块渐变底 + 白色「译」字 + 右下角 EN 角标。输出 icon.ico / icon.png。"""
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1024


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make():
    top, bottom = (255, 122, 69), (232, 48, 92)          # 橙 → 玫红（电商暖色）
    grad = Image.new("RGB", (S, S))
    px = grad.load()
    for y in range(S):
        for x in range(S):
            t = (x * 0.35 + y * 0.65) / S
            px[x, y] = lerp(top, bottom, min(1, t))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=255)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(icon)
    zh = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 600)
    l, t, r, b = d.textbbox((0, 0), "译", font=zh)
    d.text(((S - (r - l)) / 2 - l - 40, (S - (b - t)) / 2 - t - 40), "译", font=zh, fill="white")

    # 右下角 EN 角标
    bx1, by1, bx2, by2 = 600, 640, 930, 900
    d.rounded_rectangle([bx1, by1, bx2, by2], radius=70, fill="white")
    en = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 190)
    l, t, r, b = d.textbbox((0, 0), "EN", font=en)
    d.text((bx1 + (bx2 - bx1 - (r - l)) / 2 - l, by1 + (by2 - by1 - (b - t)) / 2 - t), "EN", font=en,
           fill=(232, 48, 92))

    icon.save(os.path.join(HERE, "icon.png"))
    icon.save(os.path.join(HERE, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                                     (128, 128), (256, 256)])
    icon.resize((128, 128), Image.LANCZOS).save(os.path.join(HERE, "icon_128.png"))


if __name__ == "__main__":
    make()
