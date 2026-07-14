#!/usr/bin/env python3
"""
build.py -- RA BMU Build CLI (AI Agent Ready)

统一的命令行构建入口, 供人类和 AI agent 直接调用.
所有输出支持 --json 模式, 返回结构化结果.

用法:
  python build.py                    # 增量编译
  python build.py --clean            # 清理编译
  python build.py --generate-only    # 仅生成 CMakeLists.txt
  python build.py --json             # JSON 格式输出结果
  python build.py --status           # 查询工具链/工程状态
  python build.py --timestamp        # 仅更新时间戳

返回码:
  0  构建成功
  1  构建失败 (编译错误)
  2  配置错误 (工具链缺失/config无效)
"""

import json
import os
import sys
import time
import subprocess
from datetime import datetime
from pathlib import Path

# Windows: 禁止所有子进程弹出控制台窗口 (防重复应用)
if sys.platform == "win32" and not getattr(subprocess.Popen, "_noconsole", False):
    _orig_popen = subprocess.Popen
    class _NoWinPopen(_orig_popen):
        _noconsole = True
        def __init__(self, *args, **kwargs):
            if "creationflags" not in kwargs:
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)
    subprocess.Popen = _NoWinPopen

# 确保 Soft/ 在 sys.path 中 (模块互导入)
_script_dir = str(Path(__file__).resolve().parent)       # Soft/
_tool_dir = str(Path(__file__).resolve().parent.parent)  # Build_Tool/
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)
_tool_root = Path(_script_dir).parent  # 工具根目录
_TOOL = _tool_root.name

from config_manager import get_config, ConfigManager
from gen_timestamp import generate_timestamp

# ============================================================
# 输出辅助
# ============================================================

class Output:
    """统一输出: --json 模式输出 JSON, 否则人类可读"""

    json_mode = False
    _result: dict = {}

    @classmethod
    def _reset(cls) -> None:
        """每次构建前重置结果状态 (防止同进程内重复调用时数据累积)"""
        cls._result = {
            "success": False,
            "exit_code": 0,
            "project": "",
            "timestamp": "",
            "warnings": 0,
            "errors": 0,
            "elapsed_ms": 0,
            "elf_path": "",
            "hex_path": "",
            "output_files": [],
            "steps": [],
        }

    @classmethod
    def log(cls, text: str) -> None:
        if not cls.json_mode:
            print(text)

    @classmethod
    def step(cls, name: str) -> None:
        cls._result["steps"].append({"name": name, "status": "running"})
        cls.log(f"[{len(cls._result['steps'])}/6] {name}...")

    @classmethod
    def step_ok(cls, detail: str = "") -> None:
        if cls._result["steps"]:
            cls._result["steps"][-1]["status"] = "ok"
            cls._result["steps"][-1]["detail"] = detail
        cls.log(f"       OK {detail}")

    @classmethod
    def step_fail(cls, detail: str = "") -> None:
        if cls._result["steps"]:
            cls._result["steps"][-1]["status"] = "fail"
            cls._result["steps"][-1]["detail"] = detail
        cls.log(f"       FAIL {detail}")

    @classmethod
    def finalize(cls, success: bool, exit_code: int) -> str:
        cls._result["success"] = success
        cls._result["exit_code"] = exit_code
        if cls.json_mode:
            return json.dumps(cls._result, indent=2, ensure_ascii=False)
        return ""


# ============================================================
# 状态查询
# ============================================================

def cmd_status(config: ConfigManager) -> dict:
    """查询工具链和工程状态"""
    pr = config.project_root
    info = {
        "project_root": str(pr),
        "project_name": config.project_name,
        "has_cproject": (pr / ".cproject").exists(),
        "has_project": (pr / ".project").exists(),
        "toolchain": {},
        "config_ini": str(config.config_path),
    }

    # 工具链检测 — 同时检查 PATH 和 config.ini 配置路径
    for tool_name, exe_name, config_key in [
        ("arm_gcc", "arm-none-eabi-gcc.exe", "arm_gcc_dir"),
        ("cmake", "cmake.exe", "cmake_exe"),
    ]:
        exe_path = None
        found_in_path = False
        # 先搜 PATH
        for d in os.environ.get("PATH", "").split(os.pathsep):
            if not d:  # 跳过空 PATH 条目
                continue
            candidate = Path(d) / exe_name
            if candidate.is_file():
                exe_path = str(candidate)
                found_in_path = True
                break
        # 再搜 config 中记录的路径
        if not exe_path:
            cfg_path = config.get("toolchain", config_key, "")
            if cfg_path:
                if config_key == "arm_gcc_dir":
                    candidate = Path(cfg_path) / exe_name
                else:
                    candidate = Path(cfg_path)
                if candidate.is_file():
                    exe_path = str(candidate)
        info["toolchain"][tool_name] = {
            "found": exe_path is not None,
            "path": exe_path or "",
            "in_path": found_in_path,
        }

    # 源文件统计
    source_counts = {}
    src = config.get("project", "source_dirs", "")
    for sd in [s.strip() for s in src.split(",") if s.strip()]:
        d = pr / sd
        if d.exists():
            count = len(list(d.rglob("*.c")))
            source_counts[sd] = count
    info["source_files"] = source_counts
    info["total_source_files"] = sum(source_counts.values())

    # 产物
    build_dir = pr / config.build_dir
    info["build_dir"] = str(build_dir)
    info["has_elf"] = False
    info["has_hex"] = False
    info["build_exists"] = build_dir.exists()
    if build_dir.exists():
        info["has_elf"] = len(list(build_dir.glob("*.elf"))) > 0
        info["has_hex"] = len(list(build_dir.glob("*.hex"))) > 0

    return info


# ============================================================
# 构建流程
# ============================================================

def cmd_build(
    config: ConfigManager,
    clean: bool = False,
    generate_only: bool = False,
    timestamp_only: bool = False,
) -> bool:
    """
    执行完整构建流程 (或部分步骤).

    返回 True 成功, False 失败.
    """
    import re

    Output._reset()  # 每次构建前重置结果状态
    pr = config.project_root
    build_dir = config.build_dir
    build_path = pr / build_dir
    cmake_exe = config.get("toolchain", "cmake_exe", "cmake")
    proj_name = config.project_name

    # ---- Step 1: Timestamp ----
    if config.getboolean("message_h", "auto_timestamp", fallback=True):
        Output.step("生成构建时间戳 (Begin.bat)")
        try:
            msg_dir = config.get("message_h", "message_h_dir", _TOOL)
            ts = generate_timestamp(pr, msg_dir)
            Output._result["timestamp"] = ts
            Output.step_ok(f"ts={ts}")
        except Exception as e:
            Output.step_fail(str(e))
            return False

    if timestamp_only:
        return True

    # ---- Keil 工程: UV4.exe 无头编译 ----
    proj_type = config.get("project", "project_type", "")
    if proj_type == "keil":
        if generate_only:
            Output.log("Keil 工程无需生成 CMakeLists.txt")
            return True

        uv4 = config.get("toolchain", "keil_uv4_exe", "")
        if not uv4 or not Path(uv4).is_file():
            Output.step_fail(f"未找到 Keil UV4.exe: {uv4}")
            return False

        proj_file = config.get("project", "cproject_path", "")
        uvprojx = pr / proj_file if proj_file else None
        if not uvprojx or not uvprojx.exists():
            Output.step_fail(f"未找到 Keil 工程文件: {proj_file}")
            return False

        Output.step("Keil 编译中 (UV4.exe)")
        log_file = pr / _TOOL / "build" / "_keil_build.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        cmd = [uv4, "-b" if not clean else "-r", str(uvprojx), "-j0", "-o", str(log_file)]
        proc = subprocess.Popen(cmd, cwd=str(pr))

        warnings = 0
        errors = 0
        err_re = re.compile(r".+\(\d+\):\s*(error|warning):", re.IGNORECASE)
        linker_err_re = re.compile(r".+\.(?:axf|o|lib):\s*(error|warning):", re.IGNORECASE)
        pos = 0
        while proc.poll() is None:
            if log_file.exists():
                try:
                    with open(log_file, "r", encoding="gbk", errors="replace") as f:
                        f.seek(pos)
                        for line in f:
                            ls = line.rstrip()
                            if ls:
                                if not Output.json_mode:
                                    print(f"  {ls}")
                                m = err_re.search(ls) or linker_err_re.search(ls)
                                if m:
                                    if m.group(1).lower() == "error":
                                        errors += 1
                                    else:
                                        warnings += 1
                        pos = f.tell()
                except Exception:
                    pass
            time.sleep(0.3)

        # 读剩余
        if log_file.exists():
            try:
                with open(log_file, "r", encoding="gbk", errors="replace") as f:
                    f.seek(pos)
                    for line in f:
                        ls = line.rstrip()
                        if ls:
                            if not Output.json_mode:
                                print(f"  {ls}")
                            m = err_re.search(ls) or linker_err_re.search(ls)
                            if m:
                                if m.group(1).lower() == "error":
                                    errors += 1
                                else:
                                    warnings += 1
            except Exception:
                pass

        returncode = proc.wait()
        Output._result["warnings"] = warnings
        Output._result["errors"] = errors

        if returncode != 0 and errors == 0:
            errors += 1
        if returncode != 0:
            Output.step_fail(f"exit={returncode}, warnings={warnings}, errors={errors}")
            return False
        Output.step_ok(f"warnings={warnings}, errors={errors}")

        # Post-build
        Output.step("生成烧录/升级文件 (Brun.bat)")
        from post_build import post_build as do_post_build
        output_dir_keil = config.get("output", "output_dir", "Output")
        gen_s19_keil = config.getboolean("output", "generate_s19", True)
        merge_bl_keil = config.getboolean("output", "merge_bootloader", True)
        ok = do_post_build(pr, proj_name, "keil", output_dir_keil, gen_s19_keil, merge_bl_keil)
        if ok:
            out_dir = pr / output_dir_keil
            for f in sorted(out_dir.glob(f"{proj_name}*")):
                Output._result["output_files"].append(str(f.relative_to(pr)))
            Output.step_ok()
        else:
            Output.step_fail("srec_cat failed")
            return False
        return True

    # ---- e2studio / generic: CMake + GCC ----
    # ---- Step 2: Generate CMakeLists.txt ----
    Output.step("生成 CMake 构建文件 (gen_cmake.py)")
    try:
        from gen_cmake import parse_cproject, scan_sources, generate_cmake, get_project_name
        config_data = parse_cproject(pr)
        c_files, asm_files = scan_sources(pr)
        cmake_content = generate_cmake(pr, get_project_name(pr), config_data, c_files, asm_files)
        cmake_out = pr / _TOOL / "CMakeLists.txt"
        cmake_out.parent.mkdir(parents=True, exist_ok=True)
        cmake_out.write_text(cmake_content, encoding="utf-8")
        Output.step_ok()
    except Exception as e:
        Output.step_fail(str(e)[-300:])
        return False

    if generate_only:
        return True

    # ---- Step 3: CMake Configure ----
    Output.step("CMake 配置 (检测编译器/工具链)")
    build_path.mkdir(parents=True, exist_ok=True)

    # 检测生成器
    generator = "Unix Makefiles"
    for gen, tool in [("MinGW Makefiles", "mingw32-make"), ("Ninja", "ninja")]:
        try:
            rr = subprocess.run(
                ["where", tool] if sys.platform == "win32" else ["which", tool],
                capture_output=True, text=True, timeout=3,
            )
            if rr.returncode == 0 and rr.stdout.strip():
                generator = gen
                break
        except Exception:
            pass

    r = subprocess.run(
        [cmake_exe, "-G", generator, "-S", str(pr / _TOOL), "-B", str(build_path),
         "-DCMAKE_COLOR_DIAGNOSTICS=ON"],
        cwd=str(pr),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if r.returncode != 0:
        Output.step_fail(r.stderr[-300:] if r.stderr else r.stdout[-300:])
        return False
    Output.step_ok(f"generator={generator}")

    # ---- Step 4: CMake Build ----
    Output.step("编译中 (arm-none-eabi-gcc)")
    cmd = [cmake_exe, "--build", str(build_path)]
    if clean:
        cmd.append("--clean-first")
    jobs = config.getint("build", "parallel_jobs", 0) or os.cpu_count() or 4
    cmd.extend(["-j", str(jobs)])

    proc = subprocess.Popen(
        cmd, cwd=str(pr),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    )

    warnings = 0
    errors = 0
    progress_re = re.compile(r"\[\s*(\d+)%\]")
    ansi_re = re.compile(r"\x1b\[[0-9;]*[mK]")
    assert proc.stdout is not None
    for line in proc.stdout:
        ls = ansi_re.sub("", line.rstrip())  # 去除 ANSI 颜色码
        if not Output.json_mode:
            lower = ls.lower()
            if "warning:" in lower or "error:" in lower or progress_re.search(ls):
                print(f"  {ls}")
            elif "Building" in ls or "Linking" in ls or "Built target" in ls:
                print(f"  {ls}")
        else:
            lower = ls.lower()
            if "error:" in lower:
                print(f"  {ls}")

        if "warning:" in ls.lower():
            warnings += 1
        if "error:" in ls.lower():
            errors += 1

    returncode = proc.wait()
    Output._result["warnings"] = warnings
    Output._result["errors"] = errors

    if returncode != 0:
        Output.step_fail(f"exit={returncode}, warnings={warnings}, errors={errors}")
        return False
    Output.step_ok(f"warnings={warnings}, errors={errors}")

    # 记录产物
    elfs = list(build_path.glob("*.elf"))
    hexs = list(build_path.glob("*.hex"))
    if elfs:
        Output._result["elf_path"] = str(elfs[0])
    if hexs:
        Output._result["hex_path"] = str(hexs[0])

    # ---- Step 5: Post-build ----
    Output.step("生成烧录/升级文件 (Brun.bat)")
    from post_build import post_build as do_post_build
    output_dir = config.get("output", "output_dir", "Output")
    gen_s19 = config.getboolean("output", "generate_s19", True)
    merge_bl = config.getboolean("output", "merge_bootloader", True)

    ok = do_post_build(pr, proj_name, "cmake", output_dir, gen_s19, merge_bl)
    if ok:
        # 列出输出文件
        out_dir = pr / output_dir
        for f in sorted(out_dir.glob(f"{proj_name}*")):
            Output._result["output_files"].append(str(f.relative_to(pr)))
        Output.step_ok()
    else:
        Output.step_fail("srec_cat failed")
        return False

    # 日志路径
    return True


# ============================================================
# 主入口
# ============================================================

def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="RA BMU Build CLI — AI Agent Ready",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python build.py                        # Incremental build
  python build.py --clean                # Clean rebuild
  python build.py --generate-only        # Only generate CMakeLists.txt
  python build.py --timestamp            # Only update timestamp
  python build.py --json                 # JSON output for AI agent
  python build.py --status               # Query project/toolchain status
  python build.py --status --json        # Status as JSON
""",
    )
    parser.add_argument("-p", "--project", default=None, help="Project root path")
    parser.add_argument("-f", "--project-file", default=None,
                        help="Project file relative to project root (for multi-project, e.g. HC32F4A0_Lwip_V514.uvprojx)")
    parser.add_argument("--clean", action="store_true", help="Clean rebuild")
    parser.add_argument("--generate-only", action="store_true", help="Only generate CMakeLists.txt")
    parser.add_argument("--timestamp", action="store_true", help="Only update Message.h timestamp")
    parser.add_argument("--post-build", action="store_true", help="Only run post-build (srec_cat .hex→.s19)")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--status", action="store_true", help="Show project/toolchain status")

    args = parser.parse_args()

    # 修复 Windows 终端编码
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    # 初始化
    Output.json_mode = args.json

    try:
        if args.project:
            config = ConfigManager(args.project)
        else:
            config = get_config()
    except Exception as e:
        result = {"success": False, "exit_code": 2, "error": str(e)}
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"[FATAL] Configuration error: {e}")
        sys.exit(2)

    # 多工程支持: 指定工程文件路径
    if args.project_file:
        p = Path(args.project_file)
        if p.is_absolute():
            try:
                rel = str(p.relative_to(config.project_root)).replace("\\", "/")
            except ValueError:
                Output.log(f"[WARN] 工程文件不在根目录下, 使用相对路径: {args.project_file}")
                rel = args.project_file.replace("\\", "/")
        else:
            rel = args.project_file.replace("\\", "/")
        if not (config.project_root / rel).exists():
            Output.log(f"[FATAL] 工程文件不存在: {config.project_root / rel}")
            sys.exit(2)
        config.set("project", "cproject_path", rel)
        config.reparse_project()
        config.save()
        Output.log(f"使用工程文件: {rel}")

    # --post-build 模式 (e2 studio 兼容: Brun.bat)
    if args.post_build:
        from post_build import post_build as do_post_build
        pr = config.project_root
        pn = config.project_name
        od = config.get("output", "output_dir", "Output")
        gs = config.getboolean("output", "generate_s19", True)
        mb = config.getboolean("output", "merge_bootloader", True)
        ok = do_post_build(pr, pn, "", od, gs, mb)
        sys.exit(0 if ok else 1)

    # --status 模式
    if args.status:
        info = cmd_status(config)
        if args.json:
            print(json.dumps(info, indent=2, ensure_ascii=False))
        else:
            print(f"Project:     {info['project_name']}")
            print(f"Root:        {info['project_root']}")
            print(f"Source files: {info['total_source_files']} ({info['source_files']})")
            print(f"Build dir:   {info['build_dir']} (has_elf={info['has_elf']}, has_hex={info['has_hex']})")
            for tool, tinfo in info['toolchain'].items():
                status = "OK" if tinfo['found'] else "MISSING"
                print(f"  {tool}: {status} ({tinfo['path']})")
        sys.exit(0)

    # 构建
    start = time.time()
    try:
        success = cmd_build(
            config,
            clean=args.clean,
            generate_only=args.generate_only,
            timestamp_only=args.timestamp,
        )
    except Exception as e:
        success = False
        Output.step_fail(f"构建崩溃: {e}")
        if not Output.json_mode:
            import traceback
            traceback.print_exc()
    elapsed_ms = int((time.time() - start) * 1000)
    Output._result["elapsed_ms"] = elapsed_ms

    Output.log(f"\nElapsed: {elapsed_ms / 1000:.1f}s")
    exit_code = 0 if success else 1

    final = Output.finalize(success, exit_code)
    if final:
        print(final)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
