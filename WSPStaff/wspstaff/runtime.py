"""Process-level safety nets.

* a log file (%LOCALAPPDATA%\\WSP Project Staff\\WSP Staff.log) with start/close/resume events and errors,
* a hang watchdog that writes a stack dump to the log if the window stops responding,
* a guaranteed exit once the user closes the program, even if a network folder hangs,
* non-blocking checks of whether a (network) path is reachable, so the UI thread never
  waits on a shared folder that went away while Windows was asleep.
"""
from __future__ import annotations

import faulthandler
import logging
import os
import sys
import threading
import time

LOG = logging.getLogger("wspstaff")
_stream = None


DATA_DIR = "WSP Project Staff"          # folder in %LOCALAPPDATA%


def appdata_base() -> str:
    return os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")


def data_dir() -> str:
    d = os.path.join(appdata_base(), DATA_DIR)
    os.makedirs(d, exist_ok=True)
    return d


def log_path() -> str:
    return os.path.join(data_dir(), "WSP Staff.log")


def setup_logging(version: str):
    """Start the log file and route uncaught errors (UI slots and threads) into it."""
    global _stream
    try:
        path = log_path()
        if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
            os.replace(path, path + ".old")
        h = logging.FileHandler(path, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s"))
        LOG.addHandler(h)
        LOG.setLevel(logging.INFO)
        _stream = h.stream
        faulthandler.enable(_stream, all_threads=True)
    except Exception:
        LOG.addHandler(logging.NullHandler())
    def _hook(t, v, tb):
        LOG.error("Unhandled error", exc_info=(t, v, tb))
        if sys.stderr is not None:          # running from source: also show it in the console
            sys.__excepthook__(t, v, tb)
    sys.excepthook = _hook
    threading.excepthook = lambda a: LOG.error("Unhandled error in thread %s", a.thread,
                                               exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    LOG.info("---- start v%s (pid %s)", version, os.getpid())


def exit_guard(seconds: float = 15):
    """Make sure the process really ends: if shutdown has not finished after `seconds`
    (for example a backup to a shared folder that no longer answers), end it."""
    def _force():
        LOG.warning("Shutdown not finished after %ss – ending the process", seconds)
        logging.shutdown()
        os._exit(0)
    t = threading.Timer(seconds, _force)
    t.daemon = True
    t.start()


def reachable(path: str, timeout: float = 2.0) -> bool:
    """True when `path` exists, answering within `timeout` seconds (a dead network share can
    otherwise block for a minute)."""
    if not path:
        return False
    res = []
    t = threading.Thread(target=lambda: res.append(os.path.exists(path)), daemon=True)
    t.start()
    t.join(timeout)
    return bool(res and res[0])


class PathProbe:
    """Background reachability check for the database file. poll() never blocks: it returns the
    last result, and treats a check still running after 3 s as 'not reachable'."""

    def __init__(self, get_path):
        self.get_path = get_path
        self.ok = True
        self._busy_since = None

    def poll(self) -> bool:
        now = time.time()
        if self._busy_since is None:
            self._busy_since = now
            threading.Thread(target=self._check, daemon=True).start()
        elif now - self._busy_since > 3:
            return False
        return self.ok

    def _check(self):
        try:
            self.ok = os.path.exists(self.get_path())
        except Exception:
            self.ok = False
        self._busy_since = None


class HangWatch:
    """The UI thread calls tick() from a timer; if it stops ticking for `limit` seconds while the
    PC is awake, a stack dump of every thread goes to the log (once per hang)."""

    def __init__(self, limit: float = 45):
        self.limit = limit
        self.beat = time.time()
        self.reported = False

    def tick(self):
        self.beat = time.time()
        self.reported = False

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="hang-watch").start()

    def _run(self):
        last = time.time()
        while True:
            time.sleep(5)
            now = time.time()
            if now - last > 20:          # the PC was asleep – give the UI time to catch up
                self.beat = now
            last = now
            if now - self.beat > self.limit and not self.reported:
                self.reported = True
                LOG.warning("Window not responding for %.0fs – stack dump:", now - self.beat)
                try:
                    if _stream:
                        _stream.flush()
                        faulthandler.dump_traceback(_stream, all_threads=True)
                        _stream.flush()
                except Exception:
                    pass


def style_window_frame(widget, dark: bool, caption: str | None = None):
    """Windows 11: rounded corners and a title bar that matches the theme (dark title bar in dark mode, the
    app's navy otherwise). Earlier Windows versions ignore the request; other systems are left alone."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        hwnd = wintypes.HWND(int(widget.winId()))
        dwm = ctypes.windll.dwmapi

        def put(attr, value):
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, wintypes.DWORD(attr), ctypes.byref(v), ctypes.sizeof(v))
        put(20, 1 if dark else 0)              # DWMWA_USE_IMMERSIVE_DARK_MODE
        put(33, 2)                             # DWMWA_WINDOW_CORNER_PREFERENCE = round
        if caption:                            # DWMWA_CAPTION_COLOR / DWMWA_TEXT_COLOR, as 0x00BBGGRR
            r, g, b = int(caption[1:3], 16), int(caption[3:5], 16), int(caption[5:7], 16)
            put(35, (b << 16) | (g << 8) | r)
            put(36, 0x00FFFFFF)
    except Exception:  # noqa: BLE001 – the look is optional
        pass
