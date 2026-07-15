#!/usr/bin/env python
"""
build_worker.py -- QThread-based async build worker

Runs the full build pipeline in a background thread:
  1. Generate timestamp into Message.h
  2. Call gen_cmake.py to generate CMakeLists.txt
  3. Run cmake --build
  4. Post-build: srec_cat for .s19 and bootloader merge

Emits signals for real-time UI updates.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import traceback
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
_script_dir = str(Path(__file__).resolve().parent)
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

# 工程内工具目录名 (CMakeLists.txt / Message.h / build/ 产物的父目录)
_TOOL = "Build_Tool"
import tool_config  # find_srec_cat / is_installed_mode

from PySide6.QtCore import QThread, Signal

from config_manager import ConfigManager, get_config


# ============================================================
# BuildWorker
# ============================================================

class BuildWorker(QThread):
    """异步构建工作线程"""

    # 批量发射阈值 — 避免高频逐行发射导致 GUI 卡死
    _LOG_BATCH_SIZE = 50       # 每 50 行合并发射一次
    _LOG_BATCH_INTERVAL = 0.1  # 或每 100ms 发射一次

    # Signals
    log_line = Signal(str)                         # 日志行 (支持 \n 分隔的多行批量发射)
    progress = Signal(int, int, str)                # (current, total, file_name)
    build_finished = Signal(bool, int, int, float)  # (success, warnings, errors, elapsed_sec)
    step_changed = Signal(str)                      # 当前步骤描述

    def __init__(
        self,
        config: ConfigManager | None = None,
        clean_first: bool = False,
        verbose: bool = False,
        generate_only: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._config = config or get_config()
        self._clean_first = clean_first
        self._verbose = verbose
        self._generate_only = generate_only
        self._cancel_requested = False
        self._proc: subprocess.Popen | None = None

    def _ts(self) -> str:
        """返回当前时间戳字符串 [HH:MM:SS]"""
        return datetime.now().strftime("[%H:%M:%S]")

    def _emit(self, text: str) -> None:
        """带时间戳发送日志行"""
        self.log_line.emit(f"{self._ts()} {text}")

    def cancel(self) -> None:
        """请求取消构建"""
        self._cancel_requested = True
        if self._proc:
            self._proc.terminate()

    def _run_cancellable(
        self, cmd: list[str], cwd: str | None = None, env: dict | None = None
    ) -> tuple[int, str, str]:
        """运行命令，支持取消: 使用 Popen + 轮询, 每 100ms 检查 _cancel_requested"""
        proc = subprocess.Popen(
            cmd, cwd=cwd, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,  # stderr 合并到 stdout 防管道死锁
            text=True, encoding="utf-8", errors="replace",
        )
        self._proc = proc

        while proc.poll() is None:
            if self._cancel_requested:
                proc.terminate()
                self._emit("[CANCEL] 用户取消了构建")
                self._proc = None
                return (-1, "", "Cancelled by user")
            time.sleep(0.1)

        self._proc = None
        stdout, stderr = proc.communicate()
        return (proc.returncode, stdout or "", stderr or "")

    # ---- 主流程 ----
    def run(self) -> None:
        """在后台线程中执行完整构建流程"""
        start_time = time.time()
        warning_count = 0
        error_count = 0
        success = False

        try:
            proj_type = self._config.get("project", "project_type", "")

            # ---- Step 1: 时间戳 ----
            if self._config.getboolean("message_h", "auto_timestamp", fallback=True):
                self.step_changed.emit("[1/3] 生成构建时间戳 (Begin.bat)")
                self._generate_timestamp()

            # ---- Keil 工程: UV4.exe 无头编译 ----
            if proj_type == "keil":
                if self._generate_only:
                    self._emit("[OK] Keil 工程无需生成 CMakeLists.txt")
                    success = True
                    return

                self.step_changed.emit("[2/3] Keil 编译中 (UV4.exe)")
                wc, ec = self._keil_build()
                warning_count += wc
                error_count += ec
                if ec > 0:
                    return

                if (self._config.getboolean("output", "generate_s19", fallback=True)
                        or self._config.getboolean("output", "merge_bootloader", fallback=True)):
                    self.step_changed.emit("[3/3] 生成烧录/升级文件 (Brun.bat)")
                    # Keil 产物目录从 .uvprojx 解析
                    keil_out_dir = self._config.get_keil_output_dir()
                    keil_hex = self._config.project_root / keil_out_dir / f"{self._config.project_name}.hex"
                    ok = self._post_build(keil_hex)
                    if not ok:
                        error_count += 1
                        return

                success = True
                return

            # ---- e2studio / generic: CMake + GCC ----
            # ---- Step 1: 时间戳 (done above) ----
            # ---- Step 2: 生成 CMakeLists.txt ----

            self.step_changed.emit("[2/5] 生成 CMake 构建文件 (gen_cmake.py)")
            ok = self._run_gen_cmake()
            if not ok:
                error_count += 1
                return

            if self._generate_only:
                self._emit("[OK] CMakeLists.txt 已生成, 跳过编译")
                success = True
                return

            # ---- Step 3: CMake 配置 ----
            self.step_changed.emit("[3/5] CMake 配置 (检测编译器/工具链)")
            ok = self._cmake_configure()
            if not ok:
                error_count += 1
                return

            # ---- Step 4: CMake 编译 ----
            self.step_changed.emit("[4/5] 编译中 (arm-none-eabi-gcc)")
            wc, ec = self._cmake_build()
            warning_count += wc
            error_count += ec
            if ec > 0:
                return

            # ---- Step 5: 后处理 ----
            if (self._config.getboolean("output", "generate_s19", fallback=True)
                    or self._config.getboolean("output", "merge_bootloader", fallback=True)):
                self.step_changed.emit("[5/5] 生成烧录/升级文件 (Brun.bat)")
                # CMake project() 将 () 替换为 _, 生成物用 safe_name
                safe_name = re.sub(r"[()]", "_", self._config.project_name).strip("_")
                cmake_hex = (self._config.project_root
                             / self._config.get("build", "build_dir", "Build_Tool/build")
                             / f"{safe_name}.hex")
                ok = self._post_build(cmake_hex)
                if not ok:
                    error_count += 1
                    return

            success = True

        except Exception as e:
            self._emit(f"[ERROR] 构建异常: {e}")
            self._emit(f"[TRACE] {traceback.format_exc()}")
            error_count += 1

        finally:
            elapsed = time.time() - start_time
            self.build_finished.emit(success, warning_count, error_count, elapsed)

    # ---- Step 1: Timestamp ----
    def _generate_timestamp(self) -> None:
        """生成时间戳到 Message.h (原 Begin.bat 功能)"""
        msg_dir = self._config.get("message_h", "message_h_dir", _TOOL)
        msg_path = self._config.project_root / msg_dir / "Message.h"

        now = datetime.now()
        unix_minutes = int(now.timestamp() / 60)
        date_str = now.strftime("%Y/%m/%d %A Time: %H:%M:%S")

        content = f"/* {date_str} */\n#define _BUILD_MESSAGE_ \"{unix_minutes}\"\n"
        msg_path.write_text(content, encoding="utf-8")
        self._emit(f"[Begin.bat] 构建时间戳已写入 -> {msg_path.relative_to(self._config.project_root)}")
        self._emit(f"          版本号: {unix_minutes} (Unix 分钟)  日期: {date_str}")

    # ---- Step 2: gen_cmake.py ----
    def _run_gen_cmake(self) -> bool:
        """生成 CMakeLists.txt (直接调用 gen_cmake 函数, 兼容 PyInstaller 打包)"""
        try:
            from gen_cmake import parse_cproject, scan_sources, generate_cmake, get_project_name
            pr = self._config.project_root
            config = parse_cproject(pr)
            c_files, asm_files = scan_sources(pr)
            cmake_content = generate_cmake(pr, get_project_name(pr), config, c_files, asm_files)
            cmake_path = pr / _TOOL / "CMakeLists.txt"
            cmake_path.parent.mkdir(parents=True, exist_ok=True)
            cmake_path.write_text(cmake_content, encoding="utf-8")
            self._emit(f"  [OK] CMakeLists.txt 已生成 -> {cmake_path.relative_to(pr)}")
            return True
        except Exception as e:
            self._emit(f"  [stderr] {e}")
            self._emit("[ERROR] gen_cmake.py 解析工程配置失败, 请检查工程目录是否完整")
            return False

    # ---- Step 3: CMake Configure ----
    def _cmake_configure(self) -> bool:
        """运行 cmake 配置"""
        cmake_exe = self._config.get("toolchain", "cmake_exe", "cmake")
        build_dir = self._config.get("build", "build_dir", "Build_Tool/build")
        build_path = self._config.project_root / build_dir
        build_path.mkdir(parents=True, exist_ok=True)

        # 检测 CMakeCache 是否来自旧工程, 是则清理
        cache_file = build_path / "CMakeCache.txt"
        if cache_file.exists():
            cache_text = cache_file.read_text(encoding="utf-8", errors="replace")
            current_src = str(self._config.project_root).replace("\\", "/")
            if current_src not in cache_text:
                self._emit("检测到工程变更, 清理旧 CMake 缓存...")
                import shutil
                for f in build_path.glob("CMakeCache.txt"):
                    f.unlink()
                for d in build_path.glob("CMakeFiles"):
                    shutil.rmtree(d, ignore_errors=True)

        # 自动选择生成器
        generator = self._detect_generator()

        cmd = [
            cmake_exe,
            "-G", generator,
            "-S", str(self._config.project_root / _TOOL),
            "-B", str(build_path),
            "-DCMAKE_COLOR_DIAGNOSTICS=ON",
        ]
        self._emit_cmd(cmd)

        # 可取消执行: Popen + 轮询 _cancel_requested
        returncode, stdout, stderr = self._run_cancellable(
            cmd, cwd=str(self._config.project_root),
        )
        for line in (stdout + stderr).splitlines():
            if line.strip():
                self.log_line.emit(f"  {line}")

        if returncode != 0:
            self._emit("[ERROR] CMake 配置失败, 请检查工具链路径和 CMakeLists.txt")
            return False
        return True

    def _detect_generator(self) -> str:
        """检测可用的 CMake 生成器"""
        candidates = [
            ("MinGW Makefiles", "mingw32-make"),
            ("Unix Makefiles", "make"),
            ("Ninja", "ninja"),
        ]
        for gen, tool in candidates:
            try:
                result = subprocess.run(
                    ["where", tool] if sys.platform == "win32" else ["which", tool],
                    capture_output=True, text=True, timeout=3,
                )
                if result.returncode == 0 and result.stdout.strip():
                    return gen
            except Exception:
                pass
        return "Unix Makefiles"  # 最终回退

    # ---- Step 4: CMake Build ----
    def _cmake_build(self) -> tuple[int, int]:
        """运行 cmake --build (实时输出)"""
        cmake_exe = self._config.get("toolchain", "cmake_exe", "cmake")
        build_dir = self._config.get("build", "build_dir", "Build_Tool/build")
        build_path = self._config.project_root / build_dir

        cmd = [cmake_exe, "--build", str(build_path)]
        if self._clean_first:
            cmd.append("--clean-first")
        if self._verbose:
            cmd.append("--verbose")
        else:
            jobs = self._config.getint("build", "parallel_jobs", 0) or os.cpu_count() or 4
            cmd.extend(["-j", str(jobs)])

        self._emit_cmd(cmd)

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        proc = subprocess.Popen(
            cmd,
            cwd=str(self._config.project_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
        self._proc = proc

        warning_count = 0
        error_count = 0

        # 进度正则 / ANSI 转义码
        progress_re = re.compile(r"\[\s*(\d+)%\]")
        ansi_re = re.compile(r"\x1b\[[0-9;]*[mK]")

        # 批量发射缓冲 — 避免逐行高频发射导致 GUI 卡死
        log_buf: list[str] = []
        last_flush = time.time()

        assert proc.stdout is not None
        for line in proc.stdout:
            if self._cancel_requested:
                proc.terminate()
                self._emit("[CANCEL] 用户取消了构建")
                self._proc = None
                return warning_count, error_count + 1

            line_s = line.rstrip()
            log_buf.append(line_s)

            # 达到阈值时批量发送
            now = time.time()
            if len(log_buf) >= self._LOG_BATCH_SIZE or (now - last_flush) >= self._LOG_BATCH_INTERVAL:
                self.log_line.emit("\n".join(log_buf))
                log_buf.clear()
                last_flush = now

            # 解析进度和统计 (用去除 ANSI 码后的文本)
            line_clean = ansi_re.sub("", line_s)
            m = progress_re.search(line_clean)
            if m:
                pct = int(m.group(1))
                total_files = 64
                current = int(pct * total_files / 100)
                self.progress.emit(current, total_files, "")

            lower = line_clean.lower()
            if "warning:" in lower:
                warning_count += 1
            if "error:" in lower:
                error_count += 1

        # 刷新剩余缓冲
        if log_buf:
            self.log_line.emit("\n".join(log_buf))

        returncode = proc.wait()
        self._proc = None

        if returncode != 0:
            self._emit(f"[ERROR] 编译失败, 退出码: {returncode}, 详见上方错误信息")
            error_count += 1

        return warning_count, error_count

    # ---- Step 2(Keil): UV4.exe 无头编译 ----
    def _keil_build(self) -> tuple[int, int]:
        """使用 Keil UV4.exe 命令行编译, 返回 (warnings, errors)"""
        pr = self._config.project_root
        uv4 = self._config.get("toolchain", "keil_uv4_exe", "")
        if not uv4 or not os.path.isfile(uv4):
            self._emit("[ERROR] 未找到 Keil UV4.exe, 请在配置页设置工具链路径")
            return (0, 1)

        proj_file = self._config.get("project", "cproject_path", "")
        uvprojx = pr / proj_file if proj_file else None
        if not uvprojx or not uvprojx.exists():
            self._emit(f"[ERROR] 未找到 Keil 工程文件: {proj_file}")
            return (0, 1)

        # UV4 是 GUI 程序, stdout=PIPE 捕获不到, 用 -o 输出到文件再实时读取
        # 先删除旧日志, UV4 -o 是追加模式, 不清会导致日志累积
        log_file = pr / _TOOL / "build" / "_keil_build.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)
        if log_file.exists():
            log_file.unlink()
        rebuild = self._clean_first
        cmd = [uv4, "-b" if not rebuild else "-r", str(uvprojx), "-j0", "-o", str(log_file)]
        self._emit_cmd(cmd)
        self._emit("正在启动 Keil 编译器... (UV4.exe 初始化需要 2~4 秒)")

        proc = subprocess.Popen(cmd, cwd=str(pr))
        self._proc = proc

        # 等待日志文件出现后开始读取
        warning_count = 0
        error_count = 0
        # 编译器格式: file(line): error/warning:   链接器格式: file: Warning: LxxxxW:
        err_re = re.compile(r".+\(\d+\):\s*(error|warning):", re.IGNORECASE)
        linker_err_re = re.compile(r".+\.(?:axf|o|lib):\s*(error|warning):", re.IGNORECASE)
        pos = 0
        # 批量发射缓冲
        log_buf: list[str] = []
        last_flush = time.time()

        while proc.poll() is None:
            if self._cancel_requested:
                proc.terminate()
                self._emit("[CANCEL] 用户取消了构建")
                self._proc = None
                return (warning_count, error_count + 1)
            if log_file.exists():
                try:
                    with open(log_file, "r", encoding="gbk", errors="replace") as f:
                        f.seek(pos)
                        for line in f:
                            line_s = line.rstrip()
                            if line_s:
                                log_buf.append(line_s)
                                m = err_re.search(line_s) or linker_err_re.search(line_s)
                                if m:
                                    if m.group(1).lower() == "error":
                                        error_count += 1
                                    else:
                                        warning_count += 1
                        pos = f.tell()
                        # 批量发送
                        now = time.time()
                        if len(log_buf) >= self._LOG_BATCH_SIZE or (now - last_flush) >= self._LOG_BATCH_INTERVAL:
                            self.log_line.emit("\n".join(log_buf))
                            log_buf.clear()
                            last_flush = now
                except Exception:
                    pass
            time.sleep(0.1)  # 100ms 轮询 — 同时作为批量发送的间隔

        # 读取剩余日志并刷新缓冲
        if log_file.exists():
            try:
                with open(log_file, "r", encoding="gbk", errors="replace") as f:
                    f.seek(pos)
                    for line in f:
                        line_s = line.rstrip()
                        if line_s:
                            log_buf.append(line_s)
                            m = err_re.search(line_s) or linker_err_re.search(line_s)
                            if m:
                                if m.group(1).lower() == "error":
                                    error_count += 1
                                else:
                                    warning_count += 1
            except Exception:
                pass
        if log_buf:
            self.log_line.emit("\n".join(log_buf))

        returncode = proc.wait()
        self._proc = None

        # UV4 退出码: 0=成功无警告, 1=成功有警告, 2=错误, 3=致命错误
        if returncode >= 2:
            if error_count == 0:
                error_count += 1
            self._emit(f"[ERROR] Keil 编译失败, 退出码: {returncode}")
        elif returncode == 1 and warning_count == 0:
            # 链接器警告不在 .c 文件行中, err_re 可能没匹配到
            warning_count += 1
        return (warning_count, error_count)

    # ---- Step 3(Keil) / Step 5(CMake): Post-build ----
    def _post_build(self, hex_src: Path) -> bool:
        """生成 .s19 和合并 bootloader. hex_src 由调用方精确指定 (CMake 用 safe_name, Keil 用 Objects/)"""
        pr = self._config.project_root
        proj_name = self._config.project_name
        output_dir = self._config.get("output", "output_dir", "Output")
        if not hex_src.exists():
            self._emit(f"[WARN] 未找到编译产物 HEX 文件: {hex_src}")
            return False

        out = pr / output_dir
        out.mkdir(parents=True, exist_ok=True)

        srec_candidates = [
            tool_config.find_srec_cat(),  # 工具安装目录
        ]
        # 源码模式下回退到 Soft/ 目录
        if not tool_config.is_installed_mode():
            srec_candidates.extend([
                Path(_script_dir) / "srec_cat.exe",
                Path(_script_dir).parent / "srec_cat.exe",
                Path(_script_dir).parent / "Soft" / "srec_cat.exe",
            ])
        srec = None
        for c in srec_candidates:
            if c and c.exists():
                srec = c
                break
        if srec is None:
            self._emit(f"[ERROR] 未找到 srec_cat.exe, 已搜索: {[str(c) for c in srec_candidates]}")
            return False

        # Step 5a: 生成 .s19
        if self._config.getboolean("output", "generate_s19", fallback=True):
            s19_out = out / f"{proj_name}.s19"
            cmd_s19 = [str(srec), str(hex_src), "-Intel", "-o", str(s19_out), "-Motorola"]
            self._emit_cmd(cmd_s19)
            result = subprocess.run(cmd_s19, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode != 0:
                self._emit(f"[ERROR] srec_cat 生成 .s19 升级文件失败: {result.stderr}")
                return False
            self._emit(f"[Brun.bat] 升级文件 .s19 已生成 -> {s19_out.relative_to(pr)}")

        # Step 5b: 合并 bootloader
        if self._config.getboolean("output", "merge_bootloader", fallback=True):
            bl_path = self._config.get_path("bootloader", "bootloader_path")
            if bl_path.exists():
                hex_out = out / f"{proj_name}.hex"
                cmd_merge = [str(srec), str(bl_path), "-Intel", str(hex_src), "-Intel", "-o", str(hex_out), "-Intel"]
                self._emit_cmd(cmd_merge)
                result = subprocess.run(cmd_merge, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if result.returncode != 0:
                    self._emit(f"[ERROR] srec_cat 合并 bootloader 失败: {result.stderr}")
                    return False
                self._emit(f"[Brun.bat] 合并 Bootloader + 固件 .hex 已生成 -> {hex_out.relative_to(pr)}")
            else:
                self._emit(f"[WARN] 未找到 Bootloader 文件, 跳过合并: {bl_path}")

        return True

    # ---- 辅助 ----
    def _emit_cmd(self, cmd: list[str]) -> None:
        """输出执行的命令到日志"""
        self.log_line.emit(f"[CMD] {' '.join(cmd)}")
