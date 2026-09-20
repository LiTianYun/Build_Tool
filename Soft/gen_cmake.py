#!/usr/bin/env python
"""
RA BMU CMake 构建工具
======================
从 .cproject 提取构建配置, 自动扫描源文件, 生成 CMakeLists.txt, 并提供一键编译.

功能:
  python gen_cmake.py              # 仅生成 CMakeLists.txt
  python gen_cmake.py --build      # 生成 + 编译
  python gen_cmake.py --clean      # 清理后重编
  python gen_cmake.py --verbose    # 详细输出
  python gen_cmake.py --dry-run    # 预览不写入文件
  python gen_cmake.py -p <路径>    # 指定工程路径

工作原理:
  1. 解析 .cproject XML -> 提取编译选项 / 头文件路径 / 链接脚本
  2. 扫描 ra/ ra_gen/ src/ user/ -> 自动发现源文件
  3. 生成 CMakeLists.txt (使用 CONFIGURE_DEPENDS 自动感知文件增减)
  4. 调用 cmake --build 编译

依赖: Python 3.7+, CMake 3.12+, arm-none-eabi-gcc (PATH)
"""

import os
import sys

# 修复 Windows GBK 终端 Unicode 输出问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import re
import xml.etree.ElementTree as ET
import subprocess
import argparse
from pathlib import Path
from datetime import datetime
import tool_config  # PROJECT_TOOL_DIR

# 工程内工具目录名 — 从 tool_config 单一真相来源导入
_TOOL = tool_config.PROJECT_TOOL_DIR

# 读取 config.ini (可选, 不存在则使用默认值) — 延迟加载, 避免 import 时写磁盘
_config = None
_HAS_CONFIG = False

def _lazy_config():
    """延迟加载 ConfigManager 单例，避免 import gen_cmake 时触发配置自动检测和写磁盘"""
    global _config, _HAS_CONFIG
    if not _HAS_CONFIG:
        try:
            from config_manager import get_config
            _config = get_config()
            _HAS_CONFIG = True
        except Exception:
            _config = None
            _HAS_CONFIG = True  # 标记已尝试，不再重试
    return _config


# ============================================================
# 配置常量
# ============================================================

# 需要扫描源码的目录 (相对于工程根)
def _get_source_dirs() -> list[str]:
    """从 config.ini 读取源码目录，若无配置则返回空列表"""
    cfg = _lazy_config()
    if cfg:
        val = cfg.get("project", "source_dirs", "")
        if val:
            return [d.strip() for d in val.split(",") if d.strip()]
    return []

# 排除的文件/目录模式 (Debug, Output, build 等)
EXCLUDE_PATTERNS = [
    r"(^|[/\\])Debug[/\\]",
    r"(^|[/\\])Output[/\\]",
    r"(^|[/\\])build[/\\]",
    r"(^|[/\\])\.e2studio[/\\]",
    r"(^|[/\\])\.git[/\\]",
]

# 可能的 CMake 安装路径 (Windows)
CMAKE_CANDIDATES_WIN = [
    "C:/Program Files/CMake/bin/cmake.exe",
    "C:/Program Files (x86)/CMake/bin/cmake.exe",
]

# CMake 生成器优先级 (Windows) — 按可用性依次尝试
CMAKE_GENERATORS = [
    ("MinGW Makefiles", "mingw32-make"),
    ("Unix Makefiles", "make"),
    ("Ninja", "ninja"),
]

# 可能的 ARM GCC 安装路径 (Windows)
ARM_GCC_CANDIDATES_WIN = [
    "C:/Program Files (x86)/Arm GNU Toolchain arm-none-eabi/14.2 rel1/bin",
    "C:/Program Files (x86)/GNU Arm Embedded Toolchain/10 2021.10/bin",
    "C:/Program Files (x86)/GNU Tools Arm Embedded/9 2019-q4-major/bin",
]


# ============================================================
# 工具函数
# ============================================================

def find_cmake() -> str:
    """查找 cmake 可执行文件, 优先使用 PATH 中的, 否则搜索已知路径"""
    # 先尝试 PATH
    result = shutil_which("cmake")
    if result:
        return result

    # 搜索已知路径
    for candidate in CMAKE_CANDIDATES_WIN:
        exe = Path(candidate)
        if exe.is_file():
            return str(exe)

    return "cmake"  # 实在找不到, 回退到 PATH 名称 (让 subprocess 报错)


def shutil_which(name: str) -> str | None:
    """跨平台 which"""
    if sys.platform == "win32":
        # Windows: 用 where 命令
        try:
            result = subprocess.run(
                ["where", name], capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                path = result.stdout.strip().split("\n")[0].strip()
                return path
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            pass
    else:
        try:
            result = subprocess.run(
                ["which", name], capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            pass
    return None


def get_project_root() -> Path:
    """查找工程根目录

    优先级:
      1. config.ini 中记录的 project_root
      2. 向上查找含 .cproject 或 E2Studio_Prj/.cproject 的目录
      3. 向上查找含 user/ 和 ra/ 的目录 (纯 CMake 工程)
      4. 脚本自身所在目录的祖父目录 (Build_Tool/../)
    """
    # 优先从 config.ini 读取
    cfg = _lazy_config()
    if cfg:
        configured = cfg.get("project", "project_root", "")
        if configured and Path(configured).is_dir():
            return Path(configured)

    def _is_ra_project(p: Path) -> bool:
        if (p / ".cproject").exists():
            return True
        # 搜索子目录 (如 E2Studio_Prj/)
        for d in p.iterdir():
            if d.is_dir() and not d.name.startswith("."):
                if (d / ".cproject").exists():
                    return True
        return False

    current = Path.cwd()
    for parent in [current] + list(current.parents):
        if _is_ra_project(parent):
            return parent

    script_dir = Path(__file__).resolve().parent          # Soft/
    tool_dir = script_dir.parent                          # Build_Tool/
    candidate = tool_dir.parent                           # 工程根
    if _is_ra_project(candidate):
        return candidate
    if _is_ra_project(current):
        return current
    raise FileNotFoundError("未找到 RA 工程目录 (缺少 .cproject / E2Studio_Prj/.cproject / user+ra). 请用 -p 指定")


def get_project_name(project_root: Path) -> str:
    """获取工程名: 先尝试 .project 的 <name>, 否则用目录名"""
    project_file = project_root / ".project"
    if project_file.exists():
        try:
            tree = ET.parse(str(project_file))
            name_el = tree.find("name")
            if name_el is not None and name_el.text:
                return name_el.text.strip()
        except Exception:
            pass
    return project_root.name


def safe_project_name(project_name: str) -> str:
    """把工程名净化成合法的 CMake 目标名 (空格/括号等 -> _).

    CMake 的 project()/add_executable() 名称不能含空格: 一旦含空格,
    它后面的词会被当作语言名解析. 例如工程名 "RA_BMU-L300816 V1.0.0"
    生成的 `project(RA_BMU-L300816 V1.0.0 LANGUAGES C ASM)` 会让 CMake 把
    "V1.0.0" 当成一门语言, 报错:
      Could not find cmake module file: CMakeDetermineV1.0.0Compiler.cmake

    所有需要按目标名定位产物 (hex/elf/s19) 的地方都必须调用本函数,
    保证与 CMake 实际生成的文件名一致.
    """
    return re.sub(r"[^A-Za-z0-9_.+-]", "_", project_name).strip("_") or "project"


def _quote_linker_flag_path(path: str) -> str:
    r"""在生成的 CMakeLists.txt 里给链接器参数中的路径加引号 (输出 \").

    CMAKE_EXE_LINKER_FLAGS 是整串文本, CMake 不会逐参数转义它: 工程路径含空格
    (如 "BMU-L300816 V1.0.0") 时, -T/-L 的路径会在空格处被拆成两个参数,
    链接报错 "cannot open linker script file C:/.../BMU-L300816: Invalid argument".
    """
    return '\\"' + path + '\\"'


def _find_arm_ewl_dir() -> str | None:
    """自动查找 S32DS ARM EWL 目录 (${ARM_EWL_DIR})"""
    candidates = [
        "C:/NXP/S32DS_ARM_v2.0/S32DS/arm_ewl2",
        "C:/NXP/S32DS_ARM_v2.2/S32DS/arm_ewl2",
        "C:/NXP/S32DS.3.4/S32DS/arm_ewl2",
        "C:/NXP/S32DS.3.5/S32DS/arm_ewl2",
    ]
    for c in candidates:
        if Path(c).is_dir():
            return c
    # 扫描 C:/NXP/ 下的 EWL 目录
    nxp = Path("C:/NXP")
    if nxp.is_dir():
        try:
            for d in nxp.iterdir():
                if d.is_dir():
                    ewl = d / "S32DS" / "arm_ewl2"
                    if ewl.is_dir():
                        return str(ewl)
        except Exception:
            pass
    return None


def resolve_eclipse_var(value: str, project_root: Path) -> str:
    """解析 e2 studio / S32DS Eclipse 变量, 返回绝对路径

    常见 Eclipse 变量:
      "${workspace_loc:/${ProjName}/path/to/dir}"
      "${ProjDirPath}/path/to/dir"
      "${ARM_EWL_DIR}/EWL_C/include"  (S32DS 特有)
      "fsp.ld"  (链接脚本, 配合 -L 搜索路径)
    """
    v = value.strip().strip('"')

    # 步骤 0: 替换 Eclipse 内置变量
    v = v.replace("${ProjDirPath}", str(project_root))
    if "${ARM_EWL_DIR}" in v:
        ewl_dir = _find_arm_ewl_dir()
        if ewl_dir:
            v = v.replace("${ARM_EWL_DIR}", ewl_dir)

    # 步骤 1: 移除嵌套变量前缀 "${workspace_loc:/${ProjName}"
    #   注意: 内层 ${ProjName} 的闭合 } 紧跟在 ProjName 后面,
    #   /path 或 / 跟随其后, 最后外层的 } 闭合 workspace_loc
    v = re.sub(r'\$\{workspace_loc:/\$\{ProjName\}\}?/?', '', v)
    # 去除单层 } 残留
    v = re.sub(r'^[\}\\]*|[\}\\]*$', '', v)

    # 步骤 2: 处理单层变量 ${ProjName}/path
    v = re.sub(r'\$\{ProjName\}/?', '', v)

    v = v.strip().strip('"')

    # 已经是绝对路径 (如 C:\...)
    if re.match(r'^[A-Za-z]:[/\\]', v):
        return v

    # 相对于工程根目录解析
    # 注意: 去掉前导 / 或 \\, 否则 pathlib 会把它当作从根目录开始的绝对路径
    if v:
        v_clean = v.lstrip("/\\")
        resolved = (project_root / v_clean).resolve()
        return str(resolved)
    return str(project_root)


# ============================================================
# .cproject 解析
# ============================================================

def parse_cproject(project_root: Path) -> dict:
    """从 .cproject XML 提取构建配置 (路径通过 config.ini [project] cproject_path 配置)

    只提取 config.ini [build] build_type 对应的配置 (如 Debug/Release),
    避免 Debug_RAM 覆盖正确的链接脚本。
    """
    # 从 config.ini 读取 .cproject 路径
    cproject_rel = ".cproject"
    cfg = _lazy_config()
    if cfg:
        cproject_rel = cfg.get("project", "cproject_path", ".cproject")
    cproject_path = (project_root / cproject_rel).resolve()
    if not cproject_path.exists():
        raise FileNotFoundError(f".cproject 不存在: {cproject_path}")

    # 读取目标配置名 (默认 Debug)
    build_type = "Debug"
    if cfg:
        build_type = cfg.get("build", "build_type", "Debug")

    tree = ET.parse(str(cproject_path))
    root = tree.getroot()

    config = {
        "includes": [],
        "defines": [],
        "c_flags_extra": [],
        "linker_script": None,
        "linker_paths": [],
        "mcu": "cortex-m23",  # 默认 RA2L1
        "optimization": "-O2",
        "std": "c99",
    }

    # XPath 命名空间处理
    ns_pattern = re.compile(r"\{.*\}")

    def local_tag(elem):
        return ns_pattern.sub("", elem.tag)

    # 找到 build_type 匹配的 <configuration> 元素
    target_config_elem = None
    for cfg_elem in root.iter():
        if local_tag(cfg_elem) == "configuration":
            cfg_name = cfg_elem.get("name", "")
            if cfg_name == build_type:
                target_config_elem = cfg_elem
                break

    # 回退: 找第一个非 Debug_RAM 配置
    if target_config_elem is None:
        for cfg_elem in root.iter():
            if local_tag(cfg_elem) == "configuration":
                cfg_name = cfg_elem.get("name", "")
                if "ram" not in cfg_name.lower():
                    target_config_elem = cfg_elem
                    break

    # 最终回退: 遍历全部 (兼容旧行为)
    if target_config_elem is None:
        target_config_elem = root

    # 只遍历目标配置下的元素
    for elem in target_config_elem.iter():
        tag = local_tag(elem)
        opt_id = elem.get("id", "")

        # --- C 编译器 / 汇编器 include 路径 (RA e2 studio + S32K S32DS) ---
        if "include.paths" in opt_id:
            for lv in elem.findall("listOptionValue"):
                val = lv.get("value", "")
                if val:
                    abs_path = resolve_eclipse_var(val, project_root)
                    if abs_path not in config["includes"]:
                        config["includes"].append(abs_path)

        # --- C 编译器预定义宏 (RA e2 studio + S32K S32DS) ---
        elif "compiler.defs" in opt_id or "preprocessor.def" in opt_id:
            for lv in elem.findall("listOptionValue"):
                val = lv.get("value", "")
                if val and val not in config["defines"]:
                    config["defines"].append(val)

        # --- 链接脚本 (RA e2 studio + S32K S32DS) ---
        elif "scriptfile" in opt_id:
            for lv in elem.findall("listOptionValue"):
                val = lv.get("value", "")
                if val:
                    abs_path = resolve_eclipse_var(val, project_root)
                    config["linker_script"] = abs_path

        # --- 链接器库搜索路径 ---
        elif "c.linker.paths" in opt_id:
            for lv in elem.findall("listOptionValue"):
                val = lv.get("value", "")
                if val:
                    abs_path = resolve_eclipse_var(val, project_root)
                    if abs_path not in config["linker_paths"]:
                        config["linker_paths"].append(abs_path)

        # --- 优化级别 (RA e2 studio + S32K S32DS) ---
        elif "optimization.level" in opt_id and "assembler" not in opt_id:
            val = elem.get("value", "")
            level_map = {
                "level.more": "-O2",
                "level.size": "-Os",
                "level.none": "-O0",
                "level.debug": "-Og",
                "level.most": "-O3",
                "level.fast": "-Ofast",
            }
            for k, v in level_map.items():
                if k in val:
                    config["optimization"] = v
                    break

        # --- MCU / ARM 核心 (RA e2 studio + S32K S32DS) ---
        elif "arm.target.family" in opt_id or "target.mcpu" in opt_id:
            val = elem.get("value", "")
            mcu_map = {
                "cortex-m23": "cortex-m23",
                "cortex-m4": "cortex-m4",
                "cortex-m33": "cortex-m33",
                "cortex-m0plus": "cortex-m0plus",
                "cortex-m0": "cortex-m0plus",
                "cortex-m7": "cortex-m7",
            }
            for k, v in mcu_map.items():
                if k in val:
                    config["mcu"] = v
                    break

        # --- C 语言标准 (RA e2 studio + S32K S32DS) ---
        elif "compiler.std" in opt_id or "dialect.std" in opt_id:
            val = elem.get("value", "")
            std_map = {
                "c99": "c99",
                "c11": "c11",
                "gnu11": "gnu11",
                "gnu99": "gnu99",
                "c90": "c90",
            }
            for k, v in std_map.items():
                if k in val:
                    config["std"] = v
                    break

    # 去重 (保持插入顺序)
    config["includes"] = list(dict.fromkeys(config["includes"]))
    config["defines"] = list(dict.fromkeys(config["defines"]))

    return config

def parse_keil_project(project_root: Path, uvprojx_path: Path) -> dict:
    """从 Keil .uvprojx XML 提取 include 路径、宏定义和 MCU 信息"""
    tree = ET.parse(str(uvprojx_path))
    root_el = tree.getroot()

    config = {
        "includes": [],
        "defines": [],
        "c_flags_extra": [],
        "linker_script": None,
        "linker_paths": [],
        "mcu": "cortex-m4",
        "optimization": "-O2",
        "std": "c99",
    }

    # 遍历所有 <Target> 元素
    for target in root_el.iter("Target"):
        # ---- 提取器件型号 → 推断 MCU 架构 ----
        device_el = target.find(".//Device")
        if device_el is not None and device_el.text:
            device = device_el.text.upper()
            if "HC32F460" in device or "STM32F4" in device:
                config["mcu"] = "cortex-m4"
            elif "HC32F4A0" in device:
                config["mcu"] = "cortex-m4"
            elif "HC32L" in device:
                config["mcu"] = "cortex-m0plus"
            elif "STM32F1" in device:
                config["mcu"] = "cortex-m3"
            elif "STM32H7" in device:
                config["mcu"] = "cortex-m7"

        # ---- 提取 C 编译器 Include 路径 ----
        for cads in target.iter("Cads"):
            for vc in cads.iter("VariousControls"):
                inc_el = vc.find("IncludePath")
                if inc_el is not None and inc_el.text:
                    for inc in inc_el.text.split(";"):
                        inc = inc.strip()
                        if not inc:
                            continue
                        # 解析相对路径 (Keil 用 .\ 开头)
                        inc_path = inc.lstrip(".\\").lstrip("./")
                        abs_path = str((project_root / inc_path).resolve())
                        if abs_path not in config["includes"]:
                            config["includes"].append(abs_path)

                # ---- 提取预定义宏 ----
                def_el = vc.find("Define")
                if def_el is not None and def_el.text:
                    for d in def_el.text.split(","):
                        d = d.strip()
                        if d and d not in config["defines"]:
                            config["defines"].append(d)

    # GCC 编译 Keil 工程: 定义 __CC_ARM 让 hc32_common.h 走 ARMCC 分支
    # CMSIS 的 cmsis_armcc.h 会被 Build_Tool/cmsis_armcc.h 包装器截获, 重定向到 cmsis_gcc.h
    if "__CC_ARM" not in config["defines"]:
        config["defines"].append("__CC_ARM")

    # 去重
    config["includes"] = list(dict.fromkeys(config["includes"]))
    config["defines"] = list(dict.fromkeys(config["defines"]))

    return config


# ============================================================
# 源文件扫描
# ============================================================

def is_excluded(rel_path: str) -> bool:
    """检查相对路径是否应被排除"""
    for pattern in EXCLUDE_PATTERNS:
        if re.search(pattern, rel_path):
            return True
    return False


def scan_sources(project_root: Path) -> tuple[list[str], list[str]]:
    """扫描 SOURCE_DIRS 下的所有源文件, 返回 (c_files, asm_files)

    返回的路径是相对于 project_root 的 POSIX 风格路径.
    """
    c_files: list[str] = []
    asm_files: list[str] = []

    c_exts = {".c"}
    asm_exts = {".s", ".S"}

    for sd in _get_source_dirs():
        dir_path = project_root / sd
        if not dir_path.is_dir():
            continue

        for f in dir_path.rglob("*"):
            if not f.is_file():
                continue

            rel = str(f.relative_to(project_root))
            # 转为 POSIX 分隔符 (CMake 喜欢 /)
            rel = rel.replace("\\", "/")

            if is_excluded(rel):
                continue

            ext = f.suffix
            if ext in c_exts:
                c_files.append(rel)
            elif ext in asm_exts:
                asm_files.append(rel)

    return sorted(c_files), sorted(asm_files)


# ============================================================
# CMakeLists.txt 生成
# ============================================================

def path_to_cmake(p: str) -> str:
    """将路径转为 CMake 安全的字符串 (正斜杠 + 转义括号)"""
    return p.replace("\\", "/").replace("(", "\\(").replace(")", "\\)")


def generate_cmake(
    project_root: Path,
    project_name: str,
    config: dict,
    c_files: list[str],
    asm_files: list[str],
) -> str:
    """生成 CMakeLists.txt 内容"""

    # 将绝对路径的头文件转换为相对于工程根的路径
    rel_includes: list[str] = []
    for inc in config["includes"]:
        try:
            rel = str(Path(inc).relative_to(project_root))
            rel_includes.append(rel.replace("\\", "/"))
        except ValueError:
            # 不在工程内的路径, 保持绝对路径
            rel_includes.append(inc.replace("\\", "/"))

    # 去重 (保持顺序)
    rel_includes = list(dict.fromkeys(rel_includes))

    # 过滤掉 Eclipse 变量残留
    rel_includes = [
        inc for inc in rel_includes
        if not inc.startswith("${") and not inc.startswith("&quot;")
    ]

    # 过滤掉 EWL 路径 — ARM GCC 工具链自带标准库头文件, EWL (S32DS v2.0) 与之不兼容
    rel_includes = [
        inc for inc in rel_includes
        if "arm_ewl2" not in inc.lower()
    ]

    # 链接脚本路径 — 优先级: .cproject > linker_paths 搜索 > config.ini
    ls = config.get("linker_script")
    linker_script_rel = ""
    found = False

    # 1. .cproject 解析结果
    if ls and Path(ls).is_file():
        try:
            linker_script_rel = str(Path(ls).relative_to(project_root)).replace("\\", "/")
        except ValueError:
            linker_script_rel = ls.replace("\\", "/")
        found = True
    elif ls:
        # 文件名 + linker_paths 组合查找
        script_name = Path(ls).name
        for lp in config.get("linker_paths", []):
            candidate = Path(lp) / script_name
            if candidate.is_file():
                try:
                    linker_script_rel = str(candidate.relative_to(project_root)).replace("\\", "/")
                except ValueError:
                    linker_script_rel = str(candidate).replace("\\", "/")
                found = True
                break

    # 2. 自动扫描 linker_paths 中的 .ld 文件
    if not found:
        for lp in config.get("linker_paths", []):
            ld_files = list(Path(lp).glob("*.ld"))
            if ld_files:
                try:
                    linker_script_rel = str(ld_files[0].relative_to(project_root)).replace("\\", "/")
                except ValueError:
                    linker_script_rel = str(ld_files[0]).replace("\\", "/")
                found = True
                break

    # 3. config.ini 配置的 linker_script
    if not found:
        cfg_ls = ""
        cfg = _lazy_config()
        if cfg:
            cfg_ls = cfg.get("project", "linker_script", "")
        if cfg_ls and (project_root / cfg_ls).is_file():
            linker_script_rel = cfg_ls
            found = True

    if not found:
        print("警告: 未找到链接脚本 (.ld), 请在 config.ini 中设置 linker_script")
        print("  Keil 工程需将 .sct 转换为 .ld, 或创建适配的链接脚本")
        linker_script_rel = "MISSING_LINKER_SCRIPT.ld"  # 占位, CMake 配置时将报清晰错误

    # MCU 信息
    mcu = config.get("mcu") or "cortex-m23"

    # 简短的工程名 (去空格/括号等 CMake 目标名非法字符, 避免 CMake 解析问题)
    safe_name = safe_project_name(project_name)

    lines: list[str] = []

    # ---- 文件头 ----
    lines.append("# ============================================================")
    lines.append(f"# CMakeLists.txt")
    lines.append(f"# 工程:   {project_name}")
    lines.append(f"# 生成于: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"# 工具:   gen_cmake.py")
    lines.append(f"#")
    lines.append(f"# 源文件发现: CONFIGURE_DEPENDS (自动感知增减)")
    lines.append(f"#   - 新增 .c 文件 → cmake --build 自动检测, 无需重新生成")
    lines.append(f"#   - 删除 .c 文件 → 同上")
    lines.append(f"#   - 新增/删除头文件路径 → 需重新运行 gen_cmake.py")
    lines.append(f"#   - 修改编译选项 → 需重新运行 gen_cmake.py")
    lines.append("# ============================================================")
    lines.append("")
    lines.append("cmake_minimum_required(VERSION 3.12)")
    lines.append("")

    # ---- 交叉编译工具链 ----
    lines.append("# ============ 交叉编译工具链 ============")
    lines.append("set(CMAKE_SYSTEM_NAME Generic)")
    lines.append("set(CMAKE_SYSTEM_PROCESSOR arm)")
    lines.append("")
    lines.append("set(CMAKE_C_COMPILER   arm-none-eabi-gcc)")
    lines.append("set(CMAKE_CXX_COMPILER arm-none-eabi-g++)")
    lines.append("set(CMAKE_ASM_COMPILER arm-none-eabi-gcc)")
    lines.append("set(CMAKE_OBJCOPY      arm-none-eabi-objcopy)")
    lines.append("set(CMAKE_SIZE         arm-none-eabi-size)")
    lines.append("")
    lines.append("# 避免 CMake 尝试在 x86 上运行 ARM 可执行文件")
    lines.append("set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)")
    lines.append("")

    # ---- Project ----
    lines.append(f"project({safe_name} LANGUAGES C ASM)")
    lines.append("")

    # ---- MCU 编译选项 ----
    lines.append("# ============ MCU 编译选项 ============")
    lines.append(f"set(CPU_FLAGS \"-mcpu={mcu} -mthumb\")")
    lines.append("")

    # ---- 公共编译标志 ----
    lines.append("# ============ 公共编译标志 ============")
    lines.append("set(COMMON_FLAGS \"${CPU_FLAGS} -ffunction-sections -fdata-sections "
                 "-fmessage-length=0 -fsigned-char\")")
    lines.append("")

    # ---- C 编译器标志 ----
    lines.append("# ============ C 编译器标志 ============")
    warn_flags = (
        "-Wall -Wextra -Wunused -Wuninitialized "
        "-Wmissing-declarations -Wpointer-arith -Wlogical-op -Waggregate-return"
    )
    # 从 config.ini 读取构建类型
    build_type = "Debug"
    cfg = _lazy_config()
    if cfg:
        build_type = cfg.get("build", "build_type", "Debug")
    lines.append(f"set(CMAKE_BUILD_TYPE {build_type})")
    lines.append(f"set(CMAKE_C_FLAGS_DEBUG \"-Og -g3\")")            # -Og=调试友好优化, -g3=完整符号
    lines.append(f"set(CMAKE_C_FLAGS_RELEASE \"-O2 -g0\")")          # -O2=速度优化, -g0=无调试符号
    # 基础 flags (DEBUG/RELEASE 在此基础上叠加)
    # Keil 工程 GCC 兼容头文件 (包含 __CC_ARM + CMSIS 重定向)
    keil_compat = "-include ${CMAKE_CURRENT_SOURCE_DIR}/gcc_compat.h" if "__CC_ARM" in config.get("defines", []) else ""
    lines.append(f"set(CMAKE_C_FLAGS \"${{COMMON_FLAGS}} "
                 f"-std={config['std']} -finput-charset=UTF-8 -fcommon {warn_flags} {keil_compat}\")")
    lines.append("")

    # ---- ASM 编译器标志 ----
    lines.append("# ============ 汇编器标志 ============")
    lines.append("set(CMAKE_ASM_FLAGS \"${CPU_FLAGS} -x assembler-with-cpp\")")
    lines.append("")

    # ---- 预定义宏 ----
    lines.append("# ============ 预定义宏 ============")
    for d in config["defines"]:
        lines.append(f"add_compile_definitions({d})")
    lines.append("")

    # ---- 头文件路径 ----
    lines.append("# ============ 头文件路径 ============")
    # Build_Tool/ 自身 (Message.h 存放位置, 供 #include \"Message.h\" 找到)
    lines.append("include_directories(${CMAKE_CURRENT_SOURCE_DIR})")
    for inc in rel_includes:
        inc_cmake = path_to_cmake(inc)
        # 相对路径需要 ../ 前缀 (CMakeLists.txt 在 Build_Tool/ 中)
        # 匹配任意盘符 (C:, D:, E: 等)
        if not re.match(r'^[A-Za-z]:', inc_cmake) and not inc_cmake.startswith(("/", "${")):
            inc_cmake = "../" + inc_cmake
        lines.append(f"include_directories({inc_cmake})")

    # 自动添加 source_dirs 中含 .h 的目录为 include 路径
    auto_inc_dirs: list[str] = []
    for sd in _get_source_dirs():
        sd_path = project_root / sd
        if not sd_path.is_dir():
            continue
        # 递归查找 .h 文件所在目录
        for hf in sd_path.rglob("*.h"):
            h_dir = str(hf.parent.relative_to(project_root)).replace("\\", "/")
            if h_dir not in auto_inc_dirs and h_dir not in rel_includes:
                auto_inc_dirs.append(h_dir)
    if auto_inc_dirs:
        lines.append("")
        lines.append("# ============ 源码目录中自动发现的头文件路径 ============")
        for ad in auto_inc_dirs:
            ad_cmake = path_to_cmake(ad)
            lines.append(f"include_directories(../{ad_cmake})")

    lines.append("")

    # ---- 源文件 ----
    lines.append("# ============ 源文件 (CONFIGURE_DEPENDS 自动发现) ============")
    lines.append("# 每目录一个 GLOB — 文件增减后 cmake --build 自动重新扫描")
    lines.append("# 路径以 ../ 开头 (CMakeLists.txt 在 Build_Tool/ 中)")

    for sd in _get_source_dirs():
        if not (project_root / sd).is_dir():
            continue
        var_name = sd.upper().replace("\\", "_").replace("/", "_").replace("-", "_")
        sd_cmake = path_to_cmake(sd)
        lines.append(f"file(GLOB_RECURSE {var_name}_SOURCES CONFIGURE_DEPENDS")
        lines.append(f"    \"../{sd_cmake}/*.c\"")
        lines.append(f"    \"../{sd_cmake}/*.s\"")
        lines.append(f"    \"../{sd_cmake}/*.S\"")
        lines.append(")")
        lines.append(f"list(FILTER {var_name}_SOURCES EXCLUDE REGEX "
                     f"\"(Debug/|Output/|build/)\")")
        lines.append("")

    # 合并源文件
    src_vars = []
    for sd in _get_source_dirs():
        if (project_root / sd).is_dir():
            var_name = sd.upper().replace("\\", "_").replace("/", "_").replace("-", "_")
            src_vars.append(f"${{{var_name}_SOURCES}}")

    # GCC 启动文件 (Build_Tool/startup_*_gcc.S)
    gcc_startup = sorted(project_root.glob("Build_Tool/startup_*_gcc.S"))
    if gcc_startup:
        src_vars.append(f"\"${{CMAKE_SOURCE_DIR}}/{gcc_startup[0].name}\"")

    lines.append("# ============ 合并源文件 ============")
    lines.append(f"set(ALL_SOURCES {' '.join(src_vars)})")
    lines.append("")

    # ---- 可执行文件 ----
    lines.append("# ============ 可执行文件 ============")
    lines.append(f"add_executable(${{PROJECT_NAME}} ${{ALL_SOURCES}})")
    lines.append("set_target_properties(${PROJECT_NAME} PROPERTIES SUFFIX \".elf\")")
    lines.append("")

    # ---- 链接器 ----
    lines.append("# ============ 链接器设置 ============")
    lines.append(f"set(LINKER_SCRIPT \"${{CMAKE_SOURCE_DIR}}/../{linker_script_rel}\")")

    # 库搜索路径 — 必须用绝对路径, 否则 CMake 以 build/ 为基准
    for lp in config.get("linker_paths", []):
        try:
            lp_rel = str(Path(lp).relative_to(project_root)).replace("\\", "/")
            lines.append(f"link_directories(${{CMAKE_SOURCE_DIR}}/../{lp_rel})")
        except ValueError:
            lines.append(f"link_directories({lp.replace(chr(92), '/')})")

    # 构建链接器搜索路径: 添加包含 .ld 脚本的目录
    linker_l_paths = ""
    for lp in config.get("linker_paths", []):
        try:
            lp_rel = str(Path(lp).relative_to(project_root)).replace("\\", "/")
            linker_l_paths += f" -L{_quote_linker_flag_path('${CMAKE_SOURCE_DIR}/../' + lp_rel)}"
        except ValueError:
            linker_l_paths += f" -L{_quote_linker_flag_path(lp.replace(chr(92), '/'))}"

    lines.append("")
    # CMAKE_EXE_LINKER_FLAGS 是整串文本, 不会逐参数转义 — 路径含空格 (例如工程目录
    # "BMU-L300816 V1.0.0") 时必须以 \" 包裹, 否则 -T/-L 的路径会在空格处被截断,
    # 报错 "cannot open linker script file C:/.../BMU-L300816: Invalid argument"
    lines.append("set(CMAKE_EXE_LINKER_FLAGS \"${CPU_FLAGS} "
                 f"-T{_quote_linker_flag_path('${LINKER_SCRIPT}')}{linker_l_paths} "
                 "-Wl,--gc-sections "
                 "--specs=nano.specs --specs=nosys.specs "
                 "-Wl,--allow-multiple-definition\")")
    lines.append("")
    lines.append("# 链接库 — 顺序链接, 对象文件中的符号优先于库")
    lines.append("target_link_libraries(${PROJECT_NAME} PRIVATE -lgcc -lc -lm)")
    lines.append("")

    # ---- 构建后步骤 ----
    lines.append("# ============ 构建后: HEX + SIZE ============")
    lines.append(f"add_custom_command(TARGET ${{PROJECT_NAME}} POST_BUILD")
    lines.append(f"    COMMAND ${{CMAKE_OBJCOPY}} -O ihex "
                 f"$<TARGET_FILE:${{PROJECT_NAME}}> ${{PROJECT_NAME}}.hex")
    lines.append(f"    COMMAND ${{CMAKE_SIZE}} $<TARGET_FILE:${{PROJECT_NAME}}>")
    lines.append(f"    COMMENT \">>> Generating HEX + Size report\"")
    lines.append(")")
    lines.append("")

    return "\n".join(lines)


# ============================================================
# 编译器查找 & PATH 准备
# ============================================================

def prepare_env() -> tuple[str, dict]:
    """查找 cmake 和 arm gcc, 返回 (cmake_path, env_with_path)"""
    cmake_exe = find_cmake()

    # 准备环境变量 (添加 ARM GCC 路径到 PATH)
    env = os.environ.copy()

    # 检查 arm-none-eabi-gcc 是否已在 PATH
    if not shutil_which("arm-none-eabi-gcc"):
        print("警告: arm-none-eabi-gcc 不在 PATH 中, 尝试自动查找...")
        found_gcc = False
        for candidate in ARM_GCC_CANDIDATES_WIN:
            gcc_path = Path(candidate) / "arm-none-eabi-gcc.exe"
            if gcc_path.is_file():
                env["PATH"] = candidate + os.pathsep + env.get("PATH", "")
                print(f"  [OK] 找到: {candidate}")
                found_gcc = True
                break

        if not found_gcc:
            print("  [X] 未找到 arm-none-eabi-gcc")
            print("    请从 https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads 下载并安装")
            print("    或手动添加到 PATH 后重试")
            sys.exit(1)

    return cmake_exe, env


# ============================================================
# 编译
# ============================================================

def detect_cmake_generator() -> str:
    """检测当前环境可用的 CMake 生成器, 返回生成器名称"""
    for gen_name, make_tool in CMAKE_GENERATORS:
        if shutil_which(make_tool):
            return gen_name
    # 最终回退
    return "Unix Makefiles"


def build_project(
    project_root: Path,
    build_dir: str = "build",
    clean_first: bool = False,
    verbose: bool = False,
    cmake_exe: str = "cmake",
    env: dict | None = None,
) -> bool:
    """运行 CMake 配置 + 编译"""
    cmake_file = project_root / _TOOL / "CMakeLists.txt"
    if not cmake_file.exists():
        print("错误: CMakeLists.txt 不存在, 请先运行 --generate")
        return False

    build_path = project_root / build_dir
    build_path.mkdir(parents=True, exist_ok=True)

    # ---- 检测可用的 CMake 生成器 ----
    generator = detect_cmake_generator()
    print(f"[CMake] 使用生成器: {generator}")

    # ---- CMake 配置 ----
    cmd_configure = [
        cmake_exe, "-G", generator,
        "-S", str(project_root / _TOOL), "-B", str(build_path),
        "-DCMAKE_COLOR_DIAGNOSTICS=ON",
    ]
    print("[CMake] 配置中...")
    if verbose:
        print(f"  {' '.join(cmd_configure)}")

    result_configure = subprocess.run(
        cmd_configure, cwd=str(project_root), env=env,
        capture_output=True, text=True,
    )
    if result_configure.returncode != 0:
        print("CMake 配置失败:")
        print(result_configure.stderr[-2000:] if result_configure.stderr else result_configure.stdout[-2000:])
        return False

    # ---- CMake 编译 ----
    cmd_build = [cmake_exe, "--build", str(build_path)]
    if clean_first:
        cmd_build.append("--clean-first")
    if verbose:
        cmd_build.append("--verbose")
    else:
        cfg = _lazy_config()
        if cfg:
            jobs = cfg.getint("build", "parallel_jobs", 0)
        else:
            jobs = 0
        cpu_count = jobs if jobs > 0 else (os.cpu_count() or 4)
        cmd_build.extend(["-j", str(cpu_count)])

    print("[CMake] 编译中...")
    if verbose:
        print(f"  {' '.join(cmd_build)}")

    proc = subprocess.Popen(
        cmd_build, cwd=str(project_root), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    )

    warning_count = 0; error_lines: list[tuple[int, str]] = []
    assert proc.stdout is not None
    for i, line in enumerate(proc.stdout):
        ls = line.rstrip()
        print(ls)
        lower = ls.lower()
        if "warning:" in lower: warning_count += 1
        if "error:" in lower: error_lines.append((i, ls))

    returncode = proc.wait()

    if returncode == 0:
        elf_files = list(build_path.glob("*.elf"))
        hex_files = list(build_path.glob("*.hex"))
        print(f"\n{'='*60}")
        print(f"  [OK] 编译成功!")
        if warning_count > 0:
            print(f"  编译警告: {warning_count} 条")
        print(f"  产物目录: {build_path.relative_to(project_root)}/")
        if elf_files: print(f"  ELF: {elf_files[0].relative_to(project_root)}  ({elf_files[0].stat().st_size//1024} KB)")
        if hex_files: print(f"  HEX: {hex_files[0].relative_to(project_root)}  ({hex_files[0].stat().st_size//1024} KB)")
        print(f"{'='*60}")
        return True
    else:
        print(f"\n{'='*60}")
        print(f"  [FAIL] 编译失败 (退出码: {returncode})")
        for ln, msg in error_lines[-10:]:
            print(f"    #{ln}: {msg[:140]}")
        print(f"{'='*60}")
        return False


# ============================================================
# 主入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="RA BMU CMake 构建工具 — 生成 CMakeLists.txt 并编译",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python gen_cmake.py                 # 仅生成 CMakeLists.txt (不编译)
  python gen_cmake.py --build         # 生成 + 编译 (Debug)
  python gen_cmake.py --build --clean # 清理编译
  python gen_cmake.py --build -v      # 详细编译输出
  python gen_cmake.py --dry-run       # 预览 CMakeLists.txt, 不写入文件
  python gen_cmake.py -p ../other_prj # 为其他 RA 工程生成

新增源文件后:
  直接 cmake --build build/ 或 python gen_cmake.py --build 即可
  (CONFIGURE_DEPENDS 自动发现新文件, 无需重新生成 CMakeLists.txt)
""",
    )

    parser.add_argument("-p", "--project", default=None,
                        help="工程根目录 (默认: 自动查找)")
    parser.add_argument("--generate", action="store_true", default=True,
                        help="生成 CMakeLists.txt (默认行为)")
    parser.add_argument("-b", "--build", action="store_true",
                        help="生成后编译")
    parser.add_argument("--clean", action="store_true",
                        help="清理编译 (cmake --clean-first)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="详细输出 (显示编译命令)")
    parser.add_argument("--dry-run", action="store_true",
                        help="仅预览, 不写入文件")
    parser.add_argument("--build-dir", default="Build_Tool/build",
                        help="CMake 构建目录 (默认: build)")

    args = parser.parse_args()

    # ---- 确定工程根 ----
    if args.project:
        project_root = Path(args.project).resolve()
    else:
        try:
            project_root = get_project_root()
        except FileNotFoundError as e:
            print(f"错误: {e}")
            sys.exit(1)

    print(f"工程路径: {project_root}")

    # 读取工程类型和工程文件路径
    cfg = _lazy_config()
    proj_type = cfg.get("project", "project_type", "") if cfg else ""
    proj_file_rel = cfg.get("project", "cproject_path", ".cproject") if cfg else ".cproject"
    proj_file = (project_root / proj_file_rel).resolve() if proj_file_rel else None

    # ---- 解析工程配置 ----
    if proj_type == "e2studio" and proj_file and proj_file.exists():
        # RA e2 studio 工程: 解析 .cproject
        try:
            config = parse_cproject(project_root)
        except Exception as e:
            print(f"解析 .cproject 失败: {e}")
            sys.exit(1)
        mcu = config.get("mcu", "???")
        print(f"MCU:        {mcu} | 优化: {config['optimization']} | 标准: C{config['std']}")
        print(f"头文件路径: {len(config['includes'])} 个")
        print(f"预定义宏:   {len(config['defines'])} 个")
    elif proj_type == "keil" and proj_file and proj_file.exists():
        # Keil 工程: 解析 .uvprojx 提取 include 路径和宏定义
        try:
            config = parse_keil_project(project_root, proj_file)
        except Exception as e:
            print(f"解析 .uvprojx 失败: {e}, 使用默认配置")
            config = {
                "includes": [],
                "defines": [],
                "c_flags_extra": [],
                "linker_script": None,
                "linker_paths": [],
                "mcu": "cortex-m4",
                "optimization": "-O2",
                "std": "c99",
            }
        # 尝试从 config.ini 读取链接脚本
        if cfg:
            ls = cfg.get("project", "linker_script", "")
            if ls and (project_root / ls).is_file():
                config["linker_script"] = str(project_root / ls)
        print(f"工程类型:   Keil (uvprojx → GCC 交叉编译)")
        print(f"MCU:        {config['mcu']} | 优化: {config['optimization']} | 标准: C{config['std']}")
        print(f"头文件路径: {len(config['includes'])} 个")
        print(f"预定义宏:   {len(config['defines'])} 个")
    else:
        # generic 或未检测到工程文件: 使用最简配置
        config = {
            "includes": [],
            "defines": [],
            "c_flags_extra": [],
            "linker_script": None,
            "linker_paths": [],
            "mcu": "cortex-m4",
            "optimization": "-O2",
            "std": "c99",
        }
        print(f"工程类型:   generic (未检测到 .cproject/.uvprojx)")
        print(f"MCU:        {config['mcu']} | 优化: {config['optimization']} | 标准: C{config['std']}")

    if config.get("linker_script"):
        ls_path = Path(config["linker_script"])
        print(f"链接脚本:   {ls_path.relative_to(project_root) if ls_path.is_relative_to(project_root) else str(ls_path)}")
    else:
        print("链接脚本:   未配置 (请在 config.ini 中设置 linker_script)")

    # ---- 扫描源文件 ----
    c_files, asm_files = scan_sources(project_root)
    print(f"C 源文件:   {len(c_files)} 个")
    print(f"汇编文件:   {len(asm_files)} 个")

    # ---- 生成 CMakeLists.txt ----
    project_name = get_project_name(project_root)
    cmake_content = generate_cmake(project_root, project_name, config, c_files, asm_files)

    if args.dry_run:
        print("\n" + "=" * 70)
        print("=== 预览 CMakeLists.txt ===")
        print("=" * 70)
        print(cmake_content)
        return

    cmake_path = project_root / _TOOL / "CMakeLists.txt"
    cmake_path.parent.mkdir(parents=True, exist_ok=True)
    cmake_path.write_text(cmake_content, encoding="utf-8")
    print(f"\n[OK] 已生成: {cmake_path}")

    # ---- 编译 ----
    if args.build:
        cmake_exe, env = prepare_env()
        success = build_project(
            project_root=project_root,
            build_dir=args.build_dir,
            clean_first=args.clean,
            verbose=args.verbose,
            cmake_exe=cmake_exe,
            env=env,
        )
        if not success:
            sys.exit(1)
    else:
        print()
        print("下一步: 使用以下任一方式编译")
        print(f"  1) python gen_cmake.py --build")
        print(f"  2) cmake -S . -B build -G \"Unix Makefiles\" && cmake --build build")


if __name__ == "__main__":
    main()
