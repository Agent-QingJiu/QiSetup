"""QiSetup desktop application."""

from __future__ import annotations

import shutil
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtCore import QSettings, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from qisetup.archive.safe_extract import extract_archive
from qisetup.builder.inno import compile_installer, generate_inno_script
from qisetup.domain.models import InstallerAction, Project
from qisetup.metadata.icons import save_best_icon
from qisetup.metadata.scanner import scan_executables
from qisetup.storage.project_file import load_project, save_project



def resource_path(relative_path: str) -> Path:
    """Resolve bundled resources in both source and PyInstaller builds."""
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        return Path(bundle_dir) / relative_path
    return Path(__file__).resolve().parents[2] / relative_path


class BuildWorker(QThread):
    """Run archive preparation and Inno Setup compilation outside the UI thread."""

    status_changed = Signal(str)
    succeeded = Signal(str, str)
    failed = Signal(str)

    def __init__(
        self,
        project: Project,
        base_dir: Path,
        output_dir: Path,
        password: str | None,
        iscc_path: str | None,
        staging_dir: Path | None,
    ) -> None:
        super().__init__()
        self.project = project
        self.base_dir = base_dir
        self.output_dir = output_dir
        self.password = password
        self.iscc_path = iscc_path
        self.staging_dir = staging_dir

    def run(self) -> None:
        script_path: Path | None = None
        created_staging = False
        generated_icon = self.base_dir / "qisetup-generated-icon.ico"
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            if self.staging_dir is None or not self.staging_dir.exists():
                self.staging_dir = Path(
                    tempfile.mkdtemp(prefix="qisetup-build-", dir=self.base_dir)
                )
                created_staging = True
                self.status_changed.emit("正在解压并检查软件压缩包…")
                extract_archive(
                    self.project.source_archive,
                    self.staging_dir,
                    self.password or None,
                )

            if self.project.main_executable:
                exe = (self.staging_dir / self.project.main_executable).resolve()
                if not exe.is_file() or self.staging_dir.resolve() not in exe.parents:
                    raise ValueError(
                        "Selected main executable is missing or outside the extracted payload."
                    )

            self.status_changed.emit("正在扫描程序图标…")
            icon = ""
            icon_candidates: list[Path] = []
            if self.project.main_executable:
                icon_candidates.append(self.staging_dir / self.project.main_executable)
            icon_candidates.extend(
                path for path in sorted(
                    self.staging_dir.rglob("*"),
                    key=lambda item: str(item).casefold(),
                )
                if path.is_file()
                and path.suffix.lower() in {".exe", ".dll"}
                and path not in icon_candidates
            )
            for candidate in icon_candidates:
                try:
                    extracted = save_best_icon(candidate, generated_icon)
                except Exception:
                    extracted = None
                if extracted:
                    icon = str(extracted)
                    break

            self.status_changed.emit(
                "正在生成自解压 EXE…" if not self.project.generate_installer
                else "正在生成独立安装程序…"
            )
            safe_name = "".join(
                ch for ch in self.project.name if ch.isalnum() or ch in "_-"
            ) or "QiSetupApp"
            script_path = self.base_dir / f"{safe_name}-setup.iss"
            script = generate_inno_script(
                self.project, self.staging_dir, self.output_dir, icon or None
            )
            script_path.write_text(script, encoding="utf-8-sig")
            compile_installer(script_path, self.iscc_path)

            suffix = "Setup" if self.project.generate_installer else "Extract"
            expected = self.output_dir / f"{safe_name}-{suffix}.exe"
            if not expected.is_file() or expected.stat().st_size == 0:
                raise RuntimeError(
                    "Compiler returned success but the expected EXE file was not found."
                )

            if self.staging_dir and self.staging_dir.exists():
                shutil.rmtree(self.staging_dir, ignore_errors=True)
            self.staging_dir = None
            for temporary_file in (script_path, generated_icon):
                try:
                    temporary_file.unlink(missing_ok=True)
                except OSError:
                    pass
            self.succeeded.emit(str(expected), self.project.main_executable)
        except Exception as exc:
            if created_staging and self.staging_dir and self.staging_dir.exists():
                shutil.rmtree(self.staging_dir, ignore_errors=True)
            for temporary_file in (script_path, generated_icon):
                if temporary_file:
                    try:
                        temporary_file.unlink(missing_ok=True)
                    except OSError:
                        pass
            self.failed.emit(f"{exc}\n\n{traceback.format_exc()}")


class ActionDialog(QDialog):
    """Edit one explicit installer lifecycle action."""

    PHASES = [
        ("安装前", "pre_install"),
        ("安装后", "post_install"),
        ("卸载前", "pre_uninstall"),
        ("卸载后", "post_uninstall"),
    ]
    KINDS = [
        ("运行程序或命令", "run"),
        ("打开网页", "open_url"),
        ("打开安装目录", "open_directory"),
    ]
    PRIVILEGES = [("当前用户", "user"), ("管理员", "administrator")]

    def __init__(
        self,
        parent=None,
        action: InstallerAction | None = None,
        payload_dir: str | Path | None = None,
    ):
        super().__init__(parent)
        self.payload_dir = Path(payload_dir).resolve() if payload_dir else None
        self.setWindowTitle("编辑安装动作" if action else "添加安装动作")
        self.resize(560, 520)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.phase_combo = QComboBox()
        for label, value in self.PHASES:
            self.phase_combo.addItem(label, value)
        self.kind_combo = QComboBox()
        for label, value in self.KINDS:
            self.kind_combo.addItem(label, value)
        self.command_edit = QLineEdit()
        self.command_edit.setPlaceholderText("程序路径、命令或网页地址；可使用 {app} 相对路径")
        command_row = QHBoxLayout()
        command_row.addWidget(self.command_edit)
        self.browse_payload_command = QPushButton("从软件包选择 EXE…")
        self.browse_payload_command.clicked.connect(self._browse_payload_command)
        command_row.addWidget(self.browse_payload_command)
        command_widget = QWidget()
        command_widget.setLayout(command_row)
        self.arguments_edit = QPlainTextEdit()
        self.arguments_edit.setPlaceholderText("每行一个参数；保留参数中的空格")
        self.arguments_edit.setMaximumHeight(110)
        self.working_dir_edit = QLineEdit("{app}")
        self.working_dir_edit.setPlaceholderText("{app}、{tmp} 或自定义目录")
        self.privilege_combo = QComboBox()
        for label, value in self.PRIVILEGES:
            self.privilege_combo.addItem(label, value)
        self.wait_check = QCheckBox("等待命令执行结束")
        self.wait_check.setChecked(True)

        form.addRow("执行阶段", self.phase_combo)
        form.addRow("动作类型", self.kind_combo)
        form.addRow("程序 / URL", command_widget)
        form.addRow("命令参数", self.arguments_edit)
        form.addRow("工作目录", self.working_dir_edit)
        form.addRow("执行权限", self.privilege_combo)
        form.addRow("", self.wait_check)
        layout.addLayout(form)
        layout.addWidget(QLabel(
            "提示：安装前默认工作目录可设为 {tmp}；安装后通常使用 {app}。"
            "管理员动作会让安装程序请求管理员权限。"
        ))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if action:
            self._set_combo_data(self.phase_combo, action.phase)
            self._set_combo_data(self.kind_combo, action.kind)
            self.command_edit.setText(action.command)
            self.arguments_edit.setPlainText("\n".join(action.arguments))
            self.working_dir_edit.setText(action.working_directory)
            self._set_combo_data(self.privilege_combo, action.run_as)
            self.wait_check.setChecked(action.wait)

    def _browse_payload_command(self) -> None:
        if not self.payload_dir or not self.payload_dir.is_dir():
            QMessageBox.information(self, "请先扫描软件包", "请先在项目设置中扫描并解压软件包。")
            return
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "选择软件自带的安装程序",
            str(self.payload_dir),
            "Windows 程序 (*.exe)",
        )
        if not selected:
            return
        path = Path(selected).resolve()
        try:
            relative = path.relative_to(self.payload_dir)
        except ValueError:
            QMessageBox.warning(self, "路径无效", "只能选择当前软件压缩包内的程序。")
            return
        self.command_edit.setText("{app}\\" + relative.as_posix().replace("/", "\\"))
        self._set_combo_data(self.phase_combo, "post_install")
        self.working_dir_edit.setText("{app}")
        self.wait_check.setChecked(True)

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _accept_if_valid(self) -> None:
        kind = self.kind_combo.currentData()
        if kind in {"run", "open_url"} and not self.command_edit.text().strip():
            QMessageBox.warning(self, "缺少内容", "请填写程序路径、命令或网页地址。")
            return
        self.accept()

    def get_action(self) -> InstallerAction:
        return InstallerAction(
            kind=self.kind_combo.currentData(),
            phase=self.phase_combo.currentData(),
            command=self.command_edit.text().strip(),
            arguments=self.arguments_edit.toPlainText().splitlines(),
            working_directory=self.working_dir_edit.text().strip() or "{app}",
            run_as=self.privilege_combo.currentData(),
            wait=self.wait_check.isChecked(),
        )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("QiWorksLab", "QiSetup")
        self.staging_dir: Path | None = None
        self.project_path: Path | None = None
        self.actions: list[InstallerAction] = []
        self.setWindowTitle("QiSetup")
        self.setFixedSize(610, 468)
        self._build_ui()
        self._restore_settings()

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        self.tabs = QTabWidget()

        project_tab = QWidget()
        project_layout = QVBoxLayout(project_tab)
        form = QFormLayout()
        self.name_edit = QLineEdit("New Application")
        self.version_edit = QLineEdit("1.0.0")
        self.publisher_edit = QLineEdit()
        self.archive_edit = QLineEdit()
        archive_row = QHBoxLayout()
        archive_row.addWidget(self.archive_edit)
        browse_archive = QPushButton("浏览…")
        browse_archive.clicked.connect(self._browse_archive)
        archive_row.addWidget(browse_archive)
        archive_widget = QWidget()
        archive_widget.setLayout(archive_row)
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("仅用于本次构建，不会保存到项目文件")
        self.archive_edit.textChanged.connect(self._on_archive_changed)
        self.password_edit.textChanged.connect(self._on_password_changed)
        self.install_dir_edit = QLineEdit(r"{autopf}\{#AppName}")
        self.main_exe_combo = QComboBox()
        self.main_exe_combo.setEditable(True)
        form.addRow("软件名称", self.name_edit)
        form.addRow("版本", self.version_edit)
        form.addRow("发布者", self.publisher_edit)
        form.addRow("软件压缩包 ZIP / 7Z", archive_widget)
        form.addRow("压缩包密码", self.password_edit)
        form.addRow("主程序", self.main_exe_combo)
        form.addRow("默认安装目录", self.install_dir_edit)
        project_layout.addLayout(form)

        options = QGroupBox("安装选项")
        options_layout = QHBoxLayout(options)
        self.desktop_check = QCheckBox("创建桌面快捷方式")
        self.desktop_check.setChecked(True)
        self.admin_check = QCheckBox("需要管理员权限")
        self.preserve_check = QCheckBox("卸载时保留用户数据")
        self.preserve_check.setChecked(True)
        self.generate_installer_check = QCheckBox("生成安装程序")
        self.generate_installer_check.setChecked(True)
        self.generate_installer_check.toggled.connect(self._on_installer_mode_changed)
        for control in (self.generate_installer_check, self.desktop_check, self.admin_check, self.preserve_check):
            options_layout.addWidget(control)
        project_layout.addWidget(options)

        scan_row = QHBoxLayout()
        self.scan_button = QPushButton("检查压缩包并扫描主程序")
        self.scan_button.clicked.connect(self._scan_archive)
        scan_row.addWidget(self.scan_button)
        project_layout.addLayout(scan_row)
        self.status_label = QLabel("请选择 ZIP / 7Z 软件压缩包。")
        self.status_label.setWordWrap(True)
        project_layout.addWidget(self.status_label)
        project_layout.addStretch(1)

        actions_tab = QWidget()
        actions_layout = QVBoxLayout(actions_tab)
        actions_layout.addWidget(QLabel(
            "按需添加安装前后或卸载前后的动作。所有动作均由你明确配置，"
            "QiSetup 不会自动执行压缩包内的脚本。"
        ))
        self.actions_table = QTableWidget(0, 5)
        self.actions_table.setHorizontalHeaderLabels(
            ["执行阶段", "动作类型", "程序 / URL", "参数", "权限"]
        )
        self.actions_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.actions_table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        self.actions_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.actions_table.horizontalHeader().setStretchLastSection(True)
        actions_layout.addWidget(self.actions_table)
        action_buttons = QHBoxLayout()
        add_action_button = QPushButton("添加动作")
        add_action_button.clicked.connect(self._add_action)
        edit_action_button = QPushButton("编辑动作")
        edit_action_button.clicked.connect(self._edit_action)
        remove_action_button = QPushButton("删除动作")
        remove_action_button.clicked.connect(self._remove_action)
        action_buttons.addWidget(add_action_button)
        action_buttons.addWidget(edit_action_button)
        action_buttons.addWidget(remove_action_button)
        action_buttons.addStretch(1)
        actions_layout.addLayout(action_buttons)

        settings_tab = QWidget()
        settings_layout = QFormLayout(settings_tab)
        self.temp_edit = QLineEdit()
        temp_row = QHBoxLayout()
        temp_row.addWidget(self.temp_edit)
        temp_browse = QPushButton("浏览…")
        temp_browse.clicked.connect(lambda: self._browse_directory(self.temp_edit))
        temp_row.addWidget(temp_browse)
        temp_widget = QWidget()
        temp_widget.setLayout(temp_row)
        self.output_edit = QLineEdit()
        output_row = QHBoxLayout()
        output_row.addWidget(self.output_edit)
        output_browse = QPushButton("浏览…")
        output_browse.clicked.connect(lambda: self._browse_directory(self.output_edit))
        output_row.addWidget(output_browse)
        output_widget = QWidget()
        output_widget.setLayout(output_row)
        self.iscc_edit = QLineEdit()
        self.iscc_edit.setPlaceholderText("留空则优先使用 QiSetup 内置编译器")
        iscc_row = QHBoxLayout()
        iscc_row.addWidget(self.iscc_edit)
        iscc_browse = QPushButton("浏览…")
        iscc_browse.clicked.connect(self._browse_iscc)
        iscc_row.addWidget(iscc_browse)
        iscc_widget = QWidget()
        iscc_widget.setLayout(iscc_row)
        settings_layout.addRow("临时 / 解压目录", temp_widget)
        settings_layout.addRow("安装包输出目录", output_widget)
        settings_layout.addRow("Inno Setup 编译器（ISCC.exe）", iscc_widget)

        self.tabs.addTab(project_tab, "项目设置")
        self.tabs.addTab(actions_tab, "安装动作")
        self.tabs.addTab(settings_tab, "构建设置")
        layout.addWidget(self.tabs)

        buttons = QHBoxLayout()
        new_button = QPushButton("新建项目")
        new_button.clicked.connect(self._new_project)
        open_button = QPushButton("打开项目…")
        open_button.clicked.connect(self._open_project)
        save_button = QPushButton("保存项目")
        save_button.clicked.connect(self._save_project)
        self.build_button = QPushButton("生成独立安装包")
        self.build_button.clicked.connect(self._build_installer)
        self.project_buttons = [new_button, open_button, save_button]
        buttons.addWidget(new_button)
        buttons.addWidget(open_button)
        buttons.addWidget(save_button)
        buttons.addStretch(1)
        buttons.addWidget(self.build_button)
        layout.addLayout(buttons)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.setCentralWidget(root)

    def _restore_settings(self) -> None:
        if Path("D:/").exists():
            default_temp = Path("D:/PC_Temp/QiSetup")
            default_output = Path("D:/PC_Data/QiSetup/Output")
        else:
            default_temp = Path.home() / "QiSetupTemp"
            default_output = Path.home() / "QiSetupOutput"
        self.temp_edit.setText(self.settings.value("temp_dir", str(default_temp)))
        self.output_edit.setText(self.settings.value("output_dir", str(default_output)))
        self.iscc_edit.setText(self.settings.value("iscc_path", ""))

    def _save_settings(self) -> None:
        self.settings.setValue("temp_dir", self.temp_edit.text().strip())
        self.settings.setValue("output_dir", self.output_edit.text().strip())
        self.settings.setValue("iscc_path", self.iscc_edit.text().strip())

    def _browse_directory(self, target: QLineEdit) -> None:
        selected = QFileDialog.getExistingDirectory(self, "选择目录", target.text())
        if selected:
            target.setText(selected)

    def _browse_archive(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "选择软件压缩包", "", "压缩包 (*.zip *.7z)"
        )
        if selected:
            self.archive_edit.setText(selected)
            self._discard_staging()

    def _browse_iscc(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "选择 Inno Setup 编译器", "", "ISCC (ISCC.exe)"
        )
        if selected:
            self.iscc_edit.setText(selected)

    def _on_archive_changed(self, _value: str) -> None:
        self._discard_staging()

    def _on_password_changed(self, _value: str) -> None:
        self._discard_staging()

    def _discard_staging(self) -> None:
        if self.staging_dir and self.staging_dir.exists():
            try:
                shutil.rmtree(self.staging_dir)
            except OSError:
                pass
        self.staging_dir = None
        self.main_exe_combo.clear()

    def _scan_archive(self) -> None:
        archive = Path(self.archive_edit.text().strip())
        if not archive.is_file():
            QMessageBox.warning(self, "需要选择压缩包", "请选择有效的 ZIP 或 7Z 压缩包。")
            return
        try:
            self._discard_staging()
            base = Path(self.temp_edit.text().strip()).expanduser()
            base.mkdir(parents=True, exist_ok=True)
            self.staging_dir = Path(tempfile.mkdtemp(prefix="qisetup-scan-", dir=base))
            self.status_label.setText("正在解压压缩包并扫描可执行文件…")
            QApplication.processEvents()
            extract_archive(archive, self.staging_dir, self.password_edit.text() or None)
            candidates = scan_executables(self.staging_dir)
            self.main_exe_combo.clear()
            for candidate in candidates:
                self.main_exe_combo.addItem(
                    f"{candidate.relative_path}  ({candidate.size:,} bytes)",
                    candidate.relative_path,
                )
            if candidates:
                self.main_exe_combo.setCurrentIndex(0)
                self.status_label.setText(
                    "扫描完成，已自动预选优先级最高的 EXE。"
                )
            else:
                self.status_label.setText(
                    "没有找到 EXE 文件。仍可生成安装包，"
                    "但无法创建程序快捷方式或设置卸载显示图标。"
                )
            if not self.name_edit.text().strip() or self.name_edit.text() == "New Application":
                self.name_edit.setText(archive.stem)
        except Exception as exc:
            self._discard_staging()
            self._show_error("压缩包检查失败", exc)

    def _project_from_ui(self) -> Project:
        selected = self.main_exe_combo.currentData()
        if selected is None:
            selected = self.main_exe_combo.currentText().strip()
        return Project(
            name=self.name_edit.text().strip(),
            version=self.version_edit.text().strip(),
            publisher=self.publisher_edit.text().strip(),
            source_archive=self.archive_edit.text().strip(),
            main_executable=selected or "",
            install_directory=self.install_dir_edit.text().strip(),
            create_desktop_shortcut=self.desktop_check.isChecked(),
            preserve_user_data=self.preserve_check.isChecked(),
            require_administrator=self.admin_check.isChecked(),
            generate_installer=self.generate_installer_check.isChecked(),
            actions=list(self.actions),
        )

    def _apply_project(self, project: Project) -> None:
        self.name_edit.setText(project.name)
        self.version_edit.setText(project.version)
        self.publisher_edit.setText(project.publisher)
        self.archive_edit.setText(project.source_archive)
        self.install_dir_edit.setText(project.install_directory)
        self.desktop_check.setChecked(project.create_desktop_shortcut)
        self.preserve_check.setChecked(project.preserve_user_data)
        self.admin_check.setChecked(project.require_administrator)
        self.generate_installer_check.setChecked(project.generate_installer)
        self._on_installer_mode_changed(project.generate_installer)
        self.actions = list(project.actions)
        self._refresh_actions_table()
        self._discard_staging()
        self.main_exe_combo.setEditText(project.main_executable)

    def _refresh_actions_table(self) -> None:
        phase_labels = dict((value, label) for label, value in ActionDialog.PHASES)
        kind_labels = dict((value, label) for label, value in ActionDialog.KINDS)
        privilege_labels = dict((value, label) for label, value in ActionDialog.PRIVILEGES)
        self.actions_table.setRowCount(len(self.actions))
        for row, action in enumerate(self.actions):
            values = [
                phase_labels.get(action.phase, action.phase),
                kind_labels.get(action.kind, action.kind),
                action.command or "安装目录",
                " ".join(action.arguments),
                privilege_labels.get(action.run_as, action.run_as),
            ]
            for column, value in enumerate(values):
                self.actions_table.setItem(row, column, QTableWidgetItem(value))

    def _add_action(self) -> None:
        dialog = ActionDialog(self, payload_dir=self.staging_dir)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            action = dialog.get_action()
            self.actions.append(action)
            self._refresh_actions_table()

    def _edit_action(self) -> None:
        row = self.actions_table.currentRow()
        if row < 0 or row >= len(self.actions):
            QMessageBox.information(self, "请选择动作", "请先选择一条要编辑的动作。")
            return
        dialog = ActionDialog(self, self.actions[row], payload_dir=self.staging_dir)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.actions[row] = dialog.get_action()
            self._refresh_actions_table()
            self.actions_table.selectRow(row)

    def _remove_action(self) -> None:
        row = self.actions_table.currentRow()
        if row < 0 or row >= len(self.actions):
            QMessageBox.information(self, "请选择动作", "请先选择一条要删除的动作。")
            return
        del self.actions[row]
        self._refresh_actions_table()

    def _new_project(self) -> None:
        self._discard_staging()
        self.project_path = None
        self._apply_project(Project(name="New Application"))
        self.actions = []
        self._refresh_actions_table()
        self.password_edit.clear()
        self.status_label.setText("已创建新项目。")

    def _open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开 QiSetup 项目", "", "QiSetup 项目 (*.qisetup)")
        if not path:
            return
        try:
            project = load_project(path)
            self._apply_project(project)
            self.project_path = Path(path)
            self.status_label.setText(f"已加载项目：{path}")
        except Exception as exc:
            self._show_error("打开项目失败", exc)

    def _save_project(self) -> None:
        try:
            project = self._project_from_ui()
            path = self.project_path
            if path is None:
                selected, _ = QFileDialog.getSaveFileName(
                    self, "保存 QiSetup 项目", f"{project.name}.qisetup",
                    "QiSetup 项目 (*.qisetup)"
                )
                if not selected:
                    return
                path = Path(selected)
            self.project_path = save_project(project, path)
            self.status_label.setText(f"项目已保存：{self.project_path}")
        except Exception as exc:
            self._show_error("保存项目失败", exc)

    def _on_installer_mode_changed(self, enabled: bool) -> None:
        self.admin_check.setEnabled(enabled)
        self.preserve_check.setEnabled(enabled)
        self.tabs.setTabEnabled(1, enabled)
        self.install_dir_edit.setPlaceholderText(
            "安装目录" if enabled else "自解压文件释放目录"
        )
        self.status_label.setText(
            "标准安装程序模式。" if enabled
            else "自解压模式：运行后选择目录，释放文件并创建桌面快捷方式。"
        )

    def _build_installer(self) -> None:
        if hasattr(self, "build_worker") and self.build_worker.isRunning():
            return
        try:
            project = self._project_from_ui()
            project.validate()
            if not project.source_archive:
                raise ValueError("请先选择软件压缩包。")
            if project.create_desktop_shortcut and not project.main_executable:
                answer = QMessageBox.question(
                    self, "尚未选择主程序",
                    "尚未选择主程序，无法创建桌面快捷方式。是否继续生成？",
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return

            self._save_settings()
            base = Path(self.temp_edit.text().strip()).expanduser()
            output = Path(self.output_edit.text().strip()).expanduser()
            self.progress.setRange(0, 0)
            self.progress.setValue(0)
            self.build_button.setEnabled(False)
            for button in self.project_buttons:
                button.setEnabled(False)
            self.tabs.setEnabled(False)
            self.status_label.setText("正在准备后台构建…")

            self.build_worker = BuildWorker(
                project=project,
                base_dir=base,
                output_dir=output,
                password=self.password_edit.text(),
                iscc_path=self.iscc_edit.text().strip() or None,
                staging_dir=self.staging_dir,
            )
            self.build_worker.status_changed.connect(self.status_label.setText)
            self.build_worker.succeeded.connect(self._on_build_succeeded)
            self.build_worker.failed.connect(self._on_build_failed)
            self.build_worker.finished.connect(self._on_build_finished)
            self.build_worker.start()
        except Exception as exc:
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self._show_error("构建失败", exc)

    def _on_build_succeeded(self, output_path: str, selected_main: str) -> None:
        self.staging_dir = None
        self.main_exe_combo.clear()
        self.main_exe_combo.setEditText(selected_main)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        mode = "安装程序" if self.generate_installer_check.isChecked() else "自解压 EXE"
        self.status_label.setText(f"{mode}生成完成：{output_path}")
        QMessageBox.information(self, "构建完成", f"{mode}已生成：\\n{output_path}")

    def _on_build_failed(self, detail: str) -> None:
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        QMessageBox.critical(self, "构建失败", detail)
        self.status_label.setText("构建失败，请检查设置后重试。")

    def _on_build_finished(self) -> None:
        self.tabs.setEnabled(True)
        self.build_button.setEnabled(True)
        for button in self.project_buttons:
            button.setEnabled(True)
        self.build_worker = None

    def _show_error(self, title: str, exc: Exception) -> None:
        detail = f"{exc}\n\n{traceback.format_exc()}"
        QMessageBox.critical(self, title, detail)
        self.status_label.setText(f"{title}: {exc}")

    def closeEvent(self, event) -> None:
        if hasattr(self, "build_worker") and self.build_worker.isRunning():
            self.status_label.setText("后台构建仍在进行，完成后即可关闭窗口。")
            event.ignore()
            return
        self._save_settings()
        self._discard_staging()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("QiSetup")
    app.setOrganizationName("QiWorksLab")
    icon_path = resource_path("favicon.ico")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    if icon_path.is_file():
        window.setWindowIcon(QIcon(str(icon_path)))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
