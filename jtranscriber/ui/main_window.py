"""Janela principal."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider, QSplitter, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

from .. import APP_NAME, models
from ..audio.capture import list_input_devices, system_audio_supported
from ..audio.player import Player
from ..config import Settings
from ..dictionary import Dictionary
from ..engine import Engine
from ..sessions import Session
from ..translation import Translator, lang_name
from .display_options import DisplayOptions
from .overlay import Overlay
from .settings_dialog import SettingsDialog
from .tasks import run_with_dialog
from .transcript_view import TranscriptView, fmt_time
from .word_popup import WordPopup



class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 720)
        self.settings = Settings.load()
        self.translator = Translator(self.settings)
        try:
            Translator.cleanup_legacy()   # remove pacotes do tradutor antigo (Argos)
        except Exception:
            pass
        self.dictionary = Dictionary()
        self.engine = Engine(self.settings, self.translator, self.dictionary)
        self.player = Player()
        self.session: Session | None = None       # sessão exibida
        self.sessions: dict[str, Session] = {}

        self._build_toolbar()
        self._build_body()
        self.statusBar().showMessage("Pronto.")

        self.overlay = Overlay(self.settings.overlay_font, self.settings.overlay_opacity)
        g = self.settings.overlay_geometry
        if len(g) >= 4:
            self.overlay.setGeometry(*g[:4])
            self.overlay.ensure_visible()   # posição salva fora da tela → volta ao padrão
        else:
            self.overlay.recenter()
        self.overlay.closed.connect(lambda: self.act_overlay.setChecked(False))
        self.overlay.geometryChanged.connect(self._overlay_geom)

        self.popup = WordPopup(self)
        self.popup.downloadRequested.connect(self._download_dictionary)

        e = self.engine
        e.partial.connect(self._on_partial)
        e.partial_translation.connect(self._on_partial_translation)
        e.segment_added.connect(self._on_segment_added)
        e.segment_updated.connect(self._on_segment_updated)
        e.stats.connect(self._on_stats)
        e.level.connect(lambda v: self.meter.setValue(int(v * 100)))
        e.status.connect(lambda m: self.statusBar().showMessage(m))
        e.error.connect(self._on_error)
        e.state_changed.connect(self._on_state)
        e.reprocessed.connect(self._after_reprocess)

        self.play_timer = QTimer(self)
        self.play_timer.setInterval(40)
        self.play_timer.timeout.connect(self._tick_player)

        if self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))
        self._apply_options()
        self._reload_sessions()
        if self.session_list.count():
            self.session_list.setCurrentRow(0)

    # ================================================================ construção
    def _build_toolbar(self):
        tb = QToolBar("Principal")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        self.addToolBar(tb)

        self.btn_listen = QPushButton("●  Ouvir")
        self.btn_listen.setCheckable(True)
        self.btn_listen.setMinimumWidth(110)
        self.btn_listen.setToolTip("Começar/parar de ouvir o áudio do computador (Ctrl+L)")
        self.btn_listen.setShortcut(QKeySequence("Ctrl+L"))
        self.btn_listen.clicked.connect(self._toggle_listen)
        tb.addWidget(self.btn_listen)

        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        self.meter.setFixedSize(70, 10)
        self.meter.setToolTip("Nível do áudio capturado — se ficar parado com som tocando, "
                              "a captura não está recebendo áudio")
        self.meter.setStyleSheet("QProgressBar{border:1px solid #888; border-radius:4px; background:transparent}"
                                 "QProgressBar::chunk{background:#43a047; border-radius:3px}")
        tb.addWidget(self.meter)

        self.source = QComboBox()
        self.source.setToolTip("De onde vem o áudio")
        self.source.setMinimumWidth(170)
        self._fill_sources()
        self.source.currentIndexChanged.connect(self._source_changed)
        tb.addWidget(self.source)
        tb.addSeparator()

        s = self.settings
        self.act_overlay = QAction("Legenda flutuante", self)
        self.act_overlay.setCheckable(True)
        self.act_overlay.setChecked(s.overlay_enabled)
        self.act_overlay.setToolTip("Mostra a transcrição sobre qualquer janela enquanto ouve")
        self.act_overlay.toggled.connect(self._overlay_toggled)
        tb.addAction(self.act_overlay)

        # o que a LEGENDA FLUTUANTE mostra
        self.ov_opts = DisplayOptions("", s.show_japanese, s.show_kana, s.show_romaji,
                                      s.show_translation, s.translation_lang)
        self.ov_opts.setToolTip("O que aparece na legenda flutuante")
        self._wire_opts(self.ov_opts)
        tb.addWidget(self.ov_opts)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        act = QAction("⚙ Configurações", self)
        act.triggered.connect(self._open_settings)
        tb.addAction(act)

    def _build_body(self):
        split = QSplitter(Qt.Horizontal)

        # ------- lista de sessões
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(8, 8, 4, 8)
        title = QLabel("<b>Sessões</b>")
        lv.addWidget(title)
        self.session_list = QListWidget()
        self.session_list.setAlternatingRowColors(True)
        self.session_list.currentItemChanged.connect(self._session_selected)
        lv.addWidget(self.session_list, 1)
        hb = QHBoxLayout()
        b_new = QPushButton("+ Nova")
        b_new.clicked.connect(self._new_session)
        b_ren = QPushButton("Renomear")
        b_ren.clicked.connect(self._rename_session)
        b_del = QPushButton("Excluir")
        b_del.clicked.connect(self._delete_session)
        for b in (b_new, b_ren, b_del):
            hb.addWidget(b)
        lv.addLayout(hb)
        split.addWidget(left)

        # ------- sessão
        s = self.settings
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(4, 8, 8, 8)
        head = QHBoxLayout()
        self.lbl_name = QLabel("Nenhuma sessão")
        f = self.lbl_name.font()
        f.setPointSize(f.pointSize() + 4)
        f.setBold(True)
        self.lbl_name.setFont(f)
        self.lbl_rec = QLabel("")
        self.lbl_rec.setStyleSheet("color:#e53935; font-weight:bold")
        self.lbl_stats = QLabel("")
        self.lbl_stats.setToolTip("Tempo de áudio escutado · quantidade de palavras em japonês")
        f2 = self.lbl_stats.font()
        f2.setPointSize(f2.pointSize() + 1)
        self.lbl_stats.setFont(f2)
        head.addWidget(self.lbl_name)
        head.addWidget(self.lbl_rec)
        head.addStretch(1)
        self.btn_reprocess = QPushButton("↻ Reprocessar")
        self.btn_reprocess.setToolTip("Refaz a análise do texto desta sessão (palavras, kanji, romaji) "
                                      "e a tradução com o tradutor atual")
        self.btn_reprocess.clicked.connect(self._reprocess)
        head.addWidget(self.btn_reprocess)
        head.addWidget(self.lbl_stats)
        rv.addLayout(head)

        # o que o TEXTO DA SESSÃO mostra (independente da legenda)
        orow = QHBoxLayout()
        self.sess_opts = DisplayOptions("Exibir na sessão:", s.session_show_japanese, s.session_show_kana,
                                        s.session_show_romaji, s.session_show_translation,
                                        s.session_translation_lang)
        self._wire_opts(self.sess_opts)
        orow.addWidget(self.sess_opts)
        orow.addStretch(1)
        rv.addLayout(orow)

        pb = QHBoxLayout()
        self.btn_play = QPushButton("▶")
        self.btn_play.setFixedWidth(44)
        self.btn_play.setToolTip("Reproduzir o áudio da sessão (Espaço)")
        self.btn_play.clicked.connect(self._toggle_play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.sliderMoved.connect(lambda v: self._seek(v / 10, play=False))
        self.slider.sliderReleased.connect(lambda: self._seek(self.slider.value() / 10, play=None))
        self.lbl_pos = QLabel("00:00 / 00:00")
        self.speed = QComboBox()
        for sp in ("0.5x", "0.75x", "1x", "1.25x", "1.5x", "1.75x", "2x"):
            self.speed.addItem(sp, float(sp[:-1]))
        self.speed.setCurrentIndex(2)
        self.speed.currentIndexChanged.connect(lambda: setattr(self.player, "speed", self.speed.currentData()))
        pb.addWidget(self.btn_play)
        pb.addWidget(self.slider, 1)
        pb.addWidget(self.lbl_pos)
        pb.addWidget(self.speed)
        rv.addLayout(pb)

        self.view = TranscriptView()
        self.view.base_size = self.settings.transcript_font
        self.view.tokenClicked.connect(self._token_clicked)
        self.view.seekRequested.connect(lambda t: self._seek(t, play=True))
        rv.addWidget(self.view, 1)
        hint = QLabel("Dica: clique numa palavra para ver o significado · clique no horário para ouvir "
                      "daquele ponto · Ctrl+roda do mouse muda o tamanho do texto")
        hint.setStyleSheet("color: gray; font-size: 11px")
        rv.addWidget(hint)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([260, 840])
        self.setCentralWidget(split)

        sp = QAction(self)
        sp.setShortcut(QKeySequence(Qt.Key_Space))
        sp.triggered.connect(self._toggle_play)
        self.view.addAction(sp)

    # ================================================================ fontes e idiomas
    def _fill_sources(self):
        self.source.blockSignals(True)
        self.source.clear()
        if system_audio_supported():
            self.source.addItem("🔊 Áudio do sistema", "system")
        for name in list_input_devices():
            self.source.addItem(f"🎤 {name}", f"input:{name}")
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
        w.changed.connect(self._options_changed)
        w.languageRequested.connect(lambda code, w=w: self._lang_requested(w, code))
        w.moreRequested.connect(lambda: self._open_settings(tab=1))

    def _fill_langs(self):
        for w in (self.ov_opts, self.sess_opts):
            w.fill_langs(self.translator)

    def _lang_requested(self, w: DisplayOptions, code: str):
        def apply():
            w.set_lang(code)
            self._fill_langs()
            self._options_changed()

        if self.translator.is_available(code):
            apply()
            return
        r = QMessageBox.question(
            self, "Baixar tradução",
            f"A tradução para {lang_name(code)} ainda não está instalada.\n"
            f"Baixar agora? ({self.translator.download_size_hint(code)}; apenas uma vez, funciona offline depois)")
        if r != QMessageBox.Yes:
            self._fill_langs()
            return
        run_with_dialog(self, f"Baixando {lang_name(code)}",
                        lambda p: self.translator.install_language(code, p), lambda _: apply(),
                        lambda m: (QMessageBox.warning(self, "Erro", f"Falha no download:\n{m}"),
                                   self._fill_langs()))

    # ================================================================ opções de exibição
    def _options_changed(self):
        s = self.settings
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
        self.overlay.set_options(**self.ov_opts.values())
        self._ensure_translations()

    def _ensure_translations(self):
        """Traduz sob demanda segmentos que ainda não têm o idioma escolhido."""
        s = self.settings
        lang = s.session_translation_lang
        if not (s.session_show_translation and self.session and self.translator.is_available(lang)):
            return
        missing = [g for g in self.session.segments if lang not in g.get("translations", {})]
        if missing:
            self.engine.translate_segments(self.session, lang, missing)

    # ================================================================ sessões
    def _reload_sessions(self, select_id: str | None = None):
        self.session_list.blockSignals(True)
        self.session_list.clear()
        for s in Session.list_all():
            s = self.sessions.setdefault(s.id, s)
            it = QListWidgetItem()
            it.setData(Qt.UserRole, s.id)
            self._update_item(it, s)
            self.session_list.addItem(it)
        self.session_list.blockSignals(False)
        if select_id:
            for i in range(self.session_list.count()):
                if self.session_list.item(i).data(Qt.UserRole) == select_id:
                    self.session_list.setCurrentRow(i)
                    break

    def _update_item(self, it: QListWidgetItem, s: Session):
        created = datetime.fromtimestamp(s.meta.get("created", 0)).strftime("%d/%m/%Y %H:%M")
        rec = "🔴 " if self.engine.session is s and self.engine.running else ""
        it.setText(f"{rec}{s.name}\n⏱ {fmt_time(s.duration)} · {s.words} palavras · {created}")

    def _item_for(self, sid: str) -> QListWidgetItem | None:
        for i in range(self.session_list.count()):
            it = self.session_list.item(i)
            if it.data(Qt.UserRole) == sid:
                return it
        return None

    def _session_selected(self, cur: QListWidgetItem | None, _prev=None):
        self._stop_player()
        if cur is None:
            self.session = None
            self.view.set_segments([])
            self.lbl_name.setText("Nenhuma sessão")
            self.lbl_stats.setText("")
            return
        s = self.sessions[cur.data(Qt.UserRole)]
        self.session = s
        self.lbl_name.setText(s.name)
        self.view.set_segments(s.segments)
        self._update_header()
        self.player.load(s.audio_path)
        self.player.seek(0)
        self._update_slider()
        self._ensure_translations()

    def _update_header(self):
        s = self.session
        if not s:
            return
        self.lbl_stats.setText(f"⏱ {fmt_time(s.duration)}   ·   語 {s.words} palavras")
        live = self.engine.running and self.engine.session is s
        self.lbl_rec.setText("● GRAVANDO" if live else "")

    def _reprocess(self):
        s = self.session
        if not s or not s.segments:
            return
        if self.engine.running and self.engine.session is s:
            QMessageBox.information(self, APP_NAME, "Pare de ouvir antes de reprocessar esta sessão.")
            return
        if not self.dictionary.installed():
            r = QMessageBox.question(self, APP_NAME, "Para escrever com kanji palavras transcritas em kana, "
                                     "o dicionário é necessário. Continuar mesmo assim?")
            if r != QMessageBox.Yes:
                return
        self.btn_reprocess.setEnabled(False)
        self.statusBar().showMessage("Reprocessando a sessão…")
        self.engine.reprocess_session(s)

    def _after_reprocess(self, sid: str):
        self.btn_reprocess.setEnabled(True)
        s = self.sessions.get(sid)
        if s is not None and self.session is s:
            self.view.set_segments(s.segments)
            self._update_header()
            self._ensure_translations()

    def _new_session(self):
        name, ok = QInputDialog.getText(self, "Nova sessão", "Nome da sessão:",
                                        text=datetime.now().strftime("Sessão %d/%m/%Y %H:%M"))
        if not ok:
            return None
        s = Session.create(name.strip() or None)
        self.sessions[s.id] = s
        self._reload_sessions(select_id=s.id)
        return s

    def _rename_session(self):
        if not self.session:
            return
        name, ok = QInputDialog.getText(self, "Renomear", "Novo nome:", text=self.session.name)
        if ok and name.strip():
            self.session.rename(name.strip())
            self.lbl_name.setText(self.session.name)
            it = self._item_for(self.session.id)
            if it:
                self._update_item(it, self.session)

    def _delete_session(self):
        s = self.session
        if not s:
            return
        if self.engine.running and self.engine.session is s:
            QMessageBox.information(self, "Excluir", "Pare de ouvir antes de excluir esta sessão.")
            return
        r = QMessageBox.question(self, "Excluir sessão",
                                 f"Excluir a sessão “{s.name}” com todo o texto e áudio?\n"
                                 "Esta ação não pode ser desfeita.")
        if r != QMessageBox.Yes:
            return
        self._stop_player()
        row = self.session_list.currentRow()
        s.delete()
        self.sessions.pop(s.id, None)
        self.session = None
        self._reload_sessions()
        if self.session_list.count():
            self.session_list.setCurrentRow(min(row, self.session_list.count() - 1))
        else:
            self._session_selected(None)

    # ================================================================ ouvir
    def _toggle_listen(self):
        if self.engine.running:
            self.engine.stop()
            return
        self.btn_listen.setChecked(False)
        target = self.session
        if target is not None and target.segments:
            box = QMessageBox(self)
            box.setWindowTitle("Ouvir")
            box.setText(f"Continuar gravando na sessão “{target.name}” ou criar uma nova?")
            b_cont = box.addButton("Continuar esta", QMessageBox.AcceptRole)
            b_new = box.addButton("Nova sessão", QMessageBox.ActionRole)
            box.addButton("Cancelar", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() == b_new:
                target = self._new_session()
            elif box.clickedButton() != b_cont:
                return
        elif target is None:
            target = Session.create()
            self.sessions[target.id] = target
            self._reload_sessions(select_id=target.id)
        if target is None:
            return
        size = self.settings.model_size
        if not models.is_downloaded(size):
            r = QMessageBox.question(
                self, "Baixar modelo de transcrição",
                f"Para transcrever, o modelo '{size}' precisa ser baixado (apenas uma vez).\n"
                "Baixar agora?")
            if r != QMessageBox.Yes:
                return
            run_with_dialog(self, "Modelo de transcrição", lambda p: models.download(size, p),
                            lambda _: self._start_engine(target),
                            lambda m: QMessageBox.warning(self, APP_NAME, f"Falha ao baixar o modelo:\n{m}"))
            return
        self._start_engine(target)

    def _start_engine(self, target: Session):
        missing = [l for l in self.settings.live_translation_langs() if not self.translator.is_available(l)]
        if missing:
            self.statusBar().showMessage(
                f"Tradução para {', '.join(lang_name(l) for l in missing)} não instalada — "
                "escolha o idioma para baixar.", 8000)
        self._stop_player()
        self.engine.start(target)

    def _on_state(self, running: bool):
        self.btn_listen.setChecked(running)
        self.btn_listen.setText("■  Parar" if running else "●  Ouvir")
        if running:
            self.statusBar().showMessage("Preparando (carregando o modelo)…")
        else:
            self.meter.setValue(0)
        self.btn_listen.setStyleSheet("QPushButton{background:#e53935; color:white; font-weight:bold}"
                                      if running else "")
        self.source.setEnabled(not running)
        if running and self.act_overlay.isChecked():
            self.overlay.show_segment(None)
            self.overlay.show()
        self._update_header()
        for sid in list(self.sessions):
            it = self._item_for(sid)
            if it:
                self._update_item(it, self.sessions[sid])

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
        self.overlay.show_segment(seg)

    def _on_segment_updated(self, sid: str, seg: dict):
        if self.session and self.session.id == sid:
            self.view.update_segment(seg)
        if self.engine.session is not None and self.engine.session.id == sid:
            self.overlay.update_segment(seg)

    def _on_stats(self, sid: str, duration: float, words: int):
        s = self.sessions.get(sid)
        if s is None:
            return
        if self.session is s:
            self._update_header()
            if not self.player.playing:
                self._update_slider()
        it = self._item_for(sid)
        if it:
            self._update_item(it, s)

    def _on_error(self, msg: str):
        self.statusBar().showMessage("Erro.", 5000)
        QMessageBox.warning(self, APP_NAME, msg)

    # ================================================================ reprodução
    def _toggle_play(self):
        if not self.session:
            return
        if self.player.playing:
            self.player.pause()
            self._after_pause()
            return
        pos = self.player.position
        self.player.load(self.session.audio_path)   # recarrega: a sessão pode estar gravando
        self.player.seek(pos)
        if self.player.duration <= 0:
            return
        try:
            self.player.play()
        except Exception as e:
            QMessageBox.warning(self, APP_NAME, f"Não foi possível reproduzir o áudio:\n{e}")
            return
        self.btn_play.setText("⏸")
        self.play_timer.start()

    def _after_pause(self):
        self.btn_play.setText("▶")
        self.play_timer.stop()
        self._update_slider()

    def _stop_player(self):
        if self.player.playing:
            self.player.pause()
        self._after_pause()
        self.view.highlight_time(None)

    def _seek(self, t: float, play: bool | None):
        if not self.session:
            return
        if play:
            self.player.load(self.session.audio_path)
        self.player.seek(t)
        self.view.highlight_time(t, scroll=False)
        self._update_slider()
        if play and not self.player.playing:
            self._toggle_play()

    def _tick_player(self):
        pos = self.player.position
        if not self.slider.isSliderDown():
            self._update_slider()
        self.view.highlight_time(pos)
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

    # ================================================================ dicionário
    def _token_clicked(self, si: int, gi: int, pos):
        segs = self.view.segments
        if si >= len(segs) or si >= len(self.view._groups) or gi >= len(self.view._groups[si]):
            return
        toks = [segs[si]["tokens"][j] for j in self.view._groups[si][gi]]
        self.popup.show_word(toks, self.dictionary, self.translator, self.settings.session_translation_lang, pos)

    def _download_dictionary(self):
        run_with_dialog(self, "Dicionário", self.dictionary.install,
                        lambda _: self.statusBar().showMessage("Dicionário instalado. Clique numa palavra.", 6000),
                        lambda m: QMessageBox.warning(self, "Erro", f"Falha ao baixar o dicionário:\n{m}"))

    # ================================================================ legenda / configurações
    def _overlay_toggled(self, on: bool):
        self.settings.overlay_enabled = on
        self.settings.save()
        if on and self.engine.running:
            self.overlay.show()
        elif not on:
            self.overlay.hide()

    def _overlay_geom(self, g: list):
        self.settings.overlay_geometry = g[:4]
        self.settings.overlay_font = g[4]

    def _open_settings(self, tab: int = 0):
        dlg = SettingsDialog(self.settings, self.translator, self.dictionary, self)
        if isinstance(tab, int) and tab:
            dlg.findChild(QTabWidget).setCurrentIndex(tab)
        dlg.languagesChanged.connect(self._fill_langs)
        dlg.recenterOverlay.connect(lambda: (self.overlay.recenter(), self.overlay.show()))
        if dlg.exec():
            self.overlay.set_style(self.settings.overlay_font, self.settings.overlay_opacity)
            self.view.set_font_size(self.settings.transcript_font)
        self._fill_langs()
        self._apply_options()

    def closeEvent(self, e):
        if self.engine.running:
            self.engine.stop()
            # dá tempo para a última frase ser salva
            t = self.engine._asr_thread
            if t:
                t.join(timeout=15)
        self._stop_player()
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.settings.save()
        self.overlay.close()
        super().closeEvent(e)
