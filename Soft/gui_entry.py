#!/usr/bin/env python
"""GUI + CLI 双模式入口 — PyInstaller 打包用

用法:
  双击                   → 启动 GUI
  build_tool --init [路径] → 初始化工程接口
  build_tool [其他参数]    → CLI 模式 (编译/时间戳/后处理/状态查询)
"""
import sys
from pathlib import Path

_is_cli = len(sys.argv) > 1


def _parse_init_target() -> Path | None:
    """从 sys.argv 中解析 --init 目标路径

    支持格式:
      build_tool --init <路径>
      build_tool --init=<路径>

    拒绝 --flag 形式的 token 被当作路径 (如 build_tool --init --json)
    """
    for i, arg in enumerate(sys.argv):
        if arg == "--init":
            # 空格分隔格式: --init <path>
            if i + 1 < len(sys.argv):
                candidate = sys.argv[i + 1]
                if candidate.startswith("-"):
                    print(f"[ERROR] --init 后收到非法参数 '{candidate}'，请使用 --init <工程目录>", file=sys.stderr)
                    return None
                return Path(candidate).resolve()
            return Path.cwd()
        if arg.startswith("--init="):
            # 等号格式: --init=<path>
            val = arg.split("=", 1)[1]
            if not val:
                return Path.cwd()
            if val.startswith("-"):
                print(f"[ERROR] --init= 后收到非法参数 '{val}'，请使用 --init=<工程目录>", file=sys.stderr)
                return None
            return Path(val).resolve()
    return None


if _is_cli:
    # --init 命令独立处理
    init_target = _parse_init_target()
    if init_target is not None:
        if not init_target.is_dir():
            print(f"[ERROR] 目录不存在: {init_target}", file=sys.stderr)
            sys.exit(1)
        from project_init import init_project
        success = init_project(init_target)
        sys.exit(0 if success else 1)
    elif any(a.startswith("--init") for a in sys.argv):
        # --init 参数存在但解析失败 (非法参数)
        sys.exit(1)

    # PyInstaller --windowed 模式下重新挂接控制台, 恢复 CLI 输出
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
    from ra_build_tool import main as gui_main
    gui_main()
