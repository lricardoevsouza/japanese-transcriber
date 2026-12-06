"""Ponto de entrada: python -m jtranscriber"""
from __future__ import annotations

import multiprocessing
import os
import sys


def main() -> int:
    multiprocessing.freeze_support()
    # Evita conflitos de OpenMP entre ctranslate2 e onnxruntime em alguns sistemas.
    os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

    setup_logging()
    if "--selftest" in sys.argv:
        return selftest()

    from PySide6.QtWidgets import QApplication

    from . import APP_NAME
    from .config import Settings
    from .i18n import set_language

    settings = Settings.load()
    set_language(settings.ui_language)          # antes de criar qualquer texto da interface

    from .ui import theme
    from .ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("JapaneseTranscriber")
    app.setQuitOnLastWindowClosed(True)
    theme.apply(app, settings.ui_theme)
    win = MainWindow()
    win.show()
    return app.exec()


def setup_logging() -> None:
    """Log em arquivo (pasta de dados/logs/app.log) e no terminal."""
    import logging
    from logging.handlers import RotatingFileHandler

    from .paths import sub
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s", "%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if os.environ.get("JT_DEBUG") else logging.INFO)
    fh = RotatingFileHandler(sub("logs") / "app.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if sys.stderr:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    for noisy in ("urllib3", "faster_whisper", "httpx", "huggingface_hub"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    def hook(exc_type, exc, tb):
        logging.getLogger("jtranscriber").critical("erro não tratado", exc_info=(exc_type, exc, tb))
    sys.excepthook = hook
    logging.getLogger("jtranscriber").info("iniciando — dados em %s", sub("logs").parent)


def selftest() -> int:
    """Verifica se todos os componentes estão presentes (útil no executável empacotado)."""
    import traceback

    from .paths import sub
    ok = True
    lines: list[str] = []

    def out(msg: str):
        # no Windows, um app de janela não tem console: o resultado também vai para logs/selftest.log
        lines.append(msg)
        if sys.stdout:
            print(msg, flush=True)

    def check(name, fn):
        nonlocal ok
        try:
            out(f"[ok] {name}: {fn()}")
        except Exception:
            ok = False
            out(f"[FALHA] {name}\n{traceback.format_exc()}")

    from . import japanese
    check("japonês", lambda: japanese.romaji_line(japanese.analyze("日本語を勉強します。")))
    check("faster-whisper", lambda: __import__("faster_whisper").__version__)
    check("ctranslate2", lambda: __import__("ctranslate2").__version__)
    check("sentencepiece", lambda: __import__("sentencepiece").__version__)
    check("sounddevice", lambda: len(__import__("sounddevice").query_devices()))
    check("silero VAD", lambda: __import__("faster_whisper.vad", fromlist=["x"]).get_vad_model() is not None)
    if sys.platform == "darwin":
        from .audio.capture import MacSystemAudio
        check("ajudante de áudio", MacSystemAudio.helper_path)
    if sys.platform == "win32":
        check("pyaudiowpatch", lambda: __import__("pyaudiowpatch").__version__)
    check("PyAV (áudio/vídeo anexado)", lambda: __import__("av").__version__)
    try:   # opcional: sem ele, a tradução continua com o NLLB
        out(f"[ok] llama.cpp (tradutor LLM): {__import__('llama_cpp').__version__}")
    except Exception:
        out("[--] llama.cpp (tradutor LLM, opcional): não instalado")
    from PySide6.QtWidgets import QApplication
    check("Qt", lambda: QApplication.__module__)
    check("Qt Multimedia (vídeo)", lambda: __import__("PySide6.QtMultimedia", fromlist=["x"]).QMediaPlayer.__name__)
    out("SELFTEST " + ("OK" if ok else "FALHOU"))
    (sub("logs") / "selftest.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
