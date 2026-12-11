"""Auto-saved drafts: what is typed in a window is kept in the database every few seconds.

A window closed by mistake, a crash or a power cut then loses nothing: the next time the same window is opened
(the same letter for the same staff member, or the same staff record) the program offers to put it back."""
from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import QObject, QTimer

LOG = logging.getLogger("wspstaff")


def when(saved_at: str | None) -> str:
    try:
        return datetime.fromisoformat(saved_at).strftime("%d %b %Y at %H:%M")
    except (TypeError, ValueError):
        return "earlier"


class DraftKeeper(QObject):
    """`collect()` returns what to keep (a dict), or None when nothing has been typed. Call `touch()` when anything
    changes; the draft is written a moment later. `start(key)` names what the window shows (saving the draft of what
    it showed before)."""

    def __init__(self, parent, db, kind: str, collect, title=None, delay_ms: int = 2500):
        super().__init__(parent)
        self.db, self.kind, self.collect, self.title = db, kind, collect, title
        self.key = None
        self.paused = False
        self._mine = False          # a draft was written for this key since it was opened (else one found is kept)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay_ms)
        self._timer.timeout.connect(self.save_now)

    def start(self, key):
        key = None if key is None else str(key)
        if key != self.key and self._timer.isActive():
            self.save_now()
        if key != self.key:
            self._mine = False
        self.key = key

    def touch(self, *_):
        if self.key is not None and not self.paused:
            self._timer.start()

    def save_now(self):
        self._timer.stop()
        if self.key is None or self.paused:
            return
        try:
            data = self.collect()
            if data:
                if self.db.save_draft(self.kind, self.key, data, self.title() if self.title else ""):
                    self._mine = True
                else:
                    self._timer.start()               # the database was busy: try again shortly
            elif self._mine:                          # everything typed was taken back: no draft needed
                self.db.delete_draft(self.kind, self.key)
                self._mine = False
        except Exception:  # noqa: BLE001 – a draft must never stop the officer's work
            LOG.exception("Saving the draft failed")

    def saved(self) -> dict | None:
        if self.key is None:
            return None
        try:
            return self.db.get_draft(self.kind, self.key)
        except Exception:  # noqa: BLE001
            LOG.exception("Reading the draft failed")
            return None

    def discard(self):
        self._timer.stop()
        if self.key is None:
            return
        try:
            self.db.delete_draft(self.kind, self.key)
            self._mine = False
        except Exception:  # noqa: BLE001
            LOG.exception("Removing the draft failed")

    def stop(self):
        self._timer.stop()
        self.key = None
