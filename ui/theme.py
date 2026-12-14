"""观澜全局样式：浅色工作区 + 深蓝导航的桌面端视觉系统。"""

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

from config.settings import RES_DIR

# 数值框上下箭头的图标路径占位符：apply_theme 时替换为绝对路径。
# 只给按钮尺寸而不给 image 时，Qt 不会绘制任何箭头（只剩空白按钮），
# 因此这里显式提供三角图标，保证“看得到、点得着”。
ARROW_UP_PLACEHOLDER = "__ARROW_UP__"
ARROW_DOWN_PLACEHOLDER = "__ARROW_DOWN__"

# 显式加载中文字体，避免部分环境下字体回退失败出现方块
FONT_FILES = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
]
FONT_FAMILY = "Microsoft YaHei UI"

QSS = """
* { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif; }
QWidget { font-size: 13px; color: #172033; background: #F4F7FB; }
QMainWindow, #Root { background: #F4F7FB; }

/* ---------- 侧边导航 ---------- */
#Sidebar {
    background: #102A43;
    border: none;
    color: #DCE7F5;
}
#Brand, #BrandSub, #NavGroup, #SidebarFooter { background: transparent; }
#BrandMark {
    background: #1D4ED8;
    color: #FFFFFF;
    border-radius: 10px;
    font-size: 18px;
    font-weight: 500;
    text-align: center;
}
#Brand { color: #FFFFFF; font-size: 17px; font-weight: 500; }
#BrandSub { color: #9DB4D0; font-size: 11px; }
#NavGroup { color: #8FA8C6; font-size: 11px; padding: 0 4px; }
QPushButton#NavButton {
    text-align: left;
    padding: 10px 12px;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 8px;
    color: #DCE7F5;
    background: transparent;
    font-size: 13px;
}
QPushButton#NavButton:hover {
    background: #1B3A5A;
    color: #FFFFFF;
    border-left: 3px solid #4CC2FF;
}
QPushButton#NavButton:checked {
    background: #1D4ED8;
    color: #FFFFFF;
    border-left: 3px solid #7DD3FC;
    font-weight: 500;
}
#SidebarFooter {
    color: #9DB4D0;
    font-size: 11px;
    border-top: 1px solid #2A4968;
    padding-top: 10px;
}

/* ---------- 标题与卡片 ---------- */
#PageTitle {
    color: #172033;
    font-size: 20px;
    font-weight: 500;
    border-left: 3px solid #1D4ED8;
    padding-left: 12px;
}
#PageDesc { color: #5C6B80; font-size: 12px; margin-left: 15px; }
#SectionTitle { color: #172033; font-size: 13px; font-weight: 500; }
#Hint { color: #5C6B80; font-size: 12px; }
#Warning { color: #9A3412; font-size: 12px; }
#Card, #ToolbarCard, #StatCard {
    background: #FFFFFF;
    border: 1px solid #DDE5F0;
    border-radius: 12px;
}
#ToolbarCard { background: #FBFCFE; }
#StatCard { border-top: 2px solid #1D4ED8; }
#StatTitle { color: #5C6B80; font-size: 12px; }
#StatValue { font-size: 28px; font-weight: 500; color: #172033; }
#StatValueSmall { font-size: 15px; font-weight: 500; color: #172033; background: transparent; }
#Card QLabel, #ToolbarCard QLabel, #StatCard QLabel { background: transparent; }

/* ---------- 按钮 ---------- */
QPushButton {
    background: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 7px 14px;
    color: #172033;
}
QPushButton:hover { background: #F8FAFF; border-color: #1D4ED8; color: #1D4ED8; }
QPushButton:pressed { background: #EEF4FF; }
QPushButton:disabled { color: #9AA8BC; border-color: #E5EBF3; background: #F8FAFC; }

QPushButton#Primary {
    background: #1D4ED8;
    border: 1px solid #1D4ED8;
    color: #FFFFFF;
    font-weight: 500;
    padding: 8px 18px;
}
QPushButton#Primary:hover { background: #1741B5; border-color: #1741B5; color: #FFFFFF; }
QPushButton#Primary:pressed { background: #12358F; border-color: #12358F; color: #FFFFFF; }
QPushButton#Primary:disabled { background: #A8C0F0; border-color: #A8C0F0; color: #FFFFFF; }

QPushButton#Ghost { background: transparent; border: 1px solid #CBD5E1; }
QPushButton#Ghost:hover { background: #F8FAFF; border-color: #1D4ED8; color: #1D4ED8; }

QPushButton#MiniButton {
    padding: 2px 8px;
    font-size: 11px;
    border-radius: 6px;
    color: #5C6B80;
    background: #F4F7FB;
    border: 1px solid #DDE5F0;
}
QPushButton#MiniButton:hover { color: #C0392B; border-color: #C0392B; background: #FFF5F4; }

QPushButton#Danger {
    background: #C0392B;
    border: 1px solid #C0392B;
    color: #FFFFFF;
    font-weight: 500;
}
QPushButton#Danger:hover { background: #A72E22; border-color: #A72E22; color: #FFFFFF; }
QPushButton#Danger:disabled { background: #E4B4AE; border-color: #E4B4AE; color: #FFFFFF; }

/* ---------- 表单 ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 22px;
    color: #172033;
    selection-background-color: #DCE9FF;
    selection-color: #172033;
}
/* 数值框右侧必须为步进按钮留出空间，否则按钮会压在文字上：
   表现为“点不进去输入”且“看不到上下箭头”。 */
QSpinBox, QDoubleSpinBox { padding-right: 26px; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 2px solid #1D4ED8;
    padding: 5px 9px;
}
QSpinBox:focus, QDoubleSpinBox:focus { padding-right: 25px; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    border: 1px solid #DDE5F0;
    border-radius: 8px;
    background: #FFFFFF;
    selection-background-color: #DCE9FF;
    selection-color: #172033;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    width: 22px;
    background: #F4F7FB;
    border: none;
    border-left: 1px solid #DDE5F0;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-position: top right; border-top-right-radius: 8px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-position: bottom right; border-bottom-right-radius: 8px;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background: #E4ECFA;
}
QSpinBox::up-button:pressed, QSpinBox::down-button:pressed,
QDoubleSpinBox::up-button:pressed, QDoubleSpinBox::down-button:pressed {
    background: #D3E0F7;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url("__ARROW_UP__"); width: 9px; height: 6px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url("__ARROW_DOWN__"); width: 9px; height: 6px;
}

QCheckBox, QRadioButton { color: #334155; spacing: 6px; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 15px; height: 15px; border: 1px solid #94A3B8;
    border-radius: 4px; background: #FFFFFF;
}
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background: #1D4ED8; border-color: #1D4ED8;
}

/* ---------- 数据展示 ---------- */
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #F8FAFD;
    border: 1px solid #DDE5F0;
    border-radius: 10px;
    gridline-color: transparent;
    selection-background-color: #DCE9FF;
    selection-color: #172033;
}
QTableWidget::item { padding: 7px 9px; border-bottom: 1px solid #F1F4F8; }
QHeaderView::section {
    background: #F4F7FB;
    border: none;
    border-bottom: 1px solid #DDE5F0;
    padding: 8px;
    color: #334155;
    font-weight: 500;
    font-size: 12px;
}
QTableCornerButton::section { background: #F4F7FB; border: none; }

QTextEdit, QPlainTextEdit {
    background: #FFFFFF;
    border: 1px solid #DDE5F0;
    border-radius: 10px;
    padding: 9px;
    selection-background-color: #DCE9FF;
    color: #172033;
}

QTabWidget::pane {
    border: 1px solid #DDE5F0;
    border-radius: 10px;
    background: #FFFFFF;
    top: -1px;
}
QTabBar::tab {
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 16px;
    color: #5C6B80;
    margin-right: 4px;
}
QTabBar::tab:selected { color: #1D4ED8; border-bottom: 2px solid #1D4ED8; font-weight: 500; }
QTabBar::tab:hover { color: #1D4ED8; }

QProgressBar {
    border: none;
    background: #E8EDF5;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk { background: #1D4ED8; border-radius: 4px; }

QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #CBD5E1; border-radius: 4px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #94A3B8; }
QScrollBar:add-line, QScrollBar::sub-line { height: 0; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 2px; }
QScrollBar::handle:horizontal { background: #CBD5E1; border-radius: 4px; min-width: 24px; }

QSplitter::handle { background: #DDE5F0; }
QGroupBox {
    border: 1px solid #DDE5F0;
    border-radius: 10px;
    background: #FFFFFF;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 500;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #334155; }

QDialog { background: #FFFFFF; }
QMessageBox { background: #FFFFFF; }
QToolTip { background: #172033; color: #FFFFFF; border: none; padding: 5px 9px; border-radius: 6px; }
"""


def load_fonts() -> str:
    """注册系统中文字体，返回实际可用的字体族名。"""
    loaded: list[str] = []
    for path in FONT_FILES:
        if Path(path).exists():
            fid = QFontDatabase.addApplicationFont(path)
            if fid != -1:
                loaded.extend(QFontDatabase.applicationFontFamilies(fid))
    for name in (FONT_FAMILY, "Microsoft YaHei", "SimHei"):
        if name in loaded:
            return name
    return FONT_FAMILY


def _icon_url(filename: str) -> str:
    """返回图标绝对路径（POSIX 形式，避免 Windows 反斜杠转义）。缺失返回空串。"""
    path = RES_DIR / "icons" / filename
    return path.as_posix() if path.exists() else ""


def apply_theme(app) -> None:
    family = load_fonts()
    app.setFont(QFont(family, 10))
    # 注入箭头图标路径；图标缺失时降级为不绘制（image: none），不影响启动
    up = _icon_url("arrow_up.svg")
    down = _icon_url("arrow_down.svg")
    sheet = QSS.replace(
        f'image: url("{ARROW_UP_PLACEHOLDER}")',
        f'image: url("{up}")' if up else "image: none",
    ).replace(
        f'image: url("{ARROW_DOWN_PLACEHOLDER}")',
        f'image: url("{down}")' if down else "image: none",
    )
    app.setStyleSheet(sheet)
