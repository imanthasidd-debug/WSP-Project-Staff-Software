"""Letters as PDF.

The filled-in Word letter is turned into a PDF by Microsoft Word on the PC, so the PDF looks exactly as the letter
prints from Word (fonts, letter head, page breaks). Where Word is not installed, LibreOffice is used if it is.
Word is driven through COM (comtypes, Windows only): it is started hidden, opens the letter read-only, exports
the PDF and is closed again; a Word window the user already has open is not touched.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

WD_EXPORT_PDF = 17          # wdExportFormatPDF
WD_DO_NOT_SAVE = 0          # wdDoNotSaveChanges
TIMEOUT = 180               # seconds


class PdfError(Exception):
    pass


# ------------------------------------------------------------------------------------------- engines
def word_installed() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"):
            return True
    except OSError:
        return False


def soffice_path() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            p = os.path.join(base or "", "LibreOffice", "program", "soffice.exe")
            if base and os.path.exists(p):
                return p
    return None


def engines() -> list:
    """What can make PDFs on this PC, best first: 'word', 'libreoffice'."""
    out = []
    if word_installed():
        out.append("word")
    if soffice_path():
        out.append("libreoffice")
    return out


ENGINE_NAMES = {"word": "Microsoft Word", "libreoffice": "LibreOffice"}


# ------------------------------------------------------------------------------------------- conversion
def to_pdf(docx_path: str, pdf_path: str | None = None, engine: str | None = None) -> str:
    """Write the PDF of a .docx and return its path (next to the .docx unless `pdf_path` is given)."""
    src = os.path.abspath(docx_path)
    dst = os.path.abspath(pdf_path or os.path.splitext(src)[0] + ".pdf")
    if not os.path.exists(src):
        raise PdfError(f"The Word file is missing: {src}")
    order = [engine] if engine else engines()
    if not order:
        raise PdfError("Making a PDF needs Microsoft Word, or LibreOffice, on this PC.")
    errors = []
    for e in order:
        try:
            if os.path.exists(dst):
                os.remove(dst)
            (_word if e == "word" else _libreoffice)(src, dst)
            if os.path.exists(dst) and os.path.getsize(dst) > 0:
                return dst
            errors.append(f"{ENGINE_NAMES.get(e, e)} made no PDF")
        except PermissionError:
            raise PdfError(f"The PDF could not be written – is it still open?\n{dst}") from None
        except Exception as ex:  # noqa: BLE001 – try the next engine, report all
            errors.append(f"{ENGINE_NAMES.get(e, e)}: {ex}")
    raise PdfError("The PDF could not be made.\n" + "\n".join(errors))


def _word(src: str, dst: str):
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    word = doc = None
    try:
        word = comtypes.client.CreateObject("Word.Application", dynamic=True)
        try:
            word.Visible = False
            word.DisplayAlerts = 0
        except Exception:  # noqa: BLE001
            pass
        # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
        doc = word.Documents.Open(src, False, True, False)
        doc.ExportAsFixedFormat(dst, WD_EXPORT_PDF)
    finally:
        if doc is not None:
            try:
                doc.Close(WD_DO_NOT_SAVE)
            except Exception:  # noqa: BLE001
                pass
        if word is not None:
            try:
                if word.Documents.Count == 0:          # never close a Word the user is working in
                    word.Quit(WD_DO_NOT_SAVE)
            except Exception:  # noqa: BLE001
                pass
        doc = word = None
        comtypes.CoUninitialize()


def _libreoffice(src: str, dst: str):
    exe = soffice_path()
    if not exe:
        raise PdfError("LibreOffice is not installed")
    out = tempfile.mkdtemp(prefix="wspstaff_pdf_")
    profile = tempfile.mkdtemp(prefix="wspstaff_lo_")       # works even while LibreOffice is open
    try:
        cmd = [exe, f"-env:UserInstallation={Path(profile).as_uri()}", "--headless", "--norestore",
               "--convert-to", "pdf", "--outdir", out, src]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, creationflags=flags)
        made = os.path.join(out, os.path.splitext(os.path.basename(src))[0] + ".pdf")
        if not os.path.exists(made):
            msg = (r.stderr or r.stdout or b"").decode(errors="replace").strip()
            raise PdfError(msg or f"LibreOffice stopped with code {r.returncode}")
        shutil.move(made, dst)
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(profile, ignore_errors=True)


# ------------------------------------------------------------------------------------------- folders
def preview_dir() -> str:
    """A new folder for a preview (so a preview still open in Word or a PDF viewer never blocks the next one).
    Previews older than a day are removed."""
    import time
    root = os.path.join(tempfile.gettempdir(), "WSPStaff", "preview")
    os.makedirs(root, exist_ok=True)
    for n in os.listdir(root):
        p = os.path.join(root, n)
        try:
            if n.startswith("preview_") and os.path.isdir(p) and time.time() - os.path.getmtime(p) > 86400:
                shutil.rmtree(p, ignore_errors=True)
        except OSError:
            pass
    return tempfile.mkdtemp(prefix="preview_", dir=root)


PDF_DIR_KEY = "letters/pdf_dir"


def ask_save_path(parent, name: str) -> str | None:
    """Ask where to save a PDF; starts in the folder used last time (Documents the first time)."""
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QFileDialog

    from .widgets import SETTINGS
    st = QSettings(*SETTINGS)
    folder = st.value(PDF_DIR_KEY, "") or os.path.join(os.path.expanduser("~"), "Documents")
    path, _ = QFileDialog.getSaveFileName(parent, "Save as PDF", os.path.join(folder, name), "PDF file (*.pdf)")
    if not path:
        return None
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    st.setValue(PDF_DIR_KEY, os.path.dirname(path))
    return path


# ------------------------------------------------------------------------------------------- with a progress box
_RUNNING: list = []           # conversions still running when their window closed (kept until they finish)


def make_pdf(parent, docx_path: str, pdf_path: str | None = None, what: str = "the letter") -> str | None:
    """to_pdf() with a small progress box, keeping the window responsive. Returns the PDF path, or None after
    telling the user why there is none."""
    from PySide6.QtCore import QEventLoop, Qt, QTimer
    from PySide6.QtWidgets import QProgressDialog

    from .dialogs import info
    have = engines()
    if not have:
        info(parent, "PDF", "Making a PDF needs <b>Microsoft Word</b> (or LibreOffice) on this PC. Neither was "
             "found. Use <b>Open in Word</b> instead, and save or print it as PDF from Word.", kind="warning")
        return None
    result: dict = {}

    def work():
        try:
            result["path"] = to_pdf(docx_path, pdf_path)
        except Exception as e:  # noqa: BLE001
            result["error"] = e
    th = threading.Thread(target=work, name="pdf", daemon=True)
    box = QProgressDialog(f"Making the PDF of {what} with {ENGINE_NAMES[have[0]]}…", "Stop waiting", 0, 0, parent)
    box.setWindowTitle("PDF")
    box.setWindowModality(Qt.WindowModal)
    box.setMinimumDuration(300)
    box.setAutoClose(False)
    loop = QEventLoop()
    timer = QTimer()
    timer.setInterval(100)
    timer.timeout.connect(lambda: (not th.is_alive() or box.wasCanceled()) and loop.quit())
    th.start()
    _RUNNING.append(th)
    timer.start()
    loop.exec()
    timer.stop()
    stopped = box.wasCanceled() and th.is_alive()
    box.close()
    box.deleteLater()
    _RUNNING[:] = [t for t in _RUNNING if t.is_alive()]
    if stopped:
        return None
    if "error" in result:
        info(parent, "PDF", str(result["error"]).replace("\n", "<br>"), kind="warning")
        return None
    return result.get("path")


def view_or_save(parent, docx_path: str, save: bool = False, what: str = "the letter", main=None) -> str | None:
    """Show a Word letter as a PDF in the PC's PDF viewer, or (save=True) ask where to save the PDF and save it."""
    from .dialogs import open_file
    name = os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
    if save:
        path = ask_save_path(parent, name)
        if not path:
            return None
    else:
        path = os.path.join(preview_dir(), name)
    out = make_pdf(parent, docx_path, path, what=what)
    if out and save and main is not None:
        main.toast(f"Saved {os.path.basename(out)}", open_path=out)
    elif out:
        open_file(parent, out)
    return out
