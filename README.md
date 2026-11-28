# QiSetup

QiSetup 是一款 Windows 软件封装工具，可将 ZIP / 7Z 应用压缩包制作成独立 EXE 安装程序或自解压 EXE。它提供图形化项目编辑、压缩包检查、EXE 扫描与自动预选、图标提取、安装配置和安装包构建。

QiSetup 使用仓库根目录的 `favicon.ico` 作为应用图标，应用 EXE 文件图标、运行时窗口图标保持一致。QiSetup 采用 PySide6 桌面界面与 Inno Setup 编译器。生成的应用安装程序独立运行，不依赖 QiSetup 或 Python。Windows 单文件版 QiSetup.exe 会将 Inno Setup 编译工具及其许可文件一并封装，因此使用已构建的 QiSetup.exe 制作安装包时，无需另外安装 Inno Setup。

## 功能

- 导入 ZIP / 7Z 压缩包，支持密码保护的压缩包（包括 AES 加密 ZIP）
- 检查压缩包内容，扫描并按优先级排序 EXE 文件，自动预选优先级最高的程序作为快捷方式目标
- 安装程序和自解压 EXE 使用同一套图标：默认从被封装软件的主程序 EXE 自动提取；主程序无图标时继续扫描压缩包内其他 EXE / DLL，不需要用户上传图标
- 安装向导和自解压释放向导均使用简体中文界面
- 自定义应用名称、版本、发布者和默认安装目录
- 可创建桌面快捷方式；不创建开始菜单快捷方式
- 从压缩包内选择软件自带的安装程序，按安装后动作执行；支持多个动作顺序执行
- 配置安装前、安装后、卸载前、卸载后的动作
- 安装动作支持运行程序、打开网页和打开安装目录；压缩包内程序使用 `{app}` 路径引用，可等待安装程序完成
- 桌面快捷方式由 Inno Setup 创建并在卸载时自动管理
- 配置工作目录、命令参数、等待行为及执行权限
- 保存和重新打开独立的 `.qisetup` 项目文件
- 自定义临时目录、输出目录和 Inno Setup Compiler 路径
- 可选择生成标准安装程序（默认）或自解压 EXE；自解压模式运行后选择释放目录，直接释放文件并创建桌面快捷方式，不创建卸载程序或安装记录
- 编译器在后台运行，不弹出黑色命令行窗口
- 安装包成功生成并校验后，自动清理解压目录及临时脚本 / 图标文件；失败时保留解压现场便于排错
- 主窗口固定为 610×468，不显示构建日志页
- 默认保留卸载时未由安装程序管理的用户数据；可选择清理整个应用安装目录

## 安全设计

- 压缩包内容不会因为包含脚本而被自动执行
- ZIP / 7Z 解压前检查路径，阻止绝对路径、路径穿越和 Windows 保留设备名
- ZIP 符号链接会被拒绝
- 压缩包密码只用于构建时解压，不写入 `.qisetup` 文件、日志或最终安装包
- 生命周期动作必须由项目作者显式配置
- 构建过程使用独立 staging 目录，拒绝非空目标目录
- 卸载默认保留未由安装程序管理的用户数据

## 技术栈

- Python 3.10+
- PySide6
- py7zr / pyzipper
- pefile
- Pillow
- Inno Setup 6 / 7
- PyInstaller（构建 QiSetup 单文件 EXE）

## 开发环境

开发源码时需要 Windows 10/11、Python 3.10+ 和 Inno Setup 6 或 7。推荐使用 Inno Setup 7 稳定版；已构建的单文件 QiSetup.exe 已内置编译工具。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m qisetup.main
```

运行测试：

```powershell
python -m pytest -q
python -m ruff check .
```

构建 QiSetup 单文件 EXE：

```powershell
python -m pip install pyinstaller
$InnoHome = "$env:ProgramFiles\Inno Setup 7"
if (!(Test-Path "$InnoHome\ISCC.exe")) { $InnoHome = "${env:ProgramFiles(x86)}\Inno Setup 6" }
python -m PyInstaller --noconfirm --clean --onefile --windowed --name QiSetup --icon favicon.ico --add-data "favicon.ico;." --collect-all PySide6 --collect-all py7zr --collect-all pyzipper --collect-all Cryptodome --collect-all pefile --collect-all PIL --add-data "$InnoHome;inno_setup" -p src src/qisetup/main.py
```

生成文件位于 `dist/QiSetup.exe`。

**说明：** 通过源码运行时，需要在“Build settings”中指定本机 `ISCC.exe`；正式打包的 QiSetup.exe 优先使用内置的 Inno Setup 编译器，也允许用户指定其他版本。Inno Setup 的许可文件随编译工具一并分发。

## 项目文档

- [架构与安全设计](docs/ARCHITECTURE.md)

## 开发状态

项目已包含桌面界面、项目配置读写、ZIP/7Z 解压基础、可执行文件扫描、PE 图标提取、Inno Setup 脚本生成、构建流程和初始自动化测试。

GitHub Actions 负责在 Windows 环境运行测试并构建单文件 EXE。只有通过 CI 且经过实际安装/卸载验证后，才会标记为正式发布。

## License

本项目暂未指定开源许可证。
