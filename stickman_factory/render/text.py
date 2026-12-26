"""Bengali-safe captions: Pillow + raqm shapes the text, skia composites it."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import skia
from PIL import Image, ImageDraw, ImageFont, features

FONTS = ["/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
         str(Path(__file__).resolve().parents[2] / "assets/fonts/NotoSansBengali-Bold.ttf")]


def font_path() -> str:
    if not features.check("raqm"):
        raise RuntimeError("Pillow was built without raqm; Bengali text would render incorrectly.")
    for f in FONTS:
        if Path(f).exists():
            return f
    raise RuntimeError("Noto Sans Bengali Bold not found. Install the fonts-noto-core package.")


class TextCache:
    def __init__(self):
        self.path = font_path()
        self.fonts, self.images = {}, {}

    def _font(self, size):
        if size not in self.fonts:
            self.fonts[size] = ImageFont.truetype(self.path, size, layout_engine=ImageFont.Layout.RAQM)
        return self.fonts[size]

    def _word(self, text, size, color):
        key = (text, size, color)
        if key not in self.images:
            font = self._font(size)
            stroke = max(4, size // 11)
            l, t, r, b = font.getbbox(text, stroke_width=stroke)
            asc, desc = font.getmetrics()
            img = Image.new("RGBA", (r - l + 12, asc + desc + stroke * 2 + 12), (0, 0, 0, 0))
            ImageDraw.Draw(img).text((6 - l, 6 + stroke), text, font=font, fill=color + (255,),
                                     stroke_width=stroke, stroke_fill=(18, 12, 30, 255))
            arr = np.array(img)
            self.images[key] = skia.Image.fromarray(arr, colorType=skia.kRGBA_8888_ColorType,
                                                    alphaType=skia.kUnpremul_AlphaType)
        return self.images[key]

    def _wrap(self, text, size, max_width):
        font, lines, cur = self._font(size), [], []
        for word in text.split():
            if cur and font.getlength(" ".join(cur + [word])) > max_width:
                lines.append(cur)
                cur = []
            cur.append(word)
        return lines + [cur] if cur else lines

    def _put(self, canvas, img, x, y, alpha):
        paint = skia.Paint(AntiAlias=True)
        paint.setAlphaf(max(0.0, min(1.0, alpha)))
        canvas.drawImage(img, x, y, skia.SamplingOptions(skia.FilterMode.kLinear), paint)

    def draw(self, canvas, text, y, size, color, alpha, max_width=940, spacing_box=False):
        for li, words in enumerate(self._wrap(text, size, max_width)):
            img = self._word(" ".join(words), size, color)
            self._put(canvas, img, (1080 - img.width()) / 2, y + li * size * 1.4, alpha)

    def draw_caption(self, canvas, text, y, size, accent, alpha, progress):
        """Centered caption; the word being spoken is tinted."""
        lines = self._wrap(text, size, 900)
        words = [w for line in lines for w in line]
        total = sum(len(w) + 1 for w in words)
        active, acc = len(words) - 1, 0
        for idx, w in enumerate(words):
            acc += len(w) + 1
            if progress * total <= acc:
                active = idx
                break
        space = self._font(size).getlength(" ")
        n = 0
        for li, line in enumerate(lines):
            imgs = [self._word(w, size, accent if n + j == active else (255, 255, 255)) for j, w in enumerate(line)]
            width = sum(i.width() - 12 for i in imgs) + space * (len(line) - 1)
            x = (1080 - width) / 2
            for img in imgs:
                self._put(canvas, img, x - 6, y + li * size * 1.45, alpha)
                x += img.width() - 12 + space
            n += len(line)
