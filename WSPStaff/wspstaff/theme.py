"""Colour palettes (light / dark), icon glyphs and the Qt style sheet.

Semantic colour tokens (BG, CARD, TEXT, ...) are module globals that are rebound by
``apply(mode)``. Code must always read them as ``theme.X`` at use-time.
"""

APP_NAME = "WSP Project Staff Management System"
APP_SHORT = "WSP Staff"               # sidebar title (full name is too wide)
APP_SHORT_SUB = "NWSDB project staff"
APP_ID = "NWSDB.WSPStaff.1"           # Windows AppUserModelID – must match installer shortcuts
APP_TAGLINE = "Project staff, contract extensions and approvals"
ORG_NAME = "National Water Supply & Drainage Board"
ORG_SHORT = "NWSDB"
VERSION = "1.4.0"
# shown in Data & Settings → About only
CREDITS = ("Developed by Eng. Imantha Dilshan as advised by the Deputy General Manager (DC), "
           "Eng. Lasantha Rupasinghe.")

# ---------------------------------------------------------------- fixed colours
SIDEBAR = "#0B1F3A"
SIDEBAR_2 = "#0A2A4A"
ACCENT = "#06B6D4"
SUCCESS = "#16A34A"
WARNING = "#D97706"
DANGER = "#DC2626"
INFO = "#2563EB"
PURPLE = "#7C3AED"
TEAL = "#0D9488"
ORANGE = "#EA580C"
INDIGO = "#4F46E5"
AMBER = "#F59E0B"
PINK = "#DB2777"

CHART_SERIES = ["#0E7490", "#F59E0B", "#16A34A", "#7C3AED", "#DC2626", "#2563EB",
                "#DB2777", "#0D9488", "#EA580C", "#64748B", "#84CC16", "#4F46E5"]

LIGHT = dict(
    PRIMARY="#0E7490", PRIMARY_HOVER="#0B5F76", LINK="#0E7490",
    BG="#EEF3F8", CARD="#FFFFFF", CARD_2="#F6F9FC", BORDER="#DCE4EE", GRID="#EDF2F7",
    TEXT="#0F172A", TEXT_2="#334155", MUTED="#64748B", FAINT="#94A3B8", TITLE="#0B1F3A",
    SEL="#DFF3FA", TRACK="#E6EDF4", HEADER="#F3F7FB", HOVER="#F1F7FB", INPUT="#FFFFFF",
    INPUT_DIS="#F4F6F9", ZEBRA="#F8FBFD", KPI_NAVY="#12305A", SHADOW_ALPHA=28,
    BANNER_WARN_BG="#FFF7ED", BANNER_WARN_BORDER="#FDBA74", BANNER_INFO_BG="#ECFEFF",
    BANNER_INFO_BORDER="#67E8F9", AXIS="#CBD5E1",
    # boxes still to fill in (amber) – see fill.py
    FILL_NEED_BG="#FFF3D6", FILL_NEED_LINE="#F0A20B", FILL_NEED_TEXT="#B45309",
    # liquid glass: frosted panels over a soft coloured backdrop
    GLASS="rgba(255,255,255,0.62)", GLASS_TOP="rgba(255,255,255,0.86)", GLASS_2="rgba(255,255,255,0.40)",
    GLASS_EDGE="rgba(255,255,255,0.95)", GLASS_LINE="rgba(20,50,90,0.10)", GLASS_INPUT="rgba(255,255,255,0.82)",
    GLASS_HOVER="rgba(255,255,255,0.92)", GLASS_HEAD="rgba(232,241,250,0.92)", GLASS_ROW="rgba(255,255,255,0.35)",
    CELL_LINE="rgba(20,50,90,0.13)", HEAD_LINE="rgba(20,50,90,0.22)",
    BACKDROP=("#E6F1FA", "#EEF2FB", "#F1EEFA"),
    BLOBS=(("#5EEAD4", 0.10, 0.05, 0.55, 0.42), ("#7DD3FC", 0.92, 0.18, 0.50, 0.45),
           ("#C4B5FD", 0.70, 0.98, 0.60, 0.36), ("#A5F3FC", 0.20, 0.85, 0.45, 0.30)),
)
DARK = dict(
    PRIMARY="#0891B2", PRIMARY_HOVER="#0E7490", LINK="#22D3EE",
    BG="#0E1626", CARD="#152036", CARD_2="#1A2741", BORDER="#26354F", GRID="#22314B",
    TEXT="#E2E8F0", TEXT_2="#CBD5E1", MUTED="#94A3B8", FAINT="#64748B", TITLE="#F1F5F9",
    SEL="#134E5E", TRACK="#273650", HEADER="#1A2741", HOVER="#1D2C48", INPUT="#101A2D",
    INPUT_DIS="#18233A", ZEBRA="#17233A", KPI_NAVY="#93C5FD", SHADOW_ALPHA=90,
    BANNER_WARN_BG="#3A2410", BANNER_WARN_BORDER="#9A5B13", BANNER_INFO_BG="#0B3340",
    BANNER_INFO_BORDER="#0E7490", AXIS="#3B4C69",
    FILL_NEED_BG="#3B2A0C", FILL_NEED_LINE="#D97706", FILL_NEED_TEXT="#FBBF24",
    GLASS="rgba(28,42,68,0.58)", GLASS_TOP="rgba(46,64,98,0.62)", GLASS_2="rgba(28,42,68,0.40)",
    GLASS_EDGE="rgba(255,255,255,0.16)", GLASS_LINE="rgba(0,0,0,0.30)", GLASS_INPUT="rgba(10,18,34,0.62)",
    GLASS_HOVER="rgba(60,84,124,0.62)", GLASS_HEAD="rgba(36,52,82,0.92)", GLASS_ROW="rgba(255,255,255,0.03)",
    CELL_LINE="rgba(255,255,255,0.08)", HEAD_LINE="rgba(255,255,255,0.16)",
    BACKDROP=("#0A1322", "#0D1729", "#120F26"),
    BLOBS=(("#0E7490", 0.08, 0.05, 0.55, 0.40), ("#1D4ED8", 0.95, 0.20, 0.50, 0.30),
           ("#6D28D9", 0.70, 0.98, 0.60, 0.28), ("#0891B2", 0.25, 0.90, 0.45, 0.22)),
)

MODE = "light"
globals().update(LIGHT)

ICON_FONT = "Segoe MDL2 Assets"
# Text font, then the Sinhala fonts that come with Windows (Nirmala UI is also the letters' Sinhala font), so Sinhala
# letters always come from a Sinhala font with its joined letters instead of whatever Windows picks.
UI_FONTS = ["Segoe UI", "Nirmala UI", "Iskoola Pota"]
ICONS = {
    "dashboard": "", "register": "", "queue": "", "weekly": "",
    "project": "", "archive": "", "settings": "", "add": "",
    "edit": "", "delete": "", "search": "", "refresh": "",
    "export": "", "import": "", "save": "", "clock": "",
    "check": "", "warning": "", "money": "", "people": "",
    "folder": "", "history": "", "doc": "", "flag": "",
    "filter": "", "forward": "", "calendar": "", "print": "",
    "menu": "", "sun": "", "moon": "", "mail": "", "link": "",
    "attach": "", "lock": "", "user": "", "globe": "", "sync": "",
    "copy": "", "columns": "", "sort": "", "tag": "", "open": "",
    "info": "", "close": "", "accept": "", "left": "", "right": "",
    "down": "", "up": "", "admin": "", "view": "", "timeline": "",
    "contract": "", "meeting": "", "merge": "", "update": "",
    "pie": "", "download": "", "location": "", "newfolder": "",
}
ICONS["bell"] = ""      # Segoe 'Ringer' – notifications
ICONS.update({
    "person": "\ue77b", "addperson": "\ue8fa", "library": "\ue8f1", "certificate": "\ueb95",
    "shield": "\uea18", "key": "\ue8d7", "signout": "\ue7e8", "approve": "\ue930", "reject": "\ue711",
    "return": "\ue7a7", "send": "\ue724", "report": "\ue9f9", "id": "\ue779", "batch": "\ue8b3",
    "health": "\ue9d9",
})

QSS = ""


def detect_icon_font():
    """Use Windows 11 'Segoe Fluent Icons' when available, MDL2 Assets on Windows 10."""
    global ICON_FONT
    try:
        from PySide6.QtGui import QFontDatabase
        fams = set(QFontDatabase.families())
        ICON_FONT = "Segoe Fluent Icons" if "Segoe Fluent Icons" in fams else "Segoe MDL2 Assets"
    except Exception:
        ICON_FONT = "Segoe MDL2 Assets"
    return ICON_FONT


def rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


CHECK_IMG = ""


def _make_check_image():
    """White check mark PNG used by the checkbox style (Qt style sheets need an image file)."""
    global CHECK_IMG
    try:
        import os
        import tempfile
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPen
        path = os.path.join(tempfile.gettempdir(), "wspstaff_check.png").replace("\\", "/")
        if not os.path.exists(path):
            img = QImage(32, 32, QImage.Format_ARGB32)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor("white"), 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(8, 16.5), QPointF(13.5, 22), QPointF(24, 10)])
            p.end()
            img.save(path)
        CHECK_IMG = path
    except Exception:
        CHECK_IMG = ""


def arrow_image(direction: str, color: str) -> str:
    """Chevron PNG (down/up) for drop-down and spin-box arrows; '' if it cannot be made."""
    try:
        import os
        import tempfile
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPen
        path = os.path.join(tempfile.gettempdir(),
                            f"wspstaff_arrow_{direction}_{color.strip('#')}.png").replace("\\", "/")
        if not os.path.exists(path):
            img = QImage(32, 32, QImage.Format_ARGB32)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(color), 3.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            pts = [QPointF(8, 12), QPointF(16, 20), QPointF(24, 12)]
            if direction == "up":
                pts = [QPointF(8, 20), QPointF(16, 12), QPointF(24, 20)]
            p.drawPolyline(pts)
            p.end()
            img.save(path)
        return path
    except Exception:
        return ""


def _arrow_qss(g) -> str:
    down, up = arrow_image("down", g["MUTED"]), arrow_image("up", g["MUTED"])
    if not down:
        return ""
    return (f"QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({down}); width: 12px; height: 12px; }}\n"
            f"QComboBox::down-arrow:disabled, QDateEdit::down-arrow:disabled {{ image: url({arrow_image('down', g['FAINT'])}); }}\n"
            f"QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({up}); width: 10px; height: 10px; }}\n"
            f"QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}\n"
            "QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button "
            "{ border: none; background: transparent; width: 18px; }\n")


def apply(mode: str):
    """Switch the semantic palette and rebuild the style sheet."""
    global MODE, QSS
    if not CHECK_IMG:
        _make_check_image()
    MODE = "dark" if mode == "dark" else "light"
    globals().update(DARK if MODE == "dark" else LIGHT)
    QSS = build_qss()
    return QSS


def apply_palette(app):
    from PySide6.QtGui import QColor, QPalette
    p = QPalette()
    g = globals()
    roles = {
        QPalette.Window: g["BG"], QPalette.WindowText: g["TEXT"], QPalette.Base: g["INPUT"],
        QPalette.AlternateBase: g["ZEBRA"], QPalette.Text: g["TEXT"], QPalette.Button: g["CARD"],
        QPalette.ButtonText: g["TEXT"], QPalette.Highlight: ACCENT, QPalette.HighlightedText: "#FFFFFF",
        QPalette.ToolTipBase: SIDEBAR, QPalette.ToolTipText: "#FFFFFF", QPalette.PlaceholderText: g["FAINT"],
        QPalette.Link: g["LINK"], QPalette.BrightText: "#FFFFFF", QPalette.Light: g["CARD_2"],
        QPalette.Midlight: g["BORDER"], QPalette.Mid: g["BORDER"], QPalette.Dark: g["AXIS"],
        QPalette.Shadow: "#000000",
    }
    for role, col in roles.items():
        p.setColor(role, QColor(col))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(g["FAINT"]))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(g["FAINT"]))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor(g["FAINT"]))
    app.setPalette(p)


def build_qss() -> str:
    g = globals()
    return f"""
* {{ font-family: 'Segoe UI', 'Nirmala UI', 'Iskoola Pota'; font-size: 10pt; color: {g['TEXT']}; }}
QMainWindow, QDialog {{ background: {g['BG']}; }}
#ContentArea, #DialogBody, QStackedWidget, QScrollArea > QWidget > QWidget#ContentArea {{ background: transparent; }}
QAbstractScrollArea#DialogScroll, QScrollArea#DialogScroll > QWidget {{ background: transparent; }}
QWidget#Transparent {{ background: transparent; }}
QToolTip {{ background: {SIDEBAR}; color: white; border: 1px solid {ACCENT}; padding: 6px 8px; border-radius: 6px; }}

/* ---------- sidebar ---------- */
#Sidebar {{ background: qlineargradient(x1:0, y1:0, x2:0.35, y2:1, stop:0 rgba(11,31,58,0.94), stop:0.55 rgba(10,42,74,0.90),
    stop:1 rgba(14,60,92,0.86)); border: none; border-right: 1px solid rgba(255,255,255,0.10); }}
#Sidebar QLabel {{ color: #CFE3F5; background: transparent; }}
#BrandTitle {{ color: white; font-size: 16pt; font-weight: 700; }}
#BrandSub {{ color: #7DD3FC; font-size: 8.5pt; }}
#NavButton {{ background: transparent; color: #B8CBE0; border: none; text-align: left;
    padding: 9px 12px; border-radius: 8px; font-size: 10.5pt; }}
#NavButton:hover {{ background: rgba(255,255,255,0.07); color: white; }}
#NavButton:checked {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(103,232,249,0.42),
    stop:0.5 rgba(8,145,178,0.55), stop:1 rgba(14,116,144,0.62)); border: 1px solid rgba(255,255,255,0.22);
    border-top-color: rgba(255,255,255,0.40); color: white; font-weight: 600; }}
#SideToggle {{ background: transparent; border: none; border-radius: 8px; padding: 6px; }}
#SideToggle:hover {{ background: rgba(255,255,255,0.08); }}
#SidebarFooter {{ color: #7F97B2; font-size: 8pt; }}
QScrollArea#SideScroll, QWidget#SideInner, #SideStats {{ background: transparent; border: none; }}
#SideStats {{ border-top: 1px solid rgba(255,255,255,0.10); }}
QPushButton#SideStat {{ background: transparent; border: none; border-radius: 6px; padding: 0; text-align: left; }}
QPushButton#SideStat:hover {{ background: rgba(255,255,255,0.08); }}
QPushButton#SideStat:disabled {{ background: transparent; }}
#UserChip {{ background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.10); border-radius: 10px;
    padding: 6px 8px; color: #CFE3F5; }}

/* ---------- header ---------- */
#PageTitle {{ font-size: 18pt; font-weight: 700; color: {g['TITLE']}; }}
#PageSubtitle {{ color: {g['MUTED']}; font-size: 9.5pt; }}
#FilterBar {{ background: {g['GLASS']}; border: 1px solid {g['GLASS_LINE']}; border-top-color: {g['GLASS_EDGE']};
    border-radius: 14px; }}
#FilterLabel {{ color: {g['MUTED']}; font-size: 9pt; font-weight: 600; }}

/* ---------- cards ---------- */
#Card, #WorkCard, #NotifyBox {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {g['GLASS_TOP']},
    stop:0.35 {g['GLASS']}, stop:1 {g['GLASS_2']}); border: 1px solid {g['GLASS_LINE']};
    border-top-color: {g['GLASS_EDGE']}; border-left-color: {g['GLASS_EDGE']}; border-radius: 18px; }}
#Card:hover[clickable="true"] {{ border: 1px solid {ACCENT}; }}
#CountChip {{ background: {rgba(ACCENT, 0.16)}; color: {g['LINK']}; border: 1px solid {rgba(ACCENT, 0.35)};
    border-radius: 9px; padding: 1px 9px; font-weight: 700; font-size: 9pt; }}
QPushButton#JumpChip {{ background: {g['GLASS']}; border: 1px solid {g['GLASS_LINE']}; border-top-color: {g['GLASS_EDGE']};
    border-radius: 14px; padding: 6px 14px; font-weight: 600; color: {g['TEXT_2']}; }}
QPushButton#JumpChip:hover {{ background: {g['GLASS_HOVER']}; border-color: {ACCENT}; color: {g['LINK']}; }}
#AllDone {{ color: {g['MUTED']}; font-size: 11pt; padding: 18px; }}
QLineEdit#FindStaff {{ border-radius: 17px; padding: 8px 16px; font-size: 10.5pt; }}
#CardTitle {{ font-size: 11pt; font-weight: 600; color: {g['TITLE']}; }}
#CardHint {{ color: {g['MUTED']}; font-size: 8.5pt; }}
#Muted {{ color: {g['MUTED']}; }}
#Chip {{ background: {rgba(ACCENT, 0.14)}; color: {g['LINK']}; border-radius: 11px; padding: 3px 10px; font-weight: 600; }}
QPushButton#Chip {{ border: 1px solid {rgba(ACCENT, 0.35)}; min-height: 18px; }}
QPushButton#Chip:hover {{ background: {rgba(ACCENT, 0.26)}; }}
QPushButton#Segment {{ background: {g['CARD']}; color: {g['TEXT_2']}; border: 1px solid {g['BORDER']}; border-radius: 15px;
    padding: 5px 14px; font-weight: 600; }}
QPushButton#Segment:hover {{ border-color: {ACCENT}; color: {g['LINK']}; }}
QPushButton#Segment:checked {{ background: {g['PRIMARY']}; color: white; border-color: {g['PRIMARY']}; }}
#DrillChip {{ background: {rgba(ACCENT, 0.16)}; color: {g['LINK']}; border: 1px solid {rgba(ACCENT, 0.5)};
    border-radius: 13px; padding: 4px 6px 4px 12px; font-weight: 600; }}

/* ---------- banners ---------- */
#BannerWarn {{ background: {g['BANNER_WARN_BG']}; border: 1px solid {g['BANNER_WARN_BORDER']}; border-radius: 8px; }}
#BannerInfo {{ background: {g['BANNER_INFO_BG']}; border: 1px solid {g['BANNER_INFO_BORDER']}; border-radius: 8px; }}
#BannerWarn QLabel, #BannerInfo QLabel {{ background: transparent; }}

/* ---------- dialogs ---------- */
#DialogHeader {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 rgba(11,31,58,0.96), stop:0.6 rgba(12,62,92,0.93),
    stop:1 rgba(14,116,144,0.88)); border-bottom: 1px solid rgba(255,255,255,0.18); }}
#DialogHeader QLabel {{ background: transparent; }}
#DialogTitle {{ color: white; font-size: 15pt; font-weight: 700; }}
#DialogSub {{ color: #A5D8E6; font-size: 9pt; }}
#DialogFooter {{ background: {g['GLASS']}; border-top: 1px solid {g['GLASS_EDGE']}; }}
#MsgText {{ color: {g['TEXT_2']}; font-size: 10.5pt; }}

/* ---------- buttons ---------- */
QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {g['GLASS_TOP']}, stop:1 {g['GLASS']});
    border: 1px solid {g['GLASS_LINE']}; border-top-color: {g['GLASS_EDGE']}; border-radius: 11px; padding: 7px 15px;
    font-weight: 500; }}
QPushButton:hover {{ background: {g['GLASS_HOVER']}; border-color: {rgba(ACCENT, 0.7)}; }}
QPushButton:pressed {{ background: {g['SEL']}; }}
QPushButton:disabled {{ color: {g['FAINT']}; background: {g['GLASS_2']}; border-color: {g['GLASS_LINE']}; }}
QPushButton#Primary {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #38BDD8, stop:0.48 #0E9BBB,
    stop:0.52 #0B8AA8, stop:1 #0E7490); color: white; border: 1px solid rgba(14,116,144,0.55);
    border-top-color: rgba(255,255,255,0.55); font-weight: 600; }}
QPushButton#Primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #22B5D3, stop:1 #0B6480); }}
QPushButton#Primary:disabled {{ background: {g['TRACK']}; color: {g['FAINT']}; }}
QPushButton#Danger {{ color: {DANGER}; border-color: {rgba(DANGER, 0.45)}; }}
QPushButton#Danger:hover {{ background: {rgba(DANGER, 0.08)}; border-color: {DANGER}; }}
QPushButton#DangerSolid {{ background: {DANGER}; color: white; border: none; font-weight: 600; }}
QPushButton#DangerSolid:hover {{ background: #B91C1C; }}
QPushButton#Danger:disabled {{ color: {rgba(DANGER, 0.38)}; border-color: {rgba(DANGER, 0.16)}; }}
QPushButton#DangerSolid:disabled {{ background: {rgba(DANGER, 0.35)}; }}
QPushButton#Link {{ background: transparent; border: none; color: {g['LINK']}; padding: 2px 4px; }}
QPushButton#Link:hover {{ text-decoration: underline; }}
QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; }}
QPushButton#Ghost:hover {{ background: {g['GLASS']}; border-color: {g['GLASS_LINE']}; }}
QPushButton#HeaderBtn {{ background: rgba(255,255,255,0.10); color: white; border: 1px solid rgba(255,255,255,0.18); }}
QPushButton#HeaderBtn:hover {{ background: rgba(255,255,255,0.18); }}
QPushButton#HeaderBtn:disabled {{ color: rgba(255,255,255,0.35); background: transparent; }}
QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 4px; }}
QToolButton:hover {{ background: {g['GLASS_HOVER']}; }}
QToolButton::menu-indicator {{ image: none; }}

/* ---------- inputs ---------- */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {g['GLASS_INPUT']}; border: 1px solid {g['GLASS_LINE']}; border-top-color: {rgba('#0F2846', 0.16) if MODE == 'light' else g['GLASS_LINE']};
    border-radius: 9px; padding: 5px 9px; selection-background-color: {ACCENT}; selection-color: white; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border: 1.5px solid {ACCENT}; }}
QLineEdit:disabled, QDateEdit:disabled, QComboBox:disabled, QPlainTextEdit:disabled {{ background: {g['GLASS_2']}; color: {g['FAINT']}; }}
QLineEdit[readOnly="true"], QPlainTextEdit[readOnly="true"] {{ background: {g['GLASS_2']}; }}
/* boxes still to fill in (amber) and boxes the program filled in, to check (light blue) – fill.py */
QLineEdit[fill="need"], QComboBox[fill="need"], QDateEdit[fill="need"], QPlainTextEdit[fill="need"] {{
    background: {g['FILL_NEED_BG']}; border: 1.5px solid {g['FILL_NEED_LINE']}; }}
QLineEdit[fill="check"], QComboBox[fill="check"], QDateEdit[fill="check"], QPlainTextEdit[fill="check"] {{
    background: {g['BANNER_INFO_BG']}; border: 1px solid {g['BANNER_INFO_BORDER']}; }}
QComboBox[fill="need"] QLineEdit, QComboBox[fill="check"] QLineEdit {{ border: none; }}
QLineEdit[fill="need"]:focus, QComboBox[fill="need"]:focus, QDateEdit[fill="need"]:focus,
QPlainTextEdit[fill="need"]:focus {{ border: 1.5px solid {ACCENT}; }}
QLabel#FilterLabel[fill="need"] {{ color: {g['FILL_NEED_TEXT']}; }}
#FillBar {{ background: {g['GLASS_2']}; border-top: 1px solid {g['GLASS_LINE']}; }}
#FillBar QLabel {{ background: transparent; font-size: 9.5pt; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 24px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox, QDateEdit {{ padding-right: 26px; }}
{_arrow_qss(g)}
QComboBox QAbstractItemView {{ background: {g['CARD']}; border: 1px solid {g['BORDER']}; border-radius: 8px;
    selection-background-color: {g['SEL']}; selection-color: {g['TEXT']}; outline: 0; padding: 4px; }}
#SearchBox {{ padding-left: 12px; border-radius: 17px; min-height: 22px; }}
QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1.5px solid {g['FAINT']}; background: {g['INPUT']}; }}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 9px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; {('image: url(' + CHECK_IMG + ');') if CHECK_IMG else ''} }}
QRadioButton::indicator:checked {{ border-color: {ACCENT}; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 {ACCENT}, stop:0.42 {ACCENT}, stop:0.52 {g['INPUT']}, stop:1 {g['INPUT']}); }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ background: {g['INPUT_DIS']}; border-color: {g['BORDER']}; }}
QListView::indicator {{ width: 16px; height: 16px; }}

/* ---------- item views ---------- */
QTableView, QTreeView, QListWidget, QListView {{ background: {g['GLASS']}; border: 1px solid {g['GLASS_LINE']};
    border-top-color: {g['GLASS_EDGE']}; border-radius: 14px; gridline-color: {g['CELL_LINE']};
    selection-background-color: {g['SEL']}; selection-color: {g['TEXT']}; alternate-background-color: {g['GLASS_ROW']};
    outline: 0; }}
QComboBox QAbstractItemView, QCompleter QAbstractItemView, QListView#qt_completer {{ background: {g['CARD']}; }}
QTableView::item, QTreeView::item {{ padding: 4px; }}
QTreeView::item:selected, QListWidget::item:selected {{ background: {g['SEL']}; color: {g['TEXT']}; }}
QTableView#Footer {{ background: {g['HEADER']}; border: 1px solid {g['BORDER']}; border-radius: 8px; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {g['GLASS_HEAD']}; color: {g['TITLE']}; font-weight: 600; border: none;
    border-bottom: 2px solid {g['HEAD_LINE']}; border-right: 1px solid {g['HEAD_LINE']}; padding: 4px 6px; }}
QHeaderView::section:first {{ border-top-left-radius: 13px; }}
QHeaderView::section:hover {{ background: {g['GLASS_HOVER']}; }}
QTableCornerButton::section {{ background: {g['GLASS_HEAD']}; border: none; }}

/* ---------- tabs ---------- */
QTabWidget::pane {{ border: none; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {g['MUTED']}; padding: 9px 16px; margin-right: 4px;
    border-bottom: 3px solid transparent; font-weight: 500; }}
QTabBar::tab:selected {{ color: {g['LINK']}; border-bottom: 3px solid {ACCENT}; font-weight: 600;
    background: {g['GLASS_2']}; border-top-left-radius: 10px; border-top-right-radius: 10px; }}
QTabBar::tab:hover {{ color: {g['TITLE']}; }}

/* ---------- misc ---------- */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {g['AXIS']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {g['FAINT']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {g['AXIS']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QGroupBox {{ background: {g['GLASS']}; border: 1px solid {g['GLASS_LINE']}; border-top-color: {g['GLASS_EDGE']}; border-radius: 14px; margin-top: 14px;
    padding: 14px 10px 10px 10px; font-weight: 600; color: {g['TITLE']}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; background: transparent; }}
QMenu {{ background: {g['CARD']}; border: 1px solid {g['BORDER']}; padding: 5px; border-radius: 10px; }}
QMenu::item {{ padding: 7px 24px 7px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: {g['SEL']}; color: {g['TEXT']}; }}
QMenu::separator {{ height: 1px; background: {g['BORDER']}; margin: 4px 6px; }}
QProgressBar {{ background: {g['TRACK']}; border: none; border-radius: 5px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {ACCENT}, stop:1 {SUCCESS}); border-radius: 5px; }}
/* calendars open as windows of their own: solid colours (glass would show black behind the days) */
QCalendarWidget {{ background: {g['CARD']}; border: 1px solid {g['BORDER']}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {g['SEL']}; min-height: 34px; }}
QCalendarWidget QToolButton {{ color: {g['TITLE']}; font-weight: 600; padding: 4px 8px; border-radius: 6px; }}
QCalendarWidget QToolButton:hover {{ background: {g['CARD']}; }}
QCalendarWidget QSpinBox {{ background: {g['INPUT']}; padding: 2px 4px; border-radius: 6px; min-width: 56px; }}
QCalendarWidget QMenu {{ background: {g['CARD']}; }}
QCalendarWidget QTableView, QCalendarWidget QAbstractItemView {{ background: {g['CARD']}; color: {g['TEXT']};
    alternate-background-color: {g['HEADER']}; border: none; border-radius: 0; outline: 0;
    selection-background-color: {ACCENT}; selection-color: white; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {g['FAINT']}; }}
QSplitter::handle {{ background: transparent; }}
"""


QSS = build_qss()
