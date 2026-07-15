#!/usr/bin/env python
"""
post_build.py -- 构建后处理 (替代原 Brun.bat 功能)

用法:
  python post_build.py <工程根目录> <工程名> [构建来源]

构建来源:
  (默认) -- 从 Debug\ 读取 e2 studio 产物
  cmake  -- 从 Build_Tool\build\ 读取 CMake 产物

步骤:
  1. srec_cat: .hex -> .s19 (Motorola S-record)
  2. srec_cat: bootloader.hex + firmware.hex -> merged .hex
"""

import os
import re
import subprocess
import sys
from pathlib import Path

# 确保 Soft/ 在 sys.path 中
_script_dir = Path(__file__).resolve().parent             # Soft/
if str(_script_dir) not in sys.path:
    sys.path.insert(0, str(_script_dir))

from config_manager import get_config
import tool_config  # find_srec_cat / is_installed_mode

# 工程内工具目录名
_TOOL = "Build_Tool"

SREC_CAT = "srec_cat.exe"


def post_build(
    project_root: Path,
    project_name: str,
    build_source: str = "",
    output_dir: str = "Output",
    generate_s19: bool = True,
    merge_bootloader: bool = True,
) -> bool:
    """
    执行构建后处理.

    Args:
        project_root: 工程根目录
        project_name: 工程名
        build_source: "cmake" 或空 (默认 = e2 studio Debug/)
        output_dir: 输出目录 (相对于 project_root)
        generate_s19: 是否生成 .s19
        merge_bootloader: 是否合并 bootloader

    Returns:
        True 成功, False 失败
    """
    # 确定 HEX 源目录
    src = (build_source or "").lower()
    if src == "cmake":
        hex_src_dir = project_root / _TOOL / "build"
    elif src == "keil":
        cfg = get_config()
        hex_src_dir = project_root / cfg.get_keil_output_dir()
    else:
        hex_src_dir = project_root / "Debug"

    hex_file = hex_src_dir / f"{project_name}.hex"

    # CMake 产物的文件名使用 _ 替代特殊字符
    if not hex_file.exists():
        safe_name = re.sub(r"[()]", "_", project_name).strip("_")
        alt_hex = hex_src_dir / f"{safe_name}.hex"
        if alt_hex.exists():
            hex_file = alt_hex

    if not hex_file.exists():
        print(f"[PostBuild] ERROR: HEX not found: {hex_file}", file=sys.stderr)
        return False

    out_dir = project_root / output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # 查找 srec_cat.exe — 优先安装目录, 源码模式回退 Soft/
    srec = tool_config.find_srec_cat()
    if not srec and not tool_config.is_installed_mode():
        for candidate in [
            _script_dir / SREC_CAT,
            _script_dir.parent / SREC_CAT,
            _script_dir.parent / "Soft" / SREC_CAT,
        ]:
            if candidate.exists():
                srec = candidate
                break
    if not srec or not srec.exists():
        print(f"[PostBuild] ERROR: srec_cat.exe not found", file=sys.stderr)
        return False

    # Step 1: 生成 .s19
    if generate_s19:
        s19_out = out_dir / f"{project_name}.s19"
        cmd = [str(srec), str(hex_file), "-Intel", "-o", str(s19_out), "-Motorola"]
        print(f"[PostBuild] .s19: {' '.join(cmd)}")
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"[PostBuild] ERROR: srec_cat .s19 failed\n{r.stderr}", file=sys.stderr)
            return False
        print(f"[PostBuild] {s19_out.relative_to(project_root)}")

    # Step 2: 合并 bootloader
    if merge_bootloader:
        # 查找 bootloader (优先 config.ini, 否则 Build_Tool/ 下搜索)
        bl_path = None
        try:
            cfg = get_config(project_root)
            bp = cfg.get_path("bootloader", "bootloader_path")
            if bp.exists():
                bl_path = bp
        except Exception:
            pass
        if not bl_path:
            bt_dir = project_root / _TOOL
            bl_candidates = sorted(bt_dir.glob("*bootloader*.hex"))
            if bl_candidates:
                bl_path = bl_candidates[0]

        if bl_path and bl_path.exists():
            hex_out = out_dir / f"{project_name}.hex"
            cmd = [str(srec), str(bl_path), "-Intel", str(hex_file), "-Intel", "-o", str(hex_out), "-Intel"]
            print(f"[PostBuild] merge: {' '.join(cmd)}")
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                print(f"[PostBuild] ERROR: srec_cat merge failed\n{r.stderr}", file=sys.stderr)
                return False
            print(f"[PostBuild] {hex_out.relative_to(project_root)}")
        else:
            print("[PostBuild] WARNING: bootloader not found, skipping merge")

    return True


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: post_build.py <project_root> <project_name> [build_source]", file=sys.stderr)
        print("  build_source: (default=e2studio Debug) or 'cmake'", file=sys.stderr)
        sys.exit(1)

    project_root = Path(sys.argv[1]).resolve()
    project_name = sys.argv[2]
    build_source = sys.argv[3] if len(sys.argv) > 3 else ""

    # 从 config.ini 读取输出配置
    output_dir = "Output"
    gen_s19 = True
    merge_bl = True
    try:
        cfg = get_config(project_root)
        output_dir = cfg.get("output", "output_dir", "Output")
        gen_s19 = cfg.getboolean("output", "generate_s19", True)
        merge_bl = cfg.getboolean("output", "merge_bootloader", True)
    except Exception:
        pass

    ok = post_build(project_root, project_name, build_source, output_dir, gen_s19, merge_bl)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
