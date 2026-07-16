#!/usr/bin/env python
"""
config_manager.py -- config.ini 读写模块

单例 ConfigManager 类, 供 GUI 和 gen_cmake.py 共用.
自动检测工具链/工程根/main.h位置, 首次运行生成 config.ini.
"""

from __future__ import annotations

import configparser
import os
import re
import shutil
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import tool_config

# 工程内工具目录名 — 从 tool_config 单一真相来源导入
_PROJECT_TOOL_DIR = tool_config.PROJECT_TOOL_DIR

# ============================================================
# 工具链候选路径
# ============================================================

ARM_GCC_CANDIDATES = [
    "C:/Program Files (x86)/Arm GNU Toolchain arm-none-eabi/14.2 rel1/bin",
    "C:/Program Files (x86)/Arm GNU Toolchain arm-none-eabi/13.3 rel1/bin",
    "C:/Program Files (x86)/GNU Arm Embedded Toolchain/10 2021.10/bin",
    "C:/Program Files (x86)/GNU Tools Arm Embedded/9 2019-q4-major/bin",
]

CMAKE_CANDIDATES = [
    "C:/Program Files/CMake/bin/cmake.exe",
    "C:/Program Files (x86)/CMake/bin/cmake.exe",
]

MAKE_CANDIDATES = [
    "C:/MinGW/mingw64/bin/mingw32-make.exe",
    "C:/MinGW/bin/mingw32-make.exe",
    "C:/msys64/usr/bin/make.exe",
    "C:/msys64/mingw64/bin/mingw32-make.exe",
]


# ============================================================
# 工具函数
# ============================================================

def _which(name: str) -> str | None:
    """跨平台 which — 在 PATH 中查找可执行文件"""
    if sys.platform == "win32":
        cmd = ["where", name]
    else:
        cmd = ["which", name]
    try:
        import subprocess
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        if result.returncode == 0:
            return result.stdout.strip().split("\n")[0].strip()
    except Exception:
        pass
    return None


def _find_exe(name: str, candidates: list[str]) -> str:
    """查找可执行文件: 先搜 PATH, 再搜候选目录"""
    found = _which(name)
    if found:
        return found
    for c in candidates:
        if os.path.isfile(c):
            return c
    return name  # 回退到名字本身


def _find_dir(name: str, candidates: list[str]) -> str:
    """查找目录 (工具链 bin 目录)"""
    found = _which(name)
    if found:
        return str(Path(found).parent)
    for c in candidates:
        exe = Path(c) / (name + ".exe")
        if exe.is_file():
            return c
    return candidates[0] if candidates else ""


def _find_keil_uv4() -> str:
    """查找 Keil UV4.exe: 先搜 PATH, 再搜候选目录"""
    found = _which("UV4.exe")
    if found:
        return found
    for candidate in [
        "C:/Keil_v5/UV4/UV4.exe",
        "C:/Keil/UV4/UV4.exe",
        os.environ.get("LOCALAPPDATA", "C:/Users/L/AppData/Local") + "/Keil_v5/UV4/UV4.exe",
    ]:
        if os.path.isfile(candidate):
            return candidate
    return ""


# ============================================================
# ConfigManager
# ============================================================

class ConfigManager:
    """config.ini 管理器 (单例模式, 供 GUI 和 gen_cmake.py 共用)"""

    _instance: ConfigManager | None = None

    DEFAULTS: dict[str, dict[str, str]] = {
        "project": {
            "project_root": "",
            "project_name": "",
            "project_type": "",
            "cproject_path": ".cproject",
            "source_dirs": "",
            "linker_script": "",
        },
        "build": {
            "build_type": "Debug",
            "build_dir": "Build_Tool/build",
            "parallel_jobs": "0",
            "clean_first": "false",
            "verbose": "false",
        },
        "output": {
            "output_dir": "Output",
            "generate_s19": "true",
            "merge_bootloader": "true",
        },
        "message_h": {
            "message_h_dir": _PROJECT_TOOL_DIR,
            "auto_timestamp": "true",
        },
        "bootloader": {
            "bootloader_path": "",
        },
        "toolchain": {
            "arm_gcc_dir": "",
            "cmake_exe": "",
            "make_exe": "",
            "keil_uv4_exe": "",
        },
    }

    _singleton_lock = threading.Lock()

    # ---- 构造 ----
    @classmethod
    def reset_singleton(cls) -> None:
        """重置单例实例 — 线程安全，供 init_project 等需要重建 ConfigManager 的场景调用"""
        with cls._singleton_lock:
            cls._instance = None

    def __new__(cls, *args: Any, **kwargs: Any) -> ConfigManager:
        with cls._singleton_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
        return cls._instance

    def __init__(self, project_root: str | Path | None = None):
        if self._initialized:
            return
        self._initialized = True

        self._config = configparser.ConfigParser()
        self._lock = threading.Lock()  # 保护 ConfigParser 读写操作的线程锁

        # 确定工程根
        if project_root:
            self._project_root = Path(project_root).resolve()
        else:
            self._project_root = self._detect_project_root()

        # config.ini 始终存储在工程本地的 Build_Tool/ 目录下
        self._config_path = self._project_root / _PROJECT_TOOL_DIR / "config.ini"

        # 检测是否误将工具安装目录当作工程根 (GUI 从开始菜单启动等场景)
        self._is_fallback_root = self._detect_is_fallback_root()

        if self._config_path.exists():
            self.load()
        elif not self._is_fallback_root:
            self._auto_detect_and_save()
        else:
            # 未找到工程, 仅加载默认值不写磁盘 (避免 PermissionError)
            self._set_defaults()

    # ---- 工程根检测 ----
    def _detect_project_root(self) -> Path:
        """从当前工作目录向上搜索含 .cproject 或 .uvprojx 的目录"""
        markers = [".cproject", "*.uvprojx", "*.uvproj"]
        for parent in [Path.cwd()] + list(Path.cwd().parents):
            for marker in markers:
                if list(parent.glob(marker)):
                    return parent
        return Path.cwd()

    def _detect_is_fallback_root(self) -> bool:
        """检测 project_root 是否为回退结果 (未找到真实工程时的兜底值)

        当 CWD 就是工具安装目录且无 .cproject/.uvprojx 时,
        _detect_project_root 会返回安装目录本身 — 此路径不可写入。
        """
        install_dir = tool_config.get_tool_install_dir()
        resolved_root = self._project_root.resolve()
        resolved_install = install_dir.resolve()
        if resolved_root == resolved_install or str(resolved_root).startswith(str(resolved_install) + "\\") or str(resolved_root).startswith(str(resolved_install) + "/"):
            # 检查是否有真正的工程文件
            for marker in [".cproject", "*.uvprojx", "*.uvproj"]:
                if list(resolved_root.glob(marker)):
                    return False  # 有工程文件, 是真正的工程
            return True  # 无工程文件, 是回退结果
        return False

    # ---- 自动检测 ----
    def reparse_project(self) -> None:
        """重新解析当前工程: 类型/源文件目录/链接脚本/工程名"""
        pr = self._project_root
        # 仅当已配置的工程文件路径无效时才回退为默认值
        current_cp = self.get("project", "cproject_path", "")
        if not current_cp or not (pr / current_cp).exists():
            self.set("project", "cproject_path", ".cproject")
        self.set("project", "linker_script", "")
        proj_type, source_dirs = self._detect_project_type()
        linker_script = self._detect_linker_script()
        proj_name = self._detect_project_name()
        msg_dir = self._detect_message_h_dir()
        bl_path = self._detect_bootloader()

        self.set("project", "project_root", str(pr))
        self.set("project", "project_name", proj_name)
        self.set("project", "project_type", proj_type)
        self.set("project", "source_dirs", source_dirs)
        if linker_script:
            self.set("project", "linker_script", linker_script)
        self.set("message_h", "message_h_dir", msg_dir)
        if bl_path:
            current = self.get("bootloader", "bootloader_path")
            if not current or not (self._project_root / current).exists():
                self.set("bootloader", "bootloader_path", bl_path)

    def _auto_detect_and_save(self) -> None:
        """首次运行: 自动检测所有路径并保存 config.ini
        工具链检测使用并行线程, 4 个 where 调用同时进行 (2~8s → ~2s)"""
        # 设置节 + 工程解析 (必须先于工具链检测, 确定 project_type)
        self._set_defaults()
        self.reparse_project()

        # 并行检测 4 个工具链 (where 调用各自阻塞 0.5~2s, 并行后只等最慢的)
        results: dict[str, str] = {}
        proj_type = self.get("project", "project_type", "")
        # Keil 工程不需 arm-gcc/cmake/make, 跳过以减少无意义等待
        tasks = {}
        with ThreadPoolExecutor(max_workers=4) as executor:
            tasks[executor.submit(_find_keil_uv4)] = "keil_uv4"
            if proj_type != "keil":
                tasks[executor.submit(_find_dir, "arm-none-eabi-gcc", ARM_GCC_CANDIDATES)] = "arm_gcc"
                tasks[executor.submit(_find_exe, "cmake", CMAKE_CANDIDATES)] = "cmake"
                tasks[executor.submit(_find_exe, "mingw32-make", MAKE_CANDIDATES)] = "make"

            for future in as_completed(tasks):
                key = tasks[future]
                try:
                    results[key] = future.result(timeout=10)
                except Exception:
                    results[key] = ""

        # 填充默认值 (未检测的键)
        results.setdefault("arm_gcc", "")
        results.setdefault("cmake", "")
        results.setdefault("make", "")

        self.set("toolchain", "arm_gcc_dir", results["arm_gcc"])
        self.set("toolchain", "cmake_exe", results["cmake"])
        self.set("toolchain", "make_exe", results["make"])
        self.set("toolchain", "keil_uv4_exe", results["keil_uv4"])

        self.save()

    def _detect_project_type(self) -> tuple[str, str]:
        """自动检测工程类型并返回 (type, source_dirs)
        优先使用已配置的 cproject_path, 仅在其无效时自动扫描。
        """
        pr = self._project_root

        # 优先使用已配置且存在的工程文件路径 (支持多工程手动选择)
        configured = self.get("project", "cproject_path", "")
        if configured and configured != ".cproject":
            configured_path = pr / configured
            if configured_path.exists():
                suffix = configured_path.suffix.lower()
                if suffix in (".uvprojx", ".uvproj"):
                    src = self._parse_keil_source_dirs(configured_path)
                    return ("keil", src)
                elif suffix == ".cproject":
                    if configured_path.parent != pr:
                        rel = str(configured_path.relative_to(pr)).replace("\\", "/")
                        self.set("project", "cproject_path", rel)
                    src = self._parse_e2_source_dirs(configured_path)
                    return ("e2studio", src)

        # 回退: 自动扫描工程文件
        # e2 studio: 先在根目录找, 再递归搜索一级子目录
        found_cproject: Path | None = pr / ".cproject" if (pr / ".cproject").exists() else None
        if not found_cproject:
            for d in pr.iterdir():
                if d.is_dir() and not d.name.startswith(".") and d.name not in (
                    "Debug", "Release", "Output", "build", "Build_Tool",
                ):
                    candidate = d / ".cproject"
                    if candidate.exists():
                        found_cproject = candidate
                        break
        if found_cproject:
            if found_cproject.parent != pr:
                rel = str(found_cproject.relative_to(pr)).replace("\\", "/")
                self.set("project", "cproject_path", rel)
            src = self._parse_e2_source_dirs(found_cproject)
            return ("e2studio", src)
        # Keil
        keil_files = list(pr.glob("*.uvprojx")) + list(pr.glob("*.uvproj"))
        if keil_files:
            # 保存 Keil 工程文件路径
            keil_path = keil_files[0]
            try:
                rel = str(keil_path.relative_to(pr)).replace("\\", "/")
                self.set("project", "cproject_path", rel)
            except ValueError:
                self.set("project", "cproject_path", str(keil_path).replace("\\", "/"))
            src = self._parse_keil_source_dirs(keil_path)
            return ("keil", src)
        # Generic: 扫描工程根下含 .c 文件的目录作为源码目录
        generic_dirs: list[str] = []
        for d in sorted(pr.iterdir()):
            if d.is_dir() and not d.name.startswith(".") and d.name not in (
                "Debug", "Release", "Output", "build", "Build_Tool",
            ):
                if list(d.rglob("*.c")):
                    generic_dirs.append(d.name)
        return ("generic", ",".join(generic_dirs) if generic_dirs else "")

    def _parse_e2_source_dirs(self, cproject_path: Path) -> str:
        """从 .cproject XML 解析 <sourceEntries> 获取源码目录"""
        root = self._project_root  # 已知的工程根目录

        try:
            import xml.etree.ElementTree as ET
            tree = ET.parse(str(cproject_path))
            dirs: list[str] = []
            for elem in tree.iter():
                if elem.tag.endswith("sourceEntries"):
                    for entry in elem.findall("entry"):
                        name = entry.get("name", "")
                        if name and name not in dirs:
                            dirs.append(name)
            if dirs:
                existing = [d for d in dirs if (root / d).is_dir()]
                if existing:
                    return ",".join(existing)
        except Exception as e:
            print(f"[ConfigManager] 警告: .cproject XML 解析失败 ({e}), 回退到常见目录扫描", file=sys.stderr)

        # 回退: 扫描工程根下含 .c/.h 文件的目录
        common: list[str] = []
        for d in sorted(root.iterdir()):
            if d.is_dir() and not d.name.startswith(".") and d.name not in (
                "Debug", "Release", "Output", "build", "Build_Tool",
            ):
                if list(d.rglob("*.c")) or list(d.rglob("*.h")):
                    common.append(d.name)
        return ",".join(common) if common else ""

    @staticmethod
    def _parse_keil_source_dirs(uvprojx_path: Path) -> str:
        """从 Keil .uvprojx XML 解析源文件目录"""
        try:
            import xml.etree.ElementTree as ET
            tree = ET.parse(str(uvprojx_path))
            dirs: set[str] = set()
            for elem in tree.iter():
                if "FilePath" in (elem.tag or ""):
                    path = elem.text or ""
                    parent = str(Path(path).parent) if path else ""
                    if parent and parent != ".":
                        dirs.add(parent.split("/")[0] if "/" in parent else parent)
            if dirs:
                return ",".join(sorted(dirs))
        except Exception as e:
            print(f"[ConfigManager] 警告: .uvprojx XML 解析失败 ({e})", file=sys.stderr)
        return ""

    def _detect_linker_script(self) -> str:
        """自动扫描 script/ 目录找 .ld 文件"""
        script_dir = self._project_root / "script"
        if script_dir.is_dir():
            ld_files = list(script_dir.glob("*.ld"))
            if ld_files:
                return f"script/{ld_files[0].name}"
        return ""

    def _detect_project_name(self) -> str:
        """从 .project / 已配置的 .uvprojx 或目录名获取工程名"""
        # e2 studio: .project
        project_file = self._project_root / ".project"
        if project_file.exists():
            try:
                import xml.etree.ElementTree as ET
                tree = ET.parse(str(project_file))
                name_el = tree.find("name")
                if name_el is not None and name_el.text:
                    return name_el.text.strip()
            except Exception:
                pass
        # 优先使用已配置的工程文件 (支持多工程手动选择)
        configured = self.get("project", "cproject_path", "")
        if configured:
            configured_path = self._project_root / configured
            if configured_path.exists() and configured_path.suffix.lower() in (".uvprojx", ".uvproj"):
                try:
                    import xml.etree.ElementTree as ET
                    tree = ET.parse(str(configured_path))
                    target_el = tree.find(".//TargetName")
                    if target_el is not None and target_el.text:
                        return target_el.text.strip()
                except Exception:
                    pass
        # 回退: glob 第一个 Keil 工程文件
        for keil_file in list(self._project_root.glob("*.uvprojx")) + list(self._project_root.glob("*.uvproj")):
            try:
                import xml.etree.ElementTree as ET
                tree = ET.parse(str(keil_file))
                target_el = tree.find(".//TargetName")
                if target_el is not None and target_el.text:
                    return target_el.text.strip()
            except Exception:
                pass
        return self._project_root.name

    def _detect_message_h_dir(self) -> str:
        """Message.h 统一放在工程内的 Build_Tool/ 目录下，由 CMake include 路径包含"""
        return _PROJECT_TOOL_DIR

    def _detect_bootloader(self) -> str:
        """在工程本地 Build_Tool/ 目录查找 bootloader hex 文件 (大小写不敏感)"""
        bt_dir = self._project_root / _PROJECT_TOOL_DIR
        if bt_dir.exists():
            for f in sorted(bt_dir.glob("*.hex")):
                if "bootloader" in f.stem.lower():
                    return f"{_PROJECT_TOOL_DIR}/{f.name}"
        return ""

    def _set_defaults(self) -> None:
        """填充默认节和键值"""
        for section, items in self.DEFAULTS.items():
            if not self._config.has_section(section):
                self._config.add_section(section)
            for key, val in items.items():
                if not self._config.has_option(section, key):
                    self._config.set(section, key, val)

    # ---- 读写接口 ----
    def load(self) -> None:
        """从 config.ini 加载，并校验工程路径是否与当前环境匹配"""
        self._config.read(str(self._config_path), encoding="utf-8")
        self._set_defaults()

        # 检测工程是否迁移: 比较存储的 project_root 与实际检测的路径
        stored_root = self.get("project", "project_root", "")
        current_root = str(self._project_root).replace("\\", "/")
        stored_normalized = stored_root.replace("\\", "/")

        # 检查关键工程文件是否存在于当前目录
        cproject_rel = self.get("project", "cproject_path", ".cproject")
        cproject_ok = (self._project_root / cproject_rel).exists()
        linker_ok = True
        ls = self.get("project", "linker_script", "")
        if ls:
            linker_ok = (self._project_root / ls).is_file()

        # 根目录变化 或 工程文件缺失 → 重新解析
        if stored_normalized != current_root or not cproject_ok or not linker_ok:
            if stored_normalized != current_root:
                print(f"[ConfigManager] 工程根目录已变更: {stored_root} → {self._project_root}", file=sys.stderr)
            if not cproject_ok:
                print(f"[ConfigManager] 工程文件不存在: {cproject_rel}, 重新扫描", file=sys.stderr)
            if not linker_ok and ls:
                print(f"[ConfigManager] 链接脚本不存在: {ls}, 重新扫描", file=sys.stderr)
            self.reparse_project()
            self.save()

    def save(self) -> None:
        """保存到 config.ini (UTF-8, 带注释, 原子写入: 先写临时文件再替换)"""
        # 构建文件内容
        lines: list[str] = []
        lines.append("# Build_Tool Configuration")
        lines.append(f"# Auto-generated: {__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")

        # 节注释
        section_comments: dict[str, str] = {
            "project":    "# === Project Settings ===",
            "build":      "# === Build Settings ===",
            "output":     "# === Output Settings ===",
            "message_h":  "# === Message.h Settings ===",
            "bootloader": "# === Bootloader Settings ===",
            "toolchain":  "# === Toolchain Settings (auto-detected) ===",
        }

        with self._lock:
            for section in self._config.sections():
                if section in section_comments:
                    lines.append(section_comments[section])
                lines.append(f"[{section}]")
                for key, val in self._config.items(section):
                    lines.append(f"{key} = {val}")
                lines.append("")

        # 原子写入: 先写临时文件, 再 os.replace (Windows 也支持原子替换)
        content = "\n".join(lines)
        # 确保配置文件所在目录存在 (可能尚未创建)
        try:
            self._config_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self._config_path.with_suffix(".ini.tmp")
            tmp_path.write_text(content, encoding="utf-8")
            os.replace(str(tmp_path), str(self._config_path))
        except PermissionError:
            if not tool_config.is_installed_mode():
                raise
            # 安装模式下写入安装目录无权限 → 记录警告后继续 (GUI 启动等场景)
            print(f"[ConfigManager] 警告: 无法写入配置文件 (权限不足): {self._config_path}", file=sys.stderr)
            print(f"[ConfigManager]       请确保在有效的工程目录下运行工具", file=sys.stderr)

    def get(self, section: str, key: str, fallback: str = "") -> str:
        """获取配置值 (线程安全)"""
        with self._lock:
            return self._config.get(section, key, fallback=fallback)

    def getboolean(self, section: str, key: str, fallback: bool = False) -> bool:
        """获取布尔配置值 (线程安全)"""
        with self._lock:
            return self._config.getboolean(section, key, fallback=fallback)

    def getint(self, section: str, key: str, fallback: int = 0) -> int:
        """获取整数配置值 (线程安全)"""
        with self._lock:
            return self._config.getint(section, key, fallback=fallback)

    def set(self, section: str, key: str, value: str) -> None:
        """设置配置值 (线程安全)"""
        with self._lock:
            if not self._config.has_section(section):
                self._config.add_section(section)
            self._config.set(section, key, value)

    def get_path(self, section: str, key: str, relative_to_project: bool = True) -> Path:
        """获取路径值, 相对路径解析为绝对. 空值返回非存在路径使 exists() 返回 False"""
        value = self.get(section, key)
        if not value.strip():
            return Path("__NONEXISTENT__")  # 确保 exists() 返回 False
        p = Path(value)
        if not p.is_absolute() and relative_to_project:
            return (self._project_root / p).resolve()
        return Path(str(p).replace("\\", "/"))

    def get_keil_output_dir(self) -> str:
        """从已配置的 .uvprojx 解析 <OutputDirectory>，默认 'Objects'"""
        configured = self.get("project", "cproject_path", "")
        if configured:
            uvprojx = self._project_root / configured
            if uvprojx.exists() and uvprojx.suffix.lower() in (".uvprojx", ".uvproj"):
                try:
                    import xml.etree.ElementTree as ET
                    tree = ET.parse(str(uvprojx))
                    for elem in tree.iter():
                        if elem.tag == "OutputDirectory":
                            od = (elem.text or "").strip()
                            if od.startswith(".\\"):
                                od = od[2:]
                            return od if od else "Objects"
                except Exception:
                    pass
        return "Objects"

    def set_project_root(self, path: Path) -> None:
        """线程安全地设置工程根目录"""
        with self._lock:
            self._project_root = path

    # ---- 属性 ----
    @property
    def project_root(self) -> Path:
        return self._project_root

    @property
    def project_name(self) -> str:
        return self.get("project", "project_name", self._project_root.name)

    @property
    def build_dir(self) -> str:
        return self.get("build", "build_dir", "Build_Tool/build")

    @property
    def build_type(self) -> str:
        return self.get("build", "build_type", "Debug")

    @property
    def parallel_jobs(self) -> int:
        return self.getint("build", "parallel_jobs", 0)

    @property
    def output_dir(self) -> str:
        return self.get("output", "output_dir", "Output")

    @property
    def message_h_dir(self) -> str:
        return self.get("message_h", "message_h_dir", "Build_Tool")

    @property
    def config_path(self) -> Path:
        return self._config_path


# ============================================================
# 便捷函数 (供 gen_cmake.py 导入)
# ============================================================

_config_instance: ConfigManager | None = None


def get_config(project_root: str | Path | None = None) -> ConfigManager:
    """获取 ConfigManager 单例"""
    global _config_instance
    if _config_instance is None:
        _config_instance = ConfigManager(project_root)
    return _config_instance


def reset_config() -> None:
    """重置模块级单例引用 — 供 init_project 在重建 ConfigManager 前调用"""
    global _config_instance
    ConfigManager.reset_singleton()
    _config_instance = None


def ensure_config(project_root: Path) -> ConfigManager:
    """确保 config.ini 存在并返回 ConfigManager"""
    global _config_instance
    _config_instance = ConfigManager(project_root)
    return _config_instance
