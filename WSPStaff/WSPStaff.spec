# PyInstaller spec - builds "dist/WSP Project Staff/WSP Project Staff.exe" (one-folder, windowed, no UPX)
# -*- mode: python ; coding: utf-8 -*-
import os
import re

import docx
from PyInstaller.utils.hooks import collect_data_files

# One version number for the exe properties, the installer and the About box: VERSION in wspstaff/theme.py
with open(os.path.join(SPECPATH, "wspstaff", "theme.py"), encoding="utf-8") as f:
    VERSION = re.search(r'^VERSION = "(\d+\.\d+\.\d+)"', f.read(), re.M).group(1)
with open(os.path.join(SPECPATH, "version_info.txt"), encoding="utf-8") as f:
    _vi = f.read().replace("%VERSION_TUPLE%", ", ".join(VERSION.split(".") + ["0"])).replace("%VERSION%", VERSION)
os.makedirs(workpath, exist_ok=True)
VERSION_FILE = os.path.join(workpath, "version_info.txt")
with open(VERSION_FILE, "w", encoding="utf-8") as f:
    f.write(_vi)

EXCLUDES = [
    "numpy", "pandas", "matplotlib", "tkinter", "PIL", "scipy", "IPython", "pytest",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtMultimedia", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtDataVisualization",
    "PySide6.QtGraphs", "PySide6.QtSerialPort", "PySide6.QtDesigner", "PySide6.QtHelp",
    "PySide6.QtOpenGL", "PySide6.QtSvg", "PySide6.QtXml", "PySide6.QtCharts",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    # python-docx needs its default document / style templates. It finds the header and footer ones through
    # "docx/parts/../templates", so the docx/parts folder must exist on disk as well (one small file keeps it).
    # assets/circulars: the circular texts and their scanned originals for the "Circular texts" reader
    datas=[("assets/WSPStaff.ico", "assets"), ("assets/letterhead_wsp.png", "assets"),
           ("assets/letterhead_nwsdb.png", "assets"), ("assets/circulars", "assets/circulars"),
           (os.path.join(os.path.dirname(docx.__file__), "parts", "__init__.py"), "docx/parts")]
    + collect_data_files("docx"),
    hiddenimports=["docx", "lxml.etree", "lxml._elementpath", "comtypes", "comtypes.client", "comtypes.client.dynamic",
                   "wspstaff.wording_dialog", "wspstaff.docx_pdf", "wspstaff.pccheck"],
    excludes=EXCLUDES,
    noarchive=False,
)

# Drop large Qt pieces the program never uses (software OpenGL, QML/Quick, PDF, translations)
DROP = ("opengl32sw.dll", "qt6pdf", "qpdf.dll", "qt6quick", "qt6qml", "qt6virtualkeyboard",
        "qtvirtualkeyboard", "qt6network")


def _keep(entry):
    name = entry[0].replace("\\", "/").lower()
    if "/translations/" in name and not name.endswith(("qtbase_en.qm",)):
        return False
    return not any(d in name.rsplit("/", 1)[-1] for d in DROP)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WSP Project Staff",
    console=False,
    icon="assets/WSPStaff.ico",
    version=VERSION_FILE,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="WSP Project Staff")
