"""Letters as PDF.

Where the PC has Word 2013 or later, Word turns the filled-in letter into the PDF, so it looks exactly as the letter
prints from Word. Older versions of Word do not join Sinhala letters and vowel signs correctly on every PC, so there
(and where there is no Word) the program lays out the letter itself (docx_pdf.py). LibreOffice is used, if it is
installed, for uploaded formats the program cannot lay out. The officer can choose one of them for the PC in
Data & Settings → This PC.

Word is driven through COM (comtypes, Windows only): it is started hidden, opens the letter read-only, exports
the PDF and is closed again; a Word window the user already has open is not touched.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

WD_EXPORT_PDF = 17          # wdExportFormatPDF
WD_DO_NOT_SAVE = 0          # wdDoNotSaveChanges
TIMEOUT = 180               # seconds
GOOD_WORD = 15              # Word 2013: the first one trusted with Sinhala
ENGINE_KEY = "letters/pdf_engine"            # this PC's choice (QSettings): auto, builtin, word, libreoffice
WORD_NAMES = {11: "Word 2003", 12: "Word 2007", 14: "Word 2010", 15: "Word 2013", 16: "Word 2016 or later"}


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


def word_version() -> int | None:
    """14 = Word 2010, 15 = 2013, 16 = 2016 and later; None when there is no Word or it does not say."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CurVer") as k:
            return int(str(winreg.QueryValueEx(k, "")[0]).rsplit(".", 1)[-1])
    except (OSError, ValueError):
        return None


def old_word() -> str | None:
    """The name of this PC's Word when it is too old for Sinhala letters, else None."""
    v = word_version() if word_installed() else None
    return WORD_NAMES.get(v, f"Word (version {v})") if v and v < GOOD_WORD else None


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


def engine_choice() -> str:
    from PySide6.QtCore import QSettings

    from .widgets import SETTINGS
    v = str(QSettings(*SETTINGS).value(ENGINE_KEY, "auto") or "auto")
    return v if v in ENGINE_NAMES else "auto"


def set_engine_choice(engine: str):
    from PySide6.QtCore import QSettings

    from .widgets import SETTINGS
    QSettings(*SETTINGS).setValue(ENGINE_KEY, engine)


def engines(choice: str | None = None) -> list:
    """What can make PDFs on this PC, best first: 'word', 'builtin' (the program itself), 'libreoffice'."""
    word, old, lo = word_installed(), old_word(), bool(soffice_path())
    out = (["word"] if word and not old else []) + ["builtin"] + (["libreoffice"] if lo else []) + \
        (["word"] if old else [])
    choice = choice or engine_choice()
    if choice in out:
        out.remove(choice)
        out.insert(0, choice)
    return out


ENGINE_NAMES = {"word": "Microsoft Word", "libreoffice": "LibreOffice", "builtin": "the program itself"}


def _builtin(src: str, dst: str):
    from . import docx_pdf
    try:
        docx_pdf.render(src, dst)
    except docx_pdf.Unsupported as e:
        raise PdfError(f"this format has {e}, which the program cannot lay out") from None


# ------------------------------------------------------------------------------------------- conversion
def to_pdf(docx_path: str, pdf_path: str | None = None, engine: str | None = None) -> str:
    """Write the PDF of a .docx and return its path (next to the .docx unless `pdf_path` is given)."""
    src = os.path.abspath(docx_path)
    dst = os.path.abspath(pdf_path or os.path.splitext(src)[0] + ".pdf")
    if not os.path.exists(src):
        raise PdfError(f"The Word file is missing: {src}")
    order = [engine] if engine else engines()
    errors = []
    for e in order:
        try:
            if os.path.exists(dst):
                os.remove(dst)
            {"word": _word, "libreoffice": _libreoffice, "builtin": _builtin}[e](src, dst)
            if os.path.exists(dst) and os.path.getsize(dst) > 0:
                return dst
            errors.append(f"{ENGINE_NAMES.get(e, e)} made no PDF")
        except PermissionError:
            raise PdfError(f"The PDF could not be written – is it still open?\n{dst}") from None
        except Exception as ex:  # noqa: BLE001 – try the next engine, report all
            errors.append(f"With {ENGINE_NAMES.get(e, e)}: {ex}")
    raise PdfError("The PDF could not be made.\n" + "\n".join(errors) + (
        "" if "word" in order or "libreoffice" in order else
        "\n\nThis format needs Microsoft Word 2013 or later, or LibreOffice (free), on this PC."))


def has_sinhala(docx_path: str) -> bool:
    try:
        with zipfile.ZipFile(docx_path) as z:
            return bool(re.search("[\u0d80-\u0dff]", z.read("word/document.xml").decode("utf-8", "replace")))
    except (OSError, KeyError, zipfile.BadZipFile):
        return False


_told_old_word = False


def open_word(parent, path: str):
    """Opens a letter in Word. On a PC whose Word is too old for Sinhala it says so first (once until the program
    is closed), so that nobody prints a letter with broken words from it."""
    global _told_old_word
    from .dialogs import choice, open_file
    old = old_word()
    if old and not _told_old_word and path.lower().endswith((".docx", ".doc")) and has_sinhala(path):
        c = choice(parent, "Sinhala in " + old, f"This PC has <b>{old}</b>, which may show and print Sinhala letters "
                   "wrongly (vowel signs apart from their letters). The letter itself is correct.<br><br>To read or "
                   "print it, use the <b>PDF</b>: the program makes it without Word.",
                   [("cancel", "Cancel", "default"), ("word", "Open in Word anyway", "default"),
                    ("pdf", "Open the PDF", "primary")], kind="warning")
        if c is None:
            return
        if c == "pdf":
            view_or_save(parent, path)
            return
        _told_old_word = True
    open_file(parent, path)


def show_issued(parent, path: str):
    """A letter that was just issued: in Word where that is right, otherwise as a PDF, ready to print."""
    from .dialogs import open_file
    if os.path.exists(path) and (old_word() or (sys.platform == "win32" and not word_installed())):
        view_or_save(parent, path)
    else:
        open_file(parent, path)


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
    from PySide6.QtWidgets import QApplication, QProgressDialog

    from .dialogs import info
    have = engines()
    if have[0] == "builtin":                    # takes less than a second: no progress box needed
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return to_pdf(docx_path, pdf_path, "builtin")
        except PdfError as e:
            if "still open" in str(e) or len(have) == 1:
                info_text = str(e)
            else:                               # an uploaded format it cannot lay out: the next one makes it
                info_text = None
        finally:
            QApplication.restoreOverrideCursor()
        if info_text:
            info(parent, "PDF", info_text.replace("\n", "<br>"), kind="warning")
            return None
        have = have[1:]
    result: dict = {}

    def work():
        errors = []
        for i, engine in enumerate(have):
            try:
                result["path"], result["engine"] = to_pdf(docx_path, pdf_path, engine), engine
                return
            except Exception as e:  # noqa: BLE001 – try the next one, tell about all
                errors.append(str(e).replace("The PDF could not be made.\n", ""))
                if isinstance(e, PdfError) and "still open" in str(e):
                    break
        result["error"] = "The PDF could not be made.\n" + "\n".join(errors)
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
    if result.get("engine") == "word" and old_word() and has_sinhala(docx_path):
        info(parent, "Check the Sinhala words", f"This uploaded format could be made into a PDF only with {old_word()}, "
             "which may print Sinhala letters wrongly. Check the PDF before using it. LibreOffice (free) on this PC, "
             "or a newer Word, would make it correctly.", kind="warning")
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
