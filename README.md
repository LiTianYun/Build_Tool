# Build_Tool — RA BMU Build System

嵌入式固件构建工具，支持 e² studio (GCC+CMake) 和 Keil MDK 双编译器路径，双击即用。

## 部署方式

### 方式一：系统安装（推荐, v1.1.0+）

1. 运行 `RA_Build_Tool_Setup_vX.X.X.exe`，安装到 `C:\Program Files\RA_Build_Tool\`
2. 在每个工程目录下执行初始化：

```bash
build_tool --init <工程根目录>
# 或双击 C:\Program Files\RA_Build_Tool\templates\启动工具.bat 后选取工程
```

3. 工程目录下自动创建 `Build_Tool/` 接口目录：

```
<工程根>/
├── Build_Tool/
│   ├── Begin.bat        ← 薄桩, 调用系统安装的 build_tool.exe
│   ├── Brun.bat         ← 薄桩, 调用系统安装的 build_tool.exe
│   ├── 启动工具.bat      ← 启动 GUI 的快捷方式
│   ├── config.ini       ← 工程专属配置 (自动生成)
│   └── bootloader.hex   ← 工程专属 Bootloader (手动放入)
```

4. **升级**：运行新版 Setup.exe 覆盖安装，所有工程的 BAT 接口无需修改。

### 方式二：复制部署（旧模式）

将整个 `Build_Tool/` 目录复制到工程根目录下（详见下方 File Map）。

## 环境要求

### Python

- Python 3.8 或更高版本
- 依赖包安装：`pip install -r Soft/requirements.txt`
- 唯一第三方依赖：`PySide6>=6.5.0`（其余均为标准库）

### 编译工具链

按需配备其一即可：

| 工具链 | 用途 | 下载 |
|--------|------|------|
| **ARM GCC** + **CMake** + **Make** | e² studio / RA 工程编译 | [ARM Developer](https://developer.arm.com/tools-and-software/open-source-software/developer-tools/gnu-toolchain) / [CMake](https://cmake.org/download/) |
| **Keil MDK-ARM**（含 UV4.exe） | Keil 工程无头编译 | [Keil MDK](https://www.keil.com/download/product/) |

### 可选工具

| 工具 | 用途 | 说明 |
|------|------|------|
| **srec_cat** | HEX→S19 转换、合并 Bootloader | 已随工具附带于 `Soft/`，运行时三路回退查找 |
| **J-Flash** (Segger) | 烧录固件 | 配合 `*.jflash` 工程文件使用 |

## Quick Start

```bash
# 系统安装模式 (推荐):
build_tool --init .             # 当前目录初始化工程接口
build_tool --json               # CLI 构建 (JSON 输出)
build_tool --status             # 查询工具链/工程状态

# GUI: 双击 <工程>/Build_Tool/启动工具.bat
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
| `-f <file>` | Specify project file (Keil multi-project, e.g. `HC32F4A0.uvprojx`) |
| `--init [path]` | Initialize project scaffold (Begin.bat, Brun.bat, config.ini) |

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

### 2026-07-23

- **feat**: 新增 NXP S32K S32DS 工程解析支持 — 兼容 S32DS Eclipse 变量、自动查找 EWL 目录、按 build_type 选目标配置（`cmake`）

### 2026-07-14

- **feat**: Keil 多工程支持 — CLI `-f` 指定 `.uvprojx`，输出目录从 XML 动态解析（`keil`）
- **feat**: 新增 `requirements.txt`，`out/` 中附带用户 README 说明环境要求与配置
- **refactor**: 移除 `srec_cat.exe` 冗余打包复制逻辑（`pack`）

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
