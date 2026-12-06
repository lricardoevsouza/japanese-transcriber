# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: pyinstaller --noconfirm jtranscriber.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH)
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

datas = []
for pkg in ("faster_whisper", "unidic_lite", "cutlet", "llama_cpp"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass
datas.append((str(ROOT / "assets" / "logo.png"), "assets"))     # logo da barra lateral
datas.append((str(ROOT / "assets" / "jlpt.tsv"), "assets"))     # níveis do JLPT (aba Vocabulário)

binaries = []
for pkg in ("ctranslate2", "fugashi", "sounddevice", "_sounddevice_data", "sentencepiece", "onnxruntime",
            "llama_cpp"):
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass

hiddenimports = collect_submodules("fugashi") + ["unidic_lite", "cutlet", "jaconv", "mojimoji"]

if IS_MAC:
    helper = ROOT / "native" / "macos" / "jt_audiocap"
    if not helper.exists():
        raise SystemExit("Compile o ajudante antes: scripts/build_mac.sh")
    binaries.append((str(helper), "bin"))
if IS_WIN:
    hiddenimports.append("pyaudiowpatch")

icon = None
if IS_MAC and (ROOT / "assets" / "icon.icns").exists():
    icon = str(ROOT / "assets" / "icon.icns")
elif IS_WIN and (ROOT / "assets" / "icon.ico").exists():
    icon = str(ROOT / "assets" / "icon.ico")

excludes = [
    "tkinter", "matplotlib", "torch", "tensorflow", "IPython", "jupyter", "pandas", "scipy",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf",
]

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JapaneseTranscriber",
    console=False,
    icon=icon,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="JapaneseTranscriber", upx=False)

if IS_MAC:
    app = BUNDLE(
        coll,
        name="Japanese Transcriber.app",
        icon=icon,
        bundle_identifier="app.jtranscriber.desktop",
        info_plist={
            "CFBundleDisplayName": "Japanese Transcriber",
            "CFBundleShortVersionString": "1.0.0",
            "LSMinimumSystemVersion": "13.0",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription":
                "Usado quando você escolhe um microfone ou dispositivo de entrada como fonte de áudio.",
            "NSAudioCaptureUsageDescription":
                "Usado para ouvir o áudio do computador e transcrevê-lo.",
        },
    )
