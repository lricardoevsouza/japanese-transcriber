"""Aba Vocabulário: as palavras diferentes da sessão, com filtros por categoria e nível do JLPT."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..i18n import t
from ..vocabulary import CATEGORY_LABEL
from . import theme
from .icons import icon
from .transcript_view import SearchableBrowser

# cor de fundo do selo de cada nível do JLPT (claro, escuro)
JLPT_COLORS = {5: ("#dcfce7", "#14532d"), 4: ("#dbeafe", "#1e3a8a"), 3: ("#fef9c3", "#713f12"),
               2: ("#ffedd5", "#7c2d12"), 1: ("#fee2e2", "#7f1d1d")}


class FilterPopup(QFrame):
    """Painel suspenso de filtros no estilo do app: cartão arredondado com caixas de seleção
    (como as do cartão da legenda) e atalhos "Marcar todas" / "Desmarcar todas"."""

    def __init__(self, items: list[tuple], checked, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("filterPopup")
        outer.addWidget(box)
        v = QVBoxLayout(box)
        v.setContentsMargins(12, 10, 12, 8)
        v.setSpacing(7)
        self.boxes: dict = {}
        for key, text in items:
            cb = QCheckBox(text)
            cb.setChecked(key in checked)
            cb.setCursor(Qt.PointingHandCursor)
            v.addWidget(cb)
            self.boxes[key] = cb
        line = QFrame()
        line.setObjectName("divider")
        v.addSpacing(2)
        v.addWidget(line)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.btn_all = QPushButton(t("Marcar todas"))
        self.btn_none = QPushButton(t("Desmarcar todas"))
        for btn in (self.btn_all, self.btn_none):
            btn.setObjectName("ghost")
            btn.setCursor(Qt.PointingHandCursor)
            row.addWidget(btn)
        row.addStretch(1)
        v.addLayout(row)

    def show_below(self, anchor: QWidget):
        self.adjustSize()
        self.move(anchor.mapToGlobal(QPoint(0, anchor.height() + 4)))
        self.show()


class DropdownButton(QPushButton):
    """Botão com cara de campo de seleção (seta à direita) que abre um FilterPopup."""

    def __init__(self, popup: FilterPopup, parent=None):
        super().__init__(parent)
        self.setObjectName("dropdown")
        self.setCursor(Qt.PointingHandCursor)
        self.setLayoutDirection(Qt.RightToLeft)       # ícone (seta) depois do texto
        self.popup = popup
        self.clicked.connect(lambda: self.popup.show_below(self))
        self.refresh_icon()

    def refresh_icon(self):
        self.setIcon(icon("chevron-down", theme.current().muted, 14))
        self.setIconSize(QSize(14, 14))


class VocabularyView(SearchableBrowser):
    wordClicked = Signal(int, QPoint)     # índice em `words`, posição global

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(self._on_anchor)
        self.setUndoRedoEnabled(False)
        self.document().setDocumentMargin(14)
        self.words: list[dict] = []        # palavra + info (leitura, romaji, jlpt, gloss, tr)
        self.visible_idx: list[int] = []
        self.opts = dict(ja=True, kana=True, romaji=True, tr=True, lang="en")
        self.notice = ""
        self.empty_text = ""
        self.base_size = 16

    # ------------------------------------------------------------------ estado
    def set_font_size(self, size: int):
        self.base_size = size
        self.rerender()

    def set_options(self, **opts):
        self.opts.update(opts)
        self.rerender()

    def set_words(self, words: list[dict], visible_idx: list[int]):
        self.words = words
        self.visible_idx = visible_idx
        self.rerender()

    # ------------------------------------------------------------------ renderização
    def _fmt(self, color, scale=1.0, italic=False, bold=False, anchor=None, bg=None):
        f = QTextCharFormat()
        f.setForeground(QColor(color))
        f.setFontPointSize(max(6.0, self.base_size * scale))
        f.setFontItalic(italic)
        if bold:
            f.setFontWeight(QFont.DemiBold)
        if anchor:
            f.setAnchor(True)
            f.setAnchorHref(anchor)
        if bg:
            f.setBackground(QColor(bg))
        return f

    def _new_line(self, cur: QTextCursor, top: float = 0, bottom: float = 0):
        bf = QTextBlockFormat()
        bf.setTopMargin(top)
        bf.setBottomMargin(bottom)
        bf.setLineHeight(115, 1)
        if cur.position() == 0 and cur.block().length() == 1:
            cur.setBlockFormat(bf)
        else:
            cur.insertBlock(bf)

    def rerender(self):
        sb = self.verticalScrollBar().value()
        tk = theme.current()
        self._search_colors()
        self.document().clear()
        cur = QTextCursor(self.document())
        cur.beginEditBlock()
        o = self.opts
        if self.notice:
            self._new_line(cur, bottom=8)
            cur.insertText(self.notice, self._fmt(tk.muted, 0.75, italic=True))
        if not self.visible_idx and self.empty_text:
            self._new_line(cur, top=8)
            cur.insertText(self.empty_text, self._fmt(tk.muted, 0.85))
        for i in self.visible_idx:
            w = self.words[i]
            anchor = f"voc:{i}"
            lines = []
            if o["ja"]:
                lines.append(("ja", w["form"]))
            if o["kana"] and (w["reading"] != w["form"] or not o["ja"]):
                lines.append(("kana", w["reading"]))
            if not lines:      # nem japonês nem kana: a palavra continua visível para poder clicar
                lines.append(("ja", w["form"]))
            for n, (kind, text) in enumerate(lines):
                self._new_line(cur, top=6 if n == 0 else 0)
                if kind == "ja":
                    cur.insertText(text, self._fmt(tk.text, 1.2, bold=True, anchor=anchor))
                else:
                    cur.insertText(text, self._fmt(tk.kana, 0.95, anchor=anchor))
                if n == 0:
                    self._badges(cur, w, tk)
            if o["romaji"] and w["romaji"]:
                self._new_line(cur)
                cur.insertText(w["romaji"], self._fmt(tk.romaji, 0.9))
            if o["tr"]:
                self._new_line(cur)
                tr = w.get("tr")
                if tr is None:
                    tr = "…"
                elif not tr:
                    tr = t("(sem entrada no dicionário)")
                cur.insertText(tr, self._fmt(tk.translation, 0.92, italic=True))
            bf = cur.blockFormat()
            bf.setBottomMargin(8)
            cur.setBlockFormat(bf)
        cur.endEditBlock()
        self.verticalScrollBar().setValue(sb)
        self._refresh_search()

    def _badges(self, cur: QTextCursor, w: dict, tk):
        cur.insertText("   ", self._fmt(tk.muted, 0.7))
        cur.insertText(t(CATEGORY_LABEL[w["cat"]]), self._fmt(tk.muted, 0.68))
        n = w.get("jlpt") or 0
        if n:
            cur.insertText("  ", self._fmt(tk.muted, 0.68))
            light, dark = JLPT_COLORS[n]
            cur.insertText(f" N{n} ", self._fmt(tk.text, 0.66, bold=True, bg=dark if tk.dark else light))
        if w["count"] > 1:
            cur.insertText(f"  ×{w['count']}", self._fmt(tk.faint, 0.68))

    # ------------------------------------------------------------------ eventos
    def _on_anchor(self, url: QUrl):
        href = url.toString()
        if href.startswith("voc:"):
            self.wordClicked.emit(int(href[4:]), QCursor.pos())

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.set_font_size(max(9, min(40, self.base_size + (1 if e.angleDelta().y() > 0 else -1))))
            return
        super().wheelEvent(e)
