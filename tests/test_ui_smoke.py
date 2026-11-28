import os

from PySide6.QtWidgets import QApplication

from qisetup.main import MainWindow


def test_main_window_constructs():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert window.windowTitle() == "QiSetup"
    assert window.tabs.count() == 3
    assert window._project_from_ui().name == "New Application"

    window.close()
    app.processEvents()
