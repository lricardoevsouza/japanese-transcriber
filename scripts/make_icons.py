"""Gera assets/icon.png, icon.ico (e icon.icns no macOS) — rode uma vez."""
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
OUT.mkdir(exist_ok=True)
app = QGuiApplication([])


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    m = size * 0.06
    path.addRoundedRect(QRectF(m, m, size - 2 * m, size - 2 * m), size * 0.2, size * 0.2)
    p.fillPath(path, QColor("#c62828"))
    p.setPen(QColor("white"))
    f = QFont()
    f.setPixelSize(int(size * 0.56))
    f.setBold(True)
    p.setFont(f)
    p.drawText(QRectF(0, -size * 0.04, size, size), Qt.AlignCenter, "字")
    p.end()
    return img


draw(1024).save(str(OUT / "icon.png"))
draw(256).save(str(OUT / "icon.ico"))
if sys.platform == "darwin":
    iconset = OUT / "icon.iconset"
    iconset.mkdir(exist_ok=True)
    for s in (16, 32, 64, 128, 256, 512):
        draw(s).save(str(iconset / f"icon_{s}x{s}.png"))
        draw(s * 2).save(str(iconset / f"icon_{s}x{s}@2x.png"))
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "icon.icns")], check=True)
    import shutil
    shutil.rmtree(iconset)
print("ícones gerados em", OUT)
