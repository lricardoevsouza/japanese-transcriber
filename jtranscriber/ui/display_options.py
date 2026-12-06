"""Campos de exibição (Japonês / Kana / Romaji / Tradução + idioma), usados pela legenda e pela sessão.
Cada campo é um botão compacto com símbolo, como no app web: 漢 japonês, あ kana, A romaji e o ícone de tradução."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..i18n import t
from . import theme
from .flow_layout import FlowLayout
from .icons import icon
from ..translation import Translator, lang_name

DOWNLOAD_MORE = "__more__"
NOTICE = "__notice__"     # linha informativa no topo da lista (não selecionável)


def sym_chip(text: str, tip: str, checked: bool) -> QPushButton:
    """Botão liga/desliga compacto com um símbolo (ou ícone) e a explicação na dica."""
    b = QPushButton(text)
    b.setObjectName("symChip")
    b.setCheckable(True)
    b.setChecked(checked)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


class DisplayOptions(QWidget):
    changed = Signal()                 # algum campo ou idioma mudou
    languageRequested = Signal(str)    # idioma escolhido que ainda não está instalado
    moreRequested = Signal()           # "Baixar outro idioma…"

    def __init__(self, title: str, ja: bool, kana: bool, romaji: bool, tr: bool, lang: str,
                 vertical: bool = False, parent=None):
        """vertical=False: símbolos e idioma lado a lado (sessão). vertical=True: símbolos e, embaixo, o
        idioma (cartão da legenda)."""
        super().__init__(parent)
        self.cb_ja = sym_chip("漢", t("Japonês"), ja)
        self.cb_kana = sym_chip("あ", t("Kana"), kana)
        self.cb_rom = sym_chip("A", t("Romaji"), romaji)
        self.cb_tr = sym_chip("", t("Tradução"), tr)
        self.cb_tr.setIconSize(QSize(15, 15))
        self.lang = QComboBox()
        self.lang.setMinimumWidth(140)
        # a largura não segue o item mais comprido (o aviso do LLM cortava a caixa); a lista aberta, sim
        self.lang.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.lang.setMinimumContentsLength(12)
        self.lang.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.lang.activated.connect(self._activated)
        boxes = (self.cb_ja, self.cb_kana, self.cb_rom, self.cb_tr)
        for cb in boxes:
            cb.toggled.connect(self._toggled)
        self.refresh_icons()

        chips = QHBoxLayout()
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(5)
        for cb in boxes:
            chips.addWidget(cb)
        if vertical:
            lay = QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(8)
            chips.addStretch(1)
            lay.addLayout(chips)
            lay.addWidget(self.lang)
        else:
            # símbolos, idioma e botões extras lado a lado, quebrando linha quando falta espaço
            lay = FlowLayout(self, h_spacing=6, v_spacing=8)
            self._flow = lay
            if title:
                lbl = QLabel(title)
                lbl.setObjectName("muted")
                lay.addWidget(lbl)
            group = QWidget()
            group.setLayout(chips)
            lay.addWidget(group)
            lay.addWidget(self.lang)
            lay.start_group(self.lang)      # idioma e botões nunca dividem a linha com os símbolos
        self._lang = lang
        self._locked = False
        self.lang.setEnabled(tr)

    def refresh_icons(self):
        """Ícone de tradução na cor do tema (claro quando ligado, sobre o fundo escuro)."""
        tk = theme.current()
        self.cb_tr.setIcon(icon("languages", tk.accent_text if self.cb_tr.isChecked() else tk.text, 15))

    def _fit_popup(self):
        """A lista aberta mostra os itens inteiros, mesmo com a caixa estreita."""
        view = self.lang.view()
        view.setMinimumWidth(max(self.lang.width(), view.sizeHintForColumn(0) + 24))

    def set_extras(self, on: bool, extras: tuple[QWidget, ...] = ()):
        """Mostra `extras` (ex.: botões Reprocessar e Mostrar no computador, das sessões de vídeo) depois do
        idioma. Como tudo fica num layout que quebra linha, eles passam para baixo só quando falta espaço."""
        if not hasattr(self, "_flow"):
            return
        for w in extras:
            if self._flow.indexOf(w) < 0:
                self._flow.addWidget(w)
            w.setVisible(on)
        self._flow.invalidate()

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
        """Preenche os idiomas. Com o LLM ativo, só inglês e português, com um aviso no topo; se o idioma
        atual não estiver entre eles, passa para o inglês (quem chama salva a troca)."""
        self.lang.blockSignals(True)
        self.lang.clear()
        installed = translator.installed_languages()
        langs = translator.menu_languages()
        if translator.llm_key():
            self.lang.addItem(t("⏳ Com o LLM, traduzir para um idioma novo pode levar alguns minutos"), NOTICE)
            self.lang.model().item(0).setEnabled(False)
            if self._lang not in langs:
                self._lang = "en"
        for c in langs:
            self.lang.addItem(lang_name(c) + ("" if c in installed else t("  (baixar)")), c)
        if not installed:
            self.lang.addItem(t("Baixar tradutor…"), DOWNLOAD_MORE)
        self.lang.setCurrentIndex(max(0, self.lang.findData(self._lang)))
        self.lang.blockSignals(False)
        self._fit_popup()

    # ------------------------------------------------------------------ eventos
    def set_locked(self, locked: bool, tip: str = ""):
        """Trava a troca de idioma (uma tarefa pesada está rodando: trocar de idioma começaria outra)."""
        self._locked = locked
        self.lang.setEnabled(self.cb_tr.isChecked() and not locked)
        self.lang.setToolTip(tip if locked else "")

    def _toggled(self):
        self.lang.setEnabled(self.cb_tr.isChecked() and not self._locked)
        self.refresh_icons()
        self.changed.emit()

    def _activated(self, _i):
        code = self.lang.currentData()
        if code == NOTICE:
            self.set_lang(self._lang)
        elif code == DOWNLOAD_MORE:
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
