"""Layout que coloca os itens lado a lado e quebra para a linha seguinte quando falta espaço.

Itens podem formar grupos (start_group): se tudo couber numa linha, fica numa linha só; senão, cada grupo
começa numa linha própria e quebra só entre os seus itens (os grupos nunca dividem uma linha)."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout


class FlowLayout(QLayout):
    def __init__(self, parent=None, h_spacing: int = 6, v_spacing: int = 8):
        super().__init__(parent)
        self._items = []
        self._group_starts: set = set()     # widgets que iniciam um novo grupo
        self._h = h_spacing
        self._v = v_spacing
        self.setContentsMargins(0, 0, 0, 0)

    def start_group(self, widget):
        """O `widget` (já adicionado) passa a iniciar um novo grupo."""
        self._group_starts.add(widget)

    # ---- interface de QLayout
    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._visible():
            size = size.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    # ---- posicionamento
    def _visible(self):
        return [it for it in self._items if not (it.widget() and it.widget().isHidden())]

    def _arrange(self, rect: QRect, apply: bool) -> int:
        m = self.contentsMargins()
        area = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        items = self._visible()
        total = sum(it.sizeHint().width() for it in items) + self._h * max(0, len(items) - 1)
        split_groups = total > area.width()     # não cabe tudo numa linha: cada grupo em linhas próprias
        rows: list[list] = [[]]
        x = 0
        for it in items:
            w = it.sizeHint().width()
            new_group = split_groups and it.widget() in self._group_starts
            if rows[-1] and (new_group or x + w > area.width()):
                rows.append([])
                x = 0
            rows[-1].append(it)
            x += w + self._h
        y = area.y()
        for row in rows:
            if not row:
                continue
            row_h = max(it.sizeHint().height() for it in row)
            x = area.x()
            for it in row:
                hint = it.sizeHint()
                if apply:   # centraliza verticalmente na linha (chips e caixa de idioma têm alturas diferentes)
                    it.setGeometry(QRect(QPoint(x, y + (row_h - hint.height()) // 2), hint))
                x += hint.width() + self._h
            y += row_h + self._v
        return y - self._v - area.y() + m.top() + m.bottom() if rows[0] else 0
