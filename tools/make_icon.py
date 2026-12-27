"""生成黑白 K 线桌面图标（需在带 Pillow 的环境运行一次；运行时不依赖 Pillow）。"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "desktop" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

SIZE = 512
SCALE = 4


def render_icon() -> Image.Image:
    s = SIZE * SCALE
    tile = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    # 中性灰阶渐变，顶部纯白、底部银灰；全程不使用品牌金或冷色。
    gradient = Image.new("RGB", (s, s))
    gp = gradient.load()
    for y in range(s):
        for x in range(s):
            t = (x * 0.25 + y * 0.75) / s
            v = int(0xFF + (0xC8 - 0xFF) * t)
            gp[x, y] = (v, v, v)
    mask = Image.new("L", (s, s), 0)
    margin = 22 * SCALE
    ImageDraw.Draw(mask).rounded_rectangle(
        (margin, margin, s - margin, s - margin), radius=150 * SCALE, fill=255
    )
    tile.paste(gradient.convert("RGBA"), (0, 0), mask)

    draw = ImageDraw.Draw(tile)
    ink = (16, 16, 16, 255)
    # 三根依次抬升的蜡烛：细影线 + 圆角实体。
    candles = [
        (158, 168, 406, 246, 358),
        (256, 118, 390, 188, 326),
        (354, 76, 348, 132, 278),
    ]
    for cx, wick_top, wick_bottom, body_top, body_bottom in candles:
        cx *= SCALE
        wick_half = 7 * SCALE
        body_half = 28 * SCALE
        draw.rounded_rectangle(
            (cx - wick_half, wick_top * SCALE, cx + wick_half, wick_bottom * SCALE),
            radius=wick_half,
            fill=ink,
        )
        draw.rounded_rectangle(
            (cx - body_half, body_top * SCALE, cx + body_half, body_bottom * SCALE),
            radius=10 * SCALE,
            fill=ink,
        )
    return tile.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    icon = render_icon()
    icon.resize((256, 256), Image.Resampling.LANCZOS).save(OUT / "icon.png")
    icon.save(OUT / "icon.ico", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print("saved", OUT / "icon.png", OUT / "icon.ico")
