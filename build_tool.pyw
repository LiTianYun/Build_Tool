#!/usr/bin/env python3
"""Build_Tool 统一入口 — 双击启动 GUI, 命令行参数走 CLI"""
import sys, os

# Soft/ 加入搜索路径
_sdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Soft")
if _sdir not in sys.path:
    sys.path.insert(0, _sdir)

if len(sys.argv) > 1:
    # CLI 模式 (--json, --status, -p 等)
    from build import main as cli_main
    cli_main()
else:
    # 双击启动 GUI (pythonw 无控制台)
    from ra_build_tool import main as gui_main
    gui_main()
