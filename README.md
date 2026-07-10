# Build_Tool — RA BMU Build System

## Quick Start

```bash
python Build_Tool/Soft/build.py                    # CLI build
python Build_Tool/Soft/ra_build_tool.py            # GUI
# or double-click:
Build_Tool/start_gui.bat                           # Launch GUI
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
Build_Tool/
├── start_gui.bat          # Double-click to launch GUI
├── config.ini             # Persistent project config (auto-generated)
├── README.md              # This file
│
├── Soft/                  # Python source code
│   ├── build.py           # CLI entry (AI agent interface)
│   ├── ra_build_tool.py   # GUI entry (PySide6)
│   ├── gen_cmake.py       # .cproject parser → CMakeLists.txt generator
│   ├── gen_timestamp.py   # Message.h timestamp writer
│   ├── post_build.py      # srec_cat: .hex→.s19, merge bootloader
│   ├── build_worker.py    # QThread async build (used by GUI)
│   └── config_manager.py  # config.ini read/write (shared by all)
│
├── Message.h              # 构建时间戳 (由 gen_timestamp.py 自动生成)

├── Brun/                  # Flash & e2 studio compatibility
│   ├── srec_cat.exe       # SRecord hex converter
│   ├── bootloader.hex     # Bootloader (imported by user)
│   ├── *.jflash           # J-Flash project
│   ├── Begin.bat          # e2 studio pre-build stub → Soft/gen_timestamp.py
│   └── Brun.bat           # e2 studio post-build stub → Soft/post_build.py
│
└── build/                 # CMake output (.elf, .hex)
```

## e2 Studio Compatibility

e2 studio `.cproject` pre/post-build steps remain unchanged:

```
prebuildStep="call ..\Build_Tool\Brun\Begin.bat ..\ ${ProjName}"
postbuildStep="call ..\Build_Tool\Brun\Brun.bat ..\ ${ProjName}"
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
bootloader_path = Build_Tool/Brun/bootloader.hex

[toolchain]
arm_gcc_dir = <auto-detected>
cmake_exe = <auto-detected>
make_exe = <auto-detected>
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

```
config.ini ──┬──► build.py / ra_build_tool.py
             │         │
             │         ├─[1] Soft/gen_timestamp.py  → Build_Tool/Message.h
             │         ├─[2] Soft/gen_cmake.py      → CMakeLists.txt
             │         ├─[3] cmake configure        → Build_Tool/build/
             │         ├─[4] cmake --build          → *.elf, *.hex
             │         └─[5] Soft/post_build.py     → Output/*.s19, Output/*.hex
             │
             └── (read by Soft/gen_cmake.py for paths/settings)
```

---

## 变更日志

### 2026-07-10

- **feat**: 新增 Keil UV4.exe 无头编译路径，自动检测工具链 (`keil`)
- **feat**: source_dirs 自动发现 .h 目录为 include 路径 (`build`)
- **fix**: 移除所有硬编码工程路径，支持 Keil/generic 工程 (`build`)
- **fix**: 工具链路径手动配置，CREATE_NO_WINDOW 消除控制台 (`build`)
- **fix**: UV4 日志实时 tail 显示，修复 QThread 闪退 (`build`)
