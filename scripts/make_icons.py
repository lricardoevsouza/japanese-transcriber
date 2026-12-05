"""Gera assets/icon.png, icon.ico, logo.png (e icon.icns no macOS) — rode após mudar o desenho.

Desenho: quadrado vermelho arredondado, círculo branco no centro (a bandeira do Japão ao contrário) e o
caractere 字 grande, em cinza-escuro um pouco transparente e de traço fino, maior que o círculo."""
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
OUT.mkdir(exist_ok=True)
app = QGuiApplication([])

RED = "#c62828"
CIRCLE = 0.48       # diâmetro do círculo em relação ao quadrado
GLYPH = 0.86        # tamanho do caractere em relação ao quadrado
GLYPH_COLOR = (58, 58, 58, 190)   # cinza-escuro, um pouco transparente (RGBA)


def tile(size: float, p: QPainter, x0: float = 0, y0: float = 0):
    """Desenha o quadrado do ícone (sem margem) em (x0, y0)."""
    path = QPainterPath()
    path.addRoundedRect(QRectF(x0, y0, size, size), size * 0.22, size * 0.22)
    p.fillPath(path, QColor(RED))
    cx, cy = x0 + size / 2, y0 + size / 2
    d = size * CIRCLE
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("white"))
    p.drawEllipse(QRectF(cx - d / 2, cy - d / 2, d, d))
    f = QFont()
    f.setPixelSize(int(size * GLYPH))
    glyph = QPainterPath()
    glyph.addText(QPointF(0, 0), f, "字")
    r = glyph.boundingRect()
    glyph.translate(cx - r.center().x(), cy - r.center().y())
    p.fillPath(glyph, QColor(*GLYPH_COLOR))


def draw(size: int, margin: float = 0.06) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    m = size * margin
    tile(size - 2 * m, p, m, m)
    p.end()
    return img


draw(1024).save(str(OUT / "icon.png"))
draw(256).save(str(OUT / "icon.ico"))
draw(128, margin=0).save(str(OUT / "logo.png"))     # logo da barra lateral (sem margem)
if sys.platform == "darwin":
    iconset = OUT / "icon.iconset"
    iconset.mkdir(exist_ok=True)
    for s in (16, 32, 64, 128, 256, 512):
        draw(s).save(str(iconset / f"icon_{s}x{s}.png"))
        draw(s * 2).save(str(iconset / f"icon_{s}x{s}@2x.png"))
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "icon.icns")], check=True)
    shutil.rmtree(iconset)
print("ícones gerados em", OUT)
