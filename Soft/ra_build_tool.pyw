#!/usr/bin/env python
"""
ra_build_tool.pyw -- Build_Tool GUI (PySide6)

主窗口, 4 个页签: 构建 | 配置 | 工程文件 | 日志
"""

from __future__ import annotations

import os, re, shutil, sys, subprocess
from pathlib import Path
from datetime import datetime

# Windows: 禁止所有子进程弹出控制台窗口 (防重复应用)
if sys.platform == "win32" and not getattr(subprocess.Popen, "_noconsole", False):
    _orig_popen = subprocess.Popen
    class _NoWinPopen(_orig_popen):
        _noconsole = True
        def __init__(self, *args, **kwargs):
            if "creationflags" not in kwargs:
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            super().__init__(*args, **kwargs)
    subprocess.Popen = _NoWinPopen

# ---- PySide6 import ----
import sys as _sys
from pathlib import Path as _Path
_script_dir = str(_Path(__file__).resolve().parent)
_tool_dir = str(_Path(__file__).resolve().parent.parent)
if _script_dir not in _sys.path:
    _sys.path.insert(0, _script_dir)

try:
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QTabWidget, QWidget, QVBoxLayout, QHBoxLayout,
        QFormLayout, QGroupBox, QLineEdit, QPushButton, QCheckBox, QComboBox,
        QPlainTextEdit, QTextEdit, QProgressBar, QLabel, QFileDialog, QMessageBox,
        QTreeView, QSpinBox, QFrame, QScrollArea, QScrollBar, QListWidget,
    )
    from PySide6.QtCore import Qt, QSize
    from PySide6.QtWidgets import QHeaderView
    from PySide6.QtGui import (
        QFont, QColor, QTextCharFormat, QSyntaxHighlighter,
        QStandardItemModel, QStandardItem, QPalette, QFontDatabase,
    )
except ImportError:
    print("PySide6 未安装. 请运行: python -m pip install PySide6")
    sys.exit(1)

from config_manager import ConfigManager, get_config
from build_worker import BuildWorker


# ============================================================
# 全局 Stylesheet (Fusion 暗色主题)
# ============================================================

STYLE = """
/* ---- 全局 ---- */
QMainWindow, QDialog {
    background-color: #1a1d23;
    color: #e1e4e8;
}
QWidget {
    font-size: 12px;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}

/* ---- Tab 控件 ---- */
QTabWidget::pane {
    border: 1px solid #2d333b;
    background: #1a1d23;
    border-radius: 0;
}
QTabBar::tab {
    background: #22262e;
    color: #8b949e;
    border: none;
    padding: 6px 18px;
    margin-right: 1px;
    font-size: 12px;
}
QTabBar::tab:selected {
    background: #1a1d23;
    color: #58a6ff;
    border-bottom: 2px solid #58a6ff;
}
QTabBar::tab:hover:!selected {
    color: #c9d1d9;
    background: #2d333b;
}

/* ---- 分组框 ---- */
QGroupBox {
    border: 1px solid #2d333b;
    border-radius: 5px;
    margin-top: 10px;
    padding: 12px 10px 8px 10px;
    font-weight: bold;
    color: #c9d1d9;
    font-size: 12px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
}

/* ---- 按钮 - 主操作 ---- */
QPushButton#btnBuild {
    background-color: #238636;
    color: #ffffff;
    border: 1px solid #2ea043;
    border-radius: 5px;
    padding: 7px 22px;
    font-weight: bold;
    font-size: 13px;
    min-height: 32px;
}
QPushButton#btnBuild:hover {
    background-color: #2ea043;
}
QPushButton#btnBuild:pressed {
    background-color: #196c2e;
}
QPushButton#btnBuild:disabled {
    background-color: #21262d;
    color: #484f58;
    border-color: #30363d;
}

/* ---- 按钮 - 次要操作 ---- */
QPushButton {
    background-color: #21262d;
    color: #c9d1d9;
    border: 1px solid #30363d;
    border-radius: 5px;
    padding: 5px 14px;
    min-height: 24px;
}
QPushButton:hover {
    background-color: #30363d;
    color: #f0f6fc;
}
QPushButton:pressed {
    background-color: #0d1117;
}
QPushButton:disabled {
    background-color: #161b22;
    color: #484f58;
    border-color: #21262d;
}

/* ---- 按钮 - 危险/取消 ---- */
QPushButton#btnCancel {
    background-color: #da3633;
    color: #ffffff;
    border-color: #f85149;
}
QPushButton#btnCancel:hover {
    background-color: #f85149;
}
QPushButton#btnCancel:disabled {
    background-color: #21262d;
    color: #484f58;
    border-color: #30363d;
}

/* ---- 行编辑 / 下拉框 / 数字框 ---- */
QLineEdit, QComboBox, QSpinBox {
    background-color: #0d1117;
    color: #e1e4e8;
    border: 1px solid #30363d;
    border-radius: 4px;
    padding: 4px 8px;
    min-height: 22px;
    font-size: 12px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #58a6ff;
}
QLineEdit:read-only {
    background-color: #161b22;
    color: #8b949e;
}
QComboBox::drop-down {
    border: none;
    padding-right: 6px;
}
QComboBox QAbstractItemView {
    background-color: #0d1117;
    color: #e1e4e8;
    border: 1px solid #30363d;
    selection-background-color: #1f6feb;
}

QSpinBox::up-button, QSpinBox::down-button {
    background: #21262d;
    border: 1px solid #30363d;
    width: 18px;
}

/* ---- 复选框 ---- */
QCheckBox {
    color: #c9d1d9;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #30363d;
    border-radius: 3px;
    background: #0d1117;
}
QCheckBox::indicator:checked {
    background: #1f6feb;
    border-color: #1f6feb;
}

/* ---- 进度条 ---- */
QProgressBar {
    border: 1px solid #30363d;
    border-radius: 4px;
    background: #0d1117;
    text-align: center;
    color: #e1e4e8;
    height: 20px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1f6feb, stop:1 #58a6ff);
    border-radius: 3px;
}

/* ---- 控制台 (暗色终端风) ---- */
QPlainTextEdit#console {
    background-color: #0d1117;
    color: #c9d1d9;
    border: 1px solid #2d333b;
    border-radius: 6px;
    padding: 8px;
    font-family: "Consolas", "Cascadia Code", "Courier New", monospace;
    font-size: 12px;
    selection-background-color: #264f78;
}

/* ---- 树形视图 ---- */
QTreeView {
    background-color: #0d1117;
    color: #e1e4e8;
    border: 1px solid #2d333b;
    border-radius: 6px;
    alternate-background-color: #161b22;
}
QTreeView::item:hover {
    background-color: #1f2836;
}
QTreeView::item:selected {
    background-color: #1f6feb;
}

/* ---- 标签 ---- */
QLabel {
    color: #c9d1d9;
}
QLabel#stepLabel {
    color: #8b949e;
    font-size: 12px;
}
QLabel#summaryLabel {
    color: #8b949e;
    font-size: 12px;
    padding: 4px 0;
}

/* ---- 状态栏 ---- */
QStatusBar {
    background: #161b22;
    color: #8b949e;
    border-top: 1px solid #2d333b;
    font-size: 12px;
    padding: 3px 8px;
}

/* ---- 滚动条 ---- */
QScrollBar:vertical {
    background: #1a1d23;
    width: 10px;
    border: none;
}
QScrollBar::handle:vertical {
    background: #30363d;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: #484f58;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #1a1d23;
    height: 10px;
}
QScrollBar::handle:horizontal {
    background: #30363d;
    border-radius: 5px;
    min-width: 30px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

/* ---- 分割线 ---- */
QFrame#separator {
    background: #2d333b;
    max-height: 1px;
}
"""


# ============================================================
# ANSI → HTML 转换 (GCC 颜色码直接映射)
# ============================================================

_ANSI_RE = re.compile(r"\x1b\[([0-9;]*)m|\x1b\[K")

# GCC -fdiagnostics-color 的 ANSI SGR 参数 → CSS 映射
_ANSI_MAP: dict[str, str] = {
    "0":     "color:#c9d1d9;font-weight:normal",       # reset
    "01":    "font-weight:bold",                         # bold
    "1":     "font-weight:bold",
    "01;31": "color:#f85149;font-weight:bold",          # bold red    = error
    "31":    "color:#f85149",                            # red
    "01;35": "color:#d29922;font-weight:bold",          # bold magenta= warning
    "35":    "color:#d29922",                            # magenta
    "01;36": "color:#79c0ff;font-weight:bold",          # bold cyan   = note/file
    "36":    "color:#79c0ff",                            # cyan
    "01;32": "color:#56d364;font-weight:bold",          # bold green  = success
    "32":    "color:#56d364",                            # green
    "01;34": "color:#58a6ff;font-weight:bold",          # bold blue
    "34":    "color:#58a6ff",                            # blue
}


# ---- 正则高亮规则 (无 ANSI 码时回退) ----
_RE_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^\[\d{2}:\d{2}:\d{2}\]"),        'color:#484f58'),                 # 时间戳
    (re.compile(r"\berror\b:", re.IGNORECASE),      'color:#f85149;font-weight:bold'), # error
    (re.compile(r"\bwarning\b:", re.IGNORECASE),    'color:#d29922;font-weight:bold'), # warning
    (re.compile(r"\[OK\]|Built target|成功|Done\."), 'color:#56d364;font-weight:bold'), # success
    (re.compile(r"^\[\s*\d+%\]"),                   'color:#79c0ff'),                  # cmake %
    (re.compile(r"Building|Linking|Invoking"),      'color:#79c0ff'),                  # build
    (re.compile(r"\[STEP\]|\[CMD\]|\[Pre-build\]|\[Post-build\]|\[Timestamp\]"),
                                                     'color:#58a6ff;font-weight:bold'), # 步骤/命令
    (re.compile(r"^\s+note:", re.IGNORECASE),       'color:#6e7681'),                  # note
    (re.compile(r"in function|collect2\.exe"),      'color:#6e7681'),                  # 细节
    (re.compile(r"^>>>"),                            'color:#6e7681'),                  # CMake comment
    (re.compile(r"^\s+text\s+data\s+bss|^\s+\d+\s+\d+\s+\d+|dec\s+hex\s+filename"),
                                                     'color:#7ee787'),                  # size table
    (re.compile(r"[A-Za-z]:[/\\]\S+"),               'color:#a5a5d0'),                  # 路径
]


def _regex_highlight(text: str) -> str:
    """无 ANSI 码时用正则模式着色, 返回 HTML"""
    html = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # 找出所有匹配区间, 按位置排序, 重叠时取最长
    spans: list[tuple[int, int, str]] = []
    for pat, style in _RE_PATTERNS:
        for m in pat.finditer(text):
            spans.append((m.start(), m.end(), style))
    if not spans:
        return html

    spans.sort(key=lambda x: (x[0], -(x[1] - x[0])))  # 按起点升序, 长度降序
    merged: list[tuple[int, int, str]] = []
    for s, e, style in spans:
        if merged and s < merged[-1][1]:
            continue  # 被前面更长的匹配覆盖, 跳过
        merged.append((s, e, style))
        merged.sort(key=lambda x: x[0])

    result: list[str] = []
    pos = 0
    for s, e, style in merged:
        if s > pos:
            result.append(html[pos:s])
        result.append(f'<span style="{style}">')
        result.append(html[s:e])
        result.append('</span>')
        pos = e
    if pos < len(html):
        result.append(html[pos:])
    return "".join(result)


_HAS_ANSI = re.compile(r"\x1b\[")  # 快速检测是否有 ANSI 码


def _ansi_to_html(text: str) -> str:
    """将含 ANSI 转义码的文本转为 HTML 片段"""
    html = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    parts: list[str] = []
    pos = 0
    open_span = False

    for m in _ANSI_RE.finditer(text):
        pre = html[pos:m.start()]
        if pre:
            parts.append(pre)
        pos = m.end()

        if m.group(0) == "\x1b[K":
            continue

        params = m.group(1) or "0"
        if params in ("0", "", "00"):
            if open_span:
                parts.append("</span>")
                open_span = False
        elif params in _ANSI_MAP:
            if open_span:
                parts.append("</span>")
            parts.append(f'<span style="{_ANSI_MAP[params]}">')
            open_span = True
        else:
            # 模糊匹配: 包含已知前缀
            for key in sorted(_ANSI_MAP, key=len, reverse=True):
                if params.startswith(key) and (len(params) == len(key) or params[len(key)] == ";"):
                    if open_span:
                        parts.append("</span>")
                    parts.append(f'<span style="{_ANSI_MAP[key]}">')
                    open_span = True
                    break

    tail = html[pos:]
    if tail:
        parts.append(tail)
    if open_span:
        parts.append("</span>")

    return "".join(parts)


class AnsiConsole(QTextEdit):
    """支持 ANSI 转义码的控制台, 批量追加后一次性渲染"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(QFont("Consolas", 11))
        self._lines: list[str] = []

    def append_ansi(self, text: str) -> None:
        """追加一行 — 有 ANSI 码用 ANSI 着色, 否则用正则匹配"""
        if _HAS_ANSI.search(text):
            self._lines.append(_ansi_to_html(text))
        else:
            self._lines.append(_regex_highlight(text))

    def flush(self, max_lines: int = 500) -> None:
        """渲染到控件 (限制最大行数防止内存膨胀)"""
        if len(self._lines) > max_lines:
            self._lines = self._lines[-max_lines:]
        html_body = "".join(
            f"<pre style='margin:0;white-space:pre;'>{line}</pre>" for line in self._lines
        )
        self.setHtml(f"<body style='background:#0d1117;color:#c9d1d9;'>{html_body}</body>")
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def clear_console(self) -> None:
        self._lines.clear()
        self.setHtml("")


# ============================================================
# 构建页签
# ============================================================

class BuildTab(QWidget):

    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self._config = config
        self._worker: BuildWorker | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        # 构建按钮栏
        bar = QFrame()
        bar.setStyleSheet("QFrame { background: #161b22; border-radius: 8px; }")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(12, 10, 12, 10)

        self._btn_build = QPushButton("▶  编译 (Build)")
        self._btn_build.setObjectName("btnBuild")
        self._btn_build.clicked.connect(self._start_build)
        self._btn_clean = QPushButton("清理编译 (Clean)")
        self._btn_clean.clicked.connect(self._start_clean_build)
        self._btn_gen = QPushButton("仅生成 CMakeLists.txt")
        self._btn_gen.clicked.connect(self._start_generate_only)
        self._btn_cancel = QPushButton("取消 (Cancel)")
        self._btn_cancel.setObjectName("btnCancel")
        self._btn_cancel.clicked.connect(self._cancel_build)
        self._btn_cancel.setEnabled(False)

        bar_layout.addWidget(self._btn_build)
        bar_layout.addWidget(self._btn_clean)
        bar_layout.addWidget(self._btn_gen)
        bar_layout.addWidget(self._btn_cancel)
        bar_layout.addStretch()
        btn_output = QPushButton("打开输出目录")
        btn_output.clicked.connect(self._open_output)
        bar_layout.addWidget(btn_output)
        layout.addWidget(bar)

        # 步骤标签
        self._step_label = QLabel("就绪 — 点击「编译」开始构建")
        self._step_label.setObjectName("stepLabel")
        layout.addWidget(self._step_label)

        # 进度条
        self._progress = QProgressBar()
        self._progress.setVisible(False)
        self._progress.setFixedHeight(22)
        layout.addWidget(self._progress)

        # 控制台 (ANSI 颜色支持)
        self._console = AnsiConsole()
        self._console.setObjectName("console")
        layout.addWidget(self._console, 1)

        # 分割线
        sep = QFrame()
        sep.setObjectName("separator")
        layout.addWidget(sep)

        # 摘要栏
        self._summary = QLabel("警告: 0   错误: 0   耗时: —")
        self._summary.setObjectName("summaryLabel")
        layout.addWidget(self._summary)

    def _start_build(self):
        self._run_build(clean=False, generate_only=False)

    def _start_clean_build(self):
        self._run_build(clean=True, generate_only=False)

    def _start_generate_only(self):
        self._run_build(clean=False, generate_only=True)

    def _run_build(self, clean: bool, generate_only: bool) -> None:
        self._config.save()
        self._console.clear_console()
        self._progress.setVisible(True)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)
        self._step_label.setText("启动构建...")

        for btn in [self._btn_build, self._btn_clean, self._btn_gen]:
            btn.setEnabled(False)
        self._btn_cancel.setEnabled(True)

        self._worker = BuildWorker(
            config=self._config,
            clean_first=clean,
            verbose=self._config.getboolean("build", "verbose"),
            generate_only=generate_only,
        )
        self._worker.log_line.connect(self._on_log)
        self._worker.progress.connect(self._on_progress)
        self._worker.step_changed.connect(self._on_step)
        self._worker.build_finished.connect(self._on_finish)
        self._worker.start()

    def _cancel_build(self):
        if self._worker:
            self._worker.cancel()
            self._worker.wait(3000)  # 等最多3秒让线程退出
        self._btn_cancel.setEnabled(False)

    def _open_output(self):
        out_dir = self._config.project_root / self._config.get("output", "output_dir", "Output")
        out_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(out_dir))

    def _on_log(self, text: str):
        # 支持批量发射 (多行用 \n 连接), 逐行追加到控制台
        for line in text.split("\n"):
            if line.strip():
                self._console.append_ansi(line)
        self._console.flush()

    def _on_progress(self, cur: int, total: int, name: str):
        if total > 0:
            self._progress.setValue(int(cur * 100 / total))

    def _on_step(self, text: str):
        self._step_label.setText(text)
        self._console.flush()  # 每步开始时刷新之前积累的日志

    def _on_finish(self, ok: bool, w: int, e: int, elapsed: float):
        for btn in [self._btn_build, self._btn_clean, self._btn_gen]:
            btn.setEnabled(True)
        self._btn_cancel.setEnabled(False)
        if self._worker:
            self._worker.wait(3000)  # 等待线程真正结束
            self._worker = None

        self._progress.setValue(100 if ok else 0)
        if ok:
            self._step_label.setText("✅ 编译成功")
            self._step_label.setStyleSheet("color: #56d364; font-size: 12px;")
        else:
            self._step_label.setText("❌ 编译失败")
            self._step_label.setStyleSheet("color: #f85149; font-size: 12px;")

        self._console.flush()
        self._summary.setText(
            f"警告: {w}   错误: {e}   耗时: {elapsed:.1f}s"
        )


# ============================================================
# 配置页签
# ============================================================

class ConfigTab(QWidget):

    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self._config = config
        self._loading = False  # 防止 _load_config 触发 _auto_save
        self._setup_ui()
        self._load_config()

    def _setup_ui(self) -> None:
        # 外层布局: QScrollArea 包内容
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        # === 工程 (Project) ===
        g = QGroupBox("工程 (Project)")
        f = QFormLayout(g)
        f.setSpacing(6); f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._proj_root = QLineEdit()
        btn = QPushButton("浏览..."); btn.setFixedWidth(64)
        btn.clicked.connect(self._browse_project)
        btn_scan = QPushButton("搜索工程文件"); btn_scan.setFixedWidth(100)
        btn_scan.setToolTip("在根目录中自动搜索 .cproject / .uvprojx 文件并解析配置")
        btn_scan.clicked.connect(self._auto_scan_project)
        r = QHBoxLayout(); r.addWidget(self._proj_root); r.addWidget(btn); r.addWidget(btn_scan)
        f.addRow("根目录", r)
        self._proj_type = QLabel()
        f.addRow("工程类型", self._proj_type)
        # .cproject 路径
        self._cproject_path = QLineEdit()
        self._cproject_path.setPlaceholderText(".cproject  (相对于工程根目录)")
        self._cproject_path.setToolTip(
            ".cproject / .uvprojx 文件路径, 相对于工程根目录.\n"
            "默认: .cproject (工程根目录下)\n"
            "例: E2Studio_Prj/.cproject (已移入子目录时)"
        )
        btn_cp = QPushButton("浏览..."); btn_cp.setFixedWidth(64)
        btn_cp.clicked.connect(self._browse_cproject)
        r2 = QHBoxLayout(); r2.addWidget(self._cproject_path); r2.addWidget(btn_cp)
        f.addRow("工程文件路径", r2)
        layout.addWidget(g)

        # === 源文件目录 (Source Dirs) (仅 e2studio/GCC) ===
        g = QGroupBox("源码目录 (Source Dirs)")
        self._group_src = g
        f = QFormLayout(g); f.setSpacing(6)
        self._src_list = QListWidget()
        self._src_list.setMaximumHeight(120)
        f.addRow("扫描目录", self._src_list)
        row_src = QHBoxLayout()
        btn_add = QPushButton("+ 添加"); btn_add.clicked.connect(lambda: (self._add_src_dir(), self._auto_save()))
        btn_rm = QPushButton("- 移除"); btn_rm.clicked.connect(lambda: (self._remove_src_dir(), self._auto_save()))
        row_src.addWidget(btn_add); row_src.addWidget(btn_rm); row_src.addStretch()
        f.addRow("", row_src)
        layout.addWidget(g)

        # === 链接脚本 (Linker Script) (仅 e2studio/GCC) ===
        g = QGroupBox("链接脚本 (Linker Script)")
        self._group_linker = g
        f = QFormLayout(g); f.setSpacing(6)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._linker_script = QLineEdit()
        self._linker_script.setPlaceholderText("留空则自动扫描 script/*.ld")
        f.addRow("路径", self._linker_script)
        layout.addWidget(g)

        # === 工具链 (Toolchain) ===
        g = QGroupBox("工具链 (Toolchain)")
        f = QFormLayout(g)
        f.setSpacing(6); f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        def _tc_row(placeholder: str):
            """创建工具链行: 返回 (QLineEdit, QPushButton, QWidget容器标签, QWidget容器)"""
            le = QLineEdit(); le.setPlaceholderText(placeholder)
            btn = QPushButton("浏览..."); btn.setFixedWidth(64)
            container = QWidget()
            row = QHBoxLayout(container)
            row.setContentsMargins(0, 0, 0, 0); row.addWidget(le); row.addWidget(btn)
            lbl = QLabel()
            return le, btn, lbl, container

        self._tc_arm, btn, self._lbl_tc_arm, self._row_tc_arm = _tc_row("C:/.../arm-none-eabi-gcc.exe")
        self._lbl_tc_arm.setText("ARM GCC")
        btn.clicked.connect(lambda: self._browse_exe(self._tc_arm, "arm-none-eabi-gcc"))
        f.addRow(self._lbl_tc_arm, self._row_tc_arm)

        self._tc_cmake, btn, self._lbl_tc_cmake, self._row_tc_cmake = _tc_row("C:/.../cmake.exe")
        self._lbl_tc_cmake.setText("CMake")
        btn.clicked.connect(lambda: self._browse_exe(self._tc_cmake, "cmake"))
        f.addRow(self._lbl_tc_cmake, self._row_tc_cmake)

        self._tc_make, btn, self._lbl_tc_make, self._row_tc_make = _tc_row("C:/.../mingw32-make.exe")
        self._lbl_tc_make.setText("Make")
        btn.clicked.connect(lambda: self._browse_exe(self._tc_make, "mingw32-make"))
        f.addRow(self._lbl_tc_make, self._row_tc_make)

        self._tc_keil, btn, self._lbl_tc_keil, self._row_tc_keil = _tc_row("C:/Keil_v5/UV4/UV4.exe")
        self._lbl_tc_keil.setText("Keil UV4")
        btn.clicked.connect(lambda: self._browse_exe(self._tc_keil, "UV4"))
        f.addRow(self._lbl_tc_keil, self._row_tc_keil)
        layout.addWidget(g)

        # === 构建设置 (仅 e2studio/GCC) ===
        g = QGroupBox("构建设置 (Build Settings)")
        self._group_build = g
        f = QFormLayout(g); f.setSpacing(6)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._build_type = QComboBox()
        # itemData 存储原始值 (Debug/Release), 显示文本含中文说明
        self._build_type.addItem("Debug (调试: -Og, 可断点单步, 代码较大)", "Debug")
        self._build_type.addItem("Release (发布: -O2, 速度/体积优化, 无调试符号)", "Release")
        self._build_type.setToolTip(
            "Debug: -Og -g3  轻量优化 + 完整调试符号, 适合 J-Link/OCD 调试\n"
            "Release: -O2 -g0  速度优化 + 无调试符号, 代码更小, 适合量产烧录"
        )
        f.addRow("构建类型", self._build_type)
        self._jobs = QSpinBox(); self._jobs.setRange(0, 64)
        self._jobs.setToolTip("同时编译的文件数, 0=自动取CPU核数. 例: 8核CPU设8, 编译快8倍")
        f.addRow("并行任务 (0=自动)", self._jobs)
        self._verbose = QCheckBox("详细输出 (显示完整 gcc/cmake 命令行)")
        self._verbose.setToolTip("开启: 日志显示每条 gcc 编译命令. 关闭: 仅显示进度百分比. 排查编译问题时开启.")
        f.addRow("", self._verbose)
        layout.addWidget(g)

        # === 输出 (Output) ===
        g = QGroupBox("输出 (Output)")
        f = QFormLayout(g); f.setSpacing(6)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._output_dir = QLineEdit()
        self._output_dir.setPlaceholderText("相对于工程根目录，如: Output")
        f.addRow("输出目录 (相对路径)", self._output_dir)
        self._gen_s19 = QCheckBox("生成 .s19 升级文件")
        self._merge_bl = QCheckBox("合并 Bootloader 到输出 HEX")
        f.addRow("", self._gen_s19); f.addRow("", self._merge_bl)
        layout.addWidget(g)

        # === Message.h ===
        g = QGroupBox("构建时间戳 (Message.h)")
        f = QFormLayout(g); f.setSpacing(6)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._msg_dir = QLineEdit()
        self._msg_dir.setPlaceholderText("相对于工程根目录，默认: Build_Tool")
        f.addRow("存放目录 (相对路径)", self._msg_dir)
        self._msg_auto = QCheckBox("编译前自动更新时间戳")
        f.addRow("", self._msg_auto)
        layout.addWidget(g)

        # === Bootloader ===
        g = QGroupBox("Bootloader")
        f = QFormLayout(g); f.setSpacing(6)
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self._bl_path = QLineEdit(); self._bl_path.setReadOnly(True)
        btn_imp = QPushButton("导入..."); btn_imp.clicked.connect(self._import_bl)
        btn_clr = QPushButton("清除"); btn_clr.clicked.connect(self._clear_bl)
        r = QHBoxLayout(); r.addWidget(self._bl_path); r.addWidget(btn_imp); r.addWidget(btn_clr)
        f.addRow("路径", r)
        layout.addWidget(g)

        # 操作按钮
        r = QHBoxLayout()
        b = QPushButton("恢复默认值"); b.clicked.connect(self._reset)
        r.addWidget(b); r.addStretch()
        layout.addLayout(r)
        layout.addStretch()

        # 所有可编辑控件变更时自动保存
        self._proj_root.textChanged.connect(lambda: self._auto_save())
        self._tc_arm.textChanged.connect(lambda: self._auto_save())
        self._tc_cmake.textChanged.connect(lambda: self._auto_save())
        self._tc_make.textChanged.connect(lambda: self._auto_save())
        self._tc_keil.textChanged.connect(lambda: self._auto_save())
        self._cproject_path.textChanged.connect(lambda: self._auto_save())
        self._linker_script.textChanged.connect(lambda: self._auto_save())
        self._build_type.currentIndexChanged.connect(lambda: self._auto_save())
        self._jobs.valueChanged.connect(lambda: self._auto_save())
        self._verbose.stateChanged.connect(lambda: self._auto_save())
        self._output_dir.textChanged.connect(lambda: self._auto_save())
        self._gen_s19.stateChanged.connect(lambda: self._auto_save())
        self._merge_bl.stateChanged.connect(lambda: self._auto_save())
        self._msg_dir.textChanged.connect(lambda: self._auto_save())
        self._msg_auto.stateChanged.connect(lambda: self._auto_save())

        scroll.setWidget(content)

    # ---- 加载/保存 ----
    def _load_config(self) -> None:
        self._loading = True  # 暂停自动保存
        c = self._config
        self._proj_root.setText(str(c.project_root))
        pt = c.get("project", "project_type", "")
        self._proj_type.setText(f"类型: {pt}" if pt else "类型: (未检测)")
        self._cproject_path.setText(c.get("project", "cproject_path", ".cproject"))
        self._linker_script.setText(c.get("project", "linker_script", ""))
        # 源码目录列表
        src = c.get("project", "source_dirs", "user,src,ra_gen,ra")
        self._src_list.clear()
        for d in src.split(","):
            d = d.strip()
            if d:
                self._src_list.addItem(d)
        build_type_raw = c.get("build", "build_type", "Debug")
        idx = self._build_type.findData(build_type_raw)
        if idx >= 0:
            self._build_type.setCurrentIndex(idx)
        self._jobs.setValue(c.getint("build", "parallel_jobs", 0))
        self._verbose.setChecked(c.getboolean("build", "verbose"))
        self._output_dir.setText(c.get("output", "output_dir", "Output"))
        self._gen_s19.setChecked(c.getboolean("output", "generate_s19", True))
        self._merge_bl.setChecked(c.getboolean("output", "merge_bootloader", True))
        self._msg_dir.setText(c.get("message_h", "message_h_dir", "Build_Tool"))
        self._msg_auto.setChecked(c.getboolean("message_h", "auto_timestamp", True))
        self._tc_arm.setText(c.get("toolchain", "arm_gcc_dir", ""))
        self._tc_cmake.setText(c.get("toolchain", "cmake_exe", ""))
        self._tc_make.setText(c.get("toolchain", "make_exe", ""))
        self._tc_keil.setText(c.get("toolchain", "keil_uv4_exe", ""))
        self._bl_path.setText(c.get("bootloader", "bootloader_path", ""))
        # 自动检测 bootloader: 若未配置或文件不存在, 在工具目录中查找
        bl_text = self._bl_path.text()
        if not bl_text or not (c.project_root / bl_text).exists():
            bl_found = c._detect_bootloader()
            if bl_found:
                c.set("bootloader", "bootloader_path", bl_found)
                c.save()
                self._bl_path.setText(bl_found)
        self._update_tc_status()
        self._update_visibility()
        self._loading = False  # 加载完成, 后续变更触发自动保存

    def _update_visibility(self) -> None:
        """根据工程类型显示/隐藏相关配置项"""
        pt = self._config.get("project", "project_type", "")
        is_gcc = pt in ("e2studio", "generic", "")  # GCC 工程 (含未识别)
        is_keil = (pt == "keil")

        # 仅 GCC 工程需要的配置组
        self._group_src.setVisible(is_gcc)
        self._group_linker.setVisible(is_gcc)
        self._group_build.setVisible(is_gcc)

        # 工具链行: GCC 系 vs Keil
        self._lbl_tc_arm.setVisible(is_gcc); self._row_tc_arm.setVisible(is_gcc)
        self._lbl_tc_cmake.setVisible(is_gcc); self._row_tc_cmake.setVisible(is_gcc)
        self._lbl_tc_make.setVisible(is_gcc); self._row_tc_make.setVisible(is_gcc)
        self._lbl_tc_keil.setVisible(is_keil); self._row_tc_keil.setVisible(is_keil)

    def _auto_save(self) -> None:
        """任何配置项变更时自动静默保存"""
        if self._loading:
            return  # _load_config 触发的变更, 忽略
        c = self._config
        old_cproject = c.get("project", "cproject_path", ".cproject")
        c.set("project", "project_root", self._proj_root.text())
        c.set("project", "cproject_path", self._cproject_path.text())
        c.set("project", "linker_script", self._linker_script.text())
        src = ",".join(self._src_list.item(i).text() for i in range(self._src_list.count()))
        c.set("project", "source_dirs", src)
        c.set("build", "build_type", self._build_type.currentData())  # 存储原始值 (Debug/Release)
        c.set("build", "parallel_jobs", str(self._jobs.value()))
        c.set("build", "verbose", str(self._verbose.isChecked()).lower())
        c.set("output", "output_dir", self._output_dir.text())
        c.set("output", "generate_s19", str(self._gen_s19.isChecked()).lower())
        c.set("output", "merge_bootloader", str(self._merge_bl.isChecked()).lower())
        c.set("message_h", "message_h_dir", self._msg_dir.text())
        c.set("message_h", "auto_timestamp", str(self._msg_auto.isChecked()).lower())
        c.set("toolchain", "arm_gcc_dir", self._tc_arm.text())
        c.set("toolchain", "cmake_exe", self._tc_cmake.text())
        c.set("toolchain", "make_exe", self._tc_make.text())
        c.set("toolchain", "keil_uv4_exe", self._tc_keil.text())
        c.save()
        if self._cproject_path.text() != old_cproject:
            self._refresh_after_rescan()

    def _reset(self) -> None:
        self._config._auto_detect_and_save()
        self._load_config()
        QMessageBox.information(self, "配置", "已恢复为自动检测值。")

    def _update_tc_status(self) -> None:
        """更新工具链状态指示 (根据工程类型仅检查相关工具链)"""
        ok_color = "#56d364"; bad_color = "#f85149"
        pt = self._config.get("project", "project_type", "")

        if pt == "keil":
            # Keil 工程仅需 UV4.exe
            for le in [self._tc_keil]:
                p = le.text()
                ok = p and os.path.isfile(p)
                le.setStyleSheet(f"border-color: {ok_color if ok else bad_color};")
        else:
            # GCC 工程 (e2studio / generic / 未识别): 检查 ARM GCC + CMake + Make
            for le, check_name in [
                (self._tc_arm, "arm-none-eabi-gcc.exe"),
                (self._tc_cmake, ""),
                (self._tc_make, ""),
            ]:
                p = le.text()
                ok = p and os.path.isfile(p)
                if not ok and check_name and p:
                    ok = (Path(p) / check_name).is_file() if p and ("/" in p or "\\" in p) else False
                le.setStyleSheet(f"border-color: {ok_color if ok else bad_color};")

    def _refresh_after_rescan(self):
        """重新解析工程并刷新 UI"""
        self._config.reparse_project()
        self._config.save()
        self._load_config()

    def _browse_project(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "选择工程根目录", self._proj_root.text())
        if d:
            self._proj_root.setText(d)
            self._config.set_project_root(Path(d))
            self._refresh_after_rescan()
            # 自动弹窗显示结果
            QMessageBox.information(self, "工程已更新",
                f"类型: {self._config.get('project','project_type')}\n"
                f"工程文件: {self._config.get('project','cproject_path')}\n"
                f"源码目录: {self._config.get('project','source_dirs')}")

    def _auto_scan_project(self):
        """在工程根目录中自动搜索工程文件并解析"""
        self._config.set_project_root(Path(self._proj_root.text()))
        self._refresh_after_rescan()
        QMessageBox.information(self, "搜索完成",
            f"工程类型: {self._config.get('project','project_type')}\n"
            f".cproject: {self._config.get('project','cproject_path')}\n"
            f"源文件目录: {self._config.get('project','source_dirs')}")

    def _add_src_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择源码目录", str(self._config.project_root))
        if d:
            try:
                rel = str(Path(d).relative_to(self._config.project_root)).replace("\\", "/")
            except ValueError:
                rel = d.replace("\\", "/")
            # 避免重复
            for i in range(self._src_list.count()):
                if self._src_list.item(i).text() == rel:
                    return
            self._src_list.addItem(rel)

    def _remove_src_dir(self):
        for item in self._src_list.selectedItems():
            self._src_list.takeItem(self._src_list.row(item))

    def _browse_cproject(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "选择工程文件 (.cproject/.uvprojx)", str(self._config.project_root),
                                            "工程文件 (*.cproject *.uvprojx *.uvproj);;所有文件 (*)")
        if f:
            try:
                rel = str(Path(f).relative_to(self._config.project_root)).replace("\\", "/")
            except ValueError:
                rel = f.replace("\\", "/")
            self._cproject_path.setText(rel)
            self._refresh_after_rescan()  # 自动解析并刷新 source_dirs

    def _browse_exe(self, line_edit: QLineEdit, name: str) -> None:
        ext = "exe" if sys.platform == "win32" else ""
        filt = f"{name} ({name}.{ext});;所有文件 (*)" if ext else "所有文件 (*)"
        f, _ = QFileDialog.getOpenFileName(self, f"选择 {name}", line_edit.text(), filt)
        if f:
            line_edit.setText(f)

    def _import_bl(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "选择 Bootloader HEX", "", "HEX 文件 (*.hex);;所有文件 (*)")
        if f:
            self._config.set("bootloader", "bootloader_path", f)
            self._config.save()
            self._bl_path.setText(f)
            self._merge_bl.setChecked(True)
            QMessageBox.information(self, "Bootloader", f"已记录路径: {f}")

    def _clear_bl(self) -> None:
        self._config.set("bootloader", "bootloader_path", "")
        self._config.set("bootloader", "bootloader_original", "")
        self._config.save()
        self._bl_path.setText("")
        self._merge_bl.setChecked(False)
        QMessageBox.information(self, "Bootloader", "已清除。")


# ============================================================
# 工程文件树页签
# ============================================================

class ProjectTreeTab(QWidget):

    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self._config = config
        self._setup_ui()
        self.refresh()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        row = QHBoxLayout()
        row.addWidget(QLabel("源文件树 (Source Tree)"))
        btn = QPushButton("↻ 刷新"); btn.setFixedWidth(100)
        btn.clicked.connect(self.refresh)
        row.addWidget(btn)
        layout.addLayout(row)

        self._tree = QTreeView()
        self._tree.setAlternatingRowColors(True)
        self._tree.setIndentation(20)
        self._model = QStandardItemModel()
        self._model.setHorizontalHeaderLabels(["文件", "大小"])
        self._tree.setModel(self._model)
        self._tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._tree, 1)

    def refresh(self) -> None:
        self._model.clear()
        self._model.setHorizontalHeaderLabels(["文件", "大小"])
        pr = self._config.project_root
        src = self._config.get("project", "source_dirs", "user,src,ra_gen,ra")
        for sd in [s.strip() for s in src.split(",") if s.strip()]:
            d = pr / sd
            if not d.exists():
                continue
            files = sorted(
                [f for f in d.rglob("*") if f.is_file() and f.suffix in (".c", ".s", ".S", ".h")],
                key=lambda f: str(f.relative_to(d)),
            )
            di = QStandardItem(f"📁 {sd} ({len(files)} 个文件)")
            di.setCheckable(True); di.setCheckState(Qt.CheckState.Checked)
            self._model.appendRow(di)
            for f in files:
                rel = str(f.relative_to(pr).relative_to(sd))
                fi = QStandardItem(f"📄 {rel}")
                si = QStandardItem(f"{f.stat().st_size // 1024} KB")
                fi.setCheckable(True); fi.setCheckState(Qt.CheckState.Checked)
                si.setCheckable(False)
                di.appendRow([fi, si])
        self._tree.expandAll()


# ============================================================
# 主窗口
# ============================================================

class BuildToolMainWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self._config = get_config()
        self.setStyleSheet(STYLE)
        self._setup_ui()
        self._update_statusbar()

    def _setup_ui(self) -> None:
        self.setWindowTitle(f"Build_Tool — {self._config.project_name}")
        self.resize(980, 640)
        self.setMinimumSize(780, 500)

        # 首屏只初始化 BuildTab, 其余延迟加载减少启动时间
        self._tabs = QTabWidget()
        self._build_tab = BuildTab(self._config)
        self._config_tab = None   # 延迟: 首次切换到"配置"时才创建
        self._tree_tab = None     # 延迟: 首次切换到"工程文件"时才创建

        self._tabs.addTab(self._build_tab, "构建 (Build)")
        # 占位控件, 选中时替换为真实内容
        self._config_placeholder = QWidget()
        self._tree_placeholder = QWidget()
        self._tabs.addTab(self._config_placeholder, "配置 (Config)")
        self._tabs.addTab(self._tree_placeholder, "工程文件 (Files)")
        self._tabs.currentChanged.connect(self._on_tab_changed)

        self.setCentralWidget(self._tabs)

        self._status = QLabel()
        self.statusBar().addWidget(self._status, 1)

    def _on_tab_changed(self, index: int) -> None:
        """延迟加载: 首次切换到配置/工程文件页签时才创建控件"""
        if index == 1 and self._config_tab is None:
            self._config_tab = ConfigTab(self._config)
            self._tabs.removeTab(1)
            self._tabs.insertTab(1, self._config_tab, "配置 (Config)")
            self._tabs.setCurrentIndex(1)
        elif index == 2 and self._tree_tab is None:
            self._tree_tab = ProjectTreeTab(self._config)
            self._tabs.removeTab(2)
            self._tabs.insertTab(2, self._tree_tab, "工程文件 (Files)")
            self._tabs.setCurrentIndex(2)

    def closeEvent(self, event):
        """关闭窗口前等待编译线程结束"""
        worker = self._build_tab._worker
        if worker and worker.isRunning():
            worker.cancel()
            worker.wait(5000)
        event.accept()

    def _update_statusbar(self) -> None:
        c = self._config
        pt = c.get("project", "project_type", "")

        if pt == "keil":
            keil_ok = os.path.isfile(c.get("toolchain", "keil_uv4_exe", ""))
            ts = "就绪" if keil_ok else "Keil UV4 未配置"
        else:
            gcc_ok = (Path(c.get("toolchain", "arm_gcc_dir", "")) / "arm-none-eabi-gcc.exe").exists()
            cmake_ok = os.path.isfile(c.get("toolchain", "cmake_exe", "cmake"))
            ts = "就绪" if (gcc_ok and cmake_ok) else "工具链不完整"

        self._status.setText(
            f"工具链: {ts}  |  工程: {c.project_name}  |  类型: {pt or '未识别'}"
        )


# ============================================================
# 入口
# ============================================================

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("Build_Tool")

    # 设置暗色调色板作为 fallback
    p = app.palette()
    p.setColor(QPalette.ColorRole.Window, QColor("#1a1d23"))
    p.setColor(QPalette.ColorRole.WindowText, QColor("#e1e4e8"))
    p.setColor(QPalette.ColorRole.Base, QColor("#0d1117"))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor("#161b22"))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor("#21262d"))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor("#e1e4e8"))
    p.setColor(QPalette.ColorRole.Text, QColor("#e1e4e8"))
    p.setColor(QPalette.ColorRole.Button, QColor("#21262d"))
    p.setColor(QPalette.ColorRole.ButtonText, QColor("#c9d1d9"))
    p.setColor(QPalette.ColorRole.BrightText, QColor("#f85149"))
    p.setColor(QPalette.ColorRole.Highlight, QColor("#1f6feb"))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(p)

    get_config()
    w = BuildToolMainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
