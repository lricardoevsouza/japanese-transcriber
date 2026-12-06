"""Tema visual: cores (claro/escuro) e folha de estilo do app."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Tokens:
    dark: bool
    bg: str            # fundo da janela
    sidebar: str       # barra lateral
    card: str          # cartões
    hover: str         # hover / item selecionado
    border: str
    text: str
    muted: str
    faint: str         # textos bem discretos
    accent: str        # botões principais
    accent_text: str
    red: str           # gravando
    green: str
    kana: str          # linha de kana
    romaji: str
    translation: str
    highlight: str     # palavra falada no momento
    seg_highlight: str


LIGHT = Tokens(
    dark=False, bg="#f4f4f5", sidebar="#fafafa", card="#ffffff", hover="#f1f1f3", border="#e7e7ea",
    text="#18181b", muted="#71717a", faint="#a1a1aa", accent="#18181b", accent_text="#ffffff",
    red="#e5484d", green="#30a46c", kana="#2563eb", romaji="#71717a", translation="#15803d",
    highlight="#fde68a", seg_highlight="#f6f6f7",
)
DARK = Tokens(
    dark=True, bg="#0f0f11", sidebar="#141416", card="#1a1a1d", hover="#26262a", border="#2c2c31",
    text="#ececef", muted="#9b9ba3", faint="#6b6b73", accent="#ececef", accent_text="#141416",
    red="#f2555a", green="#3dd68c", kana="#7cb2ff", romaji="#9b9ba3", translation="#7ddc9c",
    highlight="#6b5300", seg_highlight="#1f1f23",
)

_current: Tokens = LIGHT


def current() -> Tokens:
    return _current


def system_is_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def resolve(mode: str) -> Tokens:
    if mode == "dark":
        return DARK
    if mode == "light":
        return LIGHT
    return DARK if system_is_dark() else LIGHT


def apply(app: QApplication, mode: str) -> Tokens:
    global _current
    tk = resolve(mode)
    _current = tk
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in (
        (QPalette.Window, tk.bg), (QPalette.WindowText, tk.text), (QPalette.Base, tk.card),
        (QPalette.AlternateBase, tk.sidebar), (QPalette.Text, tk.text), (QPalette.Button, tk.card),
        (QPalette.ButtonText, tk.text), (QPalette.ToolTipBase, tk.card), (QPalette.ToolTipText, tk.text),
        (QPalette.PlaceholderText, tk.faint), (QPalette.Highlight, tk.accent),
        (QPalette.HighlightedText, tk.accent_text), (QPalette.Link, tk.kana), (QPalette.Mid, tk.border),
    ):
        pal.setColor(role, QColor(color))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(tk.faint))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(tk.faint))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(tk.faint))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(tk))
    return tk


def _asset(name: str, svg: str) -> str:
    """Grava um SVG pequeno (usado pela folha de estilo) na pasta de cache e devolve o caminho."""
    from ..paths import sub
    path = sub("cache") / name
    if not path.exists() or path.read_text() != svg:
        path.write_text(svg)
    return path.as_posix()


def _check_icon(tk: Tokens) -> str:
    color = tk.accent_text
    return _asset(f"check_{color.lstrip('#')}.svg",
                  f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
                  f'stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>')


def _knob_icon(state: str) -> str:
    # bolinha branca do interruptor, à direita (ligado) ou à esquerda (desligado)
    cx = 24 if state == "on" else 10
    return _asset(f"knob_{state}.svg",
                  f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 20">'
                  f'<circle cx="{cx}" cy="10" r="8" fill="#ffffff"/></svg>')


def stylesheet(tk: Tokens) -> str:
    return f"""
* {{ outline: none; }}
QMainWindow, QDialog {{ background: {tk.bg}; }}
QWidget {{ color: {tk.text}; font-size: 13px; }}
QToolTip {{ background: {tk.card}; color: {tk.text}; border: 1px solid {tk.border}; padding: 6px 8px;
           border-radius: 6px; }}

/* ---------- estrutura */
#sidebar {{ background: {tk.sidebar}; border-right: 1px solid {tk.border}; }}
#main, #rightPanel {{ background: {tk.bg}; }}
QFrame#card {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 14px; }}
QFrame#divider {{ background: {tk.border}; max-height: 1px; min-height: 1px; border: none; }}
#footer {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 10px; }}

/* ---------- textos */
QLabel#appName {{ font-size: 16px; font-weight: 600; }}
QLabel#sessionTitle {{ font-size: 18px; font-weight: 600; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: 600; }}
QLabel#section {{ color: {tk.faint}; font-size: 11px; font-weight: 600; letter-spacing: 1px; }}
QLabel#muted {{ color: {tk.muted}; }}
QLabel#small {{ color: {tk.muted}; font-size: 11px; }}
QLabel#live {{ color: {tk.red}; font-weight: 600; }}
QLabel#timer {{ color: {tk.text}; font-size: 14px; font-family: "SF Mono", "Menlo", "Consolas", monospace; }}
QLabel#logo {{ background: #c62828; color: white; border-radius: 9px; font-size: 18px; font-weight: 700; }}
QLabel#itemTitle {{ font-weight: 600; }}
QLabel#groupTitle {{ font-weight: 600; }}
QLabel#groupCount {{ color: {tk.faint}; font-size: 11px; }}
QLabel#itemSub {{ color: {tk.muted}; font-size: 11px; }}

/* ---------- botões */
QPushButton {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 9px; padding: 6px 12px; }}
QPushButton:hover {{ background: {tk.hover}; }}
QPushButton:disabled {{ color: {tk.faint}; }}
QPushButton#primary {{ background: {tk.accent}; color: {tk.accent_text}; border: 1px solid {tk.accent};
                       font-weight: 600; }}
QPushButton#primary:hover {{ background: {tk.muted}; border-color: {tk.muted}; }}
QPushButton#listen {{ border-radius: 20px; padding: 0 18px; min-height: 40px; font-weight: 600;
                      background: {tk.accent}; color: {tk.accent_text}; border: none; }}
QPushButton#listen:hover {{ background: {tk.muted}; }}
QPushButton#listen[recording="true"] {{ background: {tk.red}; color: white; }}
QPushButton#round {{ border-radius: 20px; min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px;
                     padding: 0; }}
QPushButton#ghost, QToolButton#ghost {{ background: transparent; border: none; border-radius: 8px; padding: 5px; }}
QPushButton#ghost:hover, QToolButton#ghost:hover {{ background: {tk.hover}; }}
QPushButton#tab {{ background: transparent; border: none; border-bottom: 2px solid transparent; border-radius: 0;
                   padding: 2px 2px 6px 2px; color: {tk.muted}; font-weight: 600; }}
QPushButton#tab:hover {{ color: {tk.text}; }}
QPushButton#tab:checked {{ color: {tk.text}; border-bottom-color: {tk.accent}; }}
QPushButton#dropdown {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 8px;
                        padding: 5px 9px; min-height: 18px; }}
QPushButton#dropdown:hover {{ background: {tk.card}; border-color: {tk.faint}; }}
QFrame#taskCard {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 10px; }}
QFrame#filterPopup {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 10px; }}
QPushButton#deleteAll {{ background: transparent; color: {tk.red}; border: 1px solid {tk.border}; border-radius: 10px;
                         padding: 9px 12px; font-weight: 600; }}
QPushButton#deleteAll:hover {{ background: {"#3a1d1f" if tk.dark else "#fdecec"}; border-color: {tk.red}; }}
#itemActions {{ border-radius: 10px;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 transparent, stop:0.3 {tk.hover},
                                            stop:1 {tk.hover}); }}
QPushButton#kindButton {{ text-align: left; padding: 8px 12px; border-radius: 10px; }}
QPushButton#kindButton:hover {{ background: {tk.hover}; }}
QPushButton#kindButton:checked {{ background: {tk.hover}; border: 2px solid {tk.accent}; padding: 7px 11px; }}
QPushButton#rowButton {{ text-align: left; padding: 8px 10px; border-radius: 9px; }}

/* ---------- menus (clique direito) */
QMenu {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 10px; padding: 5px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 6px; color: {tk.text}; }}
QMenu::item:selected {{ background: {tk.hover}; }}
QMenu::item:disabled {{ color: {tk.faint}; }}
QMenu::separator {{ height: 1px; background: {tk.border}; margin: 4px 6px; }}
QMenu::right-arrow {{ width: 8px; height: 8px; }}

/* ---------- chips (opções de exibição) */
QPushButton#symChip {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 13px; padding: 0;
                       min-width: 30px; max-width: 30px; min-height: 26px; max-height: 26px; font-weight: 600; }}
QPushButton#symChip:hover {{ background: {tk.hover}; }}
QPushButton#symChip:checked {{ background: {tk.accent}; color: {tk.accent_text}; border-color: {tk.accent}; }}
QPushButton#symChip:disabled {{ color: {tk.faint}; }}
QCheckBox#chip {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 13px;
                  padding: 4px 11px; color: {tk.muted}; }}
QCheckBox#chip:hover {{ background: {tk.hover}; }}
QCheckBox#chip:checked {{ background: {tk.accent}; color: {tk.accent_text}; border-color: {tk.accent}; }}
QCheckBox#chip {{ spacing: 0; }}
QCheckBox#chip::indicator {{ width: 0; height: 0; border: none; background: transparent; margin: 0; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {tk.faint};
                        background: {tk.card}; }}
QCheckBox::indicator:checked {{ background: {tk.accent}; border-color: {tk.accent}; image: url("{_check_icon(tk)}"); }}
/* interruptor (liga/desliga) */
QCheckBox#switch::indicator {{ width: 34px; height: 20px; border-radius: 10px; background: {tk.border};
                               border: none; }}
QCheckBox#switch::indicator:checked {{ background: {tk.green}; image: url("{_knob_icon("on")}"); }}
QCheckBox#switch::indicator:unchecked {{ image: url("{_knob_icon("off")}"); }}

/* ---------- campos */
QComboBox, QLineEdit, QSpinBox {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 8px;
                                  padding: 5px 9px; min-height: 18px; }}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover {{ border-color: {tk.faint}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 8px;
                               selection-background-color: {tk.hover}; selection-color: {tk.text};
                               padding: 4px; }}

/* ---------- lista de sessões */
QListWidget#sessions {{ background: transparent; border: none; }}
QListWidget#sessions::item {{ border-radius: 10px; margin: 1px 0; }}
QListWidget#sessions::item:hover {{ background: {tk.hover}; }}
QListWidget#sessions::item:selected {{ background: {tk.hover}; border: 1px solid {tk.border}; }}

/* ---------- reprodução e medidor */
QSlider::groove:horizontal {{ height: 4px; background: {tk.border}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {tk.accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {tk.card}; border: 2px solid {tk.accent}; width: 12px; height: 12px;
                              margin: -6px 0; border-radius: 8px; }}
QProgressBar#meter {{ background: {tk.hover}; border: none; border-radius: 3px; max-height: 6px; }}
QProgressBar#meter::chunk {{ background: {tk.green}; border-radius: 3px; }}
QProgressDialog QProgressBar {{ background: {tk.hover}; border: none; border-radius: 4px; height: 8px;
                                text-align: center; }}
QProgressDialog QProgressBar::chunk {{ background: {tk.accent}; border-radius: 4px; }}

/* ---------- texto da sessão */
QTextBrowser#transcript {{ background: transparent; border: none; }}

/* ---------- abas (configurações) */
QTabWidget::pane {{ border: 1px solid {tk.border}; border-radius: 12px; background: {tk.card}; top: -1px; }}
QTabBar::tab {{ background: transparent; padding: 7px 14px; color: {tk.muted}; border: none; }}
QTabBar::tab:selected {{ color: {tk.text}; border-bottom: 2px solid {tk.accent}; }}
QListWidget {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 10px; }}

/* ---------- rolagem */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {tk.border}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {tk.faint}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0; }}

/* ---------- popup do dicionário */
QFrame#wordPopup {{ background: {tk.card}; border: 1px solid {tk.border}; border-radius: 12px; }}
QFrame#wordPopup QTextBrowser {{ background: transparent; border: none; }}
"""
