"""Application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .win_utils import GlobalHotkeyManager, init_dpi_awareness


def main() -> int:
    init_dpi_awareness()
    app = QApplication(sys.argv)
    app.setApplicationName("FolioSnap")
    app.setQuitOnLastWindowClosed(False)

    hotkeys = GlobalHotkeyManager()
    app.installNativeEventFilter(hotkeys)

    window = MainWindow(hotkeys)
    window.destroyed.connect(app.quit)
    # Quit cleanly when user closes the main window explicitly
    orig_close = window.closeEvent

    def _close_and_quit(event):
        orig_close(event)
        app.quit()

    window.closeEvent = _close_and_quit  # type: ignore[method-assign]
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
