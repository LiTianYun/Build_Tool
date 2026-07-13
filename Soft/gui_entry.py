#!/usr/bin/env python3
"""GUI + CLI 双模式入口 — PyInstaller --windowed --onefile 打包用"""
import sys
import os

# 检测是否命令行调用 (有参数 = CLI 模式)
_is_cli = len(sys.argv) > 1

if _is_cli:
    # 重新挂接控制台以恢复 stdout/stderr, 供 --json/--status 等 CLI 输出
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.AttachConsole(-1)
            sys.stdout = open("CONOUT$", "w", encoding="utf-8")
            sys.stderr = open("CONOUT$", "w", encoding="utf-8")
        except Exception:
            pass
    # 转发到 build.py CLI 主入口
    from build import main as cli_main
    cli_main()
else:
    # 双击启动 GUI
    from ra_build_tool import main as gui_main
    gui_main()
