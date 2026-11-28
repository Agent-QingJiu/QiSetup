import os

from PySide6.QtWidgets import QApplication

from qisetup.domain.models import InstallerAction, Project
from qisetup.main import ActionDialog, MainWindow


def test_main_window_constructs_and_round_trips_actions():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = MainWindow()

    assert window.windowTitle() == "QiSetup"
    assert window.tabs.count() == 4
    assert window.size().width() == 610
    assert window.size().height() == 468
    assert window.minimumSize() == window.maximumSize()
    assert window.log_edit.isReadOnly()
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
    assert window.actions_table.rowCount() == 1

    dialog = ActionDialog(window, project.actions[0])
    assert dialog.get_action() == project.actions[0]

    window.close()
    app.processEvents()
