"""Campos de exibição (Japonês / Kana / Romaji / Tradução + idioma), usados pela legenda e pela sessão."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QWidget

from ..translation import Translator, lang_name

DOWNLOAD_MORE = "__more__"


class DisplayOptions(QWidget):
    changed = Signal()                 # alguma caixa ou idioma mudou
    languageRequested = Signal(str)    # idioma escolhido que ainda não está instalado
    moreRequested = Signal()           # "Baixar outro idioma…"

    def __init__(self, title: str, ja: bool, kana: bool, romaji: bool, tr: bool, lang: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if title:
            t = QLabel(f"<b>{title}</b>")
            lay.addWidget(t)
        self.cb_ja = QCheckBox("Japonês")
        self.cb_kana = QCheckBox("Kana")
        self.cb_rom = QCheckBox("Romaji")
        self.cb_tr = QCheckBox("Tradução:")
        for cb, val in ((self.cb_ja, ja), (self.cb_kana, kana), (self.cb_rom, romaji), (self.cb_tr, tr)):
            cb.setChecked(val)
            cb.toggled.connect(self._toggled)
            lay.addWidget(cb)
        self.lang = QComboBox()
        self.lang.setMinimumWidth(150)
        self.lang.activated.connect(self._activated)
        lay.addWidget(self.lang)
        self._lang = lang
        self.lang.setEnabled(tr)

    # ------------------------------------------------------------------ estado
    def values(self) -> dict:
        return dict(ja=self.cb_ja.isChecked(), kana=self.cb_kana.isChecked(), romaji=self.cb_rom.isChecked(),
                    tr=self.cb_tr.isChecked(), lang=self._lang)

    def set_lang(self, code: str):
        self._lang = code
        i = self.lang.findData(code)
        if i >= 0:
            self.lang.setCurrentIndex(i)

    def fill_langs(self, translator: Translator):
        self.lang.blockSignals(True)
        self.lang.clear()
        installed = translator.installed_languages()
        for c in dict.fromkeys(["pb", "en"] + installed):
            self.lang.addItem(lang_name(c) + ("" if c in installed else "  (baixar)"), c)
        self.lang.addItem("Baixar outro idioma…", DOWNLOAD_MORE)
        self.lang.setCurrentIndex(max(0, self.lang.findData(self._lang)))
        self.lang.blockSignals(False)

    # ------------------------------------------------------------------ eventos
    def _toggled(self):
        self.lang.setEnabled(self.cb_tr.isChecked())
        self.changed.emit()

    def _activated(self, _i):
        code = self.lang.currentData()
        if code == DOWNLOAD_MORE:
            self.set_lang(self._lang)
            self.moreRequested.emit()
        elif code != self._lang:
            self.languageRequested.emit(code)   # a janela decide (instalar ou aplicar)
