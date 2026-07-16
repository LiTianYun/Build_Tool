#!/usr/bin/env python
"""
build_release.py — 一键打包发布脚本

流程:
  1. PyInstaller 打包 → dist/build_tool/
  2. 复制模板文件到 dist/build_tool/templates/
  3. Inno Setup 编译 → dist/RA_Build_Tool_Setup_vX.X.X.exe

用法:
  python build_release.py              # 使用 spec 中的版本号
  python build_release.py 1.0.1        # 指定版本号
  python build_release.py --pyinst-only  # 仅 PyInstaller (调试用)
  python build_release.py --inno-only    # 仅 Inno Setup (调试用)
"""

import os
import re
import shutil
import subprocess
import sys

# 修复 Windows GBK 终端 Unicode 输出问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
from pathlib import Path

# 项目根目录
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
INSTALLER_DIR = ROOT / "installer"
TEMPLATES_DIR = ROOT / "templates"
SPEC_PATH = INSTALLER_DIR / "build_tool.spec"
ISS_PATH = INSTALLER_DIR / "RA_Build_Tool.iss"
BUILD_DIR = OUT / "build_tool"  # PyInstaller --onedir 输出
BUILD_VENV = ROOT / ".build_venv"


def get_build_python() -> str:
    """获取用于打包的 Python 解释器路径"""
    python_exe = BUILD_VENV / "Scripts" / "python.exe"
    if not python_exe.exists():
        # 自动创建构建 venv
        print("[SETUP] 创建构建虚拟环境...")
        base_python = sys.executable
        subprocess.run([base_python, "-m", "venv", str(BUILD_VENV)], check=True)
        subprocess.run([str(python_exe), "-m", "pip", "install", "pyinstaller", "PySide6"], check=True)
        # 下载 UPX 压缩工具 (减少 DLL 体积 30-40%, 可选组件)
        upx_exe = BUILD_VENV / "Scripts" / "upx.exe"
        if not upx_exe.exists():
            import urllib.request, zipfile, io
            print("[SETUP] 下载 UPX 压缩工具...")
            url = "https://github.com/upx/upx/releases/download/v4.2.4/upx-4.2.4-win64.zip"
            try:
                # 30 秒超时, 网络异常时降级 (UPX 为可选优化, 不影响打包)
                with urllib.request.urlopen(url, timeout=30) as r:
                    with zipfile.ZipFile(io.BytesIO(r.read())) as z:
                        z.extract("upx-4.2.4-win64/upx.exe", str(BUILD_VENV / "Scripts"))
                shutil.move(str(BUILD_VENV / "Scripts" / "upx-4.2.4-win64" / "upx.exe"), str(upx_exe))
                shutil.rmtree(str(BUILD_VENV / "Scripts" / "upx-4.2.4-win64"), ignore_errors=True)
                print("[SETUP] UPX 下载成功")
            except Exception as e:
                print(f"[SETUP] 警告: UPX 下载失败 ({e}), 打包将继续但 EXE 体积较大")
        print("[SETUP] 构建环境就绪")
    return str(python_exe)


def get_version_from_iss(iss_path: Path) -> str:
    """从 .iss 文件读取 AppVersion"""
    content = iss_path.read_text(encoding="utf-8")
    m = re.search(r'AppVersion=([\d.]+)', content)
    return m.group(1) if m else "1.0.0"


def update_iss_version(iss_path: Path, version: str) -> None:
    """更新 .iss 文件中的版本号"""
    content = iss_path.read_text(encoding="utf-8")
    content = re.sub(r'AppVersion=[\d.]+', f'AppVersion={version}', content)
    content = re.sub(
        r'OutputBaseFilename=.*_Setup_v[\d.]+',
        f'OutputBaseFilename=Build_Tool_Setup_v{version}',
        content,
    )
    content = re.sub(
        r'ValueName: "Version"; ValueData: "[^"]*"',
        f'ValueName: "Version"; ValueData: "{version}"',
        content,
    )
    iss_path.write_text(content, encoding="utf-8")
    print(f"[OK] 版本号已更新: {version}")


def step_pyinstaller() -> bool:
    """步骤 1: PyInstaller 打包"""
    print("\n" + "=" * 60)
    print("步骤 1/3: PyInstaller 打包")
    print("=" * 60)

    # 清理旧输出
    if OUT.exists():
        shutil.rmtree(OUT, ignore_errors=True)
        print(f"[CLEAN] 删除 {OUT.name}/")

    # 确保 srec_cat.exe 存在
    srec = ROOT / "Soft" / "srec_cat.exe"
    if not srec.exists():
        print("[ERROR] srec_cat.exe 未找到: " + str(srec))
        return False

    # 使用构建专用 venv (含 PyInstaller + PySide6)
    build_python = get_build_python()
    # 确保 UPX 在 PATH 中 (用于压缩 DLL, 体积减少 30-40%)
    build_env = os.environ.copy()
    upx_dir = str(BUILD_VENV / "Scripts")
    if Path(upx_dir, "upx.exe").exists():
        build_env["PATH"] = upx_dir + ";" + build_env.get("PATH", "")
        print("[BUILD] UPX 已启用")
    print("[BUILD] pyinstaller " + str(SPEC_PATH) + " --distpath out --workpath build")
    result = subprocess.run(
        [build_python, "-m", "PyInstaller", str(SPEC_PATH),
         "--distpath", str(OUT), "--workpath", str(ROOT / "build"), "--clean"],
        cwd=str(ROOT),
        env=build_env,
    )
    if result.returncode != 0:
        print("[ERROR] PyInstaller 打包失败")
        return False

    # 验证输出
    exe = BUILD_DIR / "build_tool.exe"
    if not exe.exists():
        print("[ERROR] build_tool.exe 未生成")
        return False
    print(f"[OK] PyInstaller 打包完成 → {exe}")
    return True


def step_copy_templates() -> bool:
    """步骤 2: 复制模板 + AI_README 到输出目录"""
    print("\n" + "=" * 60)
    print("步骤 2/3: 复制模板文件")
    print("=" * 60)

    # 安装包内 (Inno Setup 从此打包)
    pkg_dest = BUILD_DIR / "templates"
    pkg_dest.mkdir(parents=True, exist_ok=True)
    for f in TEMPLATES_DIR.glob("*"):
        if f.is_file():
            shutil.copy2(f, pkg_dest / f.name)
    print(f"[OK] {len(list(TEMPLATES_DIR.glob('*')))} 个模板 → build_tool/templates/")
    return True


def step_inno_setup(version: str) -> bool:
    """步骤 3: Inno Setup 编译"""
    print("\n" + "=" * 60)
    print("步骤 3/3: Inno Setup 编译安装包")
    print("=" * 60)

    # 更新版本号
    update_iss_version(ISS_PATH, version)

    # 查找 Inno Setup 编译器
    iscc = None
    candidates = [
        "C:/Program Files (x86)/Inno Setup 6/ISCC.exe",
        "C:/Program Files/Inno Setup 6/ISCC.exe",
        "C:/Program Files (x86)/Inno Setup 5/ISCC.exe",
    ]
    # 检查环境变量/路径
    for c in candidates:
        if os.path.isfile(c):
            iscc = c
            break
    if not iscc:
        # 尝试 PATH
        found = shutil.which("ISCC.exe") or shutil.which("iscc")
        if found:
            iscc = found

    if not iscc:
        print("[WARN] Inno Setup Compiler (ISCC.exe) 未找到")
        print("       请手动用 Inno Setup Compiler 打开 installer/RA_Build_Tool.iss 并编译")
        print(f"       预期输出: dist/RA_Build_Tool_Setup_v{version}.exe")
        return True  # 不阻止流程

    print(f"[BUILD] {iscc} \"{ISS_PATH}\"")
    result = subprocess.run([iscc, str(ISS_PATH)], cwd=str(ROOT))
    if result.returncode != 0:
        print("[ERROR] Inno Setup 编译失败")
        return False

    setup_exe = OUT / f"Build_Tool_Setup_v{version}.exe"
    if setup_exe.exists():
        size_mb = setup_exe.stat().st_size / (1024 * 1024)
        print(f"\n[OK] 安装包已生成 → {setup_exe} ({size_mb:.1f} MB)")
        return True
    else:
        print("[ERROR] 安装包未生成")
        return False


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="RA Build Tool 一键打包发布")
    parser.add_argument("version", nargs="?", default=None, help="版本号 (如 1.0.1)")
    parser.add_argument("--pyinst-only", action="store_true", help="仅 PyInstaller 打包")
    parser.add_argument("--inno-only", action="store_true", help="仅 Inno Setup 编译")
    args = parser.parse_args()

    # 读取版本号
    version = args.version or get_version_from_iss(ISS_PATH)
    print(f"RA Build Tool 打包发布 — v{version}")

    success = True

    if not args.inno_only:
        if not step_pyinstaller():
            success = False
        if not step_copy_templates():
            success = False

    if not args.pyinst_only and success:
        if not step_inno_setup(version):
            success = False

    if success:
        # 完整构建: 清理 PyInstaller 中间产物 (先清理，避免大小写冲突)
        if not args.pyinst_only:
            leftover = OUT / "build_tool.exe"
            if leftover.exists():
                leftover.unlink()
            if BUILD_DIR.exists():
                shutil.rmtree(BUILD_DIR, ignore_errors=True)

        # 工程模板 → out/Build_Tool/ (先清理避免残留旧模板, 再复制)
        proj_bt = OUT / "Build_Tool"
        if proj_bt.exists():
            shutil.rmtree(proj_bt, ignore_errors=True)
        proj_bt.mkdir(parents=True, exist_ok=True)
        for f in TEMPLATES_DIR.glob("*"):
            if f.is_file():
                shutil.copy2(f, proj_bt / f.name)

        # AI_README.md → out/Build_Tool/
        (proj_bt / "AI_README.md").write_text("""\
# Build_Tool -- CLI Reference

## Commands
  build_tool                    Launch GUI
  build_tool --status           Query project/toolchain
  build_tool --json             Build with JSON output
  build_tool --clean            Clean rebuild
  build_tool -p <path>          Specify project root
  build_tool -f <file>          Specify project file (Keil multi-project)
  build_tool --timestamp        Update Message.h timestamp
  build_tool --post-build       Run post-build (hex->s19 + bootloader)
  build_tool --init [path]      Initialize project scaffold

## Exit Codes
  0 = Success  1 = Build failed  2 = Config error
""", encoding="utf-8")

        print("\n" + "=" * 60)
        print(f"[OK] 打包完成! 输出: {OUT.name}/")
        for f in sorted(OUT.glob("*")):
            if f.is_file():
                size_mb = f.stat().st_size / (1024 * 1024)
                print(f"  {f.name} ({size_mb:.1f} MB)")
            elif f.is_dir():
                print(f"  {f.name}/")
        print("=" * 60)
        sys.exit(0)
    else:
        print("\n[FAIL] 打包失败, 请检查错误信息")
        sys.exit(1)


if __name__ == "__main__":
    main()
