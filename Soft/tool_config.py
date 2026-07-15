#!/usr/bin/env python
"""
tool_config.py -- 工具路径解析模块（单一真相来源）

统一管理"工具安装目录"与"工程工具目录"两个概念:
  - 工具安装目录: Python 源码 / PyInstaller EXE 所在位置（系统级，只读）
  - 工程工具目录: 每个工程内的 Build_Tool/ 目录（存放 config.ini / Message.h / CMakeLists.txt / build/）

安装模式下通过 sys.frozen 检测 PyInstaller 打包环境, 源码模式下通过 __file__ 定位。
"""

import sys
from pathlib import Path


def get_tool_install_dir() -> Path:
    """获取工具安装目录（系统级，只读 — 存放 build_tool.exe / srec_cat.exe 的位置）

    PyInstaller 打包: 返回 EXE 所在目录
    源码运行:       返回 Build_Tool/ 根目录 (Soft/ 的父目录)
    """
    if getattr(sys, 'frozen', False):
        # PyInstaller 打包模式 — sys.executable 是 build_tool.exe 的路径
        return Path(sys.executable).resolve().parent
    else:
        # 源码运行模式 — 本文件在 Soft/ 内, 父目录是 Build_Tool/
        return Path(__file__).resolve().parent.parent


def is_installed_mode() -> bool:
    """判断是否运行在安装模式下（PyInstaller 打包的 EXE）"""
    return bool(getattr(sys, 'frozen', False))


def find_srec_cat() -> Path | None:
    """查找 srec_cat.exe

    查找顺序:
      1. 工具安装目录 / srec_cat.exe
      2. 工具安装目录 / Soft / srec_cat.exe  (源码模式兼容)
      3. 工具安装目录 / _internal / srec_cat.exe (PyInstaller --onedir 内部)

    Returns:
        找到的绝对路径, 或 None
    """
    install_dir = get_tool_install_dir()

    # 候选路径列表, 按优先级排列
    candidates = [
        install_dir / "srec_cat.exe",
        install_dir / "Soft" / "srec_cat.exe",
    ]

    # PyInstaller --onedir 模式内部路径
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        meipass = Path(sys._MEIPASS)
        candidates.extend([
            meipass / "srec_cat.exe",
            meipass / "Soft" / "srec_cat.exe",
        ])

    for c in candidates:
        if c.is_file():
            return c

    return None


def get_templates_dir() -> Path:
    """获取模板文件目录（存放 Begin.bat / Brun.bat 模板）

    安装模式: <install_dir>/templates/
    源码模式: <tool_root>/templates/
    """
    return get_tool_install_dir() / "templates"
