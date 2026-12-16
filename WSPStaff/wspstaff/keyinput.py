"""Typing Sinhala (and any other script) with the keyboard comes out the same as in Word.

Two things in Qt made typed Sinhala come out wrong while pasted Sinhala was right:

* Sinhala typing programs (Singlish / phonetic and Wijesekara helpers that run in the background) send each
  letter to the program as a "Unicode key" (Windows VK_PACKET). Qt keeps a record of a key until its key-up
  arrives; some of these programs send no key-up, or send several letters before the key-ups, and Qt then takes
  every following letter for the first one held down and repeats it. Word reads the letter itself and is not
  affected. `UnicodeKeys` turns each of these keys into the letter alone (as Windows itself does for Word) before
  Qt sees the key, so Qt types the letter and keeps no key record.
* An editable drop-down list completed the text while it was typed (the rest of an earlier answer, selected).
  Typing programs that press Backspace to put a vowel sign or a joined letter in place then deleted that selected
  completion instead of their own last letter. `safe_completion` shows the matching earlier answers in a list
  under the box instead, and never changes what is typed.

Nothing else is changed: ordinary keys, input methods (IME) and the keyboards that come with Windows go through Qt
as before."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QCompleter

WM_NULL, WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0000, 0x0100, 0x0101, 0x0102
VK_PACKET = 0xE7
PM_NOREMOVE, PM_REMOVE = 0x0000, 0x0001
WH_GETMESSAGE = 3


def safe_completion(cb: QComboBox) -> QComboBox:
    """An editable drop-down: earlier answers that contain what is typed are listed under the box; the typed text is
    never completed or selected by the program (see the module note)."""
    if not cb.isEditable():
        return cb
    c = QCompleter(cb.model(), cb)
    c.setCompletionColumn(cb.modelColumn())
    c.setCaseSensitivity(Qt.CaseInsensitive)
    c.setFilterMode(Qt.MatchContains)
    c.setCompletionMode(QCompleter.PopupCompletion)
    c.setMaxVisibleItems(10)
    cb.setCompleter(c)
    return cb


class UnicodeKeys:
    """Windows only: a hook on the program's own message queue (WH_GETMESSAGE). When a "Unicode key" (VK_PACKET)
    for one of the program's windows is taken from the queue, Windows is asked to make its letter (a WM_CHAR, put
    next in the queue) and the key itself is blanked out, and so is its key-up. Qt then gets the letter on its own,
    as it gets letters from input methods, and types it into the box with the cursor.

    A letter outside the basic range (an emoji and the like) comes as two Unicode keys, one for each half. Qt
    passes a lone letter on half by half, and a text box takes no half alone, so the two halves are joined here
    and given to the box together, as Qt itself does when it reads them with their keys."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self._ct = ctypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        lresult = ctypes.c_ssize_t
        proc_t = ctypes.WINFUNCTYPE(lresult, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_t, wintypes.HINSTANCE, wintypes.DWORD]
        u.SetWindowsHookExW.restype = wintypes.HANDLE
        u.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u.CallNextHookEx.restype = lresult
        u.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
        u.UnhookWindowsHookEx.restype = wintypes.BOOL
        u.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        u.TranslateMessage.restype = wintypes.BOOL
        u.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
                                   wintypes.UINT]
        u.PeekMessageW.restype = wintypes.BOOL
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int
        k.GetCurrentThreadId.restype = wintypes.DWORD
        self._u = u
        self._msg_t = wintypes.MSG
        self._qt_hwnds: dict[int, bool] = {}
        self._high: int | None = None          # the first half of a letter outside the basic range
        self.calls = self.keys = self.packets = self.typed = 0     # what the hook saw (for the checks)
        self.errors: list[str] = []
        self._proc = proc_t(self._hook)        # kept: Windows calls it for as long as the hook is in place
        self._handle = u.SetWindowsHookExW(WH_GETMESSAGE, self._proc, None, k.GetCurrentThreadId())
        if not self._handle:
            raise OSError(ctypes.get_last_error(), "SetWindowsHookExW")

    def close(self):
        if self._handle:
            self._u.UnhookWindowsHookEx(self._handle)
            self._handle = None

    def _is_qt(self, hwnd) -> bool:
        """Only the program's own windows (Qt's window classes), never a native dialog's."""
        key = int(hwnd or 0)
        if key not in self._qt_hwnds:
            buf = self._ct.create_unicode_buffer(64)
            self._u.GetClassNameW(hwnd, buf, 64)
            if len(self._qt_hwnds) > 500:
                self._qt_hwnds.clear()
            self._qt_hwnds[key] = buf.value.startswith("Qt")
        return self._qt_hwnds[key]

    def _hook(self, code, wparam, lparam):
        try:
            if code >= 0 and wparam == PM_REMOVE and lparam:
                self._look(self._msg_t.from_address(lparam))
        except Exception as ex:  # noqa: BLE001 – never let typing break the program
            if len(self.errors) < 5:
                import traceback
                self.errors.append(f"{type(ex).__name__}: {ex}\n{traceback.format_exc(limit=3)}")
        return self._u.CallNextHookEx(None, code, wparam, lparam)

    def _look(self, msg):
        self.calls += 1
        if msg.message not in (WM_KEYDOWN, WM_KEYUP):
            return
        self.keys += 1
        if msg.wParam != VK_PACKET or not self._is_qt(msg.hWnd):
            return
        self.packets += 1
        if msg.message == WM_KEYDOWN and self._u.TranslateMessage(self._ct.byref(msg)):
            self.typed += 1                    # the letter is now next in the queue
            self._halves(msg.hWnd)
        msg.message = WM_NULL                  # Qt sees no key, so it keeps no record of one

    def _halves(self, hwnd):
        """The letter just made is half of a pair: take it out of the queue; with its other half, give both."""
        ch = self._msg_t()
        if not self._u.PeekMessageW(self._ct.byref(ch), hwnd, WM_CHAR, WM_CHAR, PM_NOREMOVE):
            return
        unit = int(ch.wParam) & 0xFFFF
        if not 0xD800 <= unit <= 0xDFFF:
            self._high = None
            return                             # an ordinary letter: Qt reads it from the queue
        self._u.PeekMessageW(self._ct.byref(ch), hwnd, WM_CHAR, WM_CHAR, PM_REMOVE)
        if unit <= 0xDBFF:
            self._high = unit
        elif self._high is not None:
            text = (chr(self._high) + chr(unit)).encode("utf-16-le", "surrogatepass").decode("utf-16-le")
            self._high = None
            commit(text)


def commit(text: str) -> bool:
    """Gives text to the box with the cursor, as Qt gives a letter made of two halves."""
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QGuiApplication, QInputMethodEvent
    target = QGuiApplication.focusObject()
    if target is None:
        return False
    ev = QInputMethodEvent()
    ev.setCommitString(text)
    QCoreApplication.sendEvent(target, ev)
    return True


_FILTER: UnicodeKeys | None = None


def install(app) -> UnicodeKeys | None:
    """Called once at start-up (and by the self-test). Does nothing outside Windows."""
    global _FILTER
    if sys.platform != "win32" or _FILTER is not None:
        return _FILTER
    try:
        _FILTER = UnicodeKeys()
    except Exception:  # noqa: BLE001
        _FILTER = None
    return _FILTER


def uninstall(app):
    global _FILTER
    if _FILTER is not None:
        _FILTER.close()
        _FILTER = None
