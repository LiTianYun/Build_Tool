#!/usr/bin/env python3
"""GUI + CLI 双模式入口 — PyInstaller 打包用

用法:
  双击                   → 启动 GUI
  build_tool --init [路径] → 初始化工程接口
  build_tool [其他参数]    → CLI 模式 (编译/时间戳/后处理/状态查询)
"""
import sys
from pathlib import Path

_is_cli = len(sys.argv) > 1

if _is_cli:
    # --init 命令独立处理
    if "--init" in sys.argv:
        init_idx = sys.argv.index("--init")
        proj_path = Path(sys.argv[init_idx + 1]).resolve() if init_idx + 1 < len(sys.argv) else Path.cwd()
        from project_init import init_project
        success = init_project(proj_path)
        sys.exit(0 if success else 1)

    # 转发到 build.py CLI 主入口
    from build import main as cli_main
    cli_main()
else:
    from ra_build_tool import main as gui_main
    gui_main()
