# -*- mode: python ; coding: utf-8 -*-
# build_tool.spec — PyInstaller 打包配置 (--onedir 模式)
# 用法: pyinstaller build_tool.spec
# 输出: dist/build_tool/  (目录, 含 EXE + 依赖 DLL + srec_cat.exe)

from pathlib import Path

ROOT = Path(SPECPATH)  # SPECPATH = .spec 文件所在目录 = installer/
SOFT = ROOT.parent / "Soft"  # Soft/ 在项目根目录下

a = Analysis(
    [str(SOFT / "gui_entry.py")],
    pathex=[str(SOFT)],
    binaries=[
        # srec_cat.exe 打包到输出根目录, tool_config.find_srec_cat() 从此查找
        (str(SOFT / "srec_cat.exe"), "."),
    ],
    datas=[],
    hiddenimports=[
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'configparser',
        'xml.etree.ElementTree',
        'concurrent.futures',
        'threading',
        'json',
        'argparse',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
        # 未使用的 PySide6 Qt 模块 (仅需 QtCore/QtGui/QtWidgets)
        'PySide6.QtNetwork', 'PySide6.QtOpenGL', 'PySide6.QtSvg',
        'PySide6.QtPrintSupport', 'PySide6.QtTest', 'PySide6.QtHelp',
        'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQml',
        'PySide6.QtDesigner', 'PySide6.QtDBus', 'PySide6.QtConcurrent',
        'PySide6.QtStateMachine', 'PySide6.QtSql', 'PySide6.QtXml',
        'PySide6.QtWebEngine', 'PySide6.QtWebEngineCore',
        'PySide6.QtWebChannel', 'PySide6.QtWebSockets',
        'PySide6.QtMultimedia', 'PySide6.QtBluetooth',
        'PySide6.QtSensors', 'PySide6.QtSerialPort',
        'PySide6.QtPositioning', 'PySide6.QtLocation',
        'PySide6.QtNfc', 'PySide6.QtRemoteObjects',
        'PySide6.Qt3DCore', 'PySide6.Qt3DInput', 'PySide6.Qt3DRender',
        'PySide6.QtCharts', 'PySide6.QtDataVisualization',
        'PySide6.QtTextToSpeech', 'PySide6.QtPdf',
        'PySide6.QtOpenGLWidgets', 'PySide6.QtSvgWidgets',
    ],
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='build_tool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    upx_exclude=[],
    console=False,  # GUI 模式: 不需要控制台, exit code 也能正确传递
    icon=str(SOFT / "icon.ico") if (SOFT / "icon.ico").exists() else None,
)

# --onedir: 收集所有依赖文件到 out/build_tool/
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=True,
    upx=True,
    upx_exclude=[],
    name='build_tool',
)
