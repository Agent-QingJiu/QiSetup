import os

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from qisetup.domain.models import InstallerAction, Project
from qisetup.main import ActionDialog, BuildWorker, MainWindow


def test_main_window_constructs_and_round_trips_actions():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert issubclass(BuildWorker, QThread)\n    assert window.windowTitle() == "QiSetup"
    assert window.tabs.count() == 3
    assert window.size().width() == 610
    assert window.size().height() == 468
    assert window.minimumSize() == window.maximumSize()
    assert not hasattr(window, "log_edit")
    assert window._project_from_ui().name == "New Application"
    assert not hasattr(window, "start_check")
    assert not hasattr(window, "icon_edit")

    project = Project(
        name="Example",
        actions=[
            InstallerAction(
                kind="run",
                phase="post_install",
                command="helper.exe",
                arguments=["--quiet", "value with spaces"],
            )
        ],
    )
    window._apply_project(project)
    saved = window._project_from_ui()
    assert saved.actions == project.actions
    assert saved.generate_installer is True
    assert window.actions_table.rowCount() == 1

    project.generate_installer = False
    window._apply_project(project)
    assert window._project_from_ui().generate_installer is False
    assert not window.tabs.isTabEnabled(1)

    dialog = ActionDialog(window, project.actions[0])
    assert dialog.get_action() == project.actions[0]

    window.close()
    app.processEvents()
