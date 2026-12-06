"""Legenda flutuante (sempre visível) sobre qualquer aplicativo."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QLabel, QSizeGrip, QSizePolicy, QVBoxLayout, QWidget

from ..i18n import t
from ..japanese import kana_line, romaji_line


def subtitle_block(text: str, tokens: list, tr: str, opts: dict, font_size: float, dim: bool = False) -> str:
    """HTML de uma frase da legenda (japonês, kana, romaji e tradução, conforme `opts`), usado pela
    legenda flutuante e pela legenda dentro do vídeo."""
    a = 0.55 if dim else 1.0

    def c(rgb):
        return f"rgba({rgb},{a})"

    fs = font_size
    out = []
    if opts.get("ja") and text:
        out.append(f"<div style='font-size:{fs:.0f}px; color:{c('255,255,255')}'>{escape(text)}</div>")
    if opts.get("kana") and tokens:
        out.append(f"<div style='font-size:{fs * 0.75:.0f}px; color:{c('159,208,255')}'>"
                   f"{escape(kana_line(tokens))}</div>")
    if opts.get("romaji") and tokens:
        out.append(f"<div style='font-size:{fs * 0.7:.0f}px; color:{c('208,208,208')}'>"
                   f"{escape(romaji_line(tokens))}</div>")
    if opts.get("tr") and tr:
        out.append(f"<div style='font-size:{fs * 0.8:.0f}px; color:{c('182,240,176')}'><i>{escape(tr)}</i></div>")
    return "".join(out)


class Overlay(QWidget):
    closed = Signal()
    geometryChanged = Signal(list)

    def __init__(self, font_size=22, opacity=0.78):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle(t("Legenda"))
        self.font_size = font_size
        self.opacity = opacity
        self.opts = dict(ja=True, kana=True, romaji=True, tr=True, lang="en")
        self._segs: list[dict] = []
        self._partial = ""
        self._partial_tokens: list = []
        self._partial_tr = ""
        self._drag: QPoint | None = None

        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.RichText)
        self.label.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        # o texto nunca define o tamanho da janela: ela fica do tamanho que o usuário deixar
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.label.setMinimumSize(1, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 10, 18, 4)
        lay.addWidget(self.label, 1)
        grip = QSizeGrip(self)
        lay.addWidget(grip, 0, Qt.AlignRight | Qt.AlignBottom)
        self.setToolTip(t("Arraste para mover • canto inferior direito para redimensionar • "
                          "roda do mouse para mudar o tamanho da fonte • duplo clique para ocultar"))
        self.setMinimumSize(240, 60)
        self.resize(900, 190)
        self._render()

    def set_options(self, **opts):
        self.opts.update(opts)
        self._render()

    def set_style(self, font_size: int, opacity: float):
        self.font_size, self.opacity = font_size, opacity
        self._render()
        self.update()

    def show_segment(self, seg: dict | None):
        """Nova frase confirmada: ela passa a ser a principal e a anterior continua visível."""
        if seg is None:
            self._segs = []
        elif self._segs and self._segs[-1].get("id") == seg.get("id"):
            self._segs[-1] = seg            # atualização (ex.: tradução chegou)
        else:
            self._segs = (self._segs + [seg])[-2:]
        self._partial = ""
        self._partial_tokens = []
        self._partial_tr = ""
        self._render()

    def update_segment(self, seg: dict):
        for i, s in enumerate(self._segs):
            if s.get("id") == seg.get("id"):
                self._segs[i] = seg
                self._render()

    def show_partial(self, text: str, tokens: list | None = None):
        if text != self._partial:
            self._partial_tr = "" if not text else self._partial_tr
        self._partial = text
        self._partial_tokens = tokens or []
        self._render()

    def show_partial_translation(self, text: str, lang: str, tr: str):
        if lang == self.opts["lang"] and self._partial and (text == self._partial or not self._partial_tr):
            self._partial_tr = tr
            self._render()

    def _block(self, text: str, tokens: list, tr: str, scale: float, dim: bool) -> str:
        return subtitle_block(text, tokens, tr, self.opts, self.font_size * scale, dim)

    def _html(self, scale: float, with_previous: bool) -> str:
        o = self.opts
        blocks = []
        if self._partial:
            segs = self._segs[-1:] if with_previous else []
        else:
            segs = self._segs[-2:] if with_previous else self._segs[-1:]
        for n, seg in enumerate(segs):
            newest = n == len(segs) - 1 and not self._partial
            tr = seg.get("translations", {}).get(o["lang"], "")
            blocks.append(self._block(seg.get("text", ""), seg.get("tokens", []), tr,
                                      scale * (1.0 if newest else 0.8), dim=not newest))
        if self._partial:
            blocks.append(self._block(self._partial, self._partial_tokens, self._partial_tr, scale, dim=False))
        blocks = [b for b in blocks if b]
        if not blocks:
            blocks = [f"<div style='font-size:{int(self.font_size * 0.7)}px; color:#bbbbbb'>"
                      + t("Aguardando fala em japonês…") + "</div>"]
        return "<div style='margin-bottom:6px'></div>".join(blocks)

    def _render(self):
        """Encaixa o texto no tamanho atual: primeiro tira a frase anterior, depois reduz a fonte.
        A janela nunca é movida nem redimensionada pelo programa."""
        w = max(50, self.label.width())
        h = max(20, self.label.height())
        attempts = [(1.0, True), (1.0, False), (0.9, False), (0.8, False), (0.7, False), (0.6, False)]
        for scale, prev in attempts:
            html = self._html(scale, prev)
            self.label.setText(html)
            if self.label.heightForWidth(w) <= h:
                return

    def ensure_visible(self, default: QRect | None = None):
        """Se a legenda estiver fora de todas as telas (ex.: monitor desconectado), traz de volta."""
        g = self.frameGeometry()
        for scr in QGuiApplication.screens():
            inter = scr.availableGeometry().intersected(g)
            if inter.width() >= 120 and inter.height() >= 40:
                return
        self.recenter()

    def recenter(self):
        scr = (QGuiApplication.primaryScreen()).availableGeometry()
        w, h = min(1000, int(scr.width() * 0.7)), 190
        self.setGeometry(scr.center().x() - w // 2, scr.bottom() - h - 60, w, h)
        self._emit_geom()

    # ------------------------------------------------------------------ eventos
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(0, 0, 0, int(255 * self.opacity)))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(self.rect(), 14, 14)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None
        self._emit_geom()

    def mouseDoubleClickEvent(self, e):
        self.hide()
        self.closed.emit()

    def wheelEvent(self, e):
        self.font_size = max(10, min(72, self.font_size + (1 if e.angleDelta().y() > 0 else -1)))
        self._render()
        self._emit_geom()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._render()
        self._emit_geom()

    def showEvent(self, e):
        super().showEvent(e)
        self.ensure_visible()
        self._render()

    def _emit_geom(self):
        g = self.geometry()
        self.geometryChanged.emit([g.x(), g.y(), g.width(), g.height(), self.font_size])
