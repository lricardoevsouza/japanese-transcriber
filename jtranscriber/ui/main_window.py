"""Janela principal."""
from __future__ import annotations

import subprocess
import sys
import uuid
from datetime import datetime

from PySide6.QtCore import QByteArray, QEvent, QProcess, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction, QColor, QDesktopServices, QGuiApplication, QIcon, QKeySequence, QPainter, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QListWidget,
    QFileDialog, QLineEdit, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider, QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, models
from ..audio.capture import list_input_devices, system_audio_supported
from ..audio.player import Player
from ..config import Settings
from ..dictionary import Dictionary
from ..engine import Engine
from ..i18n import t
from ..paths import resource_path
from ..sessions import Session
from ..translation import Translator, lang_name
from . import theme
from .display_options import DisplayOptions, sym_chip
from .icons import icon
from .media_widgets import (
    AUDIO_FILTER, KIND_ICON, VIDEO_FILTER, FileProgress, NewSessionDialog, SubtitlePopup, VideoPanel, VideoPlayer,
    limit_session_name,
)
from .overlay import Overlay
from .settings_dialog import TAB_TRANSLATION, SettingsDialog
from .tasks import run_task, run_with_dialog
from .transcript_view import TranscriptView, fmt_time
from .vocab_view import DropdownButton, FilterPopup, VocabularyView
from ..vocabulary import CATEGORIES, JLPT_LEVELS, NO_LEVEL, Vocabulary, collect
from .word_popup import WordPopup


def card(*, margins=(16, 14, 16, 14), spacing=10) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return f, lay


def divider() -> QFrame:
    d = QFrame()
    d.setObjectName("divider")
    return d


def label(text: str, name: str = "") -> QLabel:
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    return lbl


class HoverRow(QWidget):
    """Linha da lista com botões que aparecem ao passar o mouse, por cima do fim da linha
    (escondidos, não ocupam espaço)."""

    def _make_actions(self, specs: list[tuple]) -> list[QPushButton]:
        """specs: (ícone, papel da cor, dica, função)."""
        self.actions = QWidget(self)
        self.actions.setObjectName("itemActions")
        self.actions.setAttribute(Qt.WA_StyledBackground, True)
        al = QHBoxLayout(self.actions)
        al.setContentsMargins(22, 0, 6, 0)
        al.setSpacing(2)
        self._action_icons = []
        out = []
        for name, role, tip, fn in specs:
            b = QPushButton()
            b.setObjectName("ghost")
            b.setToolTip(tip)
            b.setFixedSize(26, 26)
            b.setIconSize(QSize(15, 15))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(fn)
            al.addWidget(b)
            self._action_icons.append((b, name, role))
            out.append(b)
        self.refresh_icons()
        self._show_actions(False)
        return out

    def refresh_icons(self):
        tk = theme.current()
        for b, name, role in self._action_icons:
            b.setIcon(icon(name, getattr(tk, role), 15))

    def _show_actions(self, on: bool):
        self.actions.setVisible(on)
        if on:
            self._place_actions()
            self.actions.raise_()

    def _place_actions(self):
        self.actions.adjustSize()
        w = self.actions.sizeHint().width()
        self.actions.setGeometry(self.width() - w - 2, 0, w, self.height())

    def _elide(self):
        pass

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()
        if self.actions.isVisible():
            self._place_actions()

    def enterEvent(self, e):
        self._show_actions(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._show_actions(False)
        super().leaveEvent(e)


class SessionItem(HoverRow):
    """Linha da lista de sessões: ícone do tipo (ponto vermelho quando gravando), nome e detalhes.
    Sessões dentro de um grupo ganham uma linha fina à esquerda."""

    def __init__(self, sid: str, on_rename, on_delete):
        super().__init__()
        self.sid = sid
        self._name = ""
        self.grouped = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)
        self.dot = QLabel("●")
        self.dot.setFixedWidth(14)
        self.title = label("", "itemTitle")
        self.sub = label("", "itemSub")
        for lbl in (self.title, self.sub):      # o texto se ajusta à largura (não alarga a lista)
            lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(self.title)
        col.addWidget(self.sub)
        lay.addWidget(self.dot, 0, Qt.AlignTop)
        lay.addLayout(col, 1)
        self.btn_rename, self.btn_delete = self._make_actions([
            ("pencil", "muted", t("Renomear sessão"), lambda: on_rename(self.sid)),
            ("trash", "red", t("Excluir sessão"), lambda: on_delete(self.sid)),
        ])

    def set_grouped(self, on: bool):
        self.grouped = on
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.grouped:        # guia vertical: a sessão está dentro do grupo acima
            p = QPainter(self)
            p.setPen(QPen(QColor(theme.current().border), 2))
            p.drawLine(3, 4, 3, self.height() - 4)
            p.end()

    def _elide(self):
        w = max(10, self.title.width())
        self.title.setText(self.title.fontMetrics().elidedText(self._name, Qt.ElideRight, w))

    def set(self, s: Session, live: bool, extra: str = ""):
        tk = theme.current()
        self._name = s.name
        self._elide()
        if live:
            self.sub.setText(t("Gravando") + f" · {fmt_time(s.duration)}")
        elif extra:
            self.sub.setText(extra)
        else:
            created = datetime.fromtimestamp(s.meta.get("created", 0)).strftime(t("%d/%m %H:%M"))
            self.sub.setText(f"{created} · {fmt_time(s.duration)}")
        self.setToolTip(f"{s.name}\n{fmt_time(s.duration)} · {s.words} {t('palavras')}")
        if live:
            self.dot.setPixmap(QPixmap())
            self.dot.setText("●")
            self.dot.setStyleSheet(f"color: {tk.red}; font-size: 9px;")
        else:   # ícone do tipo de sessão: microfone, arquivo de áudio ou vídeo
            self.dot.setStyleSheet("")
            self.dot.setPixmap(icon(KIND_ICON.get(s.kind, "mic"), tk.faint, 13).pixmap(13, 13))


class GroupItem(HoverRow):
    """Cabeçalho de um grupo (pasta) na lista de sessões: seta, pasta, nome e quantidade.
    Clique recolhe/expande; ao passar o mouse aparecem renomear e excluir."""

    def __init__(self, gid: str, on_toggle, on_rename, on_delete):
        super().__init__()
        self.gid = gid
        self._name = ""
        self._on_toggle = on_toggle
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 7, 10, 7)
        lay.setSpacing(6)
        self.arrow = QLabel()
        self.arrow.setFixedWidth(16)
        self.folder = QLabel()
        self.folder.setFixedWidth(16)
        self.title = label("", "groupTitle")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.count = label("", "groupCount")
        lay.addWidget(self.arrow)
        lay.addWidget(self.folder)
        lay.addWidget(self.title, 1)
        lay.addWidget(self.count)
        self._collapsed = False
        self._make_actions([
            ("pencil", "muted", t("Renomear grupo"), lambda: on_rename(self.gid)),
            ("trash", "red", t("Excluir grupo"), lambda: on_delete(self.gid)),
        ])

    def set(self, name: str, n: int, collapsed: bool):
        self._name = name
        self._collapsed = collapsed
        self.count.setText(str(n))
        self.setToolTip(t("{name} — {n} sessões · clique para recolher ou expandir", name=name, n=n))
        self._elide()
        self.refresh_icons()

    def refresh_icons(self):
        super().refresh_icons()
        tk = theme.current()
        self.arrow.setPixmap(icon("chevron-right" if self._collapsed else "chevron-down", tk.muted, 14).pixmap(14, 14))
        self.folder.setPixmap(icon("folder", tk.muted, 15).pixmap(15, 15))

    def _elide(self):
        w = max(10, self.title.width())
        self.title.setText(self.title.fontMetrics().elidedText(self._name, Qt.ElideRight, w))

    def mousePressEvent(self, e):
        e.accept()          # não seleciona a linha (o grupo não é uma sessão)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self._on_toggle(self.gid)
        e.accept()


class DeleteGroupDialog(QDialog):
    """Confirma a exclusão de um grupo, com a opção de excluir também as sessões dele."""

    def __init__(self, name: str, n: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Excluir grupo"))
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(12)
        msg = QLabel(t("Excluir o grupo “{name}”?", name=name))
        msg.setWordWrap(True)
        v.addWidget(msg)
        self.cb = QCheckBox(t("Excluir também as {n} sessões deste grupo (texto e áudio)", n=n))
        self.cb.setVisible(n > 0)
        v.addWidget(self.cb)
        note = label(t("Sem marcar, as sessões saem do grupo e continuam na lista."), "small")
        note.setWordWrap(True)
        note.setVisible(n > 0)
        v.addWidget(note)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton(t("Cancelar"))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        ok = QPushButton(t("Excluir"))
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)
        self.setMinimumWidth(400)



class ElidedLabel(QLabel):
    """Rótulo de uma linha que corta o texto com "…" quando falta espaço (o texto inteiro fica na dica)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)

    def setText(self, text: str):
        super().setText(text)
        self.setToolTip(text)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        p.setFont(self.font())
        txt = self.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width())
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, txt)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 800)
        self.settings = Settings.load()
        self.translator = Translator(self.settings)
        try:
            Translator.cleanup_legacy()   # remove pacotes do tradutor antigo (Argos)
        except Exception:
            pass
        self.dictionary = Dictionary()
        self.engine = Engine(self.settings, self.translator, self.dictionary)
        self.vocabulary = Vocabulary(self.dictionary, self.translator)
        self._vocab_words: list[dict] = []
        self._vocab_tr_running: tuple | None = None   # (sessão, idioma) traduzindo significados
        self.audio_player = Player()
        self.player = self.audio_player          # trocado pelo reprodutor de vídeo em sessões de vídeo
        self._file_frac: dict[str, float] = {}   # progresso da transcrição de arquivos, por sessão
        self._file_msg: dict[str, str] = {}
        self._layout_kind: str | None = "listen"
        self._ov_seg: int | None = None          # frase mostrada na legenda durante a reprodução
        self._vsub_seg: int | None = None        # frase mostrada sobre o vídeo
        self._tr_cancelled: set[str] = set()     # sessões cuja tradução o usuário cancelou (não recomeça sozinha)
        self._task_progress_text = ""
        self._task_lang = ""
        self._last_task_sid: str | None = None   # sessão da última tarefa (as mensagens do motor são dela)
        self.session: Session | None = None       # sessão exibida
        self.sessions: dict[str, Session] = {}
        self._icons: list[tuple] = []             # (botão, ícone, papel da cor) para trocar de tema
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(lambda: self._status(""))
        self._status_msg = ""                     # mensagem passageira (some após alguns segundos)
        self._task_text = ""                      # texto da tarefa pesada em andamento
        self._vocab_timer = QTimer(self)                # atualiza o vocabulário enquanto chegam frases
        self._vocab_timer.setSingleShot(True)
        self._vocab_timer.setInterval(700)
        self._vocab_timer.timeout.connect(self._refresh_vocab)

        self.overlay = Overlay(self.settings.overlay_font, self.settings.overlay_opacity)
        self._build()

        g = self.settings.overlay_geometry
        if len(g) >= 4:
            self.overlay.setGeometry(*g[:4])
            self.overlay.ensure_visible()   # posição salva fora da tela → volta ao padrão
        else:
            self.overlay.recenter()
        self.overlay.closed.connect(lambda: self.ov_switch.setChecked(False))
        self.overlay.geometryChanged.connect(self._overlay_geom)

        self.popup = WordPopup(self)
        self.popup.downloadRequested.connect(self._download_dictionary)

        e = self.engine
        e.partial.connect(self._on_partial)
        e.partial_translation.connect(self._on_partial_translation)
        e.segment_added.connect(self._on_segment_added)
        e.segment_updated.connect(self._on_segment_updated)
        e.stats.connect(self._on_stats)
        # níveis atrasados (fila sendo esvaziada após "Parar") não podem congelar o medidor
        e.level.connect(lambda v: self.meter.setValue(int(v * 100) if self.engine.running else 0))
        # mensagens do motor são passageiras: o que está rodando aparece no indicador de tarefa do rodapé
        e.status.connect(self._engine_status)
        e.error.connect(self._on_error)
        e.state_changed.connect(self._on_state)
        e.reprocessed.connect(self._after_reprocess)
        e.file_progress.connect(self._on_file_progress)
        e.file_state.connect(self._on_file_state)
        e.task_changed.connect(self._on_task_changed)
        e.task_progress.connect(self._on_task_progress)

        self.play_timer = QTimer(self)
        self.play_timer.setInterval(40)
        self.play_timer.timeout.connect(self._tick_player)

        try:  # tema "Sistema": acompanha a troca claro/escuro do sistema operacional
            QGuiApplication.styleHints().colorSchemeChanged.connect(
                lambda *_: self._apply_theme() if self.settings.ui_theme == "system" else None)
        except Exception:
            pass

        if self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))
        self._fit_to_screen()
        self._apply_options()
        self._reload_sessions()
        rows = [it for it in self._session_items() if not it.isHidden()] or self._session_items()
        if rows:
            self.session_list.setCurrentItem(rows[0])
        else:
            self._session_selected(None)
        self._apply_busy()
        self._status(t("Pronto."))

    # ================================================================ construção
    def _build(self):
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.sidebar = self._build_sidebar()
        h.addWidget(self.sidebar)
        h.addWidget(self._build_main(), 1)
        # painel da direita: cartões (sessões de ouvir/áudio) ou o texto da sessão (sessões de vídeo)
        self.right_panel = QWidget()
        self.right_panel.setObjectName("rightPanel")
        self.right_layout = QVBoxLayout(self.right_panel)
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.right_layout.setSpacing(12)
        self.cards_panel = self._build_right()
        self.right_layout.addWidget(self.cards_panel)
        h.addWidget(self.right_panel)
        self.setCentralWidget(root)
        self.video_player = VideoPlayer(self.video_panel.video)
        self._apply_layout(None)

    # ---- painéis laterais e cartões minimizáveis
    def _toggle_panel(self, which: str):
        attr = "show_sidebar" if which == "left" else "show_right_panel"
        setattr(self.settings, attr, not getattr(self.settings, attr))
        self.settings.save()
        self._apply_panels()

    def _apply_panels(self):
        s = self.settings
        has_right = self._layout_kind is not None
        right = s.show_right_panel and has_right
        self.sidebar.setVisible(s.show_sidebar)
        self.right_panel.setVisible(right)
        self.btn_right.setVisible(has_right)
        self.main_layout.setContentsMargins(20, 16, 12 if right else 20, 14)
        self.btn_left.setToolTip(t("Esconder sessões") if s.show_sidebar else t("Mostrar sessões"))
        self.btn_right.setToolTip(t("Esconder painel da direita") if s.show_right_panel
                                  else t("Mostrar painel da direita"))

    # ---- busca no texto
    def _toggle_search(self, on: bool):
        self.search_bar.setVisible(on)
        if on:
            self.search_edit.setFocus()
            self.search_edit.selectAll()
            self._search_target().search(self.search_edit.text().strip())
        else:
            self._search_target().search("")
            self._search_target().setFocus()

    def _on_search_changed(self, cur: int, total: int):
        if not self.search_edit.text().strip():
            self.lbl_search.setText("")
        elif total == 0:
            self.lbl_search.setText(t("Nenhum resultado"))
        else:
            self.lbl_search.setText(t("{i} de {n}", i=cur, n=total))

    def eventFilter(self, obj, e):
        if obj is getattr(self, "search_edit", None) and e.type() == QEvent.KeyPress:
            if e.key() == Qt.Key_Escape:
                self.btn_search.setChecked(False)
                return True
            if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ShiftModifier:
                self._search_target().search_step(-1)
                return True
        return super().eventFilter(obj, e)

    def _apply_layout(self, kind: str | None):
        """Monta a tela conforme o tipo da sessão aberta:
        ouvir → cartões Captura/Legenda/Áudio à direita; áudio anexado → cartão do arquivo à direita;
        vídeo → vídeo grande no meio e o texto da sessão à direita (~1/3 da janela)."""
        self._layout_kind = kind
        video = kind == "video"
        self.card_capture.setVisible(kind == "listen")
        self.card_overlay.setVisible(kind in ("listen", "audio"))
        self.card_file.setVisible(kind == "audio")
        self.card_session_audio.setVisible(kind in ("listen", "audio"))
        self.video_panel.setVisible(video)
        self.sess_opts.set_extras(video, (self.btn_reprocess_video, self.btn_reveal_video))
        for b, _name in self._toggle_icons:
            b.setVisible(video)
        # as opções da legenda ficam no cartão "Legenda flutuante" ou, no vídeo, no painel das opções
        home = self.sub_popup.body if video else self._ov_home
        if self.ov_opts.parentWidget() is not home.parentWidget():
            home.addWidget(self.ov_opts)
        if not video:
            self.video_panel.video.set_subtitle(None)
        tx = self.tx_column
        in_right = tx.parentWidget() is self.right_panel
        if video and not in_right:
            self.main_layout.removeWidget(tx)
            self.right_layout.addWidget(tx, 1)
            self.cards_panel.hide()
            self.tx_layout.removeWidget(self.playbar)
            self.video_panel.controls.addWidget(self.playbar)
            self.play_divider.hide()
        elif not video and in_right:
            self.right_layout.removeWidget(tx)
            self.main_layout.addWidget(tx, 1)
            self.cards_panel.show()
            self.video_panel.controls.removeWidget(self.playbar)
            self.tx_layout.insertWidget(1, self.playbar)   # logo abaixo das abas
            self.play_divider.show()
        # o texto à direita começa alinhado com o cartão do vídeo (abaixo do título)
        self.right_layout.setContentsMargins(4, 68, 16, 14) if video else self.right_layout.setContentsMargins(0, 0, 0, 0)
        self._fit_right_width()
        self._apply_panels()

    def _fit_to_screen(self):
        """Garante que a janela caiba na tela (a posição salva pode ser de um monitor maior ou que
        não está mais conectado)."""
        if self.isMaximized() or self.isFullScreen():
            return
        scr = QGuiApplication.screenAt(self.geometry().center()) or self.screen() or QGuiApplication.primaryScreen()
        if scr is None:
            return
        av = scr.availableGeometry()
        frame_w = max(0, self.frameGeometry().width() - self.width())
        frame_h = max(0, self.frameGeometry().height() - self.height()) or 28   # barra de título
        w = max(self.minimumWidth(), min(self.width(), av.width() - frame_w))
        h = max(self.minimumHeight(), min(self.height(), av.height() - frame_h))
        if (w, h) != (self.width(), self.height()):
            self.resize(w, h)
        x = min(max(self.x(), av.left()), av.right() + 1 - w - frame_w)
        y = min(max(self.y(), av.top()), av.bottom() + 1 - h - frame_h)
        self.move(max(av.left(), x), max(av.top(), y))

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_fitted", False):     # com a moldura já conhecida, confere de novo
            self._fitted = True
            QTimer.singleShot(0, self._fit_to_screen)

    def _fit_right_width(self):
        if self._layout_kind == "video":
            self.right_panel.setFixedWidth(max(340, self.width() // 3))
        else:
            self.right_panel.setFixedWidth(300)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "right_panel"):
            self._fit_right_width()

    def _card_header(self, key: str, cl: QVBoxLayout, title: str) -> tuple[QHBoxLayout, QVBoxLayout]:
        """Cabeçalho de cartão com seta para minimizar. Retorna (linha do cabeçalho, layout do corpo);
        o corpo some quando o cartão é minimizado, o cabeçalho continua visível."""
        row = QHBoxLayout()
        row.setSpacing(6)
        arrow = QPushButton()
        arrow.setObjectName("ghost")
        arrow.setFixedSize(24, 24)
        arrow.setCursor(Qt.PointingHandCursor)
        row.addWidget(arrow)
        row.addWidget(label(title, "cardTitle"))
        row.addStretch(1)
        cl.addLayout(row)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(cl.spacing())
        cl.addWidget(body)
        # minimizado, o cartão encolhe até o cabeçalho em vez de esticar
        cl.parentWidget().setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        def apply():
            collapsed = key in self.settings.collapsed_cards
            body.setVisible(not collapsed)
            self._set_icon(arrow, "chevron-right" if collapsed else "chevron-down", "muted", 16)
            arrow.setToolTip(t("Expandir") if collapsed else t("Minimizar"))

        def toggle():
            cards = self.settings.collapsed_cards
            if key in cards:
                cards.remove(key)
            else:
                cards.append(key)
            self.settings.save()
            apply()

        arrow.clicked.connect(toggle)
        apply()
        return row, bl

    def _set_icon(self, btn, name: str, role: str = "text", size: int = 18):
        """Define um ícone e lembra dele para recolorir quando o tema mudar."""
        self._icons = [x for x in self._icons if x[0] is not btn]
        self._icons.append((btn, name, role, size))
        self._paint_icon(btn, name, role, size)

    @staticmethod
    def _paint_icon(w, name, role, size):
        ic = icon(name, getattr(theme.current(), role), size)
        if isinstance(w, QLabel):
            w.setPixmap(ic.pixmap(size, size))
        else:
            w.setIcon(ic)
            w.setIconSize(QSize(size, size))

    def _refresh_icons(self):
        for w, name, role, size in self._icons:
            self._paint_icon(w, name, role, size)
        if hasattr(self, "_toggle_icons"):
            self._paint_toggles()
        for w in (getattr(self, "ov_opts", None), getattr(self, "sess_opts", None)):
            if w is not None:
                w.refresh_icons()

    def _paint_toggles(self):
        """Ícones dos botões de legenda do vídeo: claros quando ligados (fundo escuro), escuros quando não."""
        tk = theme.current()
        for b, name in self._toggle_icons:
            b.setIcon(icon(name, tk.accent_text if b.isChecked() else tk.text, 16))
            b.setIconSize(QSize(16, 16))

    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("sidebar")
        side.setAttribute(Qt.WA_StyledBackground, True)
        side.setFixedWidth(270)
        v = QVBoxLayout(side)
        v.setContentsMargins(16, 18, 16, 14)
        v.setSpacing(12)

        top = QHBoxLayout()
        logo = QLabel()                  # a mesma arte do ícone do app
        logo.setFixedSize(34, 34)
        pm = QPixmap(str(resource_path("assets", "logo.png")))
        if not pm.isNull():
            pm = pm.scaled(68, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(2.0)
            logo.setPixmap(pm)
        else:
            logo.setText("字")
            logo.setObjectName("logo")
            logo.setAlignment(Qt.AlignCenter)
        top.addWidget(logo)
        top.addWidget(label("Japanese Transcriber", "appName"), 1)
        v.addLayout(top)
        v.addWidget(divider())

        sec = QHBoxLayout()
        sec.addWidget(label(t("SESSÕES"), "section"))
        sec.addStretch(1)
        b_group = QPushButton()
        b_group.setObjectName("ghost")
        b_group.setToolTip(t("Novo grupo (pasta para organizar as sessões)"))
        self._set_icon(b_group, "folder-plus", "muted", 17)
        b_group.clicked.connect(lambda: self._new_group())
        sec.addWidget(b_group)
        b_new = QPushButton(t("Nova"))
        b_new.setToolTip(t("Criar uma nova sessão"))
        self._set_icon(b_new, "plus", size=14)
        b_new.clicked.connect(lambda: self._new_session())
        sec.addWidget(b_new)
        v.addLayout(sec)

        self.session_list = QListWidget()
        self.session_list.setObjectName("sessions")
        self.session_list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.session_list.currentItemChanged.connect(self._session_selected)
        self.session_list.currentItemChanged.connect(lambda *_: QTimer.singleShot(0, self._apply_busy))
        # arrastar e soltar para reordenar as sessões
        self.session_list.setDragDropMode(QListWidget.InternalMove)
        self.session_list.setDefaultDropAction(Qt.MoveAction)
        self.session_list.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, self._sessions_reordered))
        self.session_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.session_list.customContextMenuRequested.connect(self._session_menu)
        v.addWidget(self.session_list, 1)

        # tarefa pesada em andamento (ouvir, transcrever, reprocessar, traduzir), vista de qualquer sessão
        self.task_card = QFrame()
        self.task_card.setObjectName("taskCard")
        th = QHBoxLayout(self.task_card)
        th.setContentsMargins(10, 6, 4, 6)
        th.setSpacing(6)
        self.ic_task = QLabel()
        self._set_icon(self.ic_task, "wave", "text", 15)
        self.lbl_task = ElidedLabel()
        self.lbl_task.setObjectName("small")
        self.btn_goto_task = QPushButton()
        self.btn_goto_task.setObjectName("ghost")
        self.btn_goto_task.setToolTip(t("Ir para a sessão desta tarefa"))
        self._set_icon(self.btn_goto_task, "arrow-right", "muted", 15)
        self.btn_goto_task.clicked.connect(self._goto_task)
        self.btn_goto_task.hide()
        self.btn_cancel_task = QPushButton()
        self.btn_cancel_task.setObjectName("ghost")
        self._set_icon(self.btn_cancel_task, "x", "muted", 15)
        self.btn_cancel_task.setToolTip(t("Cancela a tradução desta sessão (o que já foi traduzido fica salvo)"))
        self.btn_cancel_task.clicked.connect(self._cancel_task)
        for b in (self.btn_goto_task, self.btn_cancel_task):
            b.setFixedSize(24, 24)
            b.setStyleSheet("padding: 0;")
            b.setCursor(Qt.PointingHandCursor)
        th.addWidget(self.ic_task)
        th.addWidget(self.lbl_task, 1)
        th.addWidget(self.btn_goto_task)
        th.addWidget(self.btn_cancel_task)
        self.task_card.hide()
        v.addWidget(self.task_card)

        b_clear = QPushButton(t("Excluir todas as sessões"))
        b_clear.setObjectName("deleteAll")
        b_clear.setCursor(Qt.PointingHandCursor)
        self._set_icon(b_clear, "trash", "red", size=16)
        b_clear.clicked.connect(self._delete_all_sessions)
        v.addWidget(b_clear)

        v.addWidget(divider())
        bottom = QHBoxLayout()
        b_set = QPushButton(t("Configurações"))
        b_set.setObjectName("ghost")
        self._set_icon(b_set, "settings")
        b_set.clicked.connect(lambda: self._open_settings())
        bottom.addWidget(b_set)
        bottom.addStretch(1)
        self.btn_theme = QPushButton()
        self.btn_theme.setObjectName("ghost")
        self.btn_theme.setToolTip(t("Alternar tema claro/escuro"))
        self.btn_theme.clicked.connect(self._toggle_theme)
        bottom.addWidget(self.btn_theme)
        v.addLayout(bottom)
        self._update_theme_button()
        return side

    def _build_main(self) -> QWidget:
        main = QWidget()
        main.setObjectName("main")
        v = QVBoxLayout(main)
        v.setContentsMargins(20, 16, 12, 14)
        v.setSpacing(12)
        self.main_layout = v

        # ---- cabeçalho: esconder sessões · título da sessão · esconder painel da direita
        head = QHBoxLayout()
        head.setSpacing(8)
        self.btn_left = QPushButton()
        self.btn_left.setObjectName("ghost")
        self.btn_left.setShortcut(QKeySequence("Ctrl+B"))
        self._set_icon(self.btn_left, "panel-left", "muted", 18)
        self.btn_left.clicked.connect(lambda: self._toggle_panel("left"))
        head.addWidget(self.btn_left)
        self.lbl_name = label(t("Nenhuma sessão"), "sessionTitle")
        self.lbl_name.setMinimumHeight(40)
        head.addWidget(self.lbl_name)
        head.addStretch(1)
        self.btn_right = QPushButton()
        self.btn_right.setObjectName("ghost")
        self.btn_right.setShortcut(QKeySequence("Ctrl+Alt+B"))
        self._set_icon(self.btn_right, "panel-right", "muted", 18)
        self.btn_right.clicked.connect(lambda: self._toggle_panel("right"))
        head.addWidget(self.btn_right)
        v.addLayout(head)

        # ---- vídeo (só em sessões de vídeo)
        self.video_panel = VideoPanel()
        self.video_panel.attachRequested.connect(lambda: self._attach_file())
        self.video_panel.fileDropped.connect(self._attach_file)
        self.video_panel.progress.stopRequested.connect(self.engine.stop_file)
        self.video_panel.progress.resumeRequested.connect(self._resume_file)
        v.addWidget(self.video_panel, 1)

        # ---- coluna do texto: cartão (reprodução · opções · texto) + rodapé
        self.tx_column = QWidget()
        tl = QVBoxLayout(self.tx_column)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(12)
        box, cv = card(margins=(20, 14, 20, 10), spacing=10)
        self.tx_layout = cv
        # ---- abas: Transcrição · Vocabulário
        tabs = QHBoxLayout()
        tabs.setSpacing(18)
        self.tab_buttons: list[QPushButton] = []
        for i, name in enumerate((t("Transcrição"), t("Vocabulário"))):
            b = QPushButton(name)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self._set_tab(i))
            tabs.addWidget(b)
            self.tab_buttons.append(b)
        self.tab_buttons[0].setChecked(True)
        tabs.addStretch(1)
        cv.addLayout(tabs)
        self.playbar = QWidget()
        pb = QHBoxLayout(self.playbar)
        pb.setContentsMargins(0, 0, 0, 0)
        pb.setSpacing(10)
        self.btn_play = QPushButton()
        self.btn_play.setObjectName("round")
        self.btn_play.setToolTip(t("Reproduzir o áudio da sessão (Espaço)"))
        self._set_icon(self.btn_play, "play", "text", 16)
        self.btn_play.clicked.connect(self._toggle_play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(lambda val: self._seek(val / 10, play=False))
        self.slider.sliderReleased.connect(lambda: self._seek(self.slider.value() / 10, play=None))
        self.lbl_pos = label("00:00 / 00:00", "muted")
        self.speed = QComboBox()
        self.speed.setToolTip(t("Velocidade de reprodução"))
        for sp in ("0.5x", "0.75x", "1x", "1.25x", "1.5x", "1.75x", "2x"):
            self.speed.addItem(sp, float(sp[:-1]))
        self.speed.setCurrentIndex(2)
        self.speed.currentIndexChanged.connect(lambda: setattr(self.player, "speed", self.speed.currentData()))
        pb.addWidget(self.btn_play)
        pb.addWidget(self.slider, 1)
        pb.addWidget(self.lbl_pos)
        pb.addWidget(self.speed)
        # sessões de vídeo: legenda no vídeo (CC), legenda flutuante e opções da legenda
        s = self.settings
        self.btn_cc = sym_chip("", t("Legenda no vídeo"), s.video_subtitles)
        self.btn_cc.toggled.connect(self._video_subtitles_toggled)
        self.btn_float = sym_chip("", t("Legenda flutuante (sobre qualquer janela)"), s.video_floating)
        self.btn_float.toggled.connect(self._video_floating_toggled)
        self.btn_subopts = sym_chip("", t("Opções da legenda: o que mostrar, idioma e tamanho"), False)
        self.btn_subopts.setCheckable(False)
        self.btn_subopts.clicked.connect(self._show_subtitle_popup)
        self._toggle_icons = [(self.btn_cc, "captions"), (self.btn_float, "picture-in-picture"),
                              (self.btn_subopts, "sliders")]
        for b, _name in self._toggle_icons:
            b.toggled.connect(lambda _on, b=b: self._paint_toggles())
            b.setVisible(False)
            pb.addWidget(b)
        self._paint_toggles()
        cv.addWidget(self.playbar)
        self.play_divider = divider()
        cv.addWidget(self.play_divider)

        s = self.settings
        orow = QHBoxLayout()
        self.sess_opts = DisplayOptions(t("Exibir:"), s.session_show_japanese, s.session_show_kana,
                                        s.session_show_romaji, s.session_show_translation,
                                        s.session_translation_lang)
        self.sess_opts.setToolTip(t("O que aparece no texto da sessão"))
        # sessões de vídeo não têm o painel de cartões: o "Reprocessar" fica ao lado do idioma
        self.btn_reprocess_video = QPushButton(t("Reprocessar"))
        self.btn_reprocess_video.setToolTip(t("Refaz a análise do texto desta sessão (palavras, kanji, romaji) "
                                              "e a tradução com o tradutor atual"))
        self._set_icon(self.btn_reprocess_video, "refresh", "muted", 15)
        self.btn_reprocess_video.clicked.connect(self._reprocess)
        self.btn_reprocess_video.hide()
        self.btn_reveal_video = QPushButton()      # só o ícone da pasta, para caber ao lado do idioma
        self.btn_reveal_video.setToolTip(t("Mostrar no computador") + " — "
                                         + t("Abre a pasta da sessão com o arquivo de vídeo selecionado"))
        self._set_icon(self.btn_reveal_video, "folder", "muted", 16)
        self.btn_reveal_video.clicked.connect(self._reveal_audio)
        self.btn_reveal_video.hide()
        self._wire_opts(self.sess_opts)
        orow.addWidget(self.sess_opts, 1)      # ocupa a largura toda: o layout interno quebra linha se preciso
        self.btn_search = QPushButton()        # lupa: abre a barra de busca
        self.btn_search.setObjectName("ghost")
        self.btn_search.setToolTip(t("Buscar no texto (Ctrl+F)"))
        self.btn_search.setCheckable(True)
        self._set_icon(self.btn_search, "search", "muted", 17)
        self.btn_search.toggled.connect(self._toggle_search)
        orow.addWidget(self.btn_search, 0, Qt.AlignTop)
        cv.addLayout(orow)

        # ---- barra de busca (escondida até clicar na lupa)
        self.search_bar = QWidget()
        sbl = QHBoxLayout(self.search_bar)
        sbl.setContentsMargins(0, 0, 0, 0)
        sbl.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(t("Buscar no texto…"))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda q: self._search_target().search(q.strip()))
        self.search_edit.returnPressed.connect(lambda: self._search_target().search_step(+1))
        self.search_edit.installEventFilter(self)
        sbl.addWidget(self.search_edit, 1)
        self.lbl_search = label("", "small")
        sbl.addWidget(self.lbl_search)
        for name, tip, step in (("chevron-up", t("Anterior (Shift+Enter)"), -1),
                                ("chevron-down", t("Próximo (Enter)"), +1)):
            b = QPushButton()
            b.setObjectName("ghost")
            b.setToolTip(tip)
            self._set_icon(b, name, "muted", 16)
            b.clicked.connect(lambda _=False, st=step: self._search_target().search_step(st))
            sbl.addWidget(b)
        b = QPushButton()
        b.setObjectName("ghost")
        b.setToolTip(t("Fechar (Esc)"))
        self._set_icon(b, "x", "muted", 16)
        b.clicked.connect(lambda: self.btn_search.setChecked(False))
        sbl.addWidget(b)
        self.search_bar.hide()
        cv.addWidget(self.search_bar)
        find = QAction(self)
        find.setShortcut(QKeySequence.Find)
        find.triggered.connect(lambda: (self.btn_search.setChecked(True), self.search_edit.setFocus(),
                                        self.search_edit.selectAll()))
        self.addAction(find)

        self.view = TranscriptView()
        self.view.setObjectName("transcript")
        self.view.base_size = self.settings.transcript_font
        self.view.tokenClicked.connect(self._token_clicked)
        self.view.searchChanged.connect(self._on_search_changed)
        self.view.seekRequested.connect(lambda sec: self._seek(sec, play=True))
        self.stack = QStackedWidget()
        page = QWidget()
        pl = QVBoxLayout(page)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(10)
        pl.addWidget(self.view, 1)
        hint = label(t("Clique numa palavra para ver o significado · clique no horário para ouvir daquele "
                       "ponto · Ctrl+roda do mouse muda o tamanho do texto"), "small")
        hint.setWordWrap(True)
        pl.addWidget(hint)
        self.stack.addWidget(page)
        self.stack.addWidget(self._build_vocab_page())
        cv.addWidget(self.stack, 1)
        tl.addWidget(box, 1)

        # ---- rodapé: contagens e status
        foot = QFrame()
        foot.setObjectName("footer")
        fh = QHBoxLayout(foot)
        fh.setContentsMargins(14, 7, 14, 7)
        fh.setSpacing(6)

        def stat(icon_name: str, tip: str) -> QLabel:
            ic = QLabel()
            self._set_icon(ic, icon_name, "faint", 14)
            val = label("", "small")
            ic.setToolTip(tip)
            val.setToolTip(tip)
            fh.addWidget(ic)
            fh.addWidget(val)
            fh.addSpacing(14)
            return val

        self.lbl_words = stat("type", t("Palavras em japonês"))
        self.lbl_dur = stat("clock", t("Tempo de áudio escutado"))
        self.lbl_sents = stat("list", t("Frases"))
        # uma linha de status: mensagem passageira, senão a tarefa pesada em andamento (em qualquer
        # sessão), senão "Pronto."
        self.ic_status = QLabel()
        self.lbl_status = ElidedLabel()
        self.lbl_status.setObjectName("small")
        fh.addWidget(self.ic_status)
        fh.addWidget(self.lbl_status, 1)
        tl.addWidget(foot)
        v.addWidget(self.tx_column, 1)

        sp = QAction(self)
        sp.setShortcut(QKeySequence(Qt.Key_Space))
        sp.triggered.connect(self._toggle_play)
        self.view.addAction(sp)
        self.vocab_view.addAction(sp)
        return main

    # ---- aba Vocabulário
    def _build_vocab_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        hidden_c, hidden_j = self.settings.vocab_hidden_cats, self.settings.vocab_hidden_jlpt
        self.pop_cats = FilterPopup([(k, t(n)) for k, n in CATEGORIES],
                                    {k for k, _ in CATEGORIES if k not in hidden_c}, self)
        levels = JLPT_LEVELS + (NO_LEVEL,)
        self.pop_jlpt = FilterPopup([(n, f"N{n}" if n else t("Sem nível")) for n in levels],
                                    {n for n in levels if n not in hidden_j}, self)
        self._cat_actions, self._jlpt_actions = self.pop_cats.boxes, self.pop_jlpt.boxes
        for pop in (self.pop_cats, self.pop_jlpt):
            for cb in pop.boxes.values():
                cb.toggled.connect(self._vocab_filter_changed)
            pop.btn_all.clicked.connect(lambda _=False, b=pop.boxes: self._vocab_check_all(b, True))
            pop.btn_none.clicked.connect(lambda _=False, b=pop.boxes: self._vocab_check_all(b, False))
        self.btn_cats = DropdownButton(self.pop_cats)
        self.btn_cats.setToolTip(t("Quais tipos de palavra mostrar"))
        self.btn_jlpt = DropdownButton(self.pop_jlpt)
        self.btn_jlpt.setToolTip(t("Quais níveis do JLPT mostrar (N5 é o mais fácil)"))
        row.addWidget(self.btn_cats)
        row.addWidget(self.btn_jlpt)
        row.addStretch(1)
        self.lbl_vocab = label("", "small")
        row.addWidget(self.lbl_vocab)
        v.addLayout(row)
        self.vocab_view = VocabularyView()
        self.vocab_view.setObjectName("transcript")
        self.vocab_view.base_size = self.settings.transcript_font
        self.vocab_view.wordClicked.connect(self._vocab_clicked)
        self.vocab_view.searchChanged.connect(self._on_search_changed)
        v.addWidget(self.vocab_view, 1)
        hint = label(t("Cada palavra aparece uma vez, na forma de dicionário, na ordem em que surge na sessão · "
                       "clique numa palavra para ver o significado"), "small")
        hint.setWordWrap(True)
        v.addWidget(hint)
        return page

    def _search_target(self):
        return self.vocab_view if self.stack.currentIndex() == 1 else self.view

    def _set_tab(self, i: int):
        old = self._search_target()
        for n, b in enumerate(self.tab_buttons):
            b.setChecked(n == i)
        self.stack.setCurrentIndex(i)
        new = self._search_target()
        self.search_edit.setPlaceholderText(t("Buscar no vocabulário…") if i == 1 else t("Buscar no texto…"))
        if i == 1:
            self._refresh_vocab()
        if old is not new:
            old.search("")
            new.search(self.search_edit.text().strip() if self.btn_search.isChecked() else "")

    def _vocab_check_all(self, actions: dict, on: bool):
        for a in actions.values():
            a.blockSignals(True)
            a.setChecked(on)
            a.blockSignals(False)
        self._vocab_filter_changed()

    def _vocab_filter_changed(self):
        s = self.settings
        s.vocab_hidden_cats = [k for k, a in self._cat_actions.items() if not a.isChecked()]
        s.vocab_hidden_jlpt = [n for n, a in self._jlpt_actions.items() if not a.isChecked()]
        s.save()
        self._render_vocab()

    def _refresh_vocab(self):
        """Recalcula as palavras da sessão (rápido: leitura, nível e significado ficam em cache)."""
        self._vocab_timer.stop()
        s = self.session
        words = collect(s.segments) if s else []
        for w in words:
            w.update(self.vocabulary.info(w))
        self._vocab_words = words
        self._render_vocab()
        if self.stack.currentIndex() == 1:
            self._translate_vocab()

    def _vocab_lang(self) -> str:
        return self.settings.session_translation_lang

    def _apply_vocab_tr(self):
        lang = self._vocab_lang()
        ok = self.vocabulary.can_translate(lang)
        for w in self._vocab_words:
            if not w["gloss"]:
                w["tr"] = ""
            elif ok:
                w["tr"] = self.vocabulary.cached_translation(w["gloss"], lang)
            else:
                w["tr"] = w["gloss"]           # sem tradutor para o idioma: fica em inglês
        notice = ""
        if self._vocab_words and not self.dictionary.installed():
            notice = t("Os significados vêm do dicionário offline: clique numa palavra para baixá-lo.")
        elif self._vocab_words and not ok:
            notice = t("significados em inglês — instale o tradutor para vê-los em {lang}", lang=lang_name(lang))
        self.vocab_view.notice = notice

    def _render_vocab(self):
        words = self._vocab_words
        hide_c, hide_j = set(self.settings.vocab_hidden_cats), set(self.settings.vocab_hidden_jlpt)
        idx = [i for i, w in enumerate(words) if w["cat"] not in hide_c and w["jlpt"] not in hide_j]
        self._apply_vocab_tr()
        self.vocab_view.empty_text = (t("Nenhuma palavra com os filtros escolhidos.") if words
                                      else t("As palavras da transcrição aparecem aqui."))
        self.vocab_view.set_words(words, idx)
        if getattr(self, "_vocab_to_top", False) and self.stack.currentIndex() == 1:
            self._vocab_to_top = False
            self.vocab_view.verticalScrollBar().setValue(0)
        n = len(words)
        self.lbl_vocab.setText(t("{n} palavras diferentes", n=n) if len(idx) == n
                               else t("{shown} de {n} palavras diferentes", shown=len(idx), n=n))
        if self._vocab_tr_running:
            self.lbl_vocab.setText(self.lbl_vocab.text() + " · " + t("traduzindo significados…"))
        self.tab_buttons[1].setText(t("Vocabulário") + (f" · {n}" if n else ""))
        # contagem por categoria / nível nos menus
        cats = {k: 0 for k, _ in CATEGORIES}
        levels = {k: 0 for k in self._jlpt_actions}
        for w in words:
            cats[w["cat"]] += 1
            levels[w["jlpt"]] += 1
        for key, name in CATEGORIES:
            self._cat_actions[key].setText(f"{t(name)}  ({cats[key]})")
        for k, a in self._jlpt_actions.items():
            a.setText((f"N{k}" if k else t("Sem nível")) + f"  ({levels[k]})")
        on_c = sum(a.isChecked() for a in self._cat_actions.values())
        on_j = sum(a.isChecked() for a in self._jlpt_actions.values())
        self.btn_cats.setText(t("Categorias") + ("" if on_c == len(self._cat_actions) else f" ({on_c})"))
        self.btn_jlpt.setText("JLPT" + ("" if on_j == len(self._jlpt_actions) else f" ({on_j})"))

    def _translate_vocab(self):
        """Traduz em segundo plano os significados que faltam no idioma da sessão (fica em cache)."""
        lang = self._vocab_lang()
        if (not self.settings.session_show_translation or lang == "en" or self.session is None
                or not self.vocabulary.can_translate(lang) or self._vocab_tr_running):
            return
        glosses = [w["gloss"] for w in self._vocab_words if w["gloss"] and w.get("tr") is None]
        if not glosses:
            return
        self._vocab_tr_running = (self.session.id, lang)

        def step(_msg, _frac):
            self._render_vocab()

        def done(_=None):
            self._vocab_tr_running = None
            self._render_vocab()
            if any(w["gloss"] and w.get("tr") is None for w in self._vocab_words):
                QTimer.singleShot(0, self._translate_vocab)   # mudou de sessão/idioma no meio

        run_task(lambda p: self.vocabulary.translate(glosses, lang, on_batch=lambda d, n: p("", d / n)),
                 done, lambda m: done(), step)
        self._render_vocab()

    def _vocab_clicked(self, i: int, pos):
        if i >= len(self._vocab_words):
            return
        w = self._vocab_words[i]
        src = w["tok"]
        tok = {"s": w["form"], "k": w["reading"], "r": w["romaji"], "l": w["form"], "p": src.get("p", ""),
               "p2": src.get("p2", "")}
        if src.get("lk"):
            tok["lk"] = src["lk"]
        self.popup.show_word([tok], self.dictionary, self.translator, self._vocab_lang(), pos)

    def _build_right(self) -> QWidget:
        right = QWidget()
        right.setObjectName("rightPanel")
        right.setFixedWidth(300)
        v = QVBoxLayout(right)
        v.setContentsMargins(4, 16, 16, 14)
        v.setSpacing(12)
        s = self.settings

        # ---- arquivo de áudio anexado (sessões "Anexar áudio")
        c, cl = card()
        self.card_file = c
        _, cl = self._card_header("file", cl, t("Arquivo de áudio"))
        self.lbl_file = label("", "small")
        self.lbl_file.setWordWrap(True)
        cl.addWidget(self.lbl_file)
        self.btn_attach_audio = QPushButton(t("Anexar áudio"))
        self.btn_attach_audio.setObjectName("listen")
        self.btn_attach_audio.setToolTip(t("Escolher um arquivo de áudio para transcrever"))
        self._set_icon(self.btn_attach_audio, "file-audio", "accent_text", 16)
        self.btn_attach_audio.clicked.connect(lambda: self._attach_file())
        cl.addWidget(self.btn_attach_audio)
        self.audio_progress = FileProgress()
        self.audio_progress.stopRequested.connect(self.engine.stop_file)
        self.audio_progress.resumeRequested.connect(self._resume_file)
        cl.addWidget(self.audio_progress)
        v.addWidget(c)

        # ---- captura
        c, cl = card()
        self.card_capture = c
        crow, body = self._card_header("capture", cl, t("Captura"))
        self.lbl_timer = label("", "timer")      # "● Gravando  00:12" (indicador + cronômetro)
        self.lbl_timer.setTextFormat(Qt.RichText)
        self.lbl_timer.setToolTip(t("Tempo de áudio escutado"))
        crow.addWidget(self.lbl_timer)
        cl = body
        self.source = QComboBox()
        self.source.setToolTip(t("De onde vem o áudio"))
        self._fill_sources()
        self.source.currentIndexChanged.connect(self._source_changed)
        cl.addWidget(self.source)
        mrow = QHBoxLayout()
        mrow.addWidget(label(t("Nível do áudio"), "small"))
        self.meter = QProgressBar()
        self.meter.setObjectName("meter")
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        self.meter.setToolTip(t("Nível do áudio capturado — se ficar parado com som tocando, "
                                "a captura não está recebendo áudio"))
        mrow.addWidget(self.meter, 1)
        cl.addLayout(mrow)
        self.btn_listen = QPushButton(t("Ouvir"))
        self.btn_listen.setObjectName("listen")
        self.btn_listen.setToolTip(t("Começar/parar de ouvir o áudio do computador (Ctrl+L)"))
        self.btn_listen.setShortcut(QKeySequence("Ctrl+L"))
        self._set_icon(self.btn_listen, "mic", "accent_text", 16)
        self.btn_listen.clicked.connect(self._toggle_listen)
        cl.addWidget(self.btn_listen)
        v.addWidget(c)

        # ---- legenda flutuante
        c, cl = card()
        self.card_overlay = c
        hrow, body = self._card_header("overlay", cl, t("Legenda flutuante"))
        self.ov_switch = QCheckBox()
        self.ov_switch.setObjectName("switch")
        self.ov_switch.setToolTip(t("Mostra a transcrição sobre qualquer janela enquanto ouve"))
        self.ov_switch.setChecked(s.overlay_enabled)
        self.ov_switch.toggled.connect(self._overlay_toggled)
        hrow.addWidget(self.ov_switch)
        cl = body
        note = label(t("O que aparece na legenda sobre as outras janelas:"), "small")
        note.setWordWrap(True)
        cl.addWidget(note)
        self.ov_opts = DisplayOptions("", s.show_japanese, s.show_kana, s.show_romaji,
                                      s.show_translation, s.translation_lang, vertical=True)
        self._wire_opts(self.ov_opts)
        cl.addWidget(self.ov_opts)
        self._ov_home = cl
        self.sub_popup = SubtitlePopup(s.overlay_font, self)
        self.sub_popup.fontChanged.connect(self._subtitle_font_changed)
        v.addWidget(c)

        # ---- áudio da sessão
        c, cl = card(spacing=6)
        self.card_session_audio = c
        _, cl = self._card_header("audio", cl, t("Áudio da sessão"))
        self.btn_reveal = QPushButton(t("Mostrar áudio no computador"))
        self.btn_reveal.setObjectName("rowButton")
        self.btn_reveal.setToolTip(t("Abre a pasta da sessão com o arquivo de áudio selecionado"))
        self._set_icon(self.btn_reveal, "folder", "muted", 16)
        self.btn_reveal.clicked.connect(self._reveal_audio)
        cl.addWidget(self.btn_reveal)
        self.btn_reprocess = QPushButton(t("Reprocessar texto e tradução"))
        self.btn_reprocess.setObjectName("rowButton")
        self.btn_reprocess.setToolTip(t("Refaz a análise do texto desta sessão (palavras, kanji, romaji) "
                                        "e a tradução com o tradutor atual"))
        self._set_icon(self.btn_reprocess, "refresh", "muted", 16)
        self.btn_reprocess.clicked.connect(self._reprocess)
        cl.addWidget(self.btn_reprocess)
        v.addWidget(c)
        v.addStretch(1)
        return right

    # ================================================================ status e tema
    def _status(self, msg: str, ms: int = 0):
        self._status_msg = msg
        if ms:
            self._status_timer.start(ms)
        else:
            self._status_timer.stop()
        self._refresh_status()

    def _engine_status(self, msg: str):
        """Mensagens do motor dizem respeito à sessão da tarefa: só aparecem quando ela está aberta."""
        task = self.engine.task
        sid = task[1] if task else self._last_task_sid
        if self.session is not None and self.session.id == sid:
            self._status(msg, 8000)

    def _session_state_text(self) -> str:
        """Estado da sessão aberta, para o rodapé (o rodapé mostra informações desta sessão)."""
        s = self.session
        if s is None:
            return t("Pronto.")
        task = self.engine.task
        if task is not None and task[1] == s.id:
            return self._task_text
        if s.is_file:
            if not s.attached:
                return t("Nenhum arquivo anexado.")
            if s.transcription_done:
                return t("Transcrição concluída.")
            return t("Transcrição pausada em {pos}.", pos=fmt_time(s.transcribed_to))
        return t("Pronto.")

    def _refresh_status(self):
        busy = self.engine.task is not None
        self.lbl_status.setText(self._status_msg or self._session_state_text())
        self.task_card.setVisible(busy)
        self.lbl_task.setText(self._task_text)
        if busy and self.engine.task[0] == "translate" and self._task_lang:
            self.lbl_task.setToolTip(f"{self._task_text} — {self._task_lang}")
        self._set_icon(self.ic_status, "activity", "faint", 14)

    def _apply_theme(self):
        theme.apply(QApplication.instance(), self.settings.ui_theme)
        self._refresh_icons()
        self._update_theme_button()
        self.video_panel.refresh_icons()
        self.view.rerender()
        self.vocab_view.rerender()
        self.btn_cats.refresh_icon()
        self.btn_jlpt.refresh_icon()
        for sid in list(self.sessions):
            self._refresh_item(sid)
        for i in range(self.session_list.count()):
            w = self.session_list.itemWidget(self.session_list.item(i))
            if isinstance(w, HoverRow):
                w.refresh_icons()
                w._show_actions(False)

    def _update_theme_button(self):
        dark = theme.current().dark
        self._set_icon(self.btn_theme, "sun" if dark else "moon", "muted", 17)

    def _toggle_theme(self):
        self.settings.ui_theme = "light" if theme.current().dark else "dark"
        self.settings.save()
        self._apply_theme()

    # ================================================================ fontes e idiomas
    def _fill_sources(self):
        self.source.blockSignals(True)
        self.source.clear()
        if system_audio_supported():
            self.source.addItem(t("Áudio do sistema"), "system")
        for name in list_input_devices():
            self.source.addItem(name, f"input:{name}")
        i = self.source.findData(self.settings.audio_source)
        self.source.setCurrentIndex(max(0, i))
        self.source.blockSignals(False)
        if self.source.currentData():
            self.settings.audio_source = self.source.currentData()

    def _source_changed(self):
        self.settings.audio_source = self.source.currentData()
        self.settings.save()

    def _wire_opts(self, w: DisplayOptions):
        w.fill_langs(self.translator)
        self._sync_lang(w)
        w.changed.connect(self._options_changed)
        w.languageRequested.connect(lambda code, w=w: self._lang_requested(w, code))
        w.moreRequested.connect(lambda: self._open_settings(tab=TAB_TRANSLATION))

    def _fill_langs(self):
        changed = False
        for w in (self.ov_opts, self.sess_opts):
            w.fill_langs(self.translator)
            changed |= self._sync_lang(w)
        if changed:
            self._apply_options()

    def _sync_lang(self, w: DisplayOptions) -> bool:
        """Salva o idioma que a caixa passou a mostrar, se ela o trocou (ex.: espanhol → inglês ao ativar o
        LLM, que só traduz inglês e português)."""
        attr = "session_translation_lang" if w is getattr(self, "sess_opts", None) else "translation_lang"
        lang = w.values()["lang"]
        if getattr(self.settings, attr) == lang:
            return False
        setattr(self.settings, attr, lang)
        self.settings.save()
        return True

    def _lang_requested(self, w: DisplayOptions, code: str):
        def apply():
            w.set_lang(code)
            self._fill_langs()
            self._options_changed()

        if self.translator.is_available(code):
            apply()
            return
        r = QMessageBox.question(
            self, t("Baixar tradução"),
            t("A tradução para {lang} ainda não está instalada.\nBaixar agora? ({size}; apenas uma vez, "
              "funciona offline depois)", lang=lang_name(code), size=self.translator.download_size_hint(code)))
        if r != QMessageBox.Yes:
            self._fill_langs()
            return
        run_with_dialog(self, t("Baixando tradução"),
                        lambda p: self.translator.install_language(code, p), lambda _: apply(),
                        lambda m: (QMessageBox.warning(self, t("Erro"), t("Falha no download:\n{msg}", msg=m)),
                                   self._fill_langs()))

    # ================================================================ opções de exibição
    def _options_changed(self):
        s = self.settings
        if self.session is not None:
            self._tr_cancelled.discard(self.session.id)
        o = self.ov_opts.values()
        s.show_japanese, s.show_kana, s.show_romaji = o["ja"], o["kana"], o["romaji"]
        s.show_translation, s.translation_lang = o["tr"], o["lang"]
        v = self.sess_opts.values()
        s.session_show_japanese, s.session_show_kana, s.session_show_romaji = v["ja"], v["kana"], v["romaji"]
        s.session_show_translation, s.session_translation_lang = v["tr"], v["lang"]
        s.save()
        self._apply_options()

    def _apply_options(self):
        v = self.sess_opts.values()
        self.view.set_options(tr_ok=self.translator.is_available(v["lang"]), **v)
        self.vocab_view.opts.update(v)
        self._render_vocab()
        if self.stack.currentIndex() == 1:
            self._translate_vocab()
        self.overlay.set_options(**self.ov_opts.values())
        self._ensure_translations()
        self._video_sub_follow(force=True)

    def _ensure_translations(self):
        """Traduz sob demanda segmentos que ainda não têm o idioma escolhido."""
        s = self.settings
        if not self.session:
            return
        langs = []
        if s.session_show_translation:
            langs.append(s.session_translation_lang)
        subtitle = self._overlay_follows_playback() or self._video_subtitles_on()
        if subtitle and s.show_translation and s.translation_lang not in langs:
            langs.append(s.translation_lang)      # a legenda (flutuante ou no vídeo) acompanha a reprodução
        if self.session.id in self._tr_cancelled or self.engine.busy:
            return      # cancelada pelo usuário, ou outra tarefa rodando (recomeça quando o app ficar livre)
        jobs = []
        for lang in langs:
            if not self.translator.is_available(lang):
                continue
            missing = [g for g in self.session.segments if self.translator.needs_translation(g, lang)]
            if missing:
                jobs.append((lang, missing))
        if jobs:
            self.engine.translate_segments(self.session, jobs)

    # ================================================================ sessões
    # ---- lista de sessões e grupos (pastas)
    # A ordem salva (settings.session_order) mistura ids de sessão e marcadores "group:<id>"; cada sessão
    # pertence ao grupo cujo marcador vem antes dela. Sessões que ainda não estão na ordem (novas) entram
    # no topo, fora de qualquer grupo.
    def _layout(self):
        """(sessões fora de grupo, [(grupo, [ids])], {id: Session})."""
        all_s = {s.id: s for s in Session.list_all()}          # mais recentes primeiro
        groups = {g["id"]: g for g in self.settings.session_groups}
        seen: set = set()
        ungrouped: list[str] = []
        glist: list[tuple[dict, list[str]]] = []
        cur = None
        for key in self.settings.session_order:
            if key.startswith("group:"):
                gid = key[6:]
                if gid in groups and all(g["id"] != gid for g, _ in glist):
                    cur = (groups[gid], [])
                    glist.append(cur)
                continue
            if key in all_s and key not in seen:
                seen.add(key)
                (cur[1] if cur else ungrouped).append(key)
        ungrouped = [sid for sid in all_s if sid not in seen] + ungrouped
        for g in self.settings.session_groups:
            if all(x["id"] != g["id"] for x, _ in glist):
                glist.append((g, []))
        return ungrouped, glist, all_s

    def _save_layout(self, ungrouped: list[str], glist: list[tuple[dict, list[str]]]):
        order = list(ungrouped)
        for g, sids in glist:
            order.append("group:" + g["id"])
            order += sids
        self.settings.session_order = order
        self.settings.session_groups = [g for g, _ in glist]
        self.settings.save()

    def _reload_sessions(self, select_id: str | None = None, quiet: bool = False):
        """quiet=True: seleciona `select_id` sem reabrir a sessão (não interrompe a reprodução)."""
        ungrouped, glist, all_s = self._layout()
        self.session_list.blockSignals(True)
        self.session_list.clear()

        def add_session(sid: str, grouped: bool, hidden: bool):
            s = self.sessions.setdefault(sid, all_s[sid])
            it = QListWidgetItem()
            it.setData(Qt.UserRole, s.id)
            w = SessionItem(s.id, self._rename_session, self._delete_session)
            w.set_grouped(grouped)
            self.session_list.addItem(it)
            self.session_list.setItemWidget(it, w)
            self._update_item(it, s)
            it.setHidden(hidden)

        for sid in ungrouped:
            add_session(sid, False, False)
        for g, sids in glist:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, "group:" + g["id"])
            it.setFlags(Qt.ItemIsEnabled)      # não é selecionável nem arrastável; soltar logo abaixo = entrar no grupo
            w = GroupItem(g["id"], self._toggle_group, self._rename_group, self._delete_group)
            w.set(g["name"], len(sids), bool(g.get("collapsed")))
            self.session_list.addItem(it)
            self.session_list.setItemWidget(it, w)
            it.setSizeHint(QSize(0, w.sizeHint().height()))
            for sid in sids:
                add_session(sid, True, bool(g.get("collapsed")))
        if quiet:
            self._select_row(select_id)
        self.session_list.blockSignals(False)
        if select_id and not quiet:
            self._select_row(select_id)

    def _session_items(self) -> list[QListWidgetItem]:
        return [it for it in (self.session_list.item(i) for i in range(self.session_list.count()))
                if not str(it.data(Qt.UserRole)).startswith("group:")]

    def _select_row(self, sid: str | None):
        for i in range(self.session_list.count()):
            if self.session_list.item(i).data(Qt.UserRole) == sid:
                self.session_list.setCurrentRow(i)
                break

    def _sessions_reordered(self):
        """Depois de arrastar: a ordem da lista (com os cabeçalhos dos grupos) é a nova ordem."""
        self.settings.session_order = [self.session_list.item(i).data(Qt.UserRole)
                                       for i in range(self.session_list.count())]
        self.settings.save()
        # o Qt descarta o conteúdo das linhas movidas: recria a lista mantendo a sessão aberta
        self._reload_sessions(select_id=self.session.id if self.session else None, quiet=True)

    def _reload_keep(self):
        self._reload_sessions(select_id=self.session.id if self.session else None, quiet=True)

    def _new_group(self, move_sid: str | None = None):
        name, ok = self._ask_name(t("Novo grupo"), t("Nome do grupo:"), t("Novo grupo"))
        if not ok or not name.strip():
            return
        ungrouped, glist, _ = self._layout()
        g = {"id": uuid.uuid4().hex[:8], "name": name.strip(), "collapsed": False}
        sids = []
        if move_sid:
            ungrouped = [x for x in ungrouped if x != move_sid]
            glist = [(gg, [x for x in ss if x != move_sid]) for gg, ss in glist]
            sids.append(move_sid)
        glist.insert(0, (g, sids))          # o grupo novo aparece logo abaixo das sessões soltas
        self._save_layout(ungrouped, glist)
        self._reload_keep()

    def _rename_group(self, gid: str):
        ungrouped, glist, _ = self._layout()
        g = next((g for g, _ in glist if g["id"] == gid), None)
        if g is None:
            return
        name, ok = self._ask_name(t("Renomear grupo"), t("Novo nome:"), g["name"])
        if ok and name.strip():
            g["name"] = name.strip()
            self._save_layout(ungrouped, glist)
            self._reload_keep()

    def _toggle_group(self, gid: str):
        """Recolhe/expande o grupo sem recriar a lista."""
        ungrouped, glist, _ = self._layout()
        g = next((g for g, _ in glist if g["id"] == gid), None)
        if g is None:
            return
        g["collapsed"] = not g.get("collapsed")
        self._save_layout(ungrouped, glist)
        inside = False
        for i in range(self.session_list.count()):
            it = self.session_list.item(i)
            key = str(it.data(Qt.UserRole))
            if key.startswith("group:"):
                inside = key == "group:" + gid
                if inside:
                    w = self.session_list.itemWidget(it)
                    w.set(g["name"], int(w.count.text() or 0), g["collapsed"])
            elif inside:
                it.setHidden(g["collapsed"])

    def _move_to_group(self, sid: str, gid: str | None):
        """Move a sessão para o fim do grupo `gid` (ou para fora dos grupos, se None)."""
        ungrouped, glist, _ = self._layout()
        ungrouped = [x for x in ungrouped if x != sid]
        glist = [(g, [x for x in ss if x != sid]) for g, ss in glist]
        if gid is None:
            ungrouped.append(sid)
        else:
            for g, ss in glist:
                if g["id"] == gid:
                    ss.append(sid)
        self._save_layout(ungrouped, glist)
        self._reload_keep()

    def _delete_group(self, gid: str):
        ungrouped, glist, _ = self._layout()
        entry = next(((g, ss) for g, ss in glist if g["id"] == gid), None)
        if entry is None:
            return
        g, sids = entry
        dlg = DeleteGroupDialog(g["name"], len(sids), self)
        if not dlg.exec():
            return
        delete_sessions = dlg.cb.isChecked() and sids
        if delete_sessions:
            busy = [self.sessions.get(x) for x in sids]
            if any(s is not None and ((self.engine.running and self.engine.session is s)
                                      or self.engine.file_session is s) for s in busy):
                QMessageBox.information(self, t("Excluir"), t("Pare de ouvir (ou pause a transcrição) antes de "
                                                              "excluir as sessões deste grupo."))
                return
            shown = self.session is not None and self.session.id in sids
            if shown:
                self._stop_player()
                self._use_player(None)
            for x in sids:
                s = self.sessions.pop(x, None)
                if s is not None:
                    s.delete()
            if shown:
                self.session = None
        else:
            ungrouped += sids               # as sessões saem do grupo e continuam na lista
        glist = [(gg, ss) for gg, ss in glist if gg["id"] != gid]
        self._save_layout(ungrouped, glist)
        if self.session is not None:
            self._reload_keep()
        else:
            self._reload_sessions()
            rows = self._session_items()
            if rows:
                self.session_list.setCurrentItem(rows[0])
            else:
                self._session_selected(None)

    def _session_menu(self, pos):
        """Clique direito: mover para um grupo, tirar do grupo, renomear, excluir."""
        it = self.session_list.itemAt(pos)
        menu = QMenu(self)
        key = str(it.data(Qt.UserRole)) if it else ""
        if key.startswith("group:"):
            gid = key[6:]
            menu.addAction(t("Renomear grupo"), lambda: self._rename_group(gid))
            menu.addAction(t("Excluir grupo"), lambda: self._delete_group(gid))
            menu.addSeparator()
            menu.addAction(t("Novo grupo…"), lambda: self._new_group())
        elif key:
            sid = key
            ungrouped, glist, _ = self._layout()
            current = next((g["id"] for g, ss in glist if sid in ss), None)
            sub = menu.addMenu(t("Mover para grupo"))
            for g, _ in glist:
                a = sub.addAction(g["name"], lambda gid=g["id"]: self._move_to_group(sid, gid))
                a.setEnabled(g["id"] != current)
            if glist:
                sub.addSeparator()
            sub.addAction(t("Novo grupo…"), lambda: self._new_group(move_sid=sid))
            if current:
                menu.addAction(t("Tirar do grupo"), lambda: self._move_to_group(sid, None))
            menu.addSeparator()
            menu.addAction(t("Renomear sessão"), lambda: self._rename_session(sid))
            menu.addAction(t("Excluir sessão"), lambda: self._delete_session(sid))
        else:
            menu.addAction(t("Novo grupo…"), lambda: self._new_group())
        menu.exec(self.session_list.viewport().mapToGlobal(pos))

    def _update_item(self, it: QListWidgetItem, s: Session):
        w = self.session_list.itemWidget(it)
        if isinstance(w, SessionItem):
            extra = ""
            if self.engine.file_session is s:
                frac = self._file_frac.get(s.id, -1)
                extra = t("Transcrevendo") + (f" · {int(frac * 100)}%" if frac >= 0 else "…")
            w.set(s, self.engine.session is s and self.engine.running, extra)
            it.setSizeHint(QSize(0, w.sizeHint().height()))

    def _item_for(self, sid: str) -> QListWidgetItem | None:
        for i in range(self.session_list.count()):
            it = self.session_list.item(i)
            if it.data(Qt.UserRole) == sid:
                return it
        return None

    def _refresh_item(self, sid: str):
        it = self._item_for(sid)
        if it and sid in self.sessions:
            self._update_item(it, self.sessions[sid])

    def _session_selected(self, cur: QListWidgetItem | None, _prev=None):
        if cur is not None and str(cur.data(Qt.UserRole)).startswith("group:"):
            return          # cabeçalho de grupo: não é uma sessão
        if cur is not None:
            self._tr_cancelled.discard(str(cur.data(Qt.UserRole)))   # reabrir a sessão volta a traduzir
        self._status("")       # a mensagem anterior era de outra sessão
        self._stop_player()
        self._ov_seg = None
        if not self.engine.running:
            self.overlay.hide()
            self.overlay.show_segment(None)
        has = cur is not None
        for w in (self.btn_reveal, self.btn_reprocess, self.btn_reprocess_video, self.btn_reveal_video):
            w.setEnabled(has)
        if not has:
            self.session = None
            self._use_player(None)
            self._apply_layout(None)
            self.view.set_segments([])
            self._refresh_vocab()
            self.lbl_name.setText(t("Nenhuma sessão"))
            for lbl in (self.lbl_words, self.lbl_dur, self.lbl_sents):
                lbl.setText("–")
            self._status(t("Clique em + Nova para começar uma sessão."))
            self._update_playback_enabled()
            self.lbl_timer.setText("")
            return
        s = self.sessions[cur.data(Qt.UserRole)]
        self.session = s
        self._use_player(s)
        self._apply_layout(s.kind)
        self.lbl_name.setText(s.name)
        self.view.set_segments(s.segments)
        self._vocab_to_top = True          # outra sessão: a lista de palavras começa do início
        self._refresh_vocab()
        self._update_header()
        self._update_file_ui()
        self.player.load(self._media_path())
        self.player.seek(0)
        self._update_slider()
        self._update_playback_enabled()
        self._ensure_translations()

    # ---- sessões de arquivo (áudio/vídeo anexado)
    def _media_path(self):
        s = self.session
        if s is None:
            return None
        return s.video_path if s.kind == "video" else s.audio_path

    def _use_player(self, s: Session | None):
        """Sessões de vídeo tocam o vídeo (com som); as outras, o áudio da sessão."""
        new = self.video_player if (s is not None and s.kind == "video") else self.audio_player
        if new is not self.video_player:
            self.video_player.unload()
        self.player = new
        self.player.speed = self.speed.currentData()

    def _update_file_ui(self):
        s = self.session
        if s is None or not s.is_file:
            return
        running = self.engine.file_session is s
        attached = s.attached
        prog = self.video_panel.progress if s.kind == "video" else self.audio_progress
        if s.kind == "video":
            self.video_panel.show_upload(not attached and not running)
        else:
            self.btn_attach_audio.setVisible(not attached and not running)
            name = s.meta.get("source_name")
            self.lbl_file.setText(
                f"<b>{name}</b><br>" + t("Para usar outro arquivo, crie uma nova sessão.") if name
                else t("Escolha um arquivo de áudio para transcrever. Depois de anexado, ele não pode ser "
                       "trocado: para usar outro, crie uma nova sessão."))
        if not attached and not running:
            prog.set_state(False, True, None, "")
            return
        done = s.transcription_done
        if running:
            frac, msg = self._file_frac.get(s.id, -1), self._file_msg.get(s.id, t("Preparando…"))
        elif done:
            frac, msg = 1.0, ""
        else:
            frac = s.transcribed_to / max(s.duration, 1e-6)
            msg = t("Transcrição pausada em {pos}.", pos=fmt_time(s.transcribed_to))
        prog.set_state(running, done, frac, msg, blocked=self.engine.busy and not running)

    def _attach_file(self, path: str | None = None):
        s = self.session
        if s is None or not s.is_file or s.attached or self.engine.file_session is s:
            return
        if self.engine.busy:
            QMessageBox.information(self, APP_NAME, self._busy_message())
            return
        if path is None:
            if s.kind == "video":
                flt = f"{t('Vídeos')} ({VIDEO_FILTER});;{t('Todos os arquivos')} (*)"
                title = t("Anexar vídeo")
            else:
                flt = f"{t('Áudios')} ({AUDIO_FILTER});;{t('Todos os arquivos')} (*)"
                title = t("Anexar áudio")
            path, _ = QFileDialog.getOpenFileName(self, title, "", flt)
        if not path:
            return
        self._with_model(lambda: self._start_file(s, path))

    def _resume_file(self):
        s = self.session
        if s is None or not s.attached or self.engine.busy:
            return
        self._with_model(lambda: self._start_file(s, None))

    def _start_file(self, s: Session, path: str | None):
        self._stop_player()
        self._file_frac[s.id] = -1
        self._file_msg[s.id] = t("Preparando…")
        self.engine.transcribe_file(s, path)

    def _on_file_progress(self, sid: str, frac: float, msg: str):
        self._file_frac[sid] = frac
        self._file_msg[sid] = msg
        self._update_task_text()
        s = self.sessions.get(sid)
        if s is not None and self.session is s:
            if s.kind == "video" and s.video_path and s.video_path.exists() and self.player.path != s.video_path:
                self.player.load(s.video_path)      # o vídeo já foi copiado: dá para assistir
            self._update_file_ui()
            self._update_playback_enabled()
        self._refresh_item(sid)

    def _on_file_state(self, sid: str, running: bool):
        self._apply_busy()
        s = self.sessions.get(sid)
        if s is not None and self.session is s:
            if not running:
                self.player.load(self._media_path())
                self._update_slider()
                self._ensure_translations()
            self._update_file_ui()
            self._update_header()
            self._update_playback_enabled()
        if not running:
            self._file_frac.pop(sid, None)
            self._file_msg.pop(sid, None)
        self._refresh_item(sid)

    def _with_model(self, then):
        """Executa `then` depois de garantir que o modelo de transcrição está baixado."""
        size = self.settings.model_size
        if models.is_downloaded(size):
            then()
            return
        r = QMessageBox.question(
            self, t("Baixar modelo de transcrição"),
            t("Para transcrever, o modelo '{size}' precisa ser baixado (apenas uma vez).\nBaixar agora?",
              size=size))
        if r != QMessageBox.Yes:
            return
        run_with_dialog(self, t("Modelo de transcrição"), lambda p: models.download(size, p),
                        lambda _: then(),
                        lambda m: QMessageBox.warning(self, APP_NAME, t("Falha ao baixar o modelo:\n{msg}", msg=m)))

    def _update_header(self):
        s = self.session
        if not s:
            return
        live = self.engine.running and self.engine.session is s
        timer = fmt_time(s.duration)
        if live:
            red = theme.current().red
            timer = (f"<span style='color:{red}; font-weight:600; font-family:sans-serif'>● {t('Gravando')}</span>"
                     f"&nbsp;&nbsp;&nbsp;{timer}")
        self.lbl_timer.setText(timer)
        self.lbl_words.setText(f"{s.words} {t('palavras')}")
        self.lbl_dur.setText(fmt_time(s.duration))
        self.lbl_sents.setText(f"{len(s.segments)} {t('frases')}")

    def _reveal_audio(self):
        """Abre o gerenciador de arquivos com o áudio da sessão selecionado."""
        s = self.session
        if not s:
            return
        path = s.video_path if s.kind == "video" and s.video_path else s.audio_path
        if not path.exists():
            QMessageBox.information(self, APP_NAME, t("Esta sessão ainda não tem áudio gravado."))
            return
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", "-R", str(path)])
            elif sys.platform == "win32":
                subprocess.Popen(f'explorer /select,"{path}"')
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def _reprocess(self):
        s = self.session
        if not s or not s.segments:
            return
        if self.engine.busy:
            QMessageBox.information(self, APP_NAME, self._busy_message())
            return
        if not self.dictionary.installed():
            r = QMessageBox.question(self, APP_NAME, t("Para escrever com kanji palavras transcritas em kana, "
                                                       "o dicionário é necessário. Continuar mesmo assim?"))
            if r != QMessageBox.Yes:
                return
        self._tr_cancelled.discard(s.id)
        self.engine.reprocess_session(s)

    def _after_reprocess(self, sid: str):
        s = self.sessions.get(sid)
        if s is not None and self.session is s:
            self.view.set_segments(s.segments)
            self._refresh_vocab()
            self._update_header()
            self._ensure_translations()

    def _new_session(self, kind: str | None = None):
        """Sem `kind`, pergunta o tipo: ouvir áudio, anexar áudio ou anexar vídeo."""
        if kind is None:
            dlg = NewSessionDialog(self)
            if not dlg.exec() or not dlg.kind:
                return None
            kind, name = dlg.kind, dlg.session_name()
        else:
            name, ok = self._ask_name(t("Nova sessão"), t("Nome da sessão:"),
                                      datetime.now().strftime(t("Sessão %d/%m/%Y %H:%M")))
            if not ok:
                return None
            name = name.strip() or None
        s = Session.create(name, kind=kind)
        self.sessions[s.id] = s
        self._reload_sessions(select_id=s.id)
        return s

    def _ask_name(self, title: str, prompt: str, text: str) -> tuple[str, bool]:
        """Pede um nome de sessão limitado ao que cabe na lista de sessões."""
        dlg = QInputDialog(self)
        dlg.setWindowTitle(title)
        dlg.setLabelText(prompt)
        dlg.setTextValue(text)
        edit = dlg.findChild(QLineEdit)
        if edit is not None:
            limit_session_name(edit)
        ok = bool(dlg.exec())
        return dlg.textValue(), ok

    def _rename_session(self, sid: str | None = None):
        s = self.sessions.get(sid) if sid else self.session
        if not s:
            return
        name, ok = self._ask_name(t("Renomear"), t("Novo nome:"), s.name)
        if ok and name.strip():
            s.rename(name.strip())
            if self.session is s:
                self.lbl_name.setText(s.name)
            self._refresh_item(s.id)

    def _delete_session(self, sid: str | None = None):
        s = self.sessions.get(sid) if sid else self.session
        if not s:
            return
        if self.engine.running and self.engine.session is s:
            QMessageBox.information(self, t("Excluir"), t("Pare de ouvir antes de excluir esta sessão."))
            return
        if self.engine.file_session is s:
            QMessageBox.information(self, t("Excluir"), t("Pause a transcrição antes de excluir esta sessão."))
            return
        r = QMessageBox.question(self, t("Excluir sessão"),
                                 t("Excluir a sessão “{name}” com todo o texto e áudio?\n"
                                   "Esta ação não pode ser desfeita.", name=s.name),
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)   # Enter exclui
        if r != QMessageBox.Yes:
            return
        shown = self.session is s
        if shown:
            self._stop_player()
            self._use_player(None)      # libera o arquivo de vídeo antes de apagar a pasta
        row = self.session_list.currentRow()
        keep = None if shown else (self.session.id if self.session else None)
        s.delete()
        self.sessions.pop(s.id, None)
        if shown:
            self.session = None
        self._reload_sessions(select_id=keep)
        if shown:
            rows = self._session_items()
            if rows:
                after = [it for it in rows if self.session_list.row(it) >= row and not it.isHidden()]
                self.session_list.setCurrentItem(after[0] if after else rows[-1])
            else:
                self._session_selected(None)

    def _delete_all_sessions(self):
        if not self._session_items():
            return
        if self.engine.busy:
            QMessageBox.information(self, t("Excluir"), t("Pare de ouvir antes de excluir as sessões."))
            return
        r = QMessageBox.question(self, t("Excluir todas as sessões"),
                                 t("Excluir todas as {n} sessões, com todo o texto e áudio?\n"
                                   "Esta ação não pode ser desfeita.", n=len(self._session_items())),
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        self._stop_player()
        self._use_player(None)
        for s in Session.list_all():
            (self.sessions.get(s.id) or s).delete()
        self.sessions.clear()
        self.session = None
        self._reload_sessions()
        self._session_selected(None)

    # ================================================================ ouvir
    def _toggle_listen(self):
        if self.engine.running:
            self.engine.stop()
            return
        if self.engine.busy:
            QMessageBox.information(self, t("Ouvir"), self._busy_message())
            return
        target = self.session
        if target is not None and target.segments:
            box = QMessageBox(self)
            box.setWindowTitle(t("Ouvir"))
            box.setText(t("Continuar gravando na sessão “{name}” ou criar uma nova?", name=target.name))
            b_cont = box.addButton(t("Continuar esta"), QMessageBox.AcceptRole)
            b_new = box.addButton(t("Nova sessão"), QMessageBox.ActionRole)
            box.addButton(t("Cancelar"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() == b_new:
                target = self._new_session("listen")
            elif box.clickedButton() != b_cont:
                return
        elif target is None:
            target = Session.create(datetime.now().strftime(t("Sessão %d/%m/%Y %H:%M")))
            self.sessions[target.id] = target
            self._reload_sessions(select_id=target.id)
        if target is None:
            return
        size = self.settings.model_size
        if not models.is_downloaded(size):
            r = QMessageBox.question(
                self, t("Baixar modelo de transcrição"),
                t("Para transcrever, o modelo '{size}' precisa ser baixado (apenas uma vez).\nBaixar agora?",
                  size=size))
            if r != QMessageBox.Yes:
                return
            run_with_dialog(self, t("Modelo de transcrição"), lambda p: models.download(size, p),
                            lambda _: self._start_engine(target),
                            lambda m: QMessageBox.warning(self, APP_NAME,
                                                          t("Falha ao baixar o modelo:\n{msg}", msg=m)))
            return
        self._start_engine(target)

    def _start_engine(self, target: Session):
        missing = [code for code in self.settings.live_translation_langs()
                   if not self.translator.is_available(code)]
        if missing:
            self._status(t("Tradução para {langs} não instalada — escolha o idioma para baixar.",
                           langs=", ".join(lang_name(code) for code in missing)), 8000)
        self._stop_player()
        self.engine.start(target)

    def _on_state(self, running: bool):
        self._apply_busy()
        if not running:
            QTimer.singleShot(0, self._ensure_translations)     # traduções que ficaram esperando
        self.btn_listen.setText(t("Parar") if running else t("Ouvir"))
        self.btn_listen.setProperty("recording", running)
        self.btn_listen.style().unpolish(self.btn_listen)
        self.btn_listen.style().polish(self.btn_listen)
        self._set_icon(self.btn_listen, "stop" if running else "mic", "accent_text", 16)
        if running:
            self.btn_listen.setIcon(icon("stop", "#ffffff", 16))
            self._status(t("Preparando (carregando o modelo)…"))
        else:
            self.meter.setValue(0)
        self.source.setEnabled(not running)
        if running:
            self._stop_player()          # nada toca enquanto grava
        self._update_playback_enabled()
        if running and self.ov_switch.isChecked():
            self.overlay.show_segment(None)
            self.overlay.show()
        self._update_header()
        for sid in list(self.sessions):
            self._refresh_item(sid)

    def _on_partial(self, sid: str, text: str, tokens: list):
        if self.session and self.session.id == sid:
            self.view.set_partial(text, tokens)
        self.overlay.show_partial(text, tokens)

    def _on_partial_translation(self, sid: str, text: str, lang: str, tr: str):
        if self.session and self.session.id == sid:
            self.view.set_partial_translation(text, lang, tr)
        self.overlay.show_partial_translation(text, lang, tr)

    def _on_segment_added(self, sid: str, seg: dict):
        if self.session and self.session.id == sid:
            self.view.set_partial("")
            self.view.append_segment(seg)
            self._vocab_timer.start()
        if self.engine.running and self.engine.session is not None and self.engine.session.id == sid:
            self.overlay.show_segment(seg)

    def _on_segment_updated(self, sid: str, seg: dict):
        if self.session and self.session.id == sid:
            self.view.update_segment(seg)
            self._vocab_timer.start()
        if ((self.engine.session is not None and self.engine.session.id == sid)
                or (self._overlay_follows_playback() and self.session.id == sid)):
            self.overlay.update_segment(seg)
        if self.session and self.session.id == sid and self._vsub_seg is not None:
            self._video_sub_follow(force=True)      # ex.: a tradução da frase mostrada chegou

    def _on_stats(self, sid: str, duration: float, words: int):
        s = self.sessions.get(sid)
        if s is None:
            return
        if self.session is s:
            self._update_header()
            if not self.player.playing:
                self._update_slider()
        self._refresh_item(sid)

    def _on_error(self, msg: str):
        self._status(t("Erro."), 5000)
        QMessageBox.warning(self, APP_NAME, msg)

    # ================================================================ reprodução
    def _playback_blocked(self) -> bool:
        """Enquanto grava, nenhuma sessão pode ser reproduzida."""
        if self.engine.running:
            self._status(t("Pare de ouvir para reproduzir o áudio das sessões."), 4000)
            return True
        return False

    def _update_playback_enabled(self):
        s = self.session
        ok = s is not None and not self.engine.running and (not s.is_file or s.attached
                                                             or (s.kind == "video" and self.player.path is not None))
        tip = (t("Reproduzir o áudio da sessão (Espaço)") if not self.engine.running
               else t("Pare de ouvir para reproduzir o áudio das sessões."))
        for w in (self.btn_play, self.slider, self.speed):
            w.setEnabled(ok)
            w.setToolTip(tip)

    def _toggle_play(self):
        if not self.session or (not self.player.playing and self._playback_blocked()):
            return
        if self.player.playing:
            self.player.pause()
            self._after_pause()
            return
        pos = self.player.position
        self.player.load(self._media_path())   # recarrega: a sessão pode estar gravando
        self.player.seek(pos)
        if max(self.player.duration, self.session.duration) <= 0:
            return
        try:
            self.player.play()
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, t("Não foi possível reproduzir o áudio:\n{msg}", msg=e))
            return
        self._set_icon(self.btn_play, "pause", "text", 16)
        self.play_timer.start()
        if self._overlay_follows_playback():
            self._ov_seg = None
            self.overlay.show()
            self._overlay_follow(self.player.position)

    def _after_pause(self):
        self._set_icon(self.btn_play, "play", "text", 16)
        self.play_timer.stop()
        self._update_slider()

    def _stop_player(self):
        if self.player.playing:
            self.player.pause()
        self._after_pause()
        self.view.highlight_time(None)

    def _seek(self, sec: float, play: bool | None):
        if not self.session or self._playback_blocked():
            return
        if play:
            self.player.load(self._media_path())
        self.player.seek(sec)
        self.view.highlight_time(sec, scroll=False)
        if self._overlay_follows_playback() and self.overlay.isVisible():
            self._overlay_follow(sec)
        self._update_slider()
        if play and not self.player.playing:
            self._toggle_play()

    def _tick_player(self):
        pos = self.player.position
        if not self.slider.isSliderDown():
            self._update_slider()
        self.view.highlight_time(pos)
        if self._overlay_follows_playback():
            self._overlay_follow(pos)
        if not self.player.playing:
            self._after_pause()

    def _update_slider(self):
        dur = max(self.player.duration, self.session.duration if self.session else 0)
        self.slider.blockSignals(True)
        self.slider.setRange(0, int(dur * 10))
        if not self.slider.isSliderDown():
            self.slider.setValue(int(self.player.position * 10))
        self.slider.blockSignals(False)
        self.lbl_pos.setText(f"{fmt_time(self.player.position)} / {fmt_time(dur)}")
        self._video_sub_follow()

    # ================================================================ dicionário
    def _token_clicked(self, si: int, gi: int, pos):
        segs = self.view.segments
        if si >= len(segs) or si >= len(self.view._groups) or gi >= len(self.view._groups[si]):
            return
        toks = [segs[si]["tokens"][j] for j in self.view._groups[si][gi]]
        self.popup.show_word(toks, self.dictionary, self.translator, self.settings.session_translation_lang, pos)

    def _download_dictionary(self):
        run_with_dialog(self, t("Dicionário"), self.dictionary.install,
                        lambda _: self._status(t("Dicionário instalado. Clique numa palavra."), 6000),
                        lambda m: QMessageBox.warning(self, t("Erro"),
                                                      t("Falha ao baixar o dicionário:\n{msg}", msg=m)))

    # ================================================================ legenda / configurações
    def _overlay_toggled(self, on: bool):
        self.settings.overlay_enabled = on
        self.settings.save()
        if on and (self.engine.running or (self._overlay_follows_playback() and self.player.playing)):
            self.overlay.show()
            self._ov_seg = None
            self._ensure_translations()
        elif not on:
            self.overlay.hide()

    # ---- uma tarefa pesada por vez (ouvir, transcrever arquivo, reprocessar, traduzir)
    def _task_label(self) -> str:
        task = self.engine.task
        if task is None:
            return ""
        kind, sid = task
        s = self.sessions.get(sid)
        name = s.name if s is not None else ""
        return {"listen": t("ouvindo “{name}”", name=name),
                "file": t("transcrevendo “{name}”", name=name),
                "reprocess": t("reprocessando “{name}”", name=name),
                "translate": t("traduzindo “{name}”", name=name)}.get(kind, "")

    def _busy_message(self) -> str:
        return t("Aguarde: o app está {task}. Só uma tarefa roda por vez (pare, pause ou cancele a atual "
                 "para começar outra).", task=self._task_label())

    def _apply_busy(self):
        """Trava as ações que começariam outra tarefa pesada enquanto uma está rodando."""
        task = self.engine.task
        busy = task is not None
        if busy:
            self._last_task_sid = task[1]
        tip = self._busy_message() if busy else ""
        self.btn_listen.setEnabled(not busy or task[0] == "listen")
        self.btn_listen.setToolTip(tip if busy and task[0] != "listen"
                                   else t("Começar/parar de ouvir o áudio do computador (Ctrl+L)"))
        for b in (self.btn_attach_audio, self.video_panel.btn_attach, self.btn_reprocess, self.btn_reprocess_video):
            b.setEnabled(not busy)
        for w in (self.ov_opts, self.sess_opts):
            w.set_locked(busy, tip)
        self._update_file_ui()
        self.btn_cancel_task.setVisible(busy and task[0] == "translate")
        self.btn_goto_task.setVisible(busy and (self.session is None or self.session.id != task[1]))
        if not busy:
            self._task_progress_text = ""
            self._task_text = ""
        self._update_task_text()
        self._refresh_status()

    def _update_task_text(self):
        """Texto curto da tarefa: o essencial primeiro e o nome da sessão por último (é o que se corta
        quando falta espaço); na própria sessão da tarefa, o nome é omitido."""
        task = self.engine.task
        if task is None:
            return
        kind, sid = task
        if kind == "translate":
            text = self._task_progress_text or t("Traduzindo…")
        elif kind == "file":
            frac = self._file_frac.get(sid, -1)
            text = t("Transcrevendo {pct}", pct=f"{frac:.0%}") if frac >= 0 else t("Transcrevendo…")
        elif kind == "listen":
            text = t("Ouvindo…")
        else:
            text = t("Reprocessando…")
        s = self.sessions.get(sid)
        if s is not None and (self.session is None or self.session.id != sid):
            text += f" · {s.name}"
        self._task_text = text
        self._refresh_status()

    def _goto_task(self):
        task = self.engine.task
        if task is None:
            return
        for it in self._session_items():
            if it.data(Qt.UserRole) == task[1]:
                if it.isHidden():           # dentro de um grupo recolhido: mostra a sessão mesmo assim
                    it.setHidden(False)
                self.session_list.setCurrentItem(it)
                self.session_list.scrollToItem(it)
                return

    def _on_task_changed(self):
        self._apply_busy()
        if not self.engine.busy:
            QTimer.singleShot(0, self._ensure_translations)     # traduções que ficaram esperando

    def _on_task_progress(self, sid: str, lang: str, done: int, total: int):
        s = self.sessions.get(sid)
        self._task_progress_text = t("Traduzindo {done}/{total}", done=done, total=total)
        self._task_lang = lang_name(lang)
        self._update_task_text()

    def _cancel_task(self):
        task = self.engine.task
        if task and task[0] == "translate":
            self._tr_cancelled.add(task[1])
            self.engine.cancel_task()
            self._task_progress_text = t("Cancelando…")
            self._update_task_text()

    def _overlay_follows_playback(self) -> bool:
        """Ao reproduzir uma sessão já transcrita, a legenda flutuante acompanha o áudio/vídeo que está
        tocando (no vídeo, se o botão da legenda flutuante estiver ligado). Enquanto o app ouve/grava,
        ela mostra a transcrição ao vivo."""
        if self.session is None or self.engine.running:
            return False
        if self.session.kind == "video":
            return self.settings.video_floating
        return self.session.kind in ("listen", "audio") and self.ov_switch.isChecked()

    def _video_subtitles_on(self) -> bool:
        return self.session is not None and self.session.kind == "video" and self.settings.video_subtitles

    # ---- legenda das sessões de vídeo
    def _video_sub_follow(self, force: bool = False):
        """Mostra sobre o vídeo a frase do ponto atual da reprodução."""
        vv = self.video_panel.video
        if not self._video_subtitles_on():
            if self._vsub_seg is not None or force:
                vv.set_subtitle(None)
            self._vsub_seg = None
            return
        pos = self.player.position
        idx = None
        for i, g in enumerate(self.session.segments):
            if g["start"] <= pos + 0.05:
                idx = i
            else:
                break
        # some depois do fim da frase (com uma pequena folga), como uma legenda comum
        if idx is not None and pos > self.session.segments[idx]["end"] + 0.6:
            idx = None
        if idx == self._vsub_seg and not force:
            return
        self._vsub_seg = idx
        seg = self.session.segments[idx] if idx is not None else None
        vv.set_subtitle(seg, self.ov_opts.values(), self.settings.overlay_font)

    def _video_subtitles_toggled(self, on: bool):
        self.settings.video_subtitles = on
        self.settings.save()
        if on:
            self._ensure_translations()
        self._video_sub_follow(force=True)

    def _video_floating_toggled(self, on: bool):
        self.settings.video_floating = on
        self.settings.save()
        if self.engine.running:
            return
        if on and self._overlay_follows_playback():
            self._ov_seg = None
            self.overlay.show()
            self._overlay_follow(self.player.position)
            self._ensure_translations()
        elif not on:
            self.overlay.hide()

    def _show_subtitle_popup(self):
        self.sub_popup.size.blockSignals(True)
        self.sub_popup.size.setValue(int(self.settings.overlay_font))
        self.sub_popup.size.blockSignals(False)
        self.sub_popup.show_above(self.btn_subopts)

    def _subtitle_font_changed(self, size: int):
        self.settings.overlay_font = size
        self.settings.save()
        self.overlay.set_style(size, self.settings.overlay_opacity)
        self._video_sub_follow(force=True)

    def _overlay_follow(self, pos: float):
        segs = self.session.segments if self.session else []
        idx = None
        for i, g in enumerate(segs):
            if g["start"] <= pos + 0.05:
                idx = i
            else:
                break
        if idx == self._ov_seg:
            return
        if idx is None:
            self.overlay.show_segment(None)
        else:
            if self._ov_seg is None or idx != self._ov_seg + 1:
                self.overlay.show_segment(None)       # pulou para outro ponto: começa do zero
            self.overlay.show_segment(segs[idx])
        self._ov_seg = idx

    def _overlay_geom(self, g: list):
        self.settings.overlay_geometry = g[:4]
        self.settings.overlay_font = g[4]

    def _open_settings(self, tab: int = 0):
        old_lang = self.settings.ui_language
        dlg = SettingsDialog(self.settings, self.translator, self.dictionary, self)
        if isinstance(tab, int) and tab:
            dlg.findChild(QTabWidget).setCurrentIndex(tab)
        dlg.languagesChanged.connect(self._fill_langs)
        dlg.recenterOverlay.connect(lambda: (self.overlay.recenter(), self.overlay.show()))
        dlg.themeChanged.connect(self._apply_theme)
        if dlg.exec():
            self.overlay.set_style(self.settings.overlay_font, self.settings.overlay_opacity)
            self.view.set_font_size(self.settings.transcript_font)
            self.vocab_view.set_font_size(self.settings.transcript_font)
        self._fill_langs()
        self._apply_options()
        if self.settings.ui_language != old_lang:
            self._ask_restart()

    def _ask_restart(self):
        if self.engine.running:
            QMessageBox.information(self, APP_NAME, t("O novo idioma será aplicado na próxima vez que o app abrir."))
            return
        r = QMessageBox.question(self, APP_NAME, t("Reiniciar o app agora para aplicar o novo idioma?"))
        if r == QMessageBox.Yes:
            args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
            QProcess.startDetached(sys.executable, args)
            self.close()

    def closeEvent(self, e):
        if self.engine.running:
            self.engine.stop()
            # dá tempo para a última frase ser salva
            th = self.engine._asr_thread
            if th:
                th.join(timeout=15)
        if self.engine.file_session is not None:   # pausa: continua de onde parou na próxima vez
            self.engine.stop_file()
            th = self.engine._file_thread
            if th:
                th.join(timeout=30)
        self._stop_player()
        self.video_player.unload()
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.settings.save()
        self.overlay.close()
        super().closeEvent(e)
