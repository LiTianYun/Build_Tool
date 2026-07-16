#!/usr/bin/env python
"""
gen_timestamp.py -- 构建时间戳生成 (替代原 Begin.bat 功能)

用法:
  python gen_timestamp.py <工程根目录>

从 config.ini 读取 message_h_dir, 将 Unix 时间戳 (分钟) 写入 Message.h.
供 e2 studio pre-build 步骤和 GUI build_worker 共同调用.
"""

import sys
from pathlib import Path
from datetime import datetime

# 确保 Build_Tool/ 在 sys.path 中
_script_dir = str(Path(__file__).resolve().parent)
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

from config_manager import get_config
import tool_config  # PROJECT_TOOL_DIR

# 工程内工具目录名 — 从 tool_config 单一真相来源导入
_TOOL = tool_config.PROJECT_TOOL_DIR


def generate_timestamp(project_root: Path, message_h_dir: str = _TOOL) -> str:
    """生成时间戳并写入 Message.h, 返回时间戳字符串"""
    msg_path = project_root / message_h_dir / "Message.h"
    now = datetime.now()
    unix_minutes = int(now.timestamp() / 60)
    date_str = now.strftime("%Y/%m/%d %A Time: %H:%M:%S")
    content = f"/* {date_str} */\n#define _BUILD_MESSAGE_ \"{unix_minutes}\"\n"
    msg_path.write_text(content, encoding="utf-8")
    print(f"[Timestamp] {unix_minutes} -> {msg_path.relative_to(project_root)}")
    return str(unix_minutes)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: gen_timestamp.py <project_root>", file=sys.stderr)
        sys.exit(1)

    project_root = Path(sys.argv[1]).resolve()
    if not (project_root / ".cproject").exists():
        print(f"Error: {project_root} is not a valid RA project", file=sys.stderr)
        sys.exit(1)

    # 从 config.ini 读取 message_h_dir
    msg_dir = _TOOL
    try:
        cfg = get_config(project_root)
        msg_dir = cfg.get("message_h", "message_h_dir", _TOOL)
    except Exception:
        pass

    generate_timestamp(project_root, msg_dir)


if __name__ == "__main__":
    main()
