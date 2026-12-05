"""Texto da sessão: palavras clicáveis, atualização ao vivo e destaque sincronizado com o áudio."""
from __future__ import annotations

import bisect

from PySide6.QtCore import QPoint, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QTextBrowser, QTextEdit

from ..i18n import t
from ..japanese import PUNCT_POS, group_words, kana_line, romaji_line
from . import theme


def is_dark(widget) -> bool:
    return widget.palette().window().color().lightness() < 128


def fmt_time(t: float) -> str:
    t = int(max(0, t))
    h, m, s = t // 3600, t // 60 % 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class SearchableBrowser(QTextBrowser):
    """Texto com busca: destaca todas as ocorrências e percorre os resultados (Enter / Shift+Enter).
    Subclasses chamam _refresh_search() depois de mudar o texto e podem pôr destaques próprios em
    _play_sels."""
    searchChanged = Signal(int, int)          # resultado atual (0 = nenhum), total

    def __init__(self, parent=None):
        super().__init__(parent)
        self._play_sels: list = []
        self._query = ""
        self._matches: list[tuple[int, int]] = []
        self._match_idx = -1
        self._search_colors()

    def _search_colors(self):
        tk = theme.current()
        self.c_match = QColor("#5a3412" if tk.dark else "#fed7aa")         # resultados da busca
        self.c_match_cur = QColor("#c2410c" if tk.dark else "#fb923c")     # resultado atual

    # ------------------------------------------------------------------ busca
    def search(self, query: str) -> None:
        """Destaca todas as ocorrências (em japonês, kana, romaji e tradução) e vai para a primeira."""
        self._query = query
        self._find_all()
        self._match_idx = 0 if self._matches else -1
        self._apply_selections()
        self._scroll_to_match()
        self.searchChanged.emit(self._match_idx + 1, len(self._matches))

    def search_step(self, delta: int) -> None:
        """Próximo (+1) ou anterior (−1) resultado, voltando ao início/fim."""
        if not self._matches:
            return
        self._match_idx = (self._match_idx + delta) % len(self._matches)
        self._apply_selections()
        self._scroll_to_match()
        self.searchChanged.emit(self._match_idx + 1, len(self._matches))

    def _find_all(self):
        self._matches = []
        if not self._query:
            return
        c = self.document().find(self._query, 0)
        while not c.isNull() and len(self._matches) < 5000:
            self._matches.append((c.selectionStart(), c.selectionEnd()))
            c = self.document().find(self._query, c)

    def _refresh_search(self):
        """O texto mudou (frase nova, tradução, opções): refaz a busca mantendo o resultado atual."""
        if not self._query:
            return
        n_old = len(self._matches)
        self._find_all()
        if self._matches:
            self._match_idx = min(max(self._match_idx, 0), len(self._matches) - 1)
        else:
            self._match_idx = -1
        self._apply_selections()
        if len(self._matches) != n_old:
            self.searchChanged.emit(self._match_idx + 1, len(self._matches))

    def _scroll_to_match(self):
        if self._match_idx < 0:
            return
        c = QTextCursor(self.document())
        c.setPosition(self._matches[self._match_idx][0])
        rect = self.cursorRect(c)
        vh = self.viewport().height()
        if rect.top() < 0 or rect.bottom() > vh:
            sb = self.verticalScrollBar()
            sb.setValue(sb.value() + rect.top() - int(vh * 0.4))

    def _apply_selections(self):
        sels = list(self._play_sels)
        for n, (a, b) in enumerate(self._matches):
            s = QTextEdit.ExtraSelection()
            c = QTextCursor(self.document())
            c.setPosition(a)
            c.setPosition(b, QTextCursor.KeepAnchor)
            s.cursor = c
            s.format.setBackground(self.c_match_cur if n == self._match_idx else self.c_match)
            sels.append(s)
        self.setExtraSelections(sels)


class TranscriptView(SearchableBrowser):
    tokenClicked = Signal(int, int, QPoint)   # índice do segmento, índice do token, posição global
    seekRequested = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.anchorClicked.connect(self._on_anchor)
        self.setUndoRedoEnabled(False)
        self.document().setDocumentMargin(14)
        self.segments: list[dict] = []
        self.opts = dict(ja=True, kana=True, romaji=True, tr=True, lang="en")
        self.base_size = 16
        self._seg_pos: list[int] = []            # posição inicial de cada segmento
        self._tok_pos: list[list[list]] = []     # [seg][palavra] -> [(ini, fim), ...] por linha
        self._groups: list[list[list[int]]] = []  # [seg] -> palavras (listas de índices de tokens)
        self._starts: list[float] = []
        self._partial_pos: int | None = None
        self._partial_text = ""
        self._partial_tokens: list = []
        self._partial_tr = ""
        self._hl_key = None
        self._apply_colors()

    # ------------------------------------------------------------------ aparência
    def _apply_colors(self):
        tk = theme.current()
        self.c_ja = QColor(tk.text)
        self.c_kana = QColor(tk.kana)
        self.c_rom = QColor(tk.romaji)
        self.c_tr = QColor(tk.translation)
        self.c_time = QColor(tk.faint)
        self.c_partial = QColor(tk.muted)
        self.c_hl = QColor(tk.highlight)
        self.c_seg_hl = QColor(tk.seg_highlight)
        self._search_colors()

    def set_font_size(self, size: int):
        self.base_size = size
        self.rerender()

    def set_options(self, **opts):
        self.opts.update(opts)
        self.rerender()

    # ------------------------------------------------------------------ conteúdo
    def set_segments(self, segments: list[dict]):
        self.segments = list(segments)
        self._partial_text = ""
        self.rerender()
        self.scroll_to_end()

    def append_segment(self, seg: dict):
        follow = self._at_bottom()
        self.segments.append(seg)
        self._render_from(len(self.segments) - 1)
        if follow:
            self.scroll_to_end()

    def update_segment(self, seg: dict):
        for i in range(len(self.segments) - 1, -1, -1):
            if self.segments[i].get("id") == seg.get("id"):
                self.segments[i] = seg
                follow = self._at_bottom()
                sb = self.verticalScrollBar().value()
                self._render_from(i)
                if follow:
                    self.scroll_to_end()
                else:
                    self.verticalScrollBar().setValue(sb)
                return

    def set_partial(self, text: str, tokens: list | None = None):
        if text == self._partial_text and (tokens or []) == self._partial_tokens:
            return
        if text != self._partial_text:
            self._partial_tr = ""
        self._partial_tokens = tokens or []
        self._redraw_partial(text)

    def set_partial_translation(self, text: str, lang: str, tr: str):
        if lang == self.opts["lang"] and self._partial_text and (text == self._partial_text or not self._partial_tr):
            self._partial_tr = tr
            self._redraw_partial(self._partial_text)

    def _redraw_partial(self, text: str):
        follow = self._at_bottom()
        self._partial_text = text
        cur = QTextCursor(self.document())
        if self._partial_pos is not None:
            cur.setPosition(self._partial_pos)
            cur.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
            cur.removeSelectedText()
        else:
            cur.movePosition(QTextCursor.End)
            self._partial_pos = cur.position()
        self._insert_partial(cur)
        self._refresh_search()
        if follow:
            self.scroll_to_end()

    def rerender(self):
        sb = self.verticalScrollBar().value()
        self._apply_colors()
        self.document().clear()
        self._seg_pos, self._tok_pos, self._starts, self._groups = [], [], [], []
        self._partial_pos = None
        self._render_from(0)
        self.verticalScrollBar().setValue(sb)

    # ------------------------------------------------------------------ renderização
    def _fmt(self, color: QColor, scale: float = 1.0, italic=False, bold=False, anchor: str | None = None):
        f = QTextCharFormat()
        f.setForeground(color)
        f.setFontPointSize(max(6.0, self.base_size * scale))
        f.setFontItalic(italic)
        if bold:
            f.setFontWeight(QFont.DemiBold)
        if anchor:
            f.setAnchor(True)
            f.setAnchorHref(anchor)
        return f

    def _new_line(self, cur: QTextCursor, bottom: float = 0, top: float = 0):
        bf = QTextBlockFormat()
        bf.setBottomMargin(bottom)
        bf.setTopMargin(top)
        bf.setLineHeight(115, 1)  # ProportionalHeight
        if cur.position() == 0 and cur.block().length() == 1:
            cur.setBlockFormat(bf)
        else:
            cur.insertBlock(bf)

    def _render_from(self, idx: int):
        cur = QTextCursor(self.document())
        if idx < len(self._seg_pos):
            cur.setPosition(self._seg_pos[idx])
            cur.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
            cur.removeSelectedText()
            del self._seg_pos[idx:], self._tok_pos[idx:], self._starts[idx:], self._groups[idx:]
        elif self._partial_pos is not None:
            cur.setPosition(self._partial_pos)
            cur.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
            cur.removeSelectedText()
        else:
            cur.movePosition(QTextCursor.End)
        cur.beginEditBlock()
        for i in range(idx, len(self.segments)):
            self._render_segment(cur, i, self.segments[i])
        self._partial_pos = cur.position()
        self._insert_partial(cur)
        cur.endEditBlock()
        self._hl_key = None
        self._refresh_search()

    def _render_segment(self, cur: QTextCursor, i: int, seg: dict):
        # posição antes da quebra de linha: remover a partir daqui não deixa linhas vazias
        self._seg_pos.append(cur.position())
        self._starts.append(seg.get("start", 0.0))
        tokens = seg.get("tokens", [])
        groups = group_words(tokens)
        tpos = [[None, None, None] for _ in groups]
        o = self.opts

        self._new_line(cur, top=4)
        cur.insertText(fmt_time(seg.get("start", 0)), self._fmt(self.c_time, 0.62, anchor=f"seek:{seg.get('start', 0)}"))

        def is_punct(g):
            return tokens[g[0]].get("p") in PUNCT_POS

        def line(field: str, color, scale: float, line_idx: int, spaced: bool, clickable: bool):
            self._new_line(cur)
            for gi, g in enumerate(groups):
                if spaced and gi and not is_punct(g):
                    cur.insertText(" ", self._fmt(color, scale))
                text = "".join(tokens[j].get(field, "") for j in g)
                a = cur.position()
                anchor = f"tok:{i}:{gi}" if clickable and not is_punct(g) else None
                cur.insertText(text, self._fmt(color, scale, anchor=anchor))
                tpos[gi][line_idx] = (a, cur.position())

        if o["ja"]:
            line("s", self.c_ja, 1.25, 0, False, True)
        if o["kana"]:
            line("k", self.c_kana, 0.95, 1, True, True)
        if o["romaji"]:
            line("r", self.c_rom, 0.9, 2, True, False)
        if o["tr"]:
            self._new_line(cur)
            tr = seg.get("translations", {}).get(o["lang"])
            if not tr:
                tr = "…" if o.get("tr_ok", True) else t("(tradução não instalada — escolha o idioma para baixar)")
            cur.insertText(tr, self._fmt(self.c_tr, 0.95, italic=True))
        bf = cur.blockFormat()
        bf.setBottomMargin(10)
        cur.setBlockFormat(bf)
        self._tok_pos.append(tpos)
        self._groups.append(groups)

    def _insert_partial(self, cur: QTextCursor):
        """Frase em andamento: mesmas linhas da sessão, em cinza."""
        if not self._partial_text:
            return
        o = self.opts
        toks = self._partial_tokens
        self._new_line(cur, top=4)
        cur.insertText("● " + t("ouvindo…"), self._fmt(self.c_time, 0.62, italic=True))
        if o["ja"] or not toks:
            self._new_line(cur)
            cur.insertText(self._partial_text, self._fmt(self.c_partial, 1.25, italic=True))
        if toks and o["kana"]:
            self._new_line(cur)
            cur.insertText(kana_line(toks), self._fmt(self.c_partial, 0.95, italic=True))
        if toks and o["romaji"]:
            self._new_line(cur)
            cur.insertText(romaji_line(toks), self._fmt(self.c_partial, 0.9, italic=True))
        if o["tr"] and self._partial_tr:
            self._new_line(cur)
            cur.insertText(self._partial_tr, self._fmt(self.c_partial, 0.95, italic=True))

    # ------------------------------------------------------------------ destaque durante reprodução
    def highlight_time(self, t: float | None, scroll=True):
        if t is None or not self._starts:
            if self._hl_key is not None:
                self._play_sels = []
                self._apply_selections()
                self._hl_key = None
            return
        i = bisect.bisect_right(self._starts, t) - 1
        if i < 0:
            i = 0
        seg = self.segments[i]
        in_seg = seg.get("start", 0) - 0.05 <= t <= seg.get("end", 0) + 0.4
        tok_idx = None
        if in_seg:
            for j, tk in enumerate(seg.get("tokens", [])):
                if "t0" in tk and tk["t0"] - 0.02 <= t:
                    if t <= tk.get("t1", tk["t0"]) + 0.05:
                        tok_idx = j
                    elif tk.get("p") not in PUNCT_POS:
                        tok_idx = j  # mantém a última palavra até a próxima começar
        key = (i, tok_idx, in_seg)
        if key == self._hl_key:
            return
        self._hl_key = key
        sels = []
        if in_seg:
            # fundo suave em todo o segmento
            s = QTextEdit.ExtraSelection()
            c = QTextCursor(self.document())
            c.setPosition(self._seg_pos[i])
            end = self._seg_pos[i + 1] if i + 1 < len(self._seg_pos) else (self._partial_pos or 0)
            c.setPosition(max(self._seg_pos[i], end), QTextCursor.KeepAnchor)
            s.cursor = c
            s.format.setBackground(self.c_seg_hl)
            s.format.setProperty(QTextCharFormat.FullWidthSelection, True)
            sels.append(s)
            gi = None
            if tok_idx is not None and i < len(self._groups):
                gi = next((n for n, g in enumerate(self._groups[i]) if tok_idx in g), None)
            if gi is not None and gi < len(self._tok_pos[i]):
                for rng in self._tok_pos[i][gi]:
                    if not rng or rng[0] == rng[1]:
                        continue
                    s = QTextEdit.ExtraSelection()
                    c = QTextCursor(self.document())
                    c.setPosition(rng[0])
                    c.setPosition(rng[1], QTextCursor.KeepAnchor)
                    s.cursor = c
                    s.format.setBackground(self.c_hl)
                    sels.append(s)
            if scroll:
                c = QTextCursor(self.document())
                c.setPosition(self._seg_pos[i])
                rect = self.cursorRect(c)
                vh = self.viewport().height()
                if rect.top() < 0 or rect.bottom() > vh * 0.75:
                    sb = self.verticalScrollBar()
                    sb.setValue(sb.value() + rect.top() - int(vh * 0.3))
        self._play_sels = sels
        self._apply_selections()

    # ------------------------------------------------------------------ utilidades
    def _at_bottom(self) -> bool:
        sb = self.verticalScrollBar()
        return sb.value() >= sb.maximum() - 40

    def scroll_to_end(self):
        sb = self.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _on_anchor(self, url: QUrl):
        href = url.toString()
        if href.startswith("tok:"):
            _, i, j = href.split(":")
            self.tokenClicked.emit(int(i), int(j), QCursor.pos())
        elif href.startswith("seek:"):
            self.seekRequested.emit(float(href[5:]))

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.set_font_size(max(9, min(40, self.base_size + (1 if e.angleDelta().y() > 0 else -1))))
            return
        super().wheelEvent(e)
