"""Execução de tarefas demoradas (downloads) fora da thread da interface."""
from __future__ import annotations

import threading
import traceback
from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QProgressDialog, QWidget


class _Signals(QObject):
    progress = Signal(str, float)
    done = Signal(object)
    failed = Signal(str)


_alive: set = set()


def run_task(fn: Callable, on_done: Callable | None = None, on_error: Callable | None = None,
             on_progress: Callable | None = None) -> None:
    """Executa fn(progress) numa thread; callbacks rodam na thread da interface."""
    sig = _Signals()
    _alive.add(sig)
    if on_progress:
        sig.progress.connect(on_progress)
    if on_done:
        sig.done.connect(on_done)
    if on_error:
        sig.failed.connect(on_error)
    sig.done.connect(lambda *_: _alive.discard(sig))
    sig.failed.connect(lambda *_: _alive.discard(sig))

    def run():
        try:
            res = fn(lambda msg, frac: sig.progress.emit(msg, float(frac)))
            sig.done.emit(res)
        except Exception as e:
            traceback.print_exc()
            sig.failed.emit(str(e) or e.__class__.__name__)

    threading.Thread(target=run, daemon=True).start()


def run_with_dialog(parent: QWidget, title: str, fn: Callable, on_done: Callable | None = None,
                    on_error: Callable | None = None) -> None:
    dlg = QProgressDialog(title, None, 0, 1000, parent)
    dlg.setWindowTitle(title)
    dlg.setWindowModality(Qt.WindowModal)
    dlg.setMinimumDuration(0)
    dlg.setMinimumWidth(420)
    dlg.setValue(0)
    dlg.show()

    def prog(msg, frac):
        dlg.setLabelText(msg)
        dlg.setValue(int(frac * 1000))

    def done(res):
        dlg.close()
        if on_done:
            on_done(res)

    def err(msg):
        dlg.close()
        if on_error:
            on_error(msg)

    run_task(fn, done, err, prog)
