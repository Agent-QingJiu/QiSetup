# QiSetup

QiSetup 是一款面向 Windows 的软件安装包制作工具，可将 ZIP/7Z 应用压缩包封装为独立运行的 EXE 安装程序。

目标是让用户通过图形界面完成软件识别、安装配置和安装包构建；最终生成的安装程序不依赖 QiSetup、Python 或目标电脑上预先安装的 7-Zip。

## 计划功能

- 导入 ZIP / 7Z 压缩包，支持密码保护的压缩包
- 扫描压缩包内容，辅助识别软件主程序
- 从 EXE / DLL 中提取图标及可读取的程序信息
- 自定义安装目录和安装文件布局
- 创建桌面快捷方式、开始菜单快捷方式
- 配置安装前、安装后、卸载前、卸载后的任务
- 安装完成后启动软件、打开网页、运行命令或打开安装目录
- 按项目保存配置为独立的 `.qisetup` 文件，支持再次打开和编辑
- 生成不依赖 QiSetup 的独立 EXE 安装程序
- 卸载时清理程序文件和快捷方式，默认保护用户数据

## 技术方案

- Python 3.10+
- PySide6：桌面图形界面
- Python 标准库 ZIP 支持及 py7zr：压缩包读取与解压
- pefile / Pillow：Windows PE 资源和图标读取
- Inno Setup Compiler：生成独立 Windows 安装程序

## 安全原则

- 构建过程中不会因为压缩包内存在脚本就自动执行它们
- 解压前校验压缩包路径，阻止路径穿越和越界写入
- 压缩包密码只用于构建时解压，不写入项目文件、日志或最终安装包
- 用户配置的命令会明确展示执行时机、参数、工作目录和权限
- 卸载默认不删除用户数据

## 开发状态

项目处于早期开发阶段。当前已建立 Python 项目结构、PySide6 应用入口、版本化 `.qisetup` 项目模型与读写模块、ZIP/7Z 安全解压基础模块，以及对应的初始自动化测试。图标识别、完整图形界面、Inno Setup 脚本生成和独立安装包验证尚未完成。

## 开发环境

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m qisetup.main
```

构建独立安装包需要另外安装 Inno Setup，并在后续设置中指定 Inno Setup Compiler（ISCC.exe）的位置。

## 项目文档

- [架构与安全设计](docs/ARCHITECTURE.md)

## License

本项目暂未指定开源许可证。