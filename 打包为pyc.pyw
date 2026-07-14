#!/usr/bin/env python3
"""编译 Soft/*.py → .pyc 字节码, 输出发布版到 out/Build_Tool/"""
import compileall, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT  = ROOT / "out" / "Build_Tool"
SOFT = ROOT / "Soft"

# 清理 + 重建
if OUT.exists():
    shutil.rmtree(OUT)
out_soft = OUT / "Soft"
out_soft.mkdir(parents=True)

# 复制 .py + .pyw
for f in SOFT.glob("*.py"):
    shutil.copy2(f, out_soft)
for f in SOFT.glob("*.pyw"):
    shutil.copy2(f, out_soft / (f.stem + ".py"))  # 改名 .py

# 编译 → .pyc (legacy 模式: .pyc 和 .py 同目录, 不放在 __pycache__)
print("Compiling to .pyc...")
compileall.compile_dir(str(out_soft), force=True, quiet=1, legacy=True)

# 删除 .py 源码
for f in out_soft.glob("*.py"):
    f.unlink()

# 入口文件
(OUT / "build_tool.pyw").write_text("""\
#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "Soft"))
if len(sys.argv) > 1:
    from build import main as cli_main; cli_main()
else:
    from ra_build_tool import main as gui_main; gui_main()
""", encoding="utf-8")

# srec_cat.exe (后处理工具, 放到 Soft/ 中与源码布局一致)
srec_src = SOFT / "srec_cat.exe"
if srec_src.exists():
    shutil.copy2(srec_src, out_soft / "srec_cat.exe")

# requirements.txt (依赖清单, 放到 Soft/ 中)
req_src = SOFT / "requirements.txt"
if req_src.exists():
    shutil.copy2(req_src, out_soft / "requirements.txt")

# bat 兼容接口 (从 Soft/ 复制)
for name in ["Begin.bat", "Brun.bat"]:
    src = SOFT / name
    if src.exists():
        shutil.copy2(src, OUT)

# AI_README
(OUT / "AI_README.md").write_text("""\
# Build_Tool — AI Agent Interface

## CLI
  python build_tool.pyw [OPTIONS]
  build_tool.pyw --status       Query toolchain
  build_tool.pyw --json         JSON output
  build_tool.pyw --clean        Clean rebuild
  build_tool.pyw -p <path>      Project path

## Exit Codes
  0 = Success / 1 = Build failed / 2 = Config error
""", encoding="utf-8")

print(f"Done -> {OUT}")
for f in sorted(OUT.rglob("*")):
    if f.is_file():
        print(f"  {f.relative_to(OUT)}")
