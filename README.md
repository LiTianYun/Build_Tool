# Build_Tool — RA BMU Build System

## Quick Start

```bash
python Build_Tool/Soft/build.py                    # CLI build
# or double-click (zero console):
Build_Tool/start_gui.vbs                           # VBS — 无命令行窗口
Build_Tool/start_gui.bat                           # BAT — 备选
```

---

## CLI Reference (AI Agent Interface)

### `Soft/build.py` — Primary Entry Point

```bash
python Build_Tool/Soft/build.py [OPTIONS]
```

| Flag | Effect |
|------|--------|
| *(none)* | Incremental build (gen CMakeLists → cmake → post) |
| `--clean` | Clean rebuild |
| `--generate-only` | Only generate CMakeLists.txt, skip compile |
| `--timestamp` | Only update Message.h timestamp |
| `--json` | Output machine-readable JSON |
| `--status` | Query project/toolchain state (no build) |
| `--status --json` | Status as JSON |
| `-p <path>` | Override project root |

**Exit codes**: `0`=success, `1`=build failed, `2`=config error

### `build.py --json` Output Schema

```json
{
  "success": true,
  "exit_code": 0,
  "project": "<project-name>",
  "timestamp": "29726272",
  "warnings": 8,
  "errors": 0,
  "elapsed_ms": 12345,
  "elf_path": "Build_Tool/build/<project>.elf",
  "hex_path": "Build_Tool/build/<project>.hex",
  "output_files": ["Output/...s19", "Output/...hex"],
  "steps": [
    {"name": "Timestamp", "status": "ok"},
    {"name": "Generate CMakeLists.txt", "status": "ok"},
    {"name": "CMake Configure", "status": "ok"},
    {"name": "CMake Build", "status": "ok"},
    {"name": "Post-build", "status": "ok"}
  ]
}
```

### `build.py --status` Output Schema

```json
{
  "project_root": "C:/...",
  "project_name": "RA_BMU-...",
  "has_cproject": true,
  "toolchain": {
    "arm_gcc": {"found": true, "path": "C:/.../arm-none-eabi-gcc.exe", "in_path": true},
    "cmake":   {"found": true, "path": "C:/.../cmake.exe", "in_path": false}
  },
  "source_files": {"user": 34, "src": 1, "ra_gen": 5, "ra": 24},
  "total_source_files": 64,
  "build_dir": "Build_Tool/build",
  "has_elf": true,
  "has_hex": true
}
```

---

## File Map

```
<工具根>/
├── CMakeLists.txt          # CMake 构建配置 (由 gen_cmake.py 自动生成)
├── Message.h               # 构建时间戳 (由 gen_timestamp.py 自动生成)
├── README.md
├── start_gui.vbs           # 双击启动 GUI (零命令行窗口)
├── start_gui.bat           # 备选启动方式
├── Begin.bat               # e2 studio pre-build stub → Soft/gen_timestamp.py
├── Brun.bat                # e2 studio post-build stub → Soft/post_build.py
│
├── Soft/                   # Python 源码 + 配置 + 工具
│   ├── build.py            # CLI entry (AI agent interface)
│   ├── ra_build_tool.pyw   # GUI entry (PySide6)
│   ├── gen_cmake.py        # .cproject 解析 → CMakeLists.txt 生成
│   ├── gen_timestamp.py    # Message.h 时间戳写入
│   ├── post_build.py       # srec_cat: .hex→.s19, merge bootloader
│   ├── build_worker.py     # QThread 异步构建 (GUI 使用)
│   ├── config_manager.py   # config.ini 读写 + 工程自动检测
│   ├── config.ini          # 工程配置 (自动生成, 可手动编辑)
│   └── srec_cat.exe        # SRecord hex 转换工具
│
├── bootloader.hex          # Bootloader (由用户导入)
├── *.jflash                # J-Flash 工程文件
│
└── build/                  # CMake 构建产物 (.elf, .hex) + Keil 构建日志
```

## e2 Studio Compatibility

e2 studio `.cproject` pre/post-build steps:

```
prebuildStep="call ..\<工具根>\Begin.bat ..\ ${ProjName}"
postbuildStep="call ..\<工具根>\Brun.bat ..\ ${ProjName}"
```

These `.bat` stubs delegate to `Soft/gen_timestamp.py` and `Soft/post_build.py`.

---

## config.ini Reference

```ini
[project]
project_root = <auto-detected>
project_name = <auto-detected>

[build]
build_type = Debug|Release
build_dir = Build_Tool/build
parallel_jobs = 0            # 0=auto (CPU count)
clean_first = false
verbose = false

[output]
output_dir = Output
generate_s19 = true
merge_bootloader = true

[message_h]
message_h_dir = Build_Tool
auto_timestamp = true

[bootloader]
bootloader_path = Build_Tool/bootloader.hex

[toolchain]
arm_gcc_dir = <auto-detected>
cmake_exe = <auto-detected>
make_exe = <auto-detected>
keil_uv4_exe = <auto-detected>
```

## Message.h — 构建时间戳

`Build_Tool/Message.h` 由 `Soft/gen_timestamp.py` 在每次构建前自动生成，内容格式:

```c
/* 2026/07/10 Friday Time: 10:44:35 */
#define _BUILD_MESSAGE_ "29727524"
```

- **`_BUILD_MESSAGE_`** — Unix 分钟数（自 1970-01-01 以来的分钟），作为固件版本标识
- **用途**: 每编译一次递增，固件可通过此宏对外暴露构建时间，便于区分版本先后

---

## Build Pipeline

### e2studio (RA) 工程 — CMake + ARM GCC

```
[1] Soft/gen_timestamp.py  → Message.h
[2] Soft/gen_cmake.py       → CMakeLists.txt
[3] cmake configure         → Build_Tool/build/
[4] cmake --build           → *.elf, *.hex
[5] Soft/post_build.py      → Output/*.s19, Output/*.hex
```

### Keil 工程 — UV4.exe 无头编译

```
[1] Soft/gen_timestamp.py  → Message.h
[2] UV4.exe -b project.uvprojx -j0  → Objects/*.hex
[3] Soft/post_build.py      → Output/*.s19, Output/*.hex
```

工具根据 `config.ini` 中 `project_type` 自动选择编译路径，无需手动切换。

---

## 变更日志

### 2026-07-13

- **feat**: 目录重构 — config.ini→Soft/, srec_cat.exe→Soft/, Keil log→build/
- **feat**: 所有路径引用改为动态检测目录名，支持工具文件夹随意重命名
- **feat**: 新增 `extra_includes` → 移除，改为 source_dirs 自动发现 .h 目录

### 2026-07-10

- **feat**: 新增 Keil UV4.exe 无头编译路径，零侵入不动源码 (`keil`)
- **feat**: 双编译器路径自动切换，e2studio 走 CMake+GCC，Keil 走 UV4
- **feat**: 工具链路径全部支持手动配置 + 浏览按钮 (`build`)
- **fix**: CREATE_NO_WINDOW 全局消除控制台弹出，UV4 日志实时 tail 显示
- **fix**: 修复 QThread 闪退、ConfigManager 单例线程安全、CMake 管道死锁等 15 项缺陷
