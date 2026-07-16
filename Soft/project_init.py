#!/usr/bin/env python
"""
project_init.py -- 工程初始化命令 (--init)

在工程根目录下创建最小化的 Build_Tool/ 接口目录, 包含:
  - config.ini       (自动检测并生成的工程配置)
  - Begin.bat        (调用系统安装工具的薄桩)
  - Brun.bat         (调用系统安装工具的薄桩)
  - 启动工具.bat      (启动 GUI 的快捷方式)

用法:
  python project_init.py <工程根目录>
  build_tool --init [工程路径]
"""

import shutil
import sys
from pathlib import Path

# 确保 Soft/ 在 sys.path 中
_script_dir = str(Path(__file__).resolve().parent)
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

from config_manager import ConfigManager
import tool_config  # PROJECT_TOOL_DIR

# 工程内工具目录名 — 从 tool_config 单一真相来源导入
_TOOL_DIR = tool_config.PROJECT_TOOL_DIR


# ============================================================
# BAT 薄桩模板 (内嵌, 避免依赖外部文件)
# ============================================================

BEGIN_BAT_TEMPLATE = """\
@echo off
set "PROJ=%~1"
if "%PROJ:~-1%"=="\\" set "PROJ=%PROJ:~0,-1%"

where build_tool.exe >nul 2>nul
if not errorlevel 1 (
    build_tool.exe --timestamp -p "%PROJ%"
    exit /b %errorlevel%
)

if exist "C:\\Program Files\\Build_Tool\\build_tool.exe" (
    "C:\\Program Files\\Build_Tool\\build_tool.exe" --timestamp -p "%PROJ%"
    exit /b %errorlevel%
)

echo [ERROR] Build_Tool not found. Please run the installer.
exit /b 1
"""

BRUN_BAT_TEMPLATE = """\
@echo off
set "PROJ=%~1"
if "%PROJ:~-1%"=="\\" set "PROJ=%PROJ:~0,-1%"

where build_tool.exe >nul 2>nul
if not errorlevel 1 (
    build_tool.exe --post-build -p "%PROJ%"
    exit /b %errorlevel%
)

if exist "C:\\Program Files\\Build_Tool\\build_tool.exe" (
    "C:\\Program Files\\Build_Tool\\build_tool.exe" --post-build -p "%PROJ%"
    exit /b %errorlevel%
)

echo [ERROR] Build_Tool not found. Please run the installer.
exit /b 1
"""

LAUNCHER_BAT_TEMPLATE = """\
@echo off
cd /d "%~dp0.."

where build_tool.exe >nul 2>nul
if not errorlevel 1 (
    start "" build_tool.exe
    exit /b 0
)

if exist "C:\\Program Files\\Build_Tool\\build_tool.exe" (
    start "" "C:\\Program Files\\Build_Tool\\build_tool.exe"
    exit /b 0
)

echo [ERROR] Build_Tool not found. Please run the installer.
pause
exit /b 1
"""

E2STUDIO_HELP = """\
; === e2 studio 集成说明 ===
; 在 .cproject 中设置以下 pre-build / post-build 步骤:

; Pre-build (自动生成 Message.h):
;   Command: call ..\\Build_Tool\\Begin.bat ..\\ ${ProjName}

; Post-build (HEX→S19 转换 + Bootloader 合并):
;   Command: call ..\\Build_Tool\\Brun.bat ..\\ ${ProjName}
"""


def init_project(project_path: Path, config_manager: ConfigManager | None = None) -> bool:
    """在工程目录下创建 Build_Tool/ 接口文件

    Args:
        project_path: 工程根目录路径
        config_manager: 可选的 ConfigManager 实例，已初始化则复用

    Returns:
        True 成功, False 失败
    """
    bt_dir = project_path / _TOOL_DIR

    # 创建 Build_Tool/ 目录
    try:
        bt_dir.mkdir(parents=True, exist_ok=True)
        print(f"[Init] 创建目录: {bt_dir}")
    except OSError as e:
        print(f"[ERROR] 无法创建目录 {bt_dir}: {e}", file=sys.stderr)
        return False

    # 写入模板文件 (GBK 编码, 兼容中文 Windows CMD)
    # 模板内容为 ASCII 安全字符, 不会触发编码异常
    files_to_write = [
        ("Begin.bat", BEGIN_BAT_TEMPLATE),
        ("Brun.bat", BRUN_BAT_TEMPLATE),
        ("启动工具.bat", LAUNCHER_BAT_TEMPLATE),
    ]

    for filename, content in files_to_write:
        dest = bt_dir / filename
        try:
            dest.write_text(content, encoding="gbk")
            print(f"[Init] 写入: {dest.relative_to(project_path)}")
        except OSError as e:
            print(f"[ERROR] 无法写入 {dest}: {e}", file=sys.stderr)
            return False

    # 生成 config.ini (含自动检测)

    if config_manager is None:
        # 重置 ConfigManager 单例 (通过公开 API, 线程安全)
        from config_manager import reset_config
        reset_config()
        config_manager = ConfigManager(project_path)
    # config.ini 由 ConfigManager 自动检测并保存到工程本地路径
    config_manager.set("project", "project_root", str(project_path))
    config_manager.save()
    print(f"[Init] 生成配置: {_TOOL_DIR}/config.ini")

    # Bootloader 提示
    bl_placeholder = bt_dir / "bootloader.hex"
    if not bl_placeholder.exists():
        print(f"[Init] 提示: 请将 bootloader.hex 放入 {_TOOL_DIR}/ 目录")
        print(f"[Init]       路径: {bl_placeholder}")

    # 打印 e2 studio 集成说明
    print()
    print(E2STUDIO_HELP)
    print(f"[Init] 工程初始化完成: {bt_dir}")

    return True


def main() -> None:
    """CLI 入口"""
    if len(sys.argv) < 2:
        print("用法: project_init.py <工程根目录>", file=sys.stderr)
        print("      build_tool --init [工程路径]", file=sys.stderr)
        sys.exit(1)

    project_path = Path(sys.argv[1]).resolve()

    if not project_path.is_dir():
        print(f"[ERROR] 目录不存在: {project_path}", file=sys.stderr)
        sys.exit(1)

    success = init_project(project_path)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
