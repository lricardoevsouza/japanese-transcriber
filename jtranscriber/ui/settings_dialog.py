"""Janela de configurações."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QListWidget,
    QMessageBox, QPushButton, QSlider, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from ..config import WHISPER_MODELS, Settings
from ..dictionary import Dictionary
from ..paths import data_dir
from ..translation import Translator, lang_name
from .tasks import run_with_dialog


class SettingsDialog(QDialog):
    languagesChanged = Signal()
    recenterOverlay = Signal()

    def __init__(self, settings: Settings, translator: Translator, dictionary: Dictionary, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurações")
        self.resize(560, 460)
        self.s, self.translator, self.dictionary = settings, translator, dictionary
        tabs = QTabWidget(self)

        # ---------------------------------------------------- transcrição
        w = QWidget()
        f = QFormLayout(w)
        self.model = QComboBox()
        for key, label in WHISPER_MODELS:
            self.model.addItem(label, key)
        self.model.setCurrentIndex(max(0, self.model.findData(settings.model_size)))
        f.addRow("Modelo:", self.model)
        self.device = QComboBox()
        self.device.addItem("CPU", "cpu")
        self.device.addItem("GPU NVIDIA (CUDA)", "cuda")
        import platform
        import sys
        if sys.platform == "darwin" and platform.machine() == "arm64":
            self.device.addItem("GPU Apple (Metal) — experimental, mais rápido", "mps")
        self.device.setCurrentIndex(max(0, self.device.findData(settings.device)))
        f.addRow("Processamento:", self.device)
        self.beam = QSpinBox()
        self.beam.setRange(1, 8)
        self.beam.setValue(settings.beam_size)
        self.beam.setToolTip("Maior = mais preciso, porém mais lento.")
        f.addRow("Precisão (beam):", self.beam)
        self.partial = QCheckBox("Mostrar texto provisório enquanto a frase ainda está sendo dita")
        self.partial.setChecked(settings.show_partial)
        f.addRow(self.partial)
        note = QLabel("O modelo é baixado automaticamente na primeira vez que você começa a ouvir.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray")
        f.addRow(note)
        tabs.addTab(w, "Transcrição")

        # ---------------------------------------------------- tradução
        w = QWidget()
        v = QVBoxLayout(w)
        self.tr_status = QLabel()
        self.tr_status.setWordWrap(True)
        v.addWidget(self.tr_status)
        h = QHBoxLayout()
        self.btn_install = QPushButton("Baixar tradutor")
        self.btn_remove = QPushButton("Remover tradutor")
        h.addWidget(self.btn_install)
        h.addWidget(self.btn_remove)
        h.addStretch(1)
        v.addLayout(h)
        v.addWidget(QLabel("Idiomas disponíveis (escolha na barra da legenda ou da sessão):"))
        self.langs = QListWidget()
        self.langs.setSelectionMode(QListWidget.NoSelection)
        v.addWidget(self.langs, 1)
        self.btn_install.clicked.connect(self._install_translator)
        self.btn_remove.clicked.connect(self._remove_translator)
        tabs.addTab(w, "Tradução")
        self._tr_label()

        # ---------------------------------------------------- dicionário
        w = QWidget()
        v = QVBoxLayout(w)
        self.dict_status = QLabel()
        self.dict_status.setWordWrap(True)
        v.addWidget(self.dict_status)
        b = QPushButton("Baixar / atualizar dicionário")
        b.clicked.connect(self._install_dict)
        v.addWidget(b)
        v.addStretch(1)
        tabs.addTab(w, "Dicionário")
        self._dict_label()

        # ---------------------------------------------------- legenda
        w = QWidget()
        f = QFormLayout(w)
        self.ov_font = QSpinBox()
        self.ov_font.setRange(10, 72)
        self.ov_font.setValue(settings.overlay_font)
        f.addRow("Tamanho da fonte:", self.ov_font)
        self.ov_op = QSlider(Qt.Horizontal)
        self.ov_op.setRange(20, 100)
        self.ov_op.setValue(int(settings.overlay_opacity * 100))
        f.addRow("Opacidade do fundo:", self.ov_op)
        self.tr_font = QSpinBox()
        self.tr_font.setRange(9, 40)
        self.tr_font.setValue(settings.transcript_font)
        f.addRow("Fonte do texto da sessão:", self.tr_font)
        b = QPushButton("Recentralizar legenda flutuante")
        b.setToolTip("Traz a legenda de volta para o centro, embaixo da tela principal")
        b.clicked.connect(self.recenterOverlay.emit)
        f.addRow(b)
        tabs.addTab(w, "Aparência")

        # ---------------------------------------------------- armazenamento
        w = QWidget()
        v = QVBoxLayout(w)
        lbl = QLabel(f"Sessões, modelos e dicionário ficam em:\n{data_dir()}")
        lbl.setWordWrap(True)
        v.addWidget(lbl)
        b = QPushButton("Abrir pasta")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir()))))
        v.addWidget(b)
        b = QPushButton("Abrir log (para diagnosticar problemas)")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir() / "logs" / "app.log"))))
        v.addWidget(b)
        v.addStretch(1)
        tabs.addTab(w, "Armazenamento")

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    # ---------------------------------------------------------------- tradução
    def _tr_label(self):
        ok = self.translator.installed()
        self.tr_status.setText(
            "✅ Tradutor NLLB-200 instalado (offline). Traduz o japonês direto para qualquer idioma da lista."
            if ok else "⬇️ Tradutor não instalado. Um único download (~620 MB) serve para todos os idiomas "
                       "e depois funciona sem internet.")
        self.btn_install.setVisible(not ok)
        self.btn_remove.setVisible(ok)
        self.langs.clear()
        for c in self.translator.languages():
            self.langs.addItem(f"{'✅' if ok else '⬇️'}  {lang_name(c)}")

    def _install_translator(self):
        def done(_):
            self._tr_label()
            self.languagesChanged.emit()

        run_with_dialog(self, "Baixando tradutor (~620 MB)", self.translator.install, done,
                        lambda m: QMessageBox.warning(self, "Erro", f"Falha ao baixar:\n{m}"))

    def _remove_translator(self):
        if QMessageBox.question(self, "Remover", "Remover o tradutor? As traduções já salvas nas sessões "
                                "continuam, mas novas traduções exigem baixá-lo de novo.") == QMessageBox.Yes:
            self.translator.remove()
            self._tr_label()
            self.languagesChanged.emit()

    # ---------------------------------------------------------------- dicionário
    def _dict_label(self):
        if self.dictionary.installed():
            self.dict_status.setText("✅ Dicionário JMdict + KANJIDIC2 instalado (inglês).\n"
                                     "Clique em qualquer palavra do texto para ver o significado.")
        else:
            self.dict_status.setText("⬇️ Dicionário não instalado. Baixe-o para ver o significado das "
                                     "palavras e kanji ao clicar (≈25 MB para baixar).")

    def _install_dict(self):
        run_with_dialog(self, "Dicionário", self.dictionary.install, lambda _: self._dict_label(),
                        lambda m: QMessageBox.warning(self, "Erro", f"Falha ao baixar o dicionário:\n{m}"))

    # ---------------------------------------------------------------- salvar
    def _accept(self):
        s = self.s
        s.model_size = self.model.currentData()
        s.device = self.device.currentData()
        s.beam_size = self.beam.value()
        s.show_partial = self.partial.isChecked()
        s.overlay_font = self.ov_font.value()
        s.overlay_opacity = self.ov_op.value() / 100
        s.transcript_font = self.tr_font.value()
        s.save()
        self.accept()
