"""Renders the program logo to assets/WSPStaff.ico (multi-size), assets/logo.png and the installer
wizard images."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen" if not sys.platform.startswith("win") else "windows")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from wspstaff.widgets import app_logo_pixmap  # noqa: E402
from PIL import Image  # noqa: E402

assets = os.path.join(ROOT, "assets")
os.makedirs(assets, exist_ok=True)
png = os.path.join(assets, "logo.png")
app_logo_pixmap(256).save(png, "PNG")
img = Image.open(png).convert("RGBA")
img.save(os.path.join(assets, "WSPStaff.ico"),
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
# Installer wizard images
wiz = Image.new("RGBA", (164, 314), (11, 31, 58, 255))
logo = img.resize((120, 120), Image.LANCZOS)
wiz.paste(logo, (22, 90), logo)
wiz.convert("RGB").save(os.path.join(assets, "wizard.bmp"))
small = Image.new("RGBA", (55, 55), (255, 255, 255, 255))
s = img.resize((50, 50), Image.LANCZOS)
small.paste(s, (2, 2), s)
small.convert("RGB").save(os.path.join(assets, "wizard_small.bmp"))
print("icons written to", assets)
