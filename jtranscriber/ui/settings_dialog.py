"""Janela de configurações."""
from __future__ import annotations

import platform
import sys

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QListWidget,
    QMessageBox, QPushButton, QSlider, QSpinBox, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from ..config import WHISPER_MODELS, Settings
from ..dictionary import Dictionary
from ..i18n import LANGUAGES, t
from ..paths import data_dir
from ..translation import LLM_MODELS, Translator, lang_name, llm_runtime_available
from .tasks import run_with_dialog

TAB_GENERAL, TAB_TRANSCRIPTION, TAB_TRANSLATION, TAB_DICTIONARY, TAB_APPEARANCE, TAB_STORAGE = range(6)


def _note(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setObjectName("small")
    return lbl


class SettingsDialog(QDialog):
    languagesChanged = Signal()
    recenterOverlay = Signal()
    themeChanged = Signal()

    def __init__(self, settings: Settings, translator: Translator, dictionary: Dictionary, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Configurações"))
        self.resize(640, 580)
        self.s, self.translator, self.dictionary = settings, translator, dictionary
        tabs = QTabWidget(self)
        tabs.setDocumentMode(True)

        # ---------------------------------------------------- geral
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(18, 18, 18, 18)
        f.setVerticalSpacing(12)
        self.ui_lang = QComboBox()
        for code, name in LANGUAGES:
            self.ui_lang.addItem(name, code)
        self.ui_lang.setCurrentIndex(max(0, self.ui_lang.findData(settings.ui_language)))
        f.addRow(t("Idioma do app:"), self.ui_lang)
        self.ui_theme = QComboBox()
        for code, name in (("system", t("Automático (igual ao sistema)")), ("light", t("Claro")),
                           ("dark", t("Escuro"))):
            self.ui_theme.addItem(name, code)
        self.ui_theme.setCurrentIndex(max(0, self.ui_theme.findData(settings.ui_theme)))
        self.ui_theme.currentIndexChanged.connect(self._theme_changed)
        f.addRow(t("Tema:"), self.ui_theme)
        f.addRow(_note(t("A troca de idioma do app é aplicada ao reiniciar.")))
        tabs.addTab(w, t("Geral"))

        # ---------------------------------------------------- transcrição
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(18, 18, 18, 18)
        f.setVerticalSpacing(12)
        self.model = QComboBox()
        for key, desc in WHISPER_MODELS:
            self.model.addItem(t(desc), key)
        self.model.setCurrentIndex(max(0, self.model.findData(settings.model_size)))
        f.addRow(t("Modelo:"), self.model)
        self.device = QComboBox()
        self.device.addItem(t("CPU"), "cpu")
        self.device.addItem(t("GPU NVIDIA (CUDA)"), "cuda")
        if sys.platform == "darwin" and platform.machine() == "arm64":
            self.device.addItem(t("GPU Apple (Metal) — experimental, mais rápido"), "mps")
        self.device.setCurrentIndex(max(0, self.device.findData(settings.device)))
        f.addRow(t("Processamento:"), self.device)
        self.beam = QSpinBox()
        self.beam.setRange(1, 8)
        self.beam.setValue(settings.beam_size)
        self.beam.setToolTip(t("Maior = mais preciso, porém mais lento."))
        f.addRow(t("Precisão (beam):"), self.beam)
        self.partial = QCheckBox(t("Mostrar texto provisório enquanto a frase ainda está sendo dita"))
        self.partial.setChecked(settings.show_partial)
        f.addRow(self.partial)
        f.addRow(_note(t("O modelo é baixado automaticamente na primeira vez que você começa a ouvir.")))
        tabs.addTab(w, t("Transcrição"))

        # ---------------------------------------------------- tradução
        # no topo, a escolha do tradutor; embaixo, só a parte do tradutor escolhido
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(12)
        f = QFormLayout()
        f.setContentsMargins(0, 0, 0, 0)
        self.engine = QComboBox()
        self.engine.addItem(t("NLLB-200 — rápido, todos os idiomas [padrão]"), "nllb")
        self.engine.addItem(t("LLM — melhor qualidade, entende o contexto (só inglês e português)"), "llm")
        self.engine.setCurrentIndex(max(0, self.engine.findData(settings.translation_engine)))
        lbl_engine = QLabel(t("Tradutor:"))
        f.addRow(lbl_engine, self.engine)
        v.addLayout(f)
        self.tr_pages = QStackedWidget()
        v.addWidget(self.tr_pages, 1)

        # página do NLLB
        pg = QWidget()
        pv = QVBoxLayout(pg)
        pv.setContentsMargins(0, 0, 0, 0)
        self.tr_status = QLabel()
        self.tr_status.setWordWrap(True)
        pv.addWidget(self.tr_status)
        h = QHBoxLayout()
        self.btn_install = QPushButton(t("Baixar tradutor"))
        self.btn_install.setObjectName("primary")
        self.btn_remove = QPushButton(t("Remover tradutor"))
        h.addWidget(self.btn_install)
        h.addWidget(self.btn_remove)
        h.addStretch(1)
        pv.addLayout(h)
        pv.addWidget(_note(t("Idiomas disponíveis (escolha na legenda ou na sessão):")))
        self.langs = QListWidget()
        self.langs.setSelectionMode(QListWidget.NoSelection)
        pv.addWidget(self.langs, 1)
        self.btn_install.clicked.connect(self._install_translator)
        self.btn_remove.clicked.connect(self._remove_translator)
        self.tr_pages.addWidget(pg)

        # página do LLM
        pg = QWidget()
        pv = QVBoxLayout(pg)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(10)
        f = QFormLayout()
        f.setContentsMargins(0, 0, 0, 0)
        self.llm_model = QComboBox()
        lbl_model = QLabel(t("Modelo:"))
        f.addRow(lbl_model, self.llm_model)
        lbl_langs = QLabel(t("Idiomas:"))
        f.addRow(lbl_langs, QLabel(t("inglês e português (com o LLM ativo, só eles aparecem na escolha de idioma)")))
        pv.addLayout(f)
        width = max(lbl.sizeHint().width() for lbl in (lbl_engine, lbl_model, lbl_langs))
        for lbl in (lbl_engine, lbl_model, lbl_langs):     # alinha as caixas das duas linhas
            lbl.setMinimumWidth(width)
        self.llm_status = QLabel()
        self.llm_status.setWordWrap(True)
        pv.addWidget(self.llm_status)
        h = QHBoxLayout()
        self.btn_llm_get = QPushButton(t("Baixar modelo"))
        self.btn_llm_get.setObjectName("primary")
        self.btn_llm_del = QPushButton(t("Remover modelo"))
        h.addWidget(self.btn_llm_get)
        h.addWidget(self.btn_llm_del)
        h.addStretch(1)
        pv.addLayout(h)
        self.llm_note = _note("")
        pv.addWidget(self.llm_note)
        pv.addStretch(1)
        self.tr_pages.addWidget(pg)

        self._fill_llm_models(settings.llm_model)
        self.engine.currentIndexChanged.connect(self._llm_label)
        self.llm_model.currentIndexChanged.connect(self._llm_label)
        self.btn_llm_get.clicked.connect(self._install_llm)
        self.btn_llm_del.clicked.connect(self._remove_llm)
        tabs.addTab(w, t("Tradução"))
        self._tr_label()
        self._llm_label()

        # ---------------------------------------------------- dicionário
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(18, 18, 18, 18)
        self.dict_status = QLabel()
        self.dict_status.setWordWrap(True)
        v.addWidget(self.dict_status)
        b = QPushButton(t("Baixar / atualizar dicionário"))
        b.clicked.connect(self._install_dict)
        v.addWidget(b, 0, Qt.AlignLeft)
        v.addStretch(1)
        tabs.addTab(w, t("Dicionário"))
        self._dict_label()

        # ---------------------------------------------------- aparência
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(18, 18, 18, 18)
        f.setVerticalSpacing(12)
        self.ov_font = QSpinBox()
        self.ov_font.setRange(10, 72)
        self.ov_font.setValue(settings.overlay_font)
        f.addRow(t("Fonte da legenda flutuante:"), self.ov_font)
        self.ov_op = QSlider(Qt.Horizontal)
        self.ov_op.setRange(20, 100)
        self.ov_op.setValue(int(settings.overlay_opacity * 100))
        f.addRow(t("Opacidade do fundo da legenda:"), self.ov_op)
        self.tr_font = QSpinBox()
        self.tr_font.setRange(9, 40)
        self.tr_font.setValue(settings.transcript_font)
        f.addRow(t("Fonte do texto da sessão:"), self.tr_font)
        b = QPushButton(t("Recentralizar legenda flutuante"))
        b.setToolTip(t("Traz a legenda de volta para o centro, embaixo da tela principal"))
        b.clicked.connect(self.recenterOverlay.emit)
        f.addRow(b)
        tabs.addTab(w, t("Aparência"))

        # ---------------------------------------------------- armazenamento
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(18, 18, 18, 18)
        lbl = QLabel(t("Sessões, modelos e dicionário ficam em:") + f"\n{data_dir()}")
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(lbl)
        b = QPushButton(t("Abrir pasta"))
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir()))))
        v.addWidget(b, 0, Qt.AlignLeft)
        b = QPushButton(t("Abrir log (para diagnosticar problemas)"))
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir() / "logs" / "app.log"))))
        v.addWidget(b, 0, Qt.AlignLeft)
        v.addStretch(1)
        tabs.addTab(w, t("Armazenamento"))

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(t("Salvar"))
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText(t("Cancelar"))
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    # ---------------------------------------------------------------- geral
    def _theme_changed(self):
        # aplica na hora, para ver o resultado
        self.s.ui_theme = self.ui_theme.currentData()
        self.s.save()
        self.themeChanged.emit()

    # ---------------------------------------------------------------- tradução
    def _tr_label(self):
        ok = self.translator.installed()
        self.tr_status.setText(
            t("✅ Tradutor NLLB-200 instalado (offline). Traduz o japonês direto para qualquer idioma da lista.")
            if ok else t("⬇️ Tradutor não instalado. Um único download (~620 MB) serve para todos os idiomas "
                         "e depois funciona sem internet."))
        self.btn_install.setVisible(not ok)
        self.btn_remove.setVisible(ok)
        self.langs.clear()
        for c in self.translator.languages():
            self.langs.addItem(f"{'✅' if ok else '⬇️'}  {lang_name(c)}")

    def _install_translator(self):
        def done(_):
            self._tr_label()
            self.languagesChanged.emit()

        run_with_dialog(self, t("Baixando tradutor (~620 MB)"), self.translator.install, done,
                        lambda m: QMessageBox.warning(self, t("Erro"), t("Falha ao baixar:\n{msg}", msg=m)))

    def _remove_translator(self):
        if QMessageBox.question(self, t("Remover"), t("Remover o tradutor? As traduções já salvas nas sessões "
                                "continuam, mas novas traduções exigem baixá-lo de novo.")) == QMessageBox.Yes:
            self.translator.remove()
            self._tr_label()
            self.languagesChanged.emit()

    # ---------------------------------------------------------------- tradutor LLM
    def _fill_llm_models(self, current: str):
        self.llm_model.blockSignals(True)
        self.llm_model.clear()
        for key, name, _repo, _file, size in LLM_MODELS:
            mark = "✅ " if self.translator.llm.installed(key) else ""
            self.llm_model.addItem(f"{mark}{t(name)} ({size})", key)
        self.llm_model.setCurrentIndex(max(0, self.llm_model.findData(current)))
        self.llm_model.blockSignals(False)

    def _llm_label(self):
        llm = self.engine.currentData() == "llm"
        self.tr_pages.setCurrentIndex(1 if llm else 0)
        key = self.llm_model.currentData()
        ok = self.translator.llm.installed(key)
        runtime = llm_runtime_available()
        if not runtime:
            msg = t("⚠️ O componente llama.cpp (llama-cpp-python) não está instalado neste computador; "
                    "enquanto isso, o NLLB continua sendo usado.")
        elif ok:
            msg = t("✅ Modelo instalado (offline). Inglês e português são traduzidos por ele. As traduções já "
                    "feitas não mudam; para refazê-las com o LLM, use Reprocessar na sessão.")
        else:
            msg = t("⬇️ Modelo não instalado. Baixe-o uma vez e depois ele funciona sem internet. Até lá, o NLLB "
                    "continua sendo usado.")
        self.llm_status.setText(msg)
        self.btn_llm_get.setVisible(not ok and runtime)
        self.btn_llm_del.setVisible(ok)
        self.llm_note.setText(t(
            "O LLM traduz levando em conta as frases anteriores (quem fala, sujeito oculto, tom): o resultado é "
            "bem mais natural que o do NLLB, porém mais lento — traduzir uma sessão para um idioma novo pode "
            "levar alguns minutos. A frase provisória ao ouvir e os significados do dicionário continuam com o "
            "NLLB."))

    def _install_llm(self):
        key = self.llm_model.currentData()

        def done(_):
            self._fill_llm_models(key)
            self._llm_label()

        run_with_dialog(self, t("Baixando modelo de tradução"), lambda p: self.translator.llm.download(key, p),
                        done, lambda m: QMessageBox.warning(self, t("Erro"), t("Falha ao baixar:\n{msg}", msg=m)))

    def _remove_llm(self):
        key = self.llm_model.currentData()
        if QMessageBox.question(self, t("Remover"), t("Remover este modelo? As traduções já salvas nas sessões "
                                "continuam.")) == QMessageBox.Yes:
            self.translator.llm.remove(key)
            self._fill_llm_models(key)
            self._llm_label()

    # ---------------------------------------------------------------- dicionário
    def _dict_label(self):
        if self.dictionary.installed():
            self.dict_status.setText(t("✅ Dicionário JMdict + KANJIDIC2 instalado.\n"
                                       "Clique em qualquer palavra do texto para ver o significado."))
        else:
            self.dict_status.setText(t("⬇️ Dicionário não instalado. Baixe-o para ver o significado das "
                                       "palavras e kanji ao clicar (≈25 MB para baixar)."))

    def _install_dict(self):
        run_with_dialog(self, t("Dicionário"), self.dictionary.install, lambda _: self._dict_label(),
                        lambda m: QMessageBox.warning(self, t("Erro"),
                                                      t("Falha ao baixar o dicionário:\n{msg}", msg=m)))

    # ---------------------------------------------------------------- salvar
    def _accept(self):
        s = self.s
        s.ui_language = self.ui_lang.currentData()
        s.model_size = self.model.currentData()
        s.device = self.device.currentData()
        s.beam_size = self.beam.value()
        s.show_partial = self.partial.isChecked()
        s.overlay_font = self.ov_font.value()
        s.overlay_opacity = self.ov_op.value() / 100
        s.transcript_font = self.tr_font.value()
        s.translation_engine = self.engine.currentData()
        s.llm_model = self.llm_model.currentData()
        s.save()
        self.accept()
