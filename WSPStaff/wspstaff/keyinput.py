"""Typing Sinhala (and any other script) with the keyboard comes out the same as in Word.

Two things in Qt made typed Sinhala come out wrong while pasted Sinhala was right:

* Sinhala typing programs (Singlish / phonetic and Wijesekara helpers that run in the background) send each
  letter to the program as a "Unicode key" (Windows VK_PACKET). Qt keeps a record of a key until its key-up
  arrives; some of these programs send no key-up, or send several letters before the key-ups, and Qt then takes
  every following letter for the first one held down and repeats it. Word reads the letter itself and is not
  affected. `UnicodeKeys` reads these letters itself, in order, and gives them to the box with the cursor.
* An editable drop-down list completed the text while it was typed (the rest of an earlier answer, selected).
  Typing programs that press Backspace to put a vowel sign or a joined letter in place then deleted that selected
  completion instead of their own last letter. `safe_completion` shows the matching earlier answers in a list
  under the box instead, and never changes what is typed.

Nothing else is changed: ordinary keys, input methods (IME) and the keyboards that come with Windows go through Qt
as before."""
from __future__ import annotations

import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QEvent, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QComboBox, QCompleter

WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
VK_PACKET = 0xE7
PM_REMOVE = 0x0001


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


def text_of(units: list[int]) -> str:
    """UTF-16 code units (as Windows sends them) to text; a lone half of a pair is dropped."""
    import struct
    raw = struct.pack(f"<{len(units)}H", *units)
    return raw.decode("utf-16-le", errors="ignore")


def type_text(text: str) -> bool:
    """Typed text to the focused window, routed as a key press is (to the box with the cursor, an open list's box,
    a dialog, …) – as Qt itself passes on a letter that came without a key (key code 0)."""
    win = QGuiApplication.focusWindow()
    if win is None:
        return False
    for kind in (QEvent.KeyPress, QEvent.KeyRelease):
        QCoreApplication.sendEvent(win, QKeyEvent(kind, 0, Qt.NoModifier, text))
    return True


class UnicodeKeys(QAbstractNativeEventFilter):
    """Windows only: takes the "Unicode keys" (VK_PACKET) that typing programs send before Qt's key handling sees
    them, and gives their letters to the focused box as typed text. A key-up for them is not needed."""

    def __init__(self):
        super().__init__()
        import ctypes
        from ctypes import wintypes
        self._ct, self._wt = ctypes, wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        u.TranslateMessage.restype = wintypes.BOOL
        u.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
                                   wintypes.UINT]
        u.PeekMessageW.restype = wintypes.BOOL
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int
        self._u = u
        self._msg_t = wintypes.MSG
        self._high: int | None = None          # first half of a pair of UTF-16 units (emoji and the like)
        self._qt_hwnds: dict[int, bool] = {}
        self.typed = 0                         # letters handled (for the self-test)
        self.calls = self.keys = self.packets = 0
        self.errors: list[str] = []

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

    def nativeEventFilter(self, event_type, message):
        self.calls += 1
        try:
            return self._filter(event_type, message)
        except Exception as ex:  # noqa: BLE001 – never let typing break the program
            if len(self.errors) < 5:
                import traceback
                self.errors.append(f"{type(ex).__name__}: {ex}\n{traceback.format_exc(limit=3)}")
            return False, 0

    def _filter(self, event_type, message):
        if not message:
            return False, 0
        msg = self._msg_t.from_address(int(message))
        if msg.message in (WM_KEYDOWN, WM_KEYUP):
            self.keys += 1
        if msg.wParam != VK_PACKET or msg.message not in (WM_KEYDOWN, WM_KEYUP):
            return False, 0
        self.packets += 1
        if bytes(event_type) != b"windows_generic_MSG" or not self._is_qt(msg.hWnd):
            return False, 0
        if QGuiApplication.focusWindow() is None:
            return False, 0
        if msg.message == WM_KEYUP:
            return True, 0                     # nothing to do; Qt would only look for its key record
        # Windows puts the letter in a WM_CHAR when the key is translated; read it straight away
        self._u.TranslateMessage(self._ct.byref(msg))
        units, ch = [], self._msg_t()
        while self._u.PeekMessageW(self._ct.byref(ch), msg.hWnd, WM_CHAR, WM_CHAR, PM_REMOVE):
            units.append(int(ch.wParam) & 0xFFFF)
        if self._high is not None:
            units.insert(0, self._high)
            self._high = None
        if units and 0xD800 <= units[-1] <= 0xDBFF:  # first half of a pair: wait for the second
            self._high = units.pop()
        text = text_of(units) if units else ""
        if text and type_text(text):
            self.typed += len(text)
        return True, 0


_FILTER: UnicodeKeys | None = None


def install(app) -> UnicodeKeys | None:
    """Called once at start-up (and by the self-test). Does nothing outside Windows."""
    global _FILTER
    if sys.platform != "win32" or _FILTER is not None:
        return _FILTER
    try:
        _FILTER = UnicodeKeys()
        app.installNativeEventFilter(_FILTER)
    except Exception:  # noqa: BLE001
        _FILTER = None
    return _FILTER


def uninstall(app):
    global _FILTER
    if _FILTER is not None:
        app.removeNativeEventFilter(_FILTER)
        _FILTER = None
