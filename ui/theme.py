"""全局样式（浅色主题）。"""

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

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
QWidget { font-size: 13px; color: #1F2329; }
QMainWindow { background: #F5F6F8; }
#Root { background: #F5F6F8; }

#Sidebar { background: #FFFFFF; border-right: 1px solid #E5E6EB; }
#Brand { font-size: 15px; font-weight: 500; color: #1F2329; }
#BrandSub { font-size: 11px; color: #86909C; }
#NavGroup { font-size: 11px; color: #86909C; padding: 0 4px; }

QPushButton#NavButton {
    text-align: left; padding: 11px 14px; border: none; border-radius: 8px;
    color: #4E5969; background: transparent; font-size: 13px;
}
QPushButton#NavButton:hover { background: #F2F3F5; }
QPushButton#NavButton:checked { background: #E8F1FC; color: #185FA5; font-weight: 500; }

#PageTitle { font-size: 20px; font-weight: 500; color: #1F2329; }
#PageDesc { font-size: 12px; color: #86909C; }
#SectionTitle { font-size: 13px; font-weight: 500; color: #1F2329; }
#Hint { font-size: 12px; color: #86909C; }
#Card { background: #FFFFFF; border: 1px solid #E5E6EB; border-radius: 12px; }
#StatTitle { font-size: 12px; color: #86909C; }

QPushButton {
    background: #FFFFFF; border: 1px solid #D9DCE1; border-radius: 8px;
    padding: 7px 14px; color: #1F2329;
}
QPushButton:hover { border-color: #185FA5; color: #185FA5; }
QPushButton:pressed { background: #F2F3F5; }
QPushButton:disabled { color: #C9CDD4; border-color: #E5E6EB; }

QPushButton#Primary {
    background: #185FA5; border: 1px solid #185FA5; color: #FFFFFF; font-weight: 500;
    padding: 8px 18px;
}
QPushButton#Primary:hover { background: #0C447C; border-color: #0C447C; color: #FFFFFF; }
QPushButton#Primary:disabled { background: #B5D4F4; border-color: #B5D4F4; color: #FFFFFF; }

QPushButton#Ghost { background: transparent; border: 1px solid #D9DCE1; }
QPushButton#Ghost:hover { border-color: #185FA5; color: #185FA5; }

QPushButton#MiniButton {
    padding: 2px 8px; font-size: 11px; border-radius: 6px;
    color: #86909C; background: transparent;
}
QPushButton#MiniButton:hover { color: #E24B4A; border-color: #E24B4A; }

QPushButton#Danger {
    background: #F53F3F; border: 1px solid #F53F3F; color: #FFFFFF; font-weight: 500;
}
QPushButton#Danger:hover { background: #D92F2F; border-color: #D92F2F; color: #FFFFFF; }
QPushButton#Danger:disabled { background: #F7B6B6; border-color: #F7B6B6; color: #FFFFFF; }

#Warning { color: #A32D2D; font-size: 12px; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #FFFFFF; border: 1px solid #D9DCE1; border-radius: 8px;
    padding: 6px 10px; min-height: 20px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #185FA5; }
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView {
    border: 1px solid #E5E6EB; border-radius: 8px; background: #FFFFFF;
    selection-background-color: #E8F1FC; selection-color: #185FA5;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 16px; background: #F7F8FA; border: none;
}
QSpinBox::up-button { border-top-right-radius: 8px; }
QSpinBox::down-button { border-bottom-right-radius: 8px; }

QCheckBox { color: #4E5969; spacing: 6px; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #C9CDD4; border-radius: 3px; background: #FFFFFF; }
QCheckBox::indicator:checked { background: #185FA5; border-color: #185FA5; }

QTableWidget {
    background: #FFFFFF; border: 1px solid #E5E6EB; border-radius: 10px;
    gridline-color: #F2F3F5; selection-background-color: #E8F1FC;
    selection-color: #1F2329;
}
QTableWidget::item { padding: 6px 8px; }
QHeaderView::section {
    background: #F7F8FA; border: none; border-bottom: 1px solid #E5E6EB;
    padding: 8px; color: #4E5969; font-weight: 500; font-size: 12px;
}
QTableCornerButton::section { background: #F7F8FA; border: none; }

QTextEdit, QPlainTextEdit {
    background: #FFFFFF; border: 1px solid #E5E6EB; border-radius: 10px;
    padding: 8px; selection-background-color: #E8F1FC;
}

QTabWidget::pane {
    border: 1px solid #E5E6EB; border-radius: 10px; background: #FFFFFF; top: -1px;
}
QTabBar::tab {
    background: transparent; border: none; padding: 8px 16px;
    color: #4E5969; margin-right: 4px;
}
QTabBar::tab:selected { color: #185FA5; font-weight: 500; }
QTabBar::tab:hover { color: #185FA5; }

QProgressBar {
    border: none; background: #EFF0F2; border-radius: 5px; height: 8px;
    text-align: center; color: transparent;
}
QProgressBar::chunk { background: #185FA5; border-radius: 5px; }

QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #D9DCE1; border-radius: 4px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #C9CDD4; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 2px; }
QScrollBar::handle:horizontal { background: #D9DCE1; border-radius: 4px; min-width: 24px; }

QGroupBox {
    border: 1px solid #E5E6EB; border-radius: 10px; background: #FFFFFF;
    margin-top: 14px; padding: 14px 12px 12px 12px; font-weight: 500;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #4E5969; }

QMessageBox { background: #FFFFFF; }
QToolTip { background: #1F2329; color: #FFFFFF; border: none; padding: 4px 8px; border-radius: 4px; }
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


def apply_theme(app) -> None:
    family = load_fonts()
    app.setFont(QFont(family, 10))
    app.setStyleSheet(QSS)
