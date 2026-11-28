"""QiSetup desktop application."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QProgressBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from qisetup.archive.safe_extract import extract_archive
from qisetup.builder.inno import compile_installer, generate_inno_script
from qisetup.domain.models import InstallerAction, Project
from qisetup.metadata.icons import save_best_icon
from qisetup.metadata.scanner import scan_executables
from qisetup.storage.project_file import load_project, save_project


DEFAULT_ACTIONS = """[
  {
    "kind": "run",
    "phase": "post_install",
    "command": "",
    "arguments": [],
    "working_directory": "{app}",
    "run_as": "user",
    "wait": false
  }
]"""


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("QiWorksLab", "QiSetup")
        self.staging_dir: Path | None = None
        self.project_path: Path | None = None
        self.setWindowTitle("QiSetup")
        self.resize(1080, 760)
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
        self.icon_edit = QLineEdit()
        icon_row = QHBoxLayout()
        icon_row.addWidget(self.icon_edit)
        browse_icon = QPushButton("浏览…")
        browse_icon.clicked.connect(self._browse_icon)
        icon_row.addWidget(browse_icon)
        icon_widget = QWidget()
        icon_widget.setLayout(icon_row)
        form.addRow("软件名称", self.name_edit)
        form.addRow("版本", self.version_edit)
        form.addRow("发布者", self.publisher_edit)
        form.addRow("软件压缩包 ZIP / 7Z", archive_widget)
        form.addRow("压缩包密码", self.password_edit)
        form.addRow("主程序", self.main_exe_combo)
        form.addRow("图标来源 EXE / DLL / ICO", icon_widget)
        form.addRow("默认安装目录", self.install_dir_edit)
        project_layout.addLayout(form)

        options = QGroupBox("安装选项")
        options_layout = QHBoxLayout(options)
        self.desktop_check = QCheckBox("创建桌面快捷方式")
        self.desktop_check.setChecked(True)
        self.start_check = QCheckBox("创建开始菜单快捷方式")
        self.start_check.setChecked(True)
        self.admin_check = QCheckBox("需要管理员权限")
        self.preserve_check = QCheckBox("卸载时保留用户数据")
        self.preserve_check.setChecked(True)
        for control in (self.desktop_check, self.start_check, self.admin_check, self.preserve_check):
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
            "可选的生命周期动作（JSON）。支持阶段：pre_install（安装前）、"
            "post_install（安装后）、pre_uninstall（卸载前）、post_uninstall（卸载后）。类型：run（运行程序）、open_url（打开网页）、"
            "open_directory（打开安装目录）。命令由用户明确配置，不会自动执行压缩包内的脚本。"
        ))
        self.actions_edit = QPlainTextEdit()
        self.actions_edit.setPlainText("[]")
        actions_layout.addWidget(self.actions_edit)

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
        build_button = QPushButton("生成独立安装包")
        build_button.clicked.connect(self._build_installer)
        buttons.addWidget(new_button)
        buttons.addWidget(open_button)
        buttons.addWidget(save_button)
        buttons.addStretch(1)
        buttons.addWidget(build_button)
        layout.addLayout(buttons)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.setCentralWidget(root)

    def _restore_settings(self) -> None:
        self.temp_edit.setText(self.settings.value("temp_dir", str(Path.home() / "QiSetupTemp")))
        self.output_edit.setText(self.settings.value("output_dir", str(Path.home() / "QiSetupOutput")))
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

    def _browse_icon(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "选择图标来源", "", "图标来源 (*.ico *.exe *.dll)"
        )
        if selected:
            self.icon_edit.setText(selected)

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
            QMessageBox.warning(self, "需要选择压缩包", "Choose an existing ZIP or 7Z archive.")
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
                    f"找到 {len(candidates)} 个可执行文件候选项。"
                    "请确认正确的主程序后再构建。"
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
        actions_raw = self.actions_edit.toPlainText().strip() or "[]"
        try:
            actions_data = json.loads(actions_raw)
            if not isinstance(actions_data, list):
                raise ValueError("Lifecycle actions must be a JSON array.")
            actions = [InstallerAction(**item) for item in actions_data]
        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError(f"Invalid lifecycle actions JSON: {exc}") from exc

        selected = self.main_exe_combo.currentData()
        if selected is None:
            selected = self.main_exe_combo.currentText().strip()
        return Project(
            name=self.name_edit.text().strip(),
            version=self.version_edit.text().strip(),
            publisher=self.publisher_edit.text().strip(),
            source_archive=self.archive_edit.text().strip(),
            main_executable=selected or "",
            icon_source=self.icon_edit.text().strip(),
            install_directory=self.install_dir_edit.text().strip(),
            create_desktop_shortcut=self.desktop_check.isChecked(),
            create_start_menu_shortcut=self.start_check.isChecked(),
            preserve_user_data=self.preserve_check.isChecked(),
            require_administrator=self.admin_check.isChecked(),
            actions=actions,
        )

    def _apply_project(self, project: Project) -> None:
        self.name_edit.setText(project.name)
        self.version_edit.setText(project.version)
        self.publisher_edit.setText(project.publisher)
        self.archive_edit.setText(project.source_archive)
        self.icon_edit.setText(project.icon_source)
        self.install_dir_edit.setText(project.install_directory)
        self.desktop_check.setChecked(project.create_desktop_shortcut)
        self.start_check.setChecked(project.create_start_menu_shortcut)
        self.preserve_check.setChecked(project.preserve_user_data)
        self.admin_check.setChecked(project.require_administrator)
        self.actions_edit.setPlainText(json.dumps(
            [action.__dict__ if hasattr(action, "__dict__") else {
                "kind": action.kind, "phase": action.phase, "command": action.command,
                "arguments": action.arguments, "working_directory": action.working_directory,
                "run_as": action.run_as, "wait": action.wait
            } for action in project.actions],
            ensure_ascii=False, indent=2
        ))
        self._discard_staging()
        self.main_exe_combo.setEditText(project.main_executable)

    def _new_project(self) -> None:
        self._discard_staging()
        self.project_path = None
        self._apply_project(Project(name="New Application"))
        self.actions_edit.setPlainText("[]")
        self.password_edit.clear()
        self.status_label.setText("New project.")

    def _open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开 QiSetup 项目", "", "QiSetup 项目 (*.qisetup)")
        if not path:
            return
        try:
            project = load_project(path)
            self._apply_project(project)
            self.project_path = Path(path)
            self.status_label.setText(f"Loaded project: {path}")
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
            self.status_label.setText(f"Project saved: {self.project_path}")
        except Exception as exc:
            self._show_error("保存项目失败", exc)

    def _build_installer(self) -> None:
        try:
            project = self._project_from_ui()
            project.validate()
            if not project.source_archive:
                raise ValueError("Select an application archive first.")
            if not project.main_executable:
                answer = QMessageBox.question(
                    self, "尚未选择主程序",
                    "尚未选择主程序。是否继续生成不带程序快捷方式的安装包？",
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return

            self._save_settings()
            base = Path(self.temp_edit.text().strip()).expanduser()
            output = Path(self.output_edit.text().strip()).expanduser()
            base.mkdir(parents=True, exist_ok=True)
            output.mkdir(parents=True, exist_ok=True)

            if self.staging_dir is None or not self.staging_dir.exists():
                self.staging_dir = Path(tempfile.mkdtemp(prefix="qisetup-build-", dir=base))
                extract_archive(project.source_archive, self.staging_dir, self.password_edit.text() or None)

            if project.main_executable:
                exe = (self.staging_dir / project.main_executable).resolve()
                if not exe.is_file() or self.staging_dir.resolve() not in exe.parents:
                    raise ValueError("Selected main executable is missing or outside the extracted payload.")

            icon = project.icon_source
            if icon and Path(icon).suffix.lower() in {".exe", ".dll"}:
                extracted_icon = save_best_icon(icon, base / "qisetup-selected-icon.ico")
                icon = str(extracted_icon) if extracted_icon else ""
            if not icon and project.main_executable:
                generated_icon = base / "qisetup-generated-icon.ico"
                try:
                    extracted = save_best_icon(self.staging_dir / project.main_executable, generated_icon)
                    icon = str(extracted) if extracted else ""
                except Exception:
                    icon = ""

            self.status_label.setText("正在生成安装脚本并编译安装包…")
            self.progress.setRange(0, 0)
            QApplication.processEvents()
            safe_project_name = "".join(
                ch for ch in project.name if ch.isalnum() or ch in "_-"
            ) or "QiSetupApp"
            script_path = base / f"{safe_project_name}-setup.iss"
            script = generate_inno_script(project, self.staging_dir, output, icon or None)
            script_path.write_text(script, encoding="utf-8-sig")
            compile_installer(script_path, self.iscc_edit.text().strip() or None)
            expected = output / f"{''.join(ch for ch in project.name if ch.isalnum() or ch in '_-') or 'QiSetupApp'}-Setup.exe"
            if not expected.is_file() or expected.stat().st_size == 0:
                raise RuntimeError("Compiler returned success but the expected installer file was not found.")
            self.progress.setRange(0, 1)
            self.progress.setValue(1)
            self.status_label.setText(f"Build complete: {expected}")
            QMessageBox.information(self, "构建完成", f"独立安装包已生成：\n{expected}")
        except Exception as exc:
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self._show_error("构建失败", exc)

    def _show_error(self, title: str, exc: Exception) -> None:
        detail = f"{exc}\n\n{traceback.format_exc()}"
        QMessageBox.critical(self, title, detail)
        self.status_label.setText(f"{title}: {exc}")

    def closeEvent(self, event) -> None:
        self._save_settings()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("QiSetup")
    app.setOrganizationName("QiWorksLab")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
