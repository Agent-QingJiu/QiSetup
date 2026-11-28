"""Application entry point.

The UI is added after the domain and build pipeline boundaries are established.
"""

from __future__ import annotations

import sys


def main() -> int:
    """Start QiSetup."""
    try:
        from PySide6.QtWidgets import QApplication, QLabel, QMainWindow
    except ImportError as exc:
        raise RuntimeError(
            "PySide6 is not installed. Install the project dependencies first."
        ) from exc

    app = QApplication(sys.argv)
    window = QMainWindow()
    window.setWindowTitle("QiSetup")
    window.resize(1000, 680)
    label = QLabel("QiSetup — Windows Installer Builder")
    label.setStyleSheet("font-size: 18px;")
    label.setMargin(24)
    window.setCentralWidget(label)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
