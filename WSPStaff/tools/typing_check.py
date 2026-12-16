"""Windows only. Types Sinhala into the program's boxes the way people type it, and compares the result with a
plain Windows text box (which gets typed text the way Word does):

* the two Sinhala keyboards that come with Windows ("Sinhala" and "Sinhala - Wij 9"), every key with and without
  Shift (and AltGr where the keyboard has it);
* "Unicode keys" as Sinhala typing programs send them: each letter pressed and let go, letters pressed with no
  key-up, a whole word pressed before the key-ups, and a letter put right with Backspace; and emoji, which come as
  two Unicode keys (one for each half).

Each check runs on the boxes as Qt has them and again with the program's fix (wspstaff/keyinput.py) in place.

    python tools/typing_check.py [report.txt]

Exit code 0: with the fix, every box got what the Windows box got. 1: a box did not. 2: Windows would not let the
check type into its window (no desktop), so nothing was checked."""
from __future__ import annotations

import ctypes
import faulthandler
import os
import platform
import sys
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

if sys.platform != "win32":
    print("typing_check: Windows only")
    sys.exit(0)

for stream in (sys.stdout, sys.stderr):           # the build's console cannot show Sinhala otherwise
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
faulthandler.enable()
faulthandler.dump_traceback_later(420, exit=True)

from PySide6 import __version__ as PYSIDE_VERSION  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
VK_BACK, VK_SHIFT, VK_CONTROL, VK_MENU, VK_RMENU, VK_SPACE, VK_ESCAPE = 0x08, 0x10, 0x11, 0x12, 0xA5, 0x20, 0x1B
KLF_ACTIVATE = 0x1
WS_OVERLAPPEDWINDOW, WS_VISIBLE, WS_BORDER = 0x00CF0000, 0x10000000, 0x00800000
WM_GETTEXT, WM_GETTEXTLENGTH, EM_SETSEL = 0x000D, 0x000E, 0x00B1


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.LoadKeyboardLayoutW.argtypes = [wintypes.LPCWSTR, wintypes.UINT]
user32.LoadKeyboardLayoutW.restype = ctypes.c_void_p
user32.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, wintypes.UINT]
user32.ActivateKeyboardLayout.restype = ctypes.c_void_p
user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
user32.GetKeyboardLayout.restype = ctypes.c_void_p
user32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
user32.MapVirtualKeyExW.restype = wintypes.UINT
user32.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte), wintypes.LPWSTR,
                               ctypes.c_int, wintypes.UINT, ctypes.c_void_p]
user32.ToUnicodeEx.restype = ctypes.c_int
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.SetFocus.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]

TEXT = "ශ්‍රී ලංකා ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලය – ප්‍රාදේශීය කාර්යාලය"
TEXT_PAIRS = "ජල 😀 ශ්‍රී 👍"      # letters outside the basic range come as two Unicode keys, one for each half
LAYOUTS = (("0000045B", "Sinhala"), ("0001045B", "Sinhala - Wij 9"))
KEYS = (list(range(0x30, 0x3A)) + list(range(0x41, 0x5B)) + list(range(0xBA, 0xC1)) + list(range(0xDB, 0xE0))
        + [0xE2, VK_SPACE])

lines: list[str] = []


def say(text=""):
    lines.append(text)
    print(text, flush=True)


def ki(vk=0, scan=0, flags=0) -> INPUT:
    return INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))


def send(inputs: list[INPUT]) -> int:
    if not inputs:
        return 0
    arr = (INPUT * len(inputs))(*inputs)
    return user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def uni(c: str | int, up: bool) -> INPUT:
    return ki(0, c if isinstance(c, int) else ord(c), KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0))


def halves(text: str) -> list[int]:
    """UTF-16 units: a letter outside the basic range is two of them, as typing programs send it."""
    raw = text.encode("utf-16-le")
    return [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]


def tap(vk: int) -> list[INPUT]:
    return [ki(vk, user32.MapVirtualKeyExW(vk, 0, None)),
            ki(vk, user32.MapVirtualKeyExW(vk, 0, None), KEYEVENTF_KEYUP)]


app: QApplication


def pump(ms=25):
    end = time.perf_counter() + ms / 1000
    while True:
        app.processEvents()
        if time.perf_counter() >= end:
            break
        time.sleep(0.003)


def bring(hwnd) -> bool:
    """Make hwnd the foreground window (Windows normally refuses this to a program in the background)."""
    for attempt in range(4):
        if user32.GetForegroundWindow() == hwnd:
            return True
        fg = user32.GetForegroundWindow()
        mine = kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        if other and other != mine:
            user32.AttachThreadInput(other, mine, True)
        if attempt:                                   # a key press of our own lets a window come to the front
            send([ki(VK_MENU), ki(VK_MENU, 0, KEYEVENTF_KEYUP)])
        user32.ShowWindow(hwnd, 5)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        if other and other != mine:
            user32.AttachThreadInput(other, mine, False)
        pump(80)
        if attempt:
            send(tap(VK_ESCAPE))                      # leave the menu the Alt key may have opened
            pump(30)
    return user32.GetForegroundWindow() == hwnd


class QtBox:
    def __init__(self, name, widget, top):
        self.name, self.w, self.top = name, widget, top

    def reset(self) -> bool:
        for cb in self.top.findChildren(QComboBox):       # a list left open by the last box would take the keys
            c = cb.completer()
            if c is not None and c.popup() is not None:
                c.popup().hide()
            cb.hidePopup()
        if isinstance(self.w, QComboBox):
            self.w.setEditText("")
        elif isinstance(self.w, QPlainTextEdit):
            self.w.setPlainText("")
        else:
            self.w.setText("")
        ok = bring(int(self.top.winId()))
        self.top.activateWindow()
        self.w.setFocus(Qt.OtherFocusReason)
        pump(40)
        return ok

    def text(self) -> str:
        if isinstance(self.w, QComboBox):
            return self.w.currentText()
        if isinstance(self.w, QPlainTextEdit):
            return self.w.toPlainText()
        return self.w.text()


class WinBox:
    """A plain Windows text box (EDIT control), in a window of its own."""
    name = "Windows text box"

    def __init__(self):
        self.hwnd = user32.CreateWindowExW(0, "EDIT", "", WS_OVERLAPPEDWINDOW | WS_VISIBLE | WS_BORDER,
                                           700, 120, 520, 90, None, None, None, None)

    def reset(self) -> bool:
        user32.SetWindowTextW(self.hwnd, "")
        user32.SendMessageW(self.hwnd, EM_SETSEL, 0, 0)
        ok = bring(self.hwnd)
        user32.SetFocus(self.hwnd)
        pump(40)
        return ok

    def text(self) -> str:
        n = user32.SendMessageW(self.hwnd, WM_GETTEXTLENGTH, 0, 0)
        buf = ctypes.create_unicode_buffer(n + 2)
        copied = user32.SendMessageW(self.hwnd, WM_GETTEXT, n + 1, ctypes.cast(buf, ctypes.c_void_p).value)
        return buf[:max(0, min(copied, n))]


def unicode_patterns() -> list[tuple[str, str, list[list[INPUT]]]]:
    """(name, text, keystrokes – each a list of inputs sent at once) as Sinhala typing programs send them."""
    text = TEXT
    words = text.split(" ")
    return [
        ("each letter pressed and let go", text, [[uni(c, False), uni(c, True)] for c in text]),
        ("letters pressed with no key-up", text, [[uni(c, False)] for c in text]),
        ("a word pressed before the key-ups", text,
         [[uni(c, False) for c in w + (" " if i < len(words) - 1 else "")]
          + [uni(c, True) for c in w + (" " if i < len(words) - 1 else "")] for i, w in enumerate(words)]),
        ("a letter put right with Backspace", text,
         [k for c in text for k in ([uni("්", False), uni("්", True)], tap(VK_BACK) + [uni(c, False), uni(c, True)])]),
        ("emoji as two halves, each pressed and let go", TEXT_PAIRS,
         [[uni(u, False), uni(u, True)] for u in halves(TEXT_PAIRS)]),
        ("emoji as two halves, no key-up", TEXT_PAIRS, [[uni(u, False)] for u in halves(TEXT_PAIRS)]),
    ]


def type_into(box, keystrokes) -> tuple[str | None, bool]:
    if not box.reset():
        return None, False
    for k in keystrokes:
        send(k)
        pump(12)
    pump(120)
    return box.text(), True


def show(s: str | None) -> str:
    if s is None:
        return "(could not type)"
    return s.encode("unicode_escape").decode("ascii") if any(ord(c) < 32 for c in s) else repr(s)


def main(report: str | None) -> int:
    global app
    from wspstaff import keyinput, letter_dialog
    app = QApplication.instance() or QApplication(sys.argv[:1])
    say(f"Windows {platform.version()}, PySide6 {PYSIDE_VERSION}, Python {platform.python_version()}")
    top = QWidget()
    top.setWindowTitle("WSP Staff typing check")
    lay = QVBoxLayout(top)
    le, pt = QLineEdit(), QPlainTextEdit()
    raw = QComboBox()
    raw.setEditable(True)                  # an editable drop-down as Qt makes it (completes while typing)
    app_cb = letter_dialog._choice_box()   # the program's own
    for cb in (raw, app_cb):
        cb.addItems([TEXT + " – ප්‍රධාන", "ශ්‍රී"])
    for w in (le, pt, raw, app_cb):
        lay.addWidget(w)
    top.resize(600, 260)
    top.move(60, 120)
    top.show()
    pump(300)
    native = WinBox()
    pump(200)
    qt_boxes = [QtBox("Qt text box", le, top), QtBox("Qt text area", pt, top),
                QtBox("Qt drop-down as Qt makes it", raw, top), QtBox("program's drop-down", app_cb, top)]

    if not bring(int(top.winId())) or not bring(native.hwnd):
        say("RESULT: NOT CHECKED – Windows did not let this check bring its window to the front (no desktop?)")
        return 2

    failures, checked = [], 0

    # --- Unicode keys, as typing programs send them -------------------------------------------------------------
    say("\n== Unicode keys (as Sinhala typing programs send them) ==")
    for pname, text, keys in unicode_patterns():
        want, ok = type_into(native, keys)
        say(f"\n-- {pname}\n   Windows text box: {'same as typed' if want == text else show(want)}")
        if want is None:
            continue
        for fixed in (False, True):
            if fixed:
                keyinput.install(app)
            else:
                keyinput.uninstall(app)
            f = keyinput._FILTER
            if fixed:
                say(f"   (fix: {'installed' if f else 'NOT installed'})")
            before = (f.calls, f.keys, f.packets, f.typed) if f else None
            for box in qt_boxes:
                got, ok = type_into(box, keys)
                good = got == want
                mark = "OK  " if good else ("??  " if got is None else "BAD ")
                say(f"   {mark}{'with the fix' if fixed else 'Qt as it is '}  {box.name}: "
                    + ("same as Windows" if good else show(got)))
                if got is not None:
                    checked += 1
                    if fixed and not good and box.w is not raw:
                        failures.append(f"{pname} / {box.name}")
            if f is not None and before is not None:
                say(f"   (fix saw: {f.calls - before[0]} messages, {f.keys - before[1]} key messages, "
                    f"{f.packets - before[2]} Unicode keys; typed {f.typed - before[3]} letters)")
                for e in f.errors[:3]:
                    say("   (fix error) " + e.replace("\n", " | "))
    keyinput.install(app)

    # --- the Sinhala keyboards that come with Windows ------------------------------------------------------------
    say("\n== Sinhala keyboards that come with Windows ==")
    original = user32.GetKeyboardLayout(0)
    for klid, lname in LAYOUTS:
        hkl = user32.LoadKeyboardLayoutW(klid, KLF_ACTIVATE)
        active = user32.GetKeyboardLayout(0)
        if not hkl or active != hkl:
            say(f"\n-- {lname} ({klid}): not available on this computer")
            continue
        states = {"": [], "Shift+": [VK_SHIFT]}
        altgr_state = (ctypes.c_ubyte * 256)()
        altgr_state[VK_CONTROL] = altgr_state[VK_MENU] = 0x80
        buf = ctypes.create_unicode_buffer(16)
        if any(user32.ToUnicodeEx(vk, user32.MapVirtualKeyExW(vk, 0, hkl), altgr_state, buf, 16, 4, hkl) > 0
               for vk in KEYS):
            states["AltGr+"] = ["altgr"]
        bad_qt, bad_native, n, todo = [], [], 0, []
        for prefix, mods in states.items():
            for vk in KEYS:
                ks = (ctypes.c_ubyte * 256)()
                for m in mods:
                    if m == "altgr":
                        ks[VK_CONTROL] = ks[VK_MENU] = 0x80
                    else:
                        ks[m] = 0x80
                sc = user32.MapVirtualKeyExW(vk, 0, hkl)
                r = user32.ToUnicodeEx(vk, sc, ks, buf, 16, 4, hkl)
                if r <= 0:
                    continue                                   # no letter, or a dead key
                expect = buf.value[:r]
                down, up = [], []
                for m in mods:
                    if m == "altgr":
                        down.append(ki(VK_RMENU, 0x38, KEYEVENTF_EXTENDEDKEY))
                        up.insert(0, ki(VK_RMENU, 0x38, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP))
                    else:
                        down.append(ki(m, user32.MapVirtualKeyExW(m, 0, hkl)))
                        up.insert(0, ki(m, user32.MapVirtualKeyExW(m, 0, hkl), KEYEVENTF_KEYUP))
                label = f"{prefix}{chr(vk) if 0x30 <= vk <= 0x5A else hex(vk)}"
                todo.append((label, expect, [down + [ki(vk, sc), ki(vk, sc, KEYEVENTF_KEYUP)] + up]))
        # all keys in the Windows box, then all in the Qt box (one change of window each)
        got = {box.name: [type_into(box, keys)[0] for _label, _e, keys in todo] for box in (native, qt_boxes[0])}
        for (label, expect, _k), w_native, w_qt in zip(todo, got[native.name], got[qt_boxes[0].name]):
            n += 1
            if w_native != expect:
                bad_native.append(f"{label}: Windows box {show(w_native)}, keyboard {show(expect)}")
            if w_qt != (w_native if w_native is not None else expect):
                bad_qt.append(f"{label}: Qt {show(w_qt)}, Windows box {show(w_native)}")
        checked += n
        say(f"\n-- {lname} ({klid}): {n} keys typed; Qt text box different from the Windows box: {len(bad_qt)}")
        for b in bad_qt[:40]:
            say("   BAD " + b)
        for b in bad_native[:10]:
            say("   (note) " + b)
        failures += [f"{lname} {b}" for b in bad_qt]
        user32.ActivateKeyboardLayout(original, 0)
        pump(50)

    user32.DestroyWindow(native.hwnd)
    say(f"\n{checked} checks typed.")
    if failures:
        say(f"RESULT: FAILED – {len(failures)} differences with the fix in place")
        return 1
    say("RESULT: PASSED")
    return 0


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        code = main(out)
    finally:
        if out:
            with open(out, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
    sys.exit(code)
