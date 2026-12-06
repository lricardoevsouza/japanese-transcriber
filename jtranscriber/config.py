"""Configurações persistentes do usuário (JSON)."""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field

from .paths import data_dir


@dataclass
class Settings:
    # O que exibir na LEGENDA FLUTUANTE
    show_japanese: bool = True
    show_kana: bool = True
    show_romaji: bool = True
    show_translation: bool = True
    translation_lang: str = "en"          # idioma exibido
    # O que exibir no TEXTO DA SESSÃO (independente da legenda)
    session_show_japanese: bool = True
    session_show_kana: bool = True
    session_show_romaji: bool = True
    session_show_translation: bool = True
    session_translation_lang: str = "en"

    # Tradutor: "nllb" (padrão, todos os idiomas) ou "llm" (modelo local, só inglês e português)
    translation_engine: str = "nllb"
    llm_model: str = "hunyuan-mt-7b"


    # Transcrição
    model_size: str = "small"
    device: str = "cpu"                   # cpu | cuda | auto
    show_partial: bool = True
    beam_size: int = 5

    # Áudio
    audio_source: str = "system"          # "system" ou "input:<nome do dispositivo>"

    # Legenda flutuante
    overlay_enabled: bool = True
    overlay_font: int = 22
    overlay_opacity: float = 0.78
    overlay_geometry: list = field(default_factory=list)
    video_subtitles: bool = True          # sessões de vídeo: legenda desenhada sobre o vídeo (botão CC)
    video_floating: bool = False          # sessões de vídeo: legenda flutuante acompanhando o vídeo

    # Interface
    ui_language: str = "en"               # en | pt
    ui_theme: str = "system"              # system | light | dark

    # Janela
    window_geometry: str = ""
    show_sidebar: bool = True             # painel de sessões (esquerda)
    show_right_panel: bool = True         # painel de cartões (direita)
    collapsed_cards: list = field(default_factory=list)   # cartões minimizados: capture, overlay, audio
    session_order: list = field(default_factory=list)     # ordem da lista: ids de sessão e "group:<id>"
    session_groups: list = field(default_factory=list)    # grupos (pastas): {id, name, collapsed}
    vocab_hidden_cats: list = field(default_factory=list)  # categorias escondidas na aba Vocabulário
    vocab_hidden_jlpt: list = field(default_factory=list)  # níveis escondidos (5…1; 0 = sem nível)
    transcript_font: int = 16

    _lock = threading.Lock()

    def live_translation_langs(self) -> list[str]:
        """Idiomas a traduzir enquanto ouve: o da legenda e o da sessão (se ativados)."""
        langs = []
        if self.show_translation:
            langs.append(self.translation_lang)
        if self.session_show_translation and self.session_translation_lang not in langs:
            langs.append(self.session_translation_lang)
        return langs

    @classmethod
    def load(cls) -> "Settings":
        p = data_dir() / "settings.json"
        s = cls()
        if p.exists():
            try:
                raw = json.loads(p.read_text("utf-8"))
                for k, v in raw.items():
                    if k in cls.__dataclass_fields__:
                        setattr(s, k, v)
            except Exception:
                pass
        return s

    def save(self) -> None:
        with self._lock:
            p = data_dir() / "settings.json"
            d = {k: v for k, v in asdict(self).items() if not k.startswith("_")}
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), "utf-8")
            tmp.replace(p)


# (chave, descrição) — a descrição passa por i18n.t() na interface
WHISPER_MODELS = [
    ("tiny", "Tiny — muito rápido, menos preciso (~75 MB)"),
    ("base", "Base — rápido (~145 MB)"),
    ("small", "Small — equilibrado (~480 MB) [recomendado]"),
    ("medium", "Medium — mais preciso, mais lento (~1.5 GB)"),
    ("large-v3-turbo", "Large v3 Turbo — muito preciso (~1.6 GB, precisa de CPU/GPU forte)"),
]
