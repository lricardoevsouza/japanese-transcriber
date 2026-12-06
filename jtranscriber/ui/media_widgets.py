"""Peças da interface para sessões de arquivo: escolha do tipo de sessão, progresso da transcrição,
área de vídeo e o reprodutor de vídeo (Qt Multimedia) com a mesma interface do reprodutor de áudio."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, QSizeF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QFrame, QGraphicsRectItem, QGraphicsScene, QGraphicsTextItem, QGraphicsView,
    QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QSlider, QStackedWidget, QVBoxLayout, QWidget,
)

from ..i18n import t
from . import theme
from .icons import icon

AUDIO_FILTER = "*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.opus *.wma *.aif *.aiff *.mka"
VIDEO_FILTER = "*.mp4 *.mkv *.mov *.m4v *.avi *.webm *.wmv *.flv *.mpg *.mpeg *.ts"

KINDS = (
    ("listen", "mic", "Ouvir áudio", "Transcreve em tempo real o que toca no computador."),
    ("audio", "file-audio", "Anexar áudio", "Transcreve um arquivo de áudio (mp3, m4a, wav…)."),
    ("video", "film", "Anexar vídeo", "Transcreve um vídeo e o reproduz no app junto com o texto."),
)
KIND_ICON = {k: ic for k, ic, _, _ in KINDS}


# largura disponível para o nome na lista de sessões (barra de 270 px − margens − ícone do tipo)
SESSION_NAME_PX = 194


def _name_metrics() -> QFontMetrics:
    f = QFont(QApplication.font())
    f.setPixelSize(13)              # mesma fonte do nome na lista (QLabel#itemTitle)
    f.setWeight(QFont.DemiBold)
    return QFontMetrics(f)


def limit_session_name(edit: QLineEdit) -> None:
    """Não deixa o nome passar do que cabe na lista de sessões (corta o excesso ao digitar ou colar)."""
    fm = _name_metrics()
    edit.setToolTip(t("O nome pode ter até o tamanho que cabe na lista de sessões"))

    def check(text: str):
        if fm.horizontalAdvance(text) <= SESSION_NAME_PX:
            return
        pos = edit.cursorPosition()
        while text and fm.horizontalAdvance(text) > SESSION_NAME_PX:
            cut = max(0, min(pos, len(text)) - 1) if pos > 0 else len(text) - 1   # tira o que acabou de entrar
            text = text[:cut] + text[cut + 1:]
            pos = max(0, pos - 1)
        edit.blockSignals(True)
        edit.setText(text)
        edit.setCursorPosition(pos)
        edit.blockSignals(False)

    edit.textChanged.connect(check)
    check(edit.text())


class NewSessionDialog(QDialog):
    """Nome da sessão + escolha do tipo (ouvir, anexar áudio, anexar vídeo)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Nova sessão"))
        self.kind: str | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(10)
        v.addWidget(QLabel(t("Nome da sessão:")))
        self.name = QLineEdit(datetime.now().strftime(t("Sessão %d/%m/%Y %H:%M")))
        limit_session_name(self.name)
        self.name.selectAll()
        v.addWidget(self.name)
        v.addSpacing(6)
        v.addWidget(QLabel(t("O que você quer transcrever?")))
        tk = theme.current()
        self._group = QButtonGroup(self)        # um tipo marcado por vez; confirma no OK
        self._group.setExclusive(True)
        for kind, ic, title, desc in KINDS:
            b = QPushButton(f"  {t(title)}\n  {t(desc)}")
            b.setObjectName("kindButton")
            b.setCheckable(True)
            b.setIcon(icon(ic, tk.text, 22))
            b.setIconSize(QSize(22, 22))
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(56)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, k=kind: self._choose(k))
            self._group.addButton(b)
            v.addWidget(b)
        cancel = QPushButton(t("Cancelar"))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton(t("OK"))
        self.ok.setObjectName("primary")
        self.ok.setDefault(True)
        self.ok.setEnabled(False)
        self.ok.setToolTip(t("Escolha o que você quer transcrever"))
        self.ok.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        v.addSpacing(4)
        v.addLayout(row)
        self.setMinimumWidth(440)

    def _choose(self, kind: str):
        self.kind = kind
        self.ok.setEnabled(True)
        self.ok.setToolTip("")

    def session_name(self) -> str | None:
        return self.name.text().strip() or None


class FileProgress(QWidget):
    """Mensagem + barra de progresso + botão Pausar/Continuar da transcrição de um arquivo."""
    stopRequested = Signal()
    resumeRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.msg = QLabel("")
        self.msg.setObjectName("small")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        self.bar = QProgressBar()
        self.bar.setObjectName("meter")
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        v.addWidget(self.bar)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn = QPushButton()
        self.btn.clicked.connect(self._clicked)
        row.addWidget(self.btn)
        v.addLayout(row)
        self._running = False

    def _clicked(self):
        (self.stopRequested if self._running else self.resumeRequested).emit()

    def set_state(self, running: bool, done: bool, fraction: float | None = None, msg: str | None = None,
                  blocked: bool = False):
        """running: transcrevendo agora · done: arquivo inteiro já transcrito."""
        self._running = running
        if msg is not None:
            self.msg.setText(msg)
        if fraction is not None:
            if fraction < 0:
                self.bar.setRange(0, 0)       # indeterminado (copiando / extraindo)
            else:
                self.bar.setRange(0, 1000)
                self.bar.setValue(int(fraction * 1000))
        self.btn.setText(t("Pausar") if running else t("Continuar transcrição"))
        self.btn.setVisible(running or not done)
        self.btn.setEnabled(running or not blocked)
        self.bar.setVisible(running or not done)
        self.setVisible(running or not done or bool(self.msg.text()))


class DropFrame(QFrame):
    """Cartão que aceita arquivos arrastados."""
    fileDropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.accept_drop = True

    def dragEnterEvent(self, e):
        if self.accept_drop and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = [u for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.fileDropped.emit(urls[0].toLocalFile())


class VideoPanel(DropFrame):
    """Área grande do vídeo: convite para anexar um vídeo ou o vídeo em si (com a barra de reprodução,
    que a janela principal coloca em `controls`)."""
    attachRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(10)
        self.stack = QStackedWidget()
        v.addWidget(self.stack, 1)

        # página 0: anexar
        up = QWidget()
        uv = QVBoxLayout(up)
        uv.addStretch(1)
        self.up_icon = QLabel()
        self.up_icon.setAlignment(Qt.AlignCenter)
        uv.addWidget(self.up_icon)
        title = QLabel(t("Anexe um vídeo para transcrever"))
        title.setObjectName("cardTitle")
        title.setAlignment(Qt.AlignCenter)
        uv.addWidget(title)
        sub = QLabel(t("O áudio do vídeo é transcrito inteiro e você pode assistir aqui acompanhando o texto. "
                       "Também dá para arrastar o arquivo até aqui."))
        sub.setObjectName("small")
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignCenter)
        uv.addWidget(sub)
        uv.addSpacing(8)
        self.btn_attach = QPushButton(t("Escolher vídeo…"))
        self.btn_attach.setObjectName("listen")
        self.btn_attach.setCursor(Qt.PointingHandCursor)
        self.btn_attach.clicked.connect(self.attachRequested)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.btn_attach)
        row.addStretch(1)
        uv.addLayout(row)
        uv.addStretch(1)
        self.stack.addWidget(up)

        # página 1: vídeo (com a legenda desenhada por cima)
        self.video = VideoView()
        self.stack.addWidget(self.video)

        self.progress = FileProgress()
        v.addWidget(self.progress)
        self.controls = QVBoxLayout()      # a janela principal põe aqui a barra de reprodução
        self.controls.setContentsMargins(0, 0, 0, 0)
        v.addLayout(self.controls)
        self.refresh_icons()

    def refresh_icons(self):
        tk = theme.current()
        self.up_icon.setPixmap(icon("film", tk.faint, 56).pixmap(56, 56))
        self.btn_attach.setIcon(icon("plus", tk.accent_text, 16))

    def show_upload(self, on: bool):
        self.stack.setCurrentIndex(0 if on else 1)
        self.accept_drop = on


class VideoView(QGraphicsView):
    """Vídeo numa cena gráfica, para poder desenhar a legenda por cima (um QVideoWidget comum fica
    sempre na frente de qualquer widget sobreposto). A legenda fica centralizada na parte de baixo do
    vídeo, sobre uma faixa escura, e o tamanho da fonte acompanha a altura do vídeo."""

    REF_HEIGHT = 540     # altura do vídeo em que a fonte da legenda tem o tamanho configurado

    def __init__(self, parent=None):
        super().__init__(parent)
        from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
        self.setScene(QGraphicsScene(self))
        self.setStyleSheet("background: black; border: none;")
        self.setBackgroundBrush(QColor(0, 0, 0))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self.item = QGraphicsVideoItem()
        self.item.setAspectRatioMode(Qt.KeepAspectRatio)
        self.scene().addItem(self.item)
        self.item.nativeSizeChanged.connect(lambda _s: self._layout())
        self.sub_bg = QGraphicsRectItem()
        self.sub_bg.setBrush(QColor(0, 0, 0, 165))
        self.sub_bg.setPen(QPen(Qt.NoPen))
        self.sub_bg.setZValue(1)
        self.scene().addItem(self.sub_bg)
        self.sub = QGraphicsTextItem()
        self.sub.setZValue(2)
        self.scene().addItem(self.sub)
        self._sub_args: tuple | None = None    # (frase, opções, tamanho da fonte)
        self._render_sub()

    def video_rect(self) -> QRectF:
        """Área ocupada pelo vídeo (sem as faixas pretas)."""
        w, h = self.viewport().width(), self.viewport().height()
        ns = self.item.nativeSize()
        if ns.width() <= 0 or ns.height() <= 0:
            return QRectF(0, 0, w, h)
        scale = min(w / ns.width(), h / ns.height())
        vw, vh = ns.width() * scale, ns.height() * scale
        return QRectF((w - vw) / 2, (h - vh) / 2, vw, vh)

    def set_subtitle(self, seg: dict | None, opts: dict | None = None, font_size: int = 22):
        """Mostra a frase `seg` (ou nada) com os campos de `opts` (ja, kana, romaji, tr, lang)."""
        self._sub_args = (seg, opts, font_size) if seg is not None and opts is not None else None
        self._render_sub()

    def _render_sub(self):
        from .overlay import subtitle_block
        html = ""
        vr = self.video_rect()
        if self._sub_args:
            seg, opts, fs = self._sub_args
            scale = max(0.6, min(1.6, vr.height() / self.REF_HEIGHT))
            tr = seg.get("translations", {}).get(opts.get("lang", ""), "")
            html = subtitle_block(seg.get("text", ""), seg.get("tokens", []), tr, opts, fs * scale)
        if not html:
            self.sub.hide()
            self.sub_bg.hide()
            return
        self.sub.setHtml(f"<div align='center'>{html}</div>")
        self.sub.setTextWidth(max(120.0, vr.width() * 0.9))
        br = self.sub.boundingRect()
        x = vr.center().x() - br.width() / 2
        y = vr.bottom() - br.height() - max(8.0, vr.height() * 0.04)
        self.sub.setPos(x, y)
        self.sub_bg.setRect(QRectF(x - 6, y - 2, br.width() + 12, br.height() + 4))
        self.sub.show()
        self.sub_bg.show()

    def _layout(self):
        w, h = self.viewport().width(), self.viewport().height()
        self.scene().setSceneRect(0, 0, w, h)
        self.item.setPos(0, 0)
        self.item.setSize(QSizeF(w, h))
        self._render_sub()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._layout()

    def showEvent(self, e):
        super().showEvent(e)
        self._layout()


class SubtitlePopup(QFrame):
    """Painel suspenso com as opções da legenda das sessões de vídeo: o que mostrar e o idioma (a
    janela principal coloca aqui as mesmas opções do cartão da legenda flutuante) e o tamanho do texto."""
    fontChanged = Signal(int)

    def __init__(self, font_size: int, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        box = QFrame()
        box.setObjectName("filterPopup")
        outer.addWidget(box)
        v = QVBoxLayout(box)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(10)
        title = QLabel(t("Legenda"))
        title.setObjectName("cardTitle")
        v.addWidget(title)
        note = QLabel(t("O que aparece na legenda do vídeo e na legenda flutuante:"))
        note.setObjectName("small")
        note.setWordWrap(True)
        v.addWidget(note)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        v.addLayout(self.body)
        row = QHBoxLayout()
        lbl = QLabel(t("Tamanho"))
        lbl.setObjectName("small")
        row.addWidget(lbl)
        self.size = QSlider(Qt.Horizontal)
        self.size.setRange(12, 48)
        self.size.setValue(int(font_size))
        self.size.valueChanged.connect(self.fontChanged)
        row.addWidget(self.size, 1)
        v.addLayout(row)
        self.setFixedWidth(280)

    def show_above(self, anchor: QWidget):
        """Abre acima do botão (a barra de reprodução fica embaixo do vídeo), alinhado à direita dele."""
        self.adjustSize()
        p = anchor.mapToGlobal(anchor.rect().topRight())
        self.move(p.x() - self.width(), p.y() - self.height() - 6)
        self.show()


class VideoPlayer:
    """Reprodutor de vídeo com a mesma interface do Player de áudio (load/play/pause/seek/position)."""

    def __init__(self, video_view: "VideoView"):
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        self._mp = QMediaPlayer()
        self._ao = QAudioOutput()
        self._mp.setAudioOutput(self._ao)
        self._mp.setVideoOutput(video_view.item)
        try:    # mantém o tom da voz ao mudar a velocidade (Qt 6.10+)
            if self._mp.pitchCompensationAvailability() != QMediaPlayer.PitchCompensationAvailability.Unavailable:
                self._mp.setPitchCompensation(True)
        except AttributeError:
            pass
        self._playing_state = QMediaPlayer.PlaybackState.PlayingState
        self.path: Path | None = None
        self._speed = 1.0
        self._pending_seek: float | None = None

    def load(self, path) -> None:
        path = Path(path) if path else None
        if path == self.path:
            return
        self.path = path
        self._mp.setSource(QUrl.fromLocalFile(str(path)) if path else QUrl())

    def unload(self):
        self._mp.stop()
        self.path = None
        self._mp.setSource(QUrl())

    @property
    def duration(self) -> float:
        return max(0, self._mp.duration()) / 1000

    @property
    def position(self) -> float:
        return max(0, self._mp.position()) / 1000

    @property
    def playing(self) -> bool:
        return self._mp.playbackState() == self._playing_state

    @property
    def speed(self) -> float:
        return self._speed

    @speed.setter
    def speed(self, v: float):
        self._speed = float(v or 1.0)
        self._mp.setPlaybackRate(self._speed)

    def seek(self, seconds: float) -> None:
        self._mp.setPosition(int(max(0.0, seconds) * 1000))

    def play(self) -> None:
        self._mp.setPlaybackRate(self._speed)
        self._mp.play()

    def pause(self) -> None:
        self._mp.pause()
