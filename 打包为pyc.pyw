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
""")

print(f"Done -> {OUT}")
for f in sorted(OUT.rglob("*")):
    if f.is_file():
        print(f"  {f.relative_to(OUT)}")
