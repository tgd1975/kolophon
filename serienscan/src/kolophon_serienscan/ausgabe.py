"""Ausgaben, die nie werfen.

Ist das Terminal geschlossen, wirft jedes `print`. Das darf nichts aufhalten, schon gar nicht das
Aufräumen.
"""
import contextlib
import sys


class _Nachsichtig:
    def __init__(self, strom):
        self._strom = strom

    def write(self, text: str) -> int:
        with contextlib.suppress(OSError, ValueError):
            self._strom.write(text)
        return len(text)

    def flush(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            self._strom.flush()

    def __getattr__(self, name):
        return getattr(self._strom, name)


@contextlib.contextmanager
def nachsichtig():
    """Für alles, was darin läuft, auch in anderen Fäden und Bibliotheken."""
    with contextlib.redirect_stdout(_Nachsichtig(sys.stdout)), \
            contextlib.redirect_stderr(_Nachsichtig(sys.stderr)):
        yield
