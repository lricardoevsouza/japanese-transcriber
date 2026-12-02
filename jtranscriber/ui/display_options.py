"""Campos de exibição (Japonês / Kana / Romaji / Tradução + idioma), usados pela legenda e pela sessão."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import t
from ..translation import Translator, lang_name

DOWNLOAD_MORE = "__more__"


class DisplayOptions(QWidget):
    changed = Signal()                 # alguma caixa ou idioma mudou
    languageRequested = Signal(str)    # idioma escolhido que ainda não está instalado
    moreRequested = Signal()           # "Baixar outro idioma…"

    def __init__(self, title: str, ja: bool, kana: bool, romaji: bool, tr: bool, lang: str,
                 vertical: bool = False, parent=None):
        """vertical=False: fileira de chips (sessão). vertical=True: lista com caixas (cartão da legenda)."""
        super().__init__(parent)
        self.cb_ja = QCheckBox(t("Japonês"))
        self.cb_kana = QCheckBox(t("Kana"))
        self.cb_rom = QCheckBox(t("Romaji"))
        self.cb_tr = QCheckBox(t("Tradução"))
        self.lang = QComboBox()
        self.lang.setMinimumWidth(140)
        self.lang.activated.connect(self._activated)
        boxes = (self.cb_ja, self.cb_kana, self.cb_rom, self.cb_tr)
        for cb, val in zip(boxes, (ja, kana, romaji, tr)):
            cb.setChecked(val)
            cb.toggled.connect(self._toggled)

        if vertical:
            lay = QGridLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setHorizontalSpacing(14)
            lay.setVerticalSpacing(8)
            lay.addWidget(self.cb_ja, 0, 0)
            lay.addWidget(self.cb_kana, 0, 1)
            lay.addWidget(self.cb_rom, 1, 0)
            lay.addWidget(self.cb_tr, 1, 1)
            lay.addWidget(self.lang, 2, 0, 1, 2)
        else:
            lay = QHBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(6)
            if title:
                lbl = QLabel(title)
                lbl.setObjectName("muted")
                lay.addWidget(lbl)
            for cb in boxes:
                cb.setObjectName("chip")
                lay.addWidget(cb)
            lay.addSpacing(4)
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
            self.lang.addItem(lang_name(c) + ("" if c in installed else t("  (baixar)")), c)
        if not installed:
            self.lang.addItem(t("Baixar tradutor…"), DOWNLOAD_MORE)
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


def vbox(*widgets, spacing=8, margins=(0, 0, 0, 0)) -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for w in widgets:
        lay.addWidget(w)
    return lay
