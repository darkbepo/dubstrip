#!/usr/bin/python3
"""
DubStrip — desktop GUI for finding and removing non-English /
commentary audio tracks. Wraps the same logic as find_foreign_audio.py and
remove_foreign_audio.py (via audio_core.py).

Requires:  pip install PySide6
Optional:  pip install faster-whisper   (for identifying untagged tracks)
Run:       python dubstrip.py
"""

import os
import sys
import threading
import traceback
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ERROR_LOG = os.path.join(HERE, "dubstrip_error.log")


def _report_crash(exc_type, exc, tb):
    """Launched via pythonw there's no console, so a startup error would
    otherwise vanish silently. Write it to a log next to the app and show it."""
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    msg = f"DubStrip hit an error:\n\n{exc_type.__name__}: {exc}\n\n"
    if isinstance(exc, ImportError) and exc.name and exc.name.startswith("PySide6"):
        msg += (f"PySide6 isn't installed for the Python that ran the app:\n{sys.executable}\n\n"
                f"Fix: open Command Prompt and run\n\"{sys.executable}\" -m pip install PySide6\n\n")
    msg += f"Full details saved to:\n{ERROR_LOG}"
    text += f"\nPython: {sys.executable} {sys.version}\n"
    try:
        with open(ERROR_LOG, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    if sys.stderr:
        sys.stderr.write(text)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        if QApplication.instance() is not None:
            QMessageBox.critical(None, "DubStrip", msg)
            return
    except Exception:
        pass
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, "DubStrip", 0x10)


sys.excepthook = _report_crash

try:
    import PySide6  # noqa: F401  (pyflakes: availability check)
except ImportError:
    _report_crash(*sys.exc_info())
    sys.exit(1)

from PySide6.QtCore import Qt, QThread, Signal, QSettings, QByteArray, QRect, QSize, QPoint, QTimer
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPainterPath, QColor, QFont, QPalette, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFileDialog, QTreeWidget, QTreeWidgetItem, QLineEdit,
    QComboBox, QSpinBox, QCheckBox, QProgressBar,
    QPlainTextEdit, QSplitter, QFrame, QMessageBox, QLayout, QHeaderView, QSizePolicy,
    QToolButton, QStyleFactory, QAbstractItemView, QScrollArea, QGridLayout,
)

import audio_core as core
from flags import flag_svg

APP_NAME = "DubStrip"

# --------------------------------------------------------------------------
# Icons (Lucide-style line icons, drawn from inline SVG — no icon package)
# --------------------------------------------------------------------------

_ICON_PATHS = {
    "app": '<path d="M2 13a2 2 0 0 0 2-2V7a2 2 0 0 1 4 0v13a2 2 0 0 0 4 0V4a2 2 0 0 1 4 0v13a2 2 0 0 0 4 0v-4a2 2 0 0 1 2-2"/>',
    "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
    "folder-plus": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/><path d="M12 10v6"/><path d="M9 13h6"/>',
    "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "scan": '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><circle cx="12" cy="12" r="3"/><path d="m16 16-1.9-1.9"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    "trash": '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/>',
    "eye": '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "tv": '<rect x="2" y="7" width="20" height="15" rx="2"/><path d="m17 2-5 5-5-5"/>',
    "film": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M7 3v18"/><path d="M17 3v18"/><path d="M3 7.5h4"/><path d="M3 12h18"/><path d="M3 16.5h4"/><path d="M17 7.5h4"/><path d="M17 16.5h4"/>',
    "layers": '<path d="m12 2 10 5-10 5L2 7Z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
    "file": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="m10 11 5 3-5 3Z"/>',
    "audio": '<path d="M11 5 6 9H2v6h4l5 4V5Z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>',
    "comment": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "ok": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    "warn": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "error": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "skip": '<circle cx="12" cy="12" r="10"/><path d="M8 12h8"/>',
    "export": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    "import": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5"/><path d="M12 3v12"/>',
    "expand": '<path d="m7 15 5 5 5-5"/><path d="m7 9 5-5 5 5"/>',
    "collapse": '<path d="m7 20 5-5 5 5"/><path d="m7 4 5 5 5-5"/>',
    "check-all": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="m9 12 2 2 4-4"/>',
    "check-none": '<rect x="3" y="3" width="18" height="18" rx="2"/>',
    "languages": '<path d="m5 8 6 6"/><path d="m4 14 6-6 2-3"/><path d="M2 5h12"/><path d="M7 2h1"/><path d="m22 22-5-10-5 10"/><path d="M14 18h6"/>',
    "sliders": '<path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/><path d="M12 8V3"/><path d="M20 21v-5"/><path d="M20 12V3"/><path d="M2 14h4"/><path d="M10 8h4"/><path d="M18 16h4"/>',
    "terminal": '<path d="m4 17 6-6-6-6"/><path d="M12 19h8"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "mic": '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><path d="M12 19v3"/>',
}

_icon_cache = {}

# App icon: a speaker with a track crossed out, on a purple rounded square.
APP_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#6c7bff"/><stop offset="1" stop-color="#4b3fd1"/></linearGradient></defs>'
    '<rect width="64" height="64" rx="14" fill="url(#g)"/>'
    '<path d="M13 26h7l9-8v28l-9-8h-7z" fill="#fff"/>'
    '<path d="M38 25l12 14M50 25 38 39" stroke="#fff" stroke-width="3.2" fill="none" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def app_icon() -> QIcon:
    """Multi-size app icon so Windows picks a crisp one for title bar,
    taskbar and Alt-Tab."""
    if "__app__" not in _icon_cache:
        renderer = QSvgRenderer(QByteArray(APP_ICON_SVG.encode()))
        ic = QIcon()
        for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            renderer.render(p)
            p.end()
            ic.addPixmap(pm)
        _icon_cache["__app__"] = ic
    return _icon_cache["__app__"]


def icon(name: str, color: str, size: int = 64) -> QIcon:
    key = (name, color, size)
    if key not in _icon_cache:
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               f'stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
               f'{_ICON_PATHS[name]}</svg>')
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        renderer.render(p)
        p.end()
        _icon_cache[key] = QIcon(pm)
    return _icon_cache[key]


# --------------------------------------------------------------------------
# Theme
# --------------------------------------------------------------------------

THEMES = {
    "dark": {
        "bg": "#0f1115", "surface": "#171a21", "surface2": "#1f232c", "border": "#2a2f3a",
        "text": "#e6e8ee", "muted": "#8b93a7", "accent": "#7c8cff", "accent_text": "#0f1115",
        "danger": "#f0606a", "warn": "#f3b54a", "ok": "#4cc38a", "hover": "#252a35",
        "select": "#2b3150",
    },
    "light": {
        "bg": "#f4f5f8", "surface": "#ffffff", "surface2": "#eef0f4", "border": "#dde1e8",
        "text": "#1b1f29", "muted": "#667085", "accent": "#4f5bd5", "accent_text": "#ffffff",
        "danger": "#d63a45", "warn": "#b9770e", "ok": "#1f9d61", "hover": "#eceef3",
        "select": "#e2e5fb",
    },
}


def stylesheet(t: dict) -> str:
    return f"""
    * {{ font-size: 13px; color: {t['text']}; }}
    QMainWindow, QWidget#root {{ background: {t['bg']}; }}
    QFrame#card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 12px; }}
    QLabel#h1 {{ font-size: 17px; font-weight: 600; }}
    QLabel#h2 {{ font-size: 12px; font-weight: 600; color: {t['muted']}; letter-spacing: 0.5px; }}
    QLabel#muted {{ color: {t['muted']}; }}
    QFrame#banner {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 8px; }}
    QFrame#banner QLabel {{ background: transparent; }}
    QToolButton#langTile {{ background: transparent; border: 1px solid transparent; border-radius: 8px;
        padding: 4px 1px 3px 1px; font-size: 11px; font-weight: 600; color: {t['muted']}; }}
    QToolButton#langTile:hover {{ background: {t['hover']}; border: 1px solid {t['border']}; }}
    QToolButton#langTile:checked {{ background: {t['select']}; border: 1px solid {t['accent']}; color: {t['text']}; }}
    QListWidget[dragging="true"] {{ border: 2px dashed {t['accent']}; border-radius: 8px; background: {t['select']}; }}
    QPushButton, QToolButton {{
        background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 8px;
        padding: 7px 12px;
    }}
    QPushButton:hover, QToolButton:hover {{ background: {t['hover']}; }}
    QPushButton:disabled, QToolButton:disabled {{ color: {t['muted']}; }}
    QPushButton#primary {{ background: {t['accent']}; color: {t['accent_text']}; border: none; font-weight: 600; }}
    QPushButton#primary:disabled {{ background: {t['border']}; color: {t['muted']}; }}
    QPushButton#danger {{ background: {t['danger']}; color: #ffffff; border: none; font-weight: 600; }}
    QPushButton#danger:disabled {{ background: {t['border']}; color: {t['muted']}; }}
    QToolButton#flat {{ background: transparent; border: none; padding: 4px; }}
    QToolButton#flat:hover {{ background: {t['hover']}; }}
    QFrame#chip {{ background: {t['select']}; border: 1px solid {t['accent']}; border-radius: 12px; }}
    QFrame#chip QLabel {{ font-weight: 600; padding-left: 4px; }}
    QFrame#chip QToolButton {{ background: transparent; border: none; padding: 1px; }}
    QLineEdit, QComboBox, QSpinBox {{
        background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px 8px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {t['accent']}; }}
    QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border']};
        selection-background-color: {t['select']}; }}
    QListWidget, QTreeWidget, QPlainTextEdit {{
        background: {t['surface']}; border: none; outline: none;
    }}
    QTreeWidget::item, QListWidget::item {{ padding: 4px 2px; border-radius: 6px; }}
    QTreeWidget::item:hover, QListWidget::item:hover {{ background: {t['hover']}; }}
    QTreeWidget::item:selected, QListWidget::item:selected {{ background: {t['select']}; color: {t['text']}; }}
    QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; border: none;
        border-bottom: 1px solid {t['border']}; padding: 6px; font-weight: 600; }}
    QPlainTextEdit {{ font-family: Consolas, "Cascadia Mono", Menlo, monospace; font-size: 12px; color: {t['muted']}; }}
    QProgressBar {{ background: {t['surface2']}; border: none; border-radius: 4px; height: 8px; }}
    QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
    QCheckBox, QRadioButton {{ spacing: 8px; }}
    QSplitter::handle {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 24px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 24px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 4px; }}
    """


_indicator_dir = None


def indicator_css(t: dict) -> str:
    """Writes small SVGs for checkbox / radio states and returns stylesheet
    rules using them (Qt stylesheets can only draw indicators from files)."""
    global _indicator_dir
    import tempfile
    if _indicator_dir is None:
        _indicator_dir = tempfile.mkdtemp(prefix="dubstrip_icons_")
    a, b, bg = t["accent"], t["muted"], t["surface2"]
    svgs = {
        "cb_off": f'<rect x="1.5" y="1.5" width="15" height="15" rx="4" fill="{bg}" stroke="{b}" stroke-width="1.5"/>',
        "cb_on": f'<rect x="1" y="1" width="16" height="16" rx="4" fill="{a}"/>'
                 f'<path d="m5 9 3 3 5-6" fill="none" stroke="{t["accent_text"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
        "cb_part": f'<rect x="1" y="1" width="16" height="16" rx="4" fill="{a}"/>'
                   f'<path d="M5 9h8" stroke="{t["accent_text"]}" stroke-width="2" stroke-linecap="round"/>',
        "cb_dis": f'<rect x="1.5" y="1.5" width="15" height="15" rx="4" fill="{bg}" stroke="{t["border"]}" stroke-width="1.5"/>',
        "rb_off": f'<circle cx="9" cy="9" r="7.5" fill="{bg}" stroke="{b}" stroke-width="1.5"/>',
        "rb_on": f'<circle cx="9" cy="9" r="8" fill="{a}"/><circle cx="9" cy="9" r="3.2" fill="{t["accent_text"]}"/>',
    }
    paths = {}
    for name, body in svgs.items():
        fn = os.path.join(_indicator_dir, f"{name}_{t['accent'][1:]}_{t['surface2'][1:]}.svg")
        with open(fn, "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 18 18">{body}</svg>')
        paths[name] = fn.replace("\\", "/")
    u = {k: "url('" + v + "')" for k, v in paths.items()}
    rules = []
    for w in ("QCheckBox", "QTreeWidget", "QRadioButton"):
        ind = "QTreeWidget::indicator" if w == "QTreeWidget" else f"{w}::indicator"
        rules.append(f"{ind} {{ width: 16px; height: 16px; }}")
        if w == "QRadioButton":
            rules.append(f"{ind}:unchecked {{ image: {u['rb_off']}; }}")
            rules.append(f"{ind}:checked {{ image: {u['rb_on']}; }}")
        else:
            rules.append(f"{ind}:unchecked {{ image: {u['cb_off']}; }}")
            rules.append(f"{ind}:checked {{ image: {u['cb_on']}; }}")
            rules.append(f"{ind}:indeterminate {{ image: {u['cb_part']}; }}")
    return "\n".join(rules)


def palette_for(t: dict) -> QPalette:
    pal = QPalette()
    for role, key in [(QPalette.Window, "bg"), (QPalette.Base, "surface"), (QPalette.AlternateBase, "surface2"),
                      (QPalette.Button, "surface2"), (QPalette.Text, "text"), (QPalette.WindowText, "text"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                      (QPalette.HighlightedText, "accent_text"), (QPalette.ToolTipBase, "surface2"),
                      (QPalette.ToolTipText, "text"), (QPalette.PlaceholderText, "muted")]:
        pal.setColor(role, QColor(t[key]))
    return pal


# --------------------------------------------------------------------------
# Small widgets
# --------------------------------------------------------------------------

class FlowLayout(QLayout):
    """Wrapping layout for the language chips."""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self._items, self._spacing = [], spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._layout(QRect(0, 0, w, 0), dry=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, dry=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _layout(self, rect, dry):
        x, y, line_h = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() and line_h > 0:
                x, y, line_h = rect.x(), y + line_h + self._spacing, 0
            if not dry:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()


_flag_cache = {}


def flag_icon(code: str) -> QIcon:
    """Rounded flag; full colour when selected (On), faded when not (Off)."""
    if code not in _flag_cache:
        w, h, r = 72, 48, 8
        renderer = QSvgRenderer(QByteArray(flag_svg(code).encode()))
        icon_ = QIcon()
        for state, opacity in ((QIcon.On, 1.0), (QIcon.Off, 0.38)):
            pm = QPixmap(w, h)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(0, 0, w, h, r, r)
            p.setClipPath(path)
            p.setOpacity(opacity)
            renderer.render(p)
            p.end()
            icon_.addPixmap(pm, QIcon.Normal, state)
            icon_.addPixmap(pm, QIcon.Disabled, state)
        _flag_cache[code] = icon_
    return _flag_cache[code]


class LanguagePicker(QWidget):
    """Grid of flag tiles (flag with the code underneath). Click to toggle
    whether a language is kept. Codes typed in, or found in the library,
    that have no flag get a globe tile."""
    changed = Signal()
    COLUMNS = 5

    def __init__(self, langs):
        super().__init__()
        self._order = list(core.LANGUAGES)          # fixed order: tiles never jump around
        self._selected = []
        self._tiles = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.summary.setWordWrap(True)
        outer.addWidget(self.summary)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        outer.addWidget(self.grid_host)
        row = QHBoxLayout()
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Other code, e.g. ind")
        self.edit.setAcceptDrops(False)
        self.edit.returnPressed.connect(self._add_from_edit)
        self.add_btn = QToolButton()
        self.add_btn.setToolTip("Add a language that isn't in the grid")
        self.add_btn.clicked.connect(self._add_from_edit)
        row.addWidget(self.edit, 1)
        row.addWidget(self.add_btn)
        outer.addLayout(row)
        self.set_langs(langs)

    # -- public API --
    def langs(self):
        return list(self._selected)

    def set_langs(self, langs):
        self._selected = []
        for l in langs:
            c = core.canonical_lang(l)
            if c and c not in self._selected:
                self._selected.append(c)
            if c and c not in self._order:
                self._order.append(c)
        if not self._selected:
            self._selected = ["eng"]
        self._rebuild_tiles()

    def add_available(self, codes):
        """Adds tiles for languages found in the library (unselected)."""
        added = False
        for l in codes:
            c = core.canonical_lang(l)
            if c and c not in core.audio_lang_id.UNDEFINED_LANGS and c != "unknown" and c not in self._order:
                self._order.append(c)
                added = True
        if added:
            self._rebuild_tiles()

    def rebuild(self, accent_text_color="#ffffff"):
        self.add_btn.setIcon(icon("plus", self.palette().color(QPalette.Text).name()))

    # -- internals --
    def _rebuild_tiles(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide()            # detach now; deleteLater alone leaves old tiles
                w.setParent(None)   # painted underneath until the next event loop pass
                w.deleteLater()
        self._tiles = {}
        for i, code in enumerate(self._order):
            b = QToolButton()
            b.setObjectName("langTile")
            b.setCheckable(True)
            b.setChecked(code in self._selected)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIcon(flag_icon(code))
            b.setIconSize(QSize(33, 22))
            b.setText(code.upper())
            b.setToolTip(core.lang_name(code) + ("" if code in core.LANGUAGES else f" ({code})"))
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.toggled.connect(lambda on, c=code, btn=b: self._toggle(c, on, btn))
            self.grid.addWidget(b, i // self.COLUMNS, i % self.COLUMNS)
            self._tiles[code] = b
        self._update_summary()

    def _toggle(self, code, on, btn):
        if on and code not in self._selected:
            self._selected.append(code)
        elif not on and code in self._selected:
            if len(self._selected) == 1:
                btn.blockSignals(True)
                btn.setChecked(True)
                btn.blockSignals(False)
                QMessageBox.information(self, APP_NAME, "Keep at least one language.")
                return
            self._selected.remove(code)
        self._update_summary()
        self.changed.emit()

    def _update_summary(self):
        names = [core.lang_name(c) for c in self._order if c in self._selected]
        self.summary.setText("Keeping: <b>" + ", ".join(names) + "</b>")

    def _add_from_edit(self):
        for code in self.edit.text().replace(";", ",").split(","):
            c = core.canonical_lang(code)
            if not c:
                continue
            if not c.isalpha() or not 2 <= len(c) <= 3:
                QMessageBox.information(self, APP_NAME, f"'{code.strip()}' doesn't look like a language code "
                                        "(2 or 3 letters, e.g. ind).")
                continue
            if c not in self._order:
                self._order.append(c)
            if c not in self._selected:
                self._selected.append(c)
        self.edit.clear()
        self._rebuild_tiles()
        self.changed.emit()


class NoWheelComboBox(QComboBox):
    """Scrolling over it scrolls the panel instead of changing the value."""
    def wheelEvent(self, ev):
        ev.ignore()


class NoWheelSpinBox(QSpinBox):
    def wheelEvent(self, ev):
        ev.ignore()


class FolderList(QListWidget):
    """Folder/file list that shows a hint when empty. Drops are handled by
    the main window so they work anywhere on it."""

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self.count() == 0:
            p = QPainter(self.viewport())
            p.setPen(self.palette().color(QPalette.PlaceholderText))
            p.drawText(self.viewport().rect().adjusted(12, 12, -12, -12), Qt.AlignCenter | Qt.TextWordWrap,
                       "Drag folders or episodes here\nor use Add folder below")
            p.end()


def card(title=None, icon_name=None, owner=None):
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(10)
    if title:
        row = QHBoxLayout()
        row.setSpacing(6)
        ic = QLabel()
        ic.setProperty("icon_name", icon_name)
        if owner is not None:
            owner._header_icons.append(ic)
        row.addWidget(ic)
        lbl = QLabel(title.upper())
        lbl.setObjectName("h2")
        row.addWidget(lbl)
        row.addStretch(1)
        lay.addLayout(row)
        f.header_row = row
    return f, lay


# --------------------------------------------------------------------------
# Background job runner
# --------------------------------------------------------------------------

class Job(QThread):
    log = Signal(str)
    progress = Signal(int, int, str)
    file_done = Signal(object)
    result = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, **kwargs):
        super().__init__()
        self.fn, self.kwargs = fn, kwargs
        self.cancel_event = threading.Event()

    def run(self):
        try:
            extra = {}
            if self.fn is core.remove_selected:
                extra["on_file_done"] = self.file_done.emit
            res = self.fn(log=self.log.emit, progress=self.progress.emit,
                          cancel=self.cancel_event, **self.kwargs, **extra)
            self.result.emit(res)
        except Exception as e:
            import traceback
            self.log.emit(traceback.format_exc())
            self.failed.emit(str(e))


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

ROLE_KIND = Qt.UserRole
ROLE_OBJ = Qt.UserRole + 1
STATUS_TEXT = {"pending": "", "dry": "Dry run OK", "done": "Removed", "skipped": "Skipped", "error": "Error"}
STATUS_ICON = {"dry": ("eye", "accent"), "done": ("ok", "ok"), "skipped": ("skip", "warn"), "error": ("error", "danger")}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("DubStrip", "DubStrip")
        if not self.settings.allKeys():
            # Carry settings over from before the app was renamed.
            old = QSettings("AudioTrackCleaner", "AudioTrackCleaner")
            for k in old.allKeys():
                self.settings.setValue(k, old.value(k))
        self.media = []            # list[core.MediaFile]
        self.scanned_count = 0
        self.job = None
        self.tools = core.check_tools()
        self._header_icons = []
        self._updating_tree = False

        saved_theme = self.settings.value("theme", "")
        if saved_theme not in THEMES:
            scheme = QApplication.styleHints().colorScheme()
            saved_theme = "light" if scheme == Qt.ColorScheme.Light else "dark"
        self.theme_name = saved_theme

        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(1360, 820)
        self._build_ui()
        self._load_settings()
        self.apply_theme()
        self._update_buttons()

    # ---- helpers -------------------------------------------------------
    @property
    def t(self):
        return THEMES[self.theme_name]

    def c(self, key):
        return self.t[key]

    # ---- UI construction ----------------------------------------------
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(12)

        # Header
        header = QHBoxLayout()
        self.app_icon_lbl = QLabel()
        header.addWidget(self.app_icon_lbl)
        title = QLabel(APP_NAME)
        title.setObjectName("h1")
        header.addWidget(title)
        sub = QLabel("Find and strip foreign-language & commentary audio tracks")
        sub.setObjectName("muted")
        header.addSpacing(8)
        header.addWidget(sub)
        header.addStretch(1)
        self.theme_btn = QToolButton()
        self.theme_btn.setObjectName("flat")
        self.theme_btn.setIconSize(QSize(20, 20))
        self.theme_btn.setToolTip("Toggle light / dark")
        self.theme_btn.clicked.connect(self.toggle_theme)
        header.addWidget(self.theme_btn)
        outer.addLayout(header)

        # Tool banner (missing ffmpeg / faster-whisper / mkvpropedit)
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bh = QHBoxLayout(self.banner)
        bh.setContentsMargins(10, 6, 8, 6)
        self.banner_lbl = QLabel()
        self.banner_lbl.setWordWrap(True)
        self.banner_lbl.setTextFormat(Qt.RichText)
        self.banner_lbl.setOpenExternalLinks(True)
        bh.addWidget(self.banner_lbl, 1)
        self.install_whisper_btn = QPushButton("Install faster-whisper")
        self.install_whisper_btn.setObjectName("primary")
        self.install_whisper_btn.setToolTip("Runs pip install faster-whisper for the Python running this app")
        self.install_whisper_btn.clicked.connect(self.install_whisper)
        bh.addWidget(self.install_whisper_btn, 0, Qt.AlignVCenter)
        self.install_ffmpeg_btn = QPushButton()
        self.install_ffmpeg_btn.setObjectName("primary")
        self.install_ffmpeg_btn.clicked.connect(self.install_ffmpeg)
        bh.addWidget(self.install_ffmpeg_btn, 0, Qt.AlignVCenter)
        self.install_mkv_btn = QPushButton()
        self.install_mkv_btn.setObjectName("primary")
        self.install_mkv_btn.clicked.connect(self.install_mkvtoolnix)
        bh.addWidget(self.install_mkv_btn, 0, Qt.AlignVCenter)
        outer.addWidget(self.banner)

        # Three columns
        cols = QSplitter(Qt.Horizontal)
        cols.setHandleWidth(12)
        cols.setChildrenCollapsible(False)

        # --- Left: folders
        left, ll = card("Folders & files", "folder", self)
        self.folder_list = FolderList()
        self.folder_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.folder_list.setMinimumWidth(220)
        ll.addWidget(self.folder_list, 1)
        frow = QHBoxLayout()
        self.add_folder_btn = QPushButton("Add folder")
        self.add_folder_btn.clicked.connect(self.add_folder)
        self.remove_folder_btn = QPushButton("Remove")
        self.remove_folder_btn.clicked.connect(self.remove_folders)
        frow.addWidget(self.add_folder_btn, 1)
        frow.addWidget(self.remove_folder_btn)
        ll.addLayout(frow)
        self.scan_btn = QPushButton("Scan library")
        self.scan_btn.setObjectName("primary")
        self.scan_btn.setMinimumHeight(38)
        self.scan_btn.clicked.connect(self.start_scan)
        ll.addWidget(self.scan_btn)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.cancel_job)
        ll.addWidget(self.cancel_btn)
        lrow = QHBoxLayout()
        self.import_btn = QPushButton("Import list")
        self.import_btn.setToolTip("Load a list produced by find_foreign_audio.py")
        self.import_btn.clicked.connect(self.import_list)
        self.export_btn = QPushButton("Export list")
        self.export_btn.setToolTip("Save ticked tracks in remove_foreign_audio.py's list format")
        self.export_btn.clicked.connect(self.export_list)
        lrow.addWidget(self.import_btn)
        lrow.addWidget(self.export_btn)
        ll.addLayout(lrow)
        cols.addWidget(left)

        # --- Middle: results tree
        mid, ml = card("Results", "tv", self)
        self.summary_lbl = QLabel("Add a folder and press Scan.")
        self.summary_lbl.setObjectName("muted")
        mid.header_row.addWidget(self.summary_lbl)
        trow = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter shows, episodes, languages…")
        self.search.setClearButtonEnabled(True)
        self.search.setAcceptDrops(False)
        self.search.textChanged.connect(self.apply_filter)
        self.search_action = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        trow.addWidget(self.search, 1)
        self.tree_btns = {}
        for key, tip, fn in [("expand", "Expand all", lambda: self.tree.expandAll()),
                             ("collapse", "Collapse to shows", self.collapse_to_shows),
                             ("check-all", "Tick everything", lambda: self.set_all_checked(True)),
                             ("check-none", "Untick everything", lambda: self.set_all_checked(False))]:
            b = QToolButton()
            b.setToolTip(tip)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(fn)
            trow.addWidget(b)
            self.tree_btns[key] = b
        ml.addLayout(trow)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["Name", "Language", "Details", "Status"])
        self.tree.setUniformRowHeights(True)
        self.tree.setAnimated(True)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setIndentation(18)
        hdr = self.tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setStretchLastSection(False)
        self.tree.setColumnWidth(0, 360)
        self.tree.itemChanged.connect(self.on_item_changed)
        ml.addWidget(self.tree, 1)
        cols.addWidget(mid)

        # --- Right: settings (always visible)
        right, right_outer = card("Settings", "sliders", self)
        right.setMinimumWidth(300)
        right.setMaximumWidth(370)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        settings_body = QWidget()
        settings_body.setObjectName("settingsBody")
        rl = QVBoxLayout(settings_body)
        rl.setContentsMargins(0, 0, 6, 0)
        rl.setSpacing(10)
        scroll.setWidget(settings_body)
        scroll.viewport().setAutoFillBackground(False)
        settings_body.setAutoFillBackground(False)
        right_outer.addWidget(scroll, 1)

        rl.addWidget(self._section_label("Languages to keep"))
        self.lang_chips = LanguagePicker(["eng"])
        self.lang_chips.changed.connect(self._on_settings_changed)
        rl.addWidget(self.lang_chips)
        hint = QLabel("Click flags to choose. Tracks in any other language are flagged. "
                      "Hover a flag for its name.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        rl.addWidget(hint)

        rl.addWidget(self._divider())
        rl.addWidget(self._section_label("Detection"))
        g = QHBoxLayout()
        g.addWidget(QLabel("Whisper model"))
        self.model_combo = NoWheelComboBox()
        self.model_combo.addItems(core.WHISPER_MODELS)
        self.model_combo.setFocusPolicy(Qt.StrongFocus)
        self.model_combo.setToolTip("Used for untagged tracks. Bigger = more accurate but slower.")
        self.model_combo.currentIndexChanged.connect(self._on_settings_changed)
        g.addWidget(self.model_combo, 1)
        rl.addLayout(g)
        g = QHBoxLayout()
        g.addWidget(QLabel("Probe workers"))
        self.workers_spin = NoWheelSpinBox()
        self.workers_spin.setRange(1, 64)
        self.workers_spin.setFocusPolicy(Qt.StrongFocus)
        self.workers_spin.setToolTip("Parallel ffprobe calls during the fast metadata pass")
        self.workers_spin.valueChanged.connect(self._on_settings_changed)
        g.addWidget(self.workers_spin, 1)
        rl.addLayout(g)
        self.commentary_chk = QCheckBox("Flag commentary tracks (any language)")
        self.commentary_chk.toggled.connect(self._on_settings_changed)
        rl.addWidget(self.commentary_chk)
        self.tag_chk = QCheckBox("Tag identified MKV tracks during scan")
        self.tag_chk.setToolTip("Writes the Whisper-detected language into the MKV header via mkvpropedit\n"
                                "(cheap header edit, no rewrite) so future scans skip Whisper.")
        self.tag_chk.toggled.connect(self._on_settings_changed)
        rl.addWidget(self.tag_chk)

        rl.addStretch(1)
        self.selection_lbl = QLabel("")
        self.selection_lbl.setObjectName("muted")
        self.selection_lbl.setWordWrap(True)
        right_outer.addWidget(self.selection_lbl)
        self.remove_btn = QPushButton()
        self.remove_btn.setMinimumHeight(40)
        self.remove_btn.clicked.connect(self.start_remove)
        right_outer.addWidget(self.remove_btn)
        cols.addWidget(right)

        cols.setStretchFactor(0, 0)
        cols.setStretchFactor(1, 1)
        cols.setStretchFactor(2, 0)
        cols.setSizes([260, 760, 320])

        # Bottom: progress + log
        vsplit = self.vsplit = QSplitter(Qt.Vertical)
        vsplit.setHandleWidth(12)
        vsplit.setChildrenCollapsible(True)
        vsplit.addWidget(cols)
        bottom, bl = card("Activity", "terminal", self)
        self.progress_lbl = QLabel("Idle")
        self.progress_lbl.setObjectName("muted")
        bottom.header_row.addWidget(self.progress_lbl)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        bl.addWidget(self.progress)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(20000)
        bl.addWidget(self.log_view, 1)
        vsplit.addWidget(bottom)
        vsplit.setStretchFactor(0, 1)
        vsplit.setStretchFactor(1, 0)   # extra height goes to the results, not the log
        self.log_view.setMinimumHeight(40)
        vsplit.setSizes([720, 120])
        outer.addWidget(vsplit, 1)

    def _section_label(self, text):
        l = QLabel(text)
        l.setStyleSheet("font-weight: 600;")
        return l

    def _divider(self):
        d = QFrame()
        d.setFixedHeight(1)
        d.setObjectName("divider")
        return d

    # ---- theme ---------------------------------------------------------
    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.settings.setValue("theme", self.theme_name)
        self.apply_theme()

    def apply_theme(self):
        t = self.t
        app = QApplication.instance()
        app.setPalette(palette_for(t))
        app.setStyleSheet(stylesheet(t) + f"QFrame#divider {{ background: {t['border']}; }}"
                         f"QWidget#settingsBody, QScrollArea {{ background: transparent; }}\n" + indicator_css(t))
        txt, muted = t["text"], t["muted"]
        self.app_icon_lbl.setPixmap(app_icon().pixmap(28, 28))
        self.theme_btn.setIcon(icon("sun" if self.theme_name == "dark" else "moon", txt))
        for lbl in self._header_icons:
            lbl.setPixmap(icon(lbl.property("icon_name"), muted).pixmap(15, 15))
        self.add_folder_btn.setIcon(icon("folder-plus", txt))
        self.remove_folder_btn.setIcon(icon("x", txt))
        self.scan_btn.setIcon(icon("scan", t["accent_text"]))
        self.cancel_btn.setIcon(icon("stop", txt))
        self.import_btn.setIcon(icon("import", txt))
        self.install_whisper_btn.setIcon(icon("export", t["accent_text"]))
        self.install_mkv_btn.setIcon(icon("export", t["accent_text"]))
        self.install_ffmpeg_btn.setIcon(icon("export", t["accent_text"]))
        self.export_btn.setIcon(icon("export", txt))
        self.search_action.setIcon(icon("search", muted))
        for key, b in self.tree_btns.items():
            b.setIcon(icon(key, txt))
        self.lang_chips.rebuild()
        self.lang_chips.add_btn.setIcon(icon("plus", txt))
        for i in range(self.folder_list.count()):
            it = self.folder_list.item(i)
            it.setIcon(icon("file" if os.path.isfile(it.data(Qt.UserRole)) else "folder", t["accent"]))
        self._update_remove_button()
        self._update_banner()
        self.rebuild_tree()

    def _update_banner(self):
        t, tl = self.t, self.tools
        msgs = []
        if not (tl["ffmpeg"] and tl["ffprobe"]):
            msgs.append(f'<span style="color:{t["danger"]}"><b>ffmpeg / ffprobe not found</b></span> — '
                        f'scanning is disabled until it\'s installed.')
        if not tl["faster_whisper"]:
            msgs.append(f'<span style="color:{t["warn"]}"><b>faster-whisper not installed</b></span> — '
                        f'untagged tracks can\'t be identified and will be left for manual review.')
        if not tl["mkvpropedit"]:
            msgs.append(f'<span style="color:{t["warn"]}"><b>mkvpropedit not found</b></span> — MKV tagging disabled '
                        f'(it\'s part of <a href="{core.MKVTOOLNIX_URL}" style="color:{t["accent"]}">MKVToolNix</a>).')
        self.banner_lbl.setText("<br>".join(msgs))
        self.banner.setVisible(bool(msgs))
        self.install_whisper_btn.setVisible(not tl["faster_whisper"])
        self.install_mkv_btn.setVisible(not tl["mkvpropedit"])
        self.install_ffmpeg_btn.setVisible(not (tl["ffmpeg"] and tl["ffprobe"]))
        self.install_ffmpeg_btn.setText("Install ffmpeg" if core.can_use_winget() else "Download ffmpeg")
        if core.can_auto_install_mkvtoolnix():
            self.install_mkv_btn.setText("Install MKVToolNix")
            self.install_mkv_btn.setToolTip("Installs MKVToolNix (includes mkvpropedit) with winget")
        else:
            self.install_mkv_btn.setText("Download MKVToolNix")
            self.install_mkv_btn.setToolTip("Opens the MKVToolNix download page in your browser")

    # ---- settings ------------------------------------------------------
    def _load_settings(self):
        self._loading = True
        try:
            self._load_settings_inner()
        finally:
            self._loading = False

    def _load_settings_inner(self):
        s = self.settings
        langs = s.value("keep_langs", "eng")
        self.lang_chips.set_langs([l for l in str(langs).split(",") if l] or ["eng"])
        model = s.value("whisper_model", "small")
        self.model_combo.setCurrentText(model if model in core.WHISPER_MODELS else "small")
        self.workers_spin.setValue(int(s.value("workers", 8)))
        self.commentary_chk.setChecked(s.value("remove_commentary", "true") == "true")
        self.tag_chk.setChecked(s.value("tag_mkv", "false") == "true" and self.tools["mkvpropedit"])
        self.tag_chk.setEnabled(self.tools["mkvpropedit"])
        # The folder list deliberately starts empty on every launch.
        s.remove("folders")  # drop the list older versions saved

    def _on_settings_changed(self, *_):
        if getattr(self, "_loading", False):
            return
        s = self.settings
        s.setValue("keep_langs", ",".join(self.lang_chips.langs()))
        s.setValue("whisper_model", self.model_combo.currentText())
        s.setValue("workers", self.workers_spin.value())
        s.setValue("remove_commentary", "true" if self.commentary_chk.isChecked() else "false")
        s.setValue("tag_mkv", "true" if self.tag_chk.isChecked() else "false")

    def _update_remove_button(self):
        self.remove_btn.setText("Remove selected tracks")
        self.remove_btn.setObjectName("danger")
        self.remove_btn.setIcon(icon("trash", "#ffffff"))
        self.remove_btn.style().unpolish(self.remove_btn)
        self.remove_btn.style().polish(self.remove_btn)

    # ---- folders -------------------------------------------------------
    def folders(self):
        return [self.folder_list.item(i).data(Qt.UserRole) for i in range(self.folder_list.count())]

    def _add_folder_item(self, path):
        if path in self.folders():
            return
        it = QListWidgetItem(icon("file" if os.path.isfile(path) else "folder", self.c("accent")),
                             Path(path).name or path)
        it.setToolTip(path)
        it.setData(Qt.UserRole, path)
        self.folder_list.addItem(it)

    def add_folder(self):
        start = self.folders()[-1] if self.folders() else ""
        d = QFileDialog.getExistingDirectory(self, "Choose a library folder", start)
        if d:
            self._add_folder_item(os.path.normpath(d))
            self._update_buttons()

    def _dropped_paths(self, mime):
        if not mime.hasUrls():
            return [], []
        ok, ignored = [], []
        for url in mime.urls():
            p = url.toLocalFile()
            if not p:
                continue
            p = os.path.normpath(p)
            if os.path.isdir(p) or (os.path.isfile(p) and Path(p).suffix.lower() in core.VIDEO_EXTENSIONS):
                ok.append(p)
            else:
                ignored.append(p)
        return ok, ignored

    def _set_drag_highlight(self, on):
        self.folder_list.setProperty("dragging", "true" if on else "false")
        self.folder_list.style().unpolish(self.folder_list)
        self.folder_list.style().polish(self.folder_list)

    def dragEnterEvent(self, ev):
        ok, _ = self._dropped_paths(ev.mimeData())
        if ok and not self._busy():
            ev.acceptProposedAction()
            self._set_drag_highlight(True)
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):
        ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self._set_drag_highlight(False)

    def dropEvent(self, ev):
        self._set_drag_highlight(False)
        ok, ignored = self._dropped_paths(ev.mimeData())
        before = len(self.folders())
        for p in ok:
            self._add_folder_item(p)
        added = len(self.folders()) - before
        if ignored:
            self._log(f"Ignored {len(ignored)} dropped item(s) that aren't folders or .mkv/.mp4/.avi files.")
        self.progress_lbl.setText(f"Added {added} item(s) — press Scan" if added else "Already in the list")
        self._update_buttons()
        ev.acceptProposedAction()

    def remove_folders(self):
        for it in self.folder_list.selectedItems():
            self.folder_list.takeItem(self.folder_list.row(it))
        self._update_buttons()

    # ---- tree ----------------------------------------------------------
    def rebuild_tree(self):
        """Builds Show → Season → Episode → Track (or Movies → File → Track)
        from self.media. Selection state lives on the Track objects, so this
        can be called any time (e.g. after a theme change) without losing it."""
        t = self.t
        self._updating_tree = True
        self.tree.blockSignals(True)
        expanded = self._expanded_keys()
        self.tree.clear()
        visible = [m for m in self.media if m.flagged_tracks or m.status != "pending"]

        shows, movies = {}, []
        for mf in visible:
            if mf.kind == "episode":
                shows.setdefault(mf.show, {}).setdefault(mf.season, []).append(mf)
            else:
                movies.append(mf)

        def group(parent, text, icon_name, key, detail=""):
            it = QTreeWidgetItem(parent, [text, "", detail, ""])
            it.setToolTip(2, detail)
            it.setIcon(0, icon(icon_name, t["accent"] if icon_name in ("tv", "film") else t["muted"]))
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            it.setCheckState(0, Qt.Unchecked)
            it.setData(0, ROLE_KIND, "group")
            it.setData(0, ROLE_OBJ, key)
            f = it.font(0)
            f.setWeight(QFont.DemiBold)
            it.setFont(0, f)
            return it

        for show in sorted(shows, key=str.lower):
            seasons = shows[show]
            n_eps = sum(len(v) for v in seasons.values())
            s_item = group(self.tree, show, "tv", ("show", show),
                           f"{len(seasons)} season(s) · {n_eps} episode(s)")
            for season in sorted(seasons, key=lambda x: (x is None, x)):
                eps = sorted(seasons[season], key=lambda m: (m.episode is None, m.episode or 0, m.path.lower()))
                label = "Specials" if season == 0 else (f"Season {season}" if season is not None else "Unknown season")
                se_item = group(s_item, label, "layers", ("season", show, season), f"{len(eps)} episode(s)")
                for mf in eps:
                    self._add_file_item(se_item, mf)
        if movies:
            m_item = group(self.tree, "Movies & other files", "film", ("movies",), f"{len(movies)} file(s)")
            for mf in sorted(movies, key=lambda m: m.show.lower()):
                self._add_file_item(m_item, mf)

        self._restore_expanded(expanded)
        self.tree.blockSignals(False)
        self._updating_tree = False
        self.apply_filter(self.search.text())
        self._update_summary()

    def _add_file_item(self, parent, mf):
        t = self.t
        name = Path(mf.path).name
        if mf.kind == "episode" and mf.episode is not None:
            name = f"E{mf.episode:02d}  ·  {name}"
        kept = [tr for tr in mf.tracks if not tr.flagged]
        kept_txt = ", ".join(f"{tr.detected or 'und'} {tr.channels}ch {tr.codec}" for tr in kept)
        def lang_label(tr):
            code = tr.detected or tr.language or "und"
            code = "?" if code in ("unknown", "und", "") else code.upper()
            return code + (" (commentary)" if tr.reason == "commentary" else "")
        langs = " · ".join(lang_label(tr) for tr in mf.tracks)
        it = QTreeWidgetItem(parent, [name, langs, f"keeps: {kept_txt}" if kept_txt else "",
                                      STATUS_TEXT.get(mf.status, "")])
        it.setToolTip(1, "Audio tracks in this file, in order: " + langs)
        it.setToolTip(2, it.text(2))
        it.setToolTip(0, mf.path)
        it.setToolTip(3, mf.message)
        it.setIcon(0, icon("file", t["muted"]))
        it.setData(0, ROLE_KIND, "file")
        it.setData(0, ROLE_OBJ, mf.path)
        if mf.status in STATUS_ICON:
            n, ckey = STATUS_ICON[mf.status]
            it.setIcon(3, icon(n, t[ckey]))
            it.setForeground(3, QColor(t[ckey]))

        flagged = mf.flagged_tracks
        if flagged:
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            it.setCheckState(0, Qt.Unchecked)
            for tr in flagged:
                self._add_track_item(it, mf, tr)
        else:
            # Already handled (e.g. tracks removed) — nothing left to tick.
            it.setFlags(Qt.ItemIsEnabled)
            it.setData(0, Qt.CheckStateRole, Qt.Unchecked)
            it.setForeground(0, QColor(t["muted"]))
        return it

    def _add_track_item(self, parent, mf, tr):
        t = self.t
        title = f" — “{tr.title}”" if tr.title else ""
        label = f"Track {tr.position}{title}"
        lang = tr.detected or "und"
        if tr.language in ("", "und") and tr.detected not in ("", "und", "unknown"):
            lang = f"und → {tr.detected}"
        it = QTreeWidgetItem(parent, [label, lang, f"{tr.channels}ch {tr.codec}  ·  {tr.note}", ""])
        it.setToolTip(2, it.text(2))
        it.setData(0, ROLE_OBJ, tr)
        it.setData(0, ROLE_KIND, "track")
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
        it.setCheckState(0, Qt.Checked if tr.selected else Qt.Unchecked)
        if tr.needs_review:
            it.setIcon(0, icon("warn", t["warn"]))
            it.setForeground(1, QColor(t["warn"]))
            it.setToolTip(0, "Language couldn't be determined — check it yourself before ticking.")
        elif tr.reason == "commentary":
            it.setIcon(0, icon("comment", t["accent"]))
        else:
            it.setIcon(0, icon("audio", t["danger"]))
            it.setForeground(1, QColor(t["danger"]))
        return it

    def _iter_items(self, root=None):
        stack = [self.tree.invisibleRootItem() if root is None else root]
        while stack:
            it = stack.pop()
            for i in range(it.childCount()):
                ch = it.child(i)
                yield ch
                stack.append(ch)

    def _expanded_keys(self):
        return {repr(it.data(0, ROLE_OBJ)) for it in self._iter_items()
                if it.isExpanded() and it.data(0, ROLE_KIND) in ("group", "file")}

    def _restore_expanded(self, keys):
        for it in self._iter_items():
            kind = it.data(0, ROLE_KIND)
            if kind not in ("group", "file"):
                continue
            if keys:
                it.setExpanded(repr(it.data(0, ROLE_OBJ)) in keys)
            else:
                # First build: shows and seasons open, episodes closed.
                it.setExpanded(kind == "group")

    def collapse_to_shows(self):
        self.tree.collapseAll()

    def on_item_changed(self, item, column):
        if column != 0 or item.data(0, ROLE_KIND) != "track" or item.data(0, ROLE_OBJ) is None:
            return
        item.data(0, ROLE_OBJ).selected = item.checkState(0) == Qt.Checked
        if not self._updating_tree:
            self._schedule_summary()

    def _schedule_summary(self):
        # Ticking a show fires itemChanged for every track — batch the recount.
        if not hasattr(self, "_summary_timer"):
            self._summary_timer = QTimer(self, singleShot=True, interval=30)
            self._summary_timer.timeout.connect(self._update_summary)
        self._summary_timer.start()

    def set_all_checked(self, checked):
        state = Qt.Checked if checked else Qt.Unchecked
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            if not top.isHidden():
                top.setCheckState(0, state)

    def apply_filter(self, text):
        text = (text or "").strip().lower()

        def visit(it):
            own = not text or any(text in (it.text(c) or "").lower() for c in range(4))
            child_match = False
            for i in range(it.childCount()):
                child_match |= visit(it.child(i))
            show = own or child_match
            it.setHidden(not show)
            if own and text:
                for i in range(it.childCount()):
                    unhide(it.child(i))
            return show

        def unhide(it):
            it.setHidden(False)
            for i in range(it.childCount()):
                unhide(it.child(i))

        for i in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(i))
        if text:
            self.tree.expandAll()

    def _update_summary(self):
        flagged_files = [m for m in self.media if m.flagged_tracks]
        sel_files = [m for m in self.media if m.selected_tracks]
        sel_tracks = sum(len(m.selected_tracks) for m in self.media)
        review = sum(1 for m in self.media for tr in m.flagged_tracks if tr.needs_review)
        if self.media:
            clean = len(self.media) - len(flagged_files)
            txt = f"{len(flagged_files)} flagged · {clean} clean (hidden)"
            if review:
                txt += f" · {review} need review"
            self.summary_lbl.setText(txt)
        self.selection_lbl.setText(
            f"<b>{sel_tracks}</b> track(s) ticked across <b>{len(sel_files)}</b> file(s)." if self.media else "")
        self._update_buttons()

    # ---- jobs ----------------------------------------------------------
    def _busy(self):
        return self.job is not None and self.job.isRunning()

    def _update_buttons(self):
        busy = self._busy()
        tools_ok = self.tools["ffmpeg"] and self.tools["ffprobe"]
        has_sel = any(m.selected_tracks for m in self.media)
        self.scan_btn.setEnabled(not busy and tools_ok and bool(self.folders()))
        self.cancel_btn.setEnabled(busy)
        self.import_btn.setEnabled(not busy and tools_ok)
        self.export_btn.setEnabled(not busy and has_sel)
        self.remove_btn.setEnabled(not busy and tools_ok and has_sel)
        for w in (self.add_folder_btn, self.remove_folder_btn, self.tree, self.lang_chips,
                  self.model_combo, self.workers_spin, self.commentary_chk):
            w.setEnabled(not busy)
        self.tag_chk.setEnabled(not busy and self.tools["mkvpropedit"])
        self.install_whisper_btn.setEnabled(not busy)
        self.install_mkv_btn.setEnabled(not busy)
        self.install_ffmpeg_btn.setEnabled(not busy)
        for b in self.tree_btns.values():
            b.setEnabled(not busy)

    def _log(self, msg):
        self.log_view.appendPlainText(msg)

    def _on_progress(self, done, total, label):
        if total <= 0:
            self.progress.setRange(0, 0)  # busy indicator
        else:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
        self.progress_lbl.setText(f"{label}  ({done}/{total})" if total else label)

    def _start_job(self, job, on_result):
        self.job = job
        job.log.connect(self._log)
        job.progress.connect(self._on_progress)
        job.result.connect(on_result)
        job.failed.connect(lambda e: QMessageBox.critical(self, APP_NAME, f"Something went wrong:\n{e}"))
        job.finished.connect(self._on_job_finished)
        job.start()
        self._update_buttons()

    def _on_job_finished(self):
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        if self.progress_lbl.text().startswith("Cancel"):
            self.progress_lbl.setText("Cancelled")
        self.job = None
        self._update_buttons()

    def install_whisper(self):
        exe = core.python_console_exe()
        r = QMessageBox.question(
            self, APP_NAME,
            "Install faster-whisper now?\n\n"
            "It lets the app identify the language of untagged audio tracks.\n"
            "Download is roughly 100-200 MB and can take a few minutes. Progress shows in the "
            "Activity log.\n\n"
            "The first time a Whisper model is actually used it also downloads the model "
            "itself (a few hundred MB, once).\n\n"
            f"Installing for:\n{exe}")
        if r != QMessageBox.Yes:
            return
        self.log_view.clear()
        job = Job(core.pip_install, package="faster-whisper")
        self._start_job(job, lambda res: self._on_install_result(
            res, "faster-whisper", "faster-whisper is installed. Re-scan to identify untagged tracks."))

    def install_ffmpeg(self):
        if not core.can_use_winget():
            QDesktopServices.openUrl(QUrl(core.FFMPEG_URL))
            QMessageBox.information(self, APP_NAME, "The ffmpeg download page is open in your browser.\n\n"
                                    "Download a build, extract it, and add its 'bin' folder to PATH "
                                    "(or extract it to C:\\ffmpeg). Then restart this app.")
            return
        r = QMessageBox.question(
            self, APP_NAME,
            "Install ffmpeg now?\n\n"
            "ffmpeg and ffprobe are required: they read the audio tracks and do the removal.\n\n"
            "This uses winget (built into Windows) to install Gyan's ffmpeg build, about 100 MB. "
            "If Windows asks for permission, approve it.")
        if r != QMessageBox.Yes:
            return
        self.log_view.clear()
        job = Job(core.install_ffmpeg)
        self._start_job(job, lambda res: self._on_install_result(
            res, "ffmpeg", "ffmpeg is installed. You can scan now."))

    def install_mkvtoolnix(self):
        if not core.can_auto_install_mkvtoolnix():
            QDesktopServices.openUrl(QUrl(core.MKVTOOLNIX_URL))
            QMessageBox.information(self, APP_NAME, "The MKVToolNix download page is open in your browser.\n\n"
                                    "Install it, then restart this app. It's found automatically in its "
                                    "default install folder.")
            return
        r = QMessageBox.question(
            self, APP_NAME,
            "Install MKVToolNix now?\n\n"
            "It includes mkvpropedit, which lets the app permanently tag the language of identified MKV "
            "tracks (a quick header edit, no rewrite), so future scans can skip Whisper.\n\n"
            "This uses winget (built into Windows). Windows will probably ask for administrator "
            "permission. Approve that prompt to continue.")
        if r != QMessageBox.Yes:
            return
        self.log_view.clear()
        job = Job(core.install_mkvtoolnix)
        self._start_job(job, lambda res: self._on_install_result(
            res, "MKVToolNix", "MKVToolNix is installed. MKV tagging is now available in Settings."))

    def _on_install_result(self, res, name, success_msg):
        ok, msg = res
        self.tools = core.check_tools()
        self._update_banner()
        self._update_buttons()
        self.tag_chk.setEnabled(self.tools["mkvpropedit"])
        if ok:
            self.progress_lbl.setText(f"{name} installed")
            QMessageBox.information(self, APP_NAME, success_msg)
        else:
            self.progress_lbl.setText("Install failed")
            QMessageBox.warning(self, APP_NAME, f"Installing {name} didn't work:\n{msg}\n\n"
                                "The Activity log at the bottom has the installer's full output.")

    def cancel_job(self):
        if self._busy():
            self.job.cancel_event.set()
            self.progress_lbl.setText("Cancelling… (finishes the current file first)")
            self.cancel_btn.setEnabled(False)

    def start_scan(self):
        if not self.folders():
            return
        self.log_view.clear()
        self.media = []
        self.rebuild_tree()
        job = Job(core.scan, roots=self.folders(), keep_langs=self.lang_chips.langs(),
                  whisper_model=self.model_combo.currentText(), workers=self.workers_spin.value(),
                  remove_commentary=self.commentary_chk.isChecked(),
                  tag_mkv=self.tag_chk.isChecked() and self.tools["mkvpropedit"])
        self._start_job(job, self._on_scan_result)

    def _on_scan_result(self, res):
        media, errors = res
        self.media = media
        self.lang_chips.add_available({t.detected or t.language for m in media for t in m.tracks})
        self.rebuild_tree()
        self.progress_lbl.setText(f"Scan complete — {len(media)} file(s) probed"
                                  + (f", {len(errors)} unreadable (see log)" if errors else ""))

    def import_list(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open list", "", "List files (*.txt *.tsv);;All files (*)")
        if not path:
            return
        self.log_view.clear()
        job = Job(core.import_list, list_path=path, roots=self.folders())
        # import_list doesn't take progress/cancel — wrap it.
        job.fn = lambda log, progress, cancel, **kw: (progress(0, 0, "Importing list…"),
                                                      core.import_list(log=log, **kw))[1]
        self._start_job(job, self._on_import_result)

    def _on_import_result(self, media):
        self.media = media
        self.rebuild_tree()
        self.progress_lbl.setText(f"Imported {len(media)} file(s) from list")

    def export_list(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save list", "foreign_audio_list.txt", "Text files (*.txt)")
        if path:
            n = core.export_list(self.media, path, selected_only=True)
            self._log(f"Exported {n} file(s) to {path}")
            self.progress_lbl.setText(f"Exported {n} file(s)")

    def start_remove(self):
        sel = [m for m in self.media if m.selected_tracks]
        if not sel:
            return
        n_tracks = sum(len(m.selected_tracks) for m in sel)
        review = sum(1 for m in sel for tr in m.selected_tracks if tr.needs_review)
        extra = (f"\n\n⚠ {review} of these track(s) could not be identified — they will be "
                 f"re-checked and skipped if still undetectable.") if review else ""
        box = QMessageBox(QMessageBox.Warning, APP_NAME,
                          f"Permanently remove {n_tracks} audio track(s) from {len(sel)} file(s)?\n\n"
                          f"Each file is re-checked and rewritten (stream copy, no re-encode). "
                          f"This takes about as long as copying the files.{extra}",
                          QMessageBox.Cancel, self)
        go = box.addButton("Remove tracks", QMessageBox.DestructiveRole)
        box.setDefaultButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is not go:
            return
        for m in sel:
            m.status, m.message = "pending", ""
        self.log_view.clear()
        job = Job(core.remove_selected, media=self.media, keep_langs=self.lang_chips.langs(),
                  whisper_model=self.model_combo.currentText(), apply=True)
        job.file_done.connect(self._on_file_done)
        self._start_job(job, self._on_remove_result)

    def _on_file_done(self, mf):
        self.rebuild_tree()

    def _on_remove_result(self, counts):
        parts = [f"{v} {k}" for k, v in counts.items() if v]
        self.progress_lbl.setText("Finished — " + (", ".join(parts) or "nothing to do"))
        self.rebuild_tree()

    def closeEvent(self, ev):
        if self._busy():
            r = QMessageBox.question(self, APP_NAME, "A job is still running. Cancel it and quit?\n"
                                     "(The current file finishes first; originals are never left half-written.)")
            if r != QMessageBox.Yes:
                ev.ignore()
                return
            self.job.cancel_event.set()
            self.job.wait()
        ev.accept()


def bring_to_front(w):
    """Windows' focus-stealing protection often keeps a freshly launched
    app behind the Explorer window it was started from. Briefly make the
    window topmost, then attach to the foreground thread's input so
    SetForegroundWindow is allowed to give it focus."""
    w.setWindowState((w.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
    w.raise_()
    w.activateWindow()
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        hwnd = wintypes.HWND(int(w.winId()))
        SWP_NOSIZE, SWP_NOMOVE, SWP_SHOWWINDOW = 0x0001, 0x0002, 0x0040
        flags = SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW
        user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, flags)   # HWND_TOPMOST
        user32.SetWindowPos(hwnd, wintypes.HWND(-2), 0, 0, 0, 0, flags)   # HWND_NOTOPMOST
        fg = user32.GetForegroundWindow()
        fg_thread = user32.GetWindowThreadProcessId(fg, None)
        me = kernel32.GetCurrentThreadId()
        attached = fg_thread and fg_thread != me and user32.AttachThreadInput(fg_thread, me, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        if attached:
            user32.AttachThreadInput(fg_thread, me, False)
    except Exception:
        pass  # purely cosmetic — never let this stop the app


def show_fitted(w):
    """Opens at the preferred size when the screen has room for it,
    otherwise maximised: on laptops (e.g. 1366x768, or 1920x1080 at 125-150%
    scaling) a fixed 1360x820 window would run off the bottom of the screen."""
    preferred_w, preferred_h = 1360, 820
    screen = w.screen() or QApplication.primaryScreen()
    avail = screen.availableGeometry() if screen else None
    if avail is not None and (avail.width() < preferred_w + 40 or avail.height() < preferred_h + 40):
        w.showMaximized()
    else:
        w.resize(preferred_w, preferred_h)
        w.show()
        if avail is not None:
            frame = w.frameGeometry()          # includes the title bar once shown
            frame.moveCenter(avail.center())
            w.move(frame.topLeft())
    QTimer.singleShot(0, lambda: fit_log_pane(w))


def fit_log_pane(w):
    """Keep the Activity log compact (about 4 lines), whatever the height."""
    total = sum(w.vsplit.sizes())
    if total <= 220:   # not laid out yet
        return
    bottom = max(110, min(150, int(total * 0.16)))
    w.vsplit.setSizes([total - bottom, bottom])


def main():
    if sys.platform == "win32":
        # Without this, Windows groups the window under pythonw.exe and
        # shows the Python logo in the taskbar instead of the app's icon.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DubStrip.App")
        except Exception:
            pass
    try:
        os.remove(ERROR_LOG)  # clear the previous crash report
    except OSError:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle(QStyleFactory.create("Fusion"))
    f = app.font()
    f.setFamilies(["Segoe UI Variable", "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Arial"])
    app.setFont(f)
    app.setWindowIcon(app_icon())
    w = MainWindow()
    show_fitted(w)
    QTimer.singleShot(0, lambda: bring_to_front(w))
    QTimer.singleShot(400, lambda: bring_to_front(w))  # again once the window has fully painted
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        _report_crash(*sys.exc_info())
        sys.exit(1)
