from __future__ import annotations

import os
import textwrap
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import curses

from .editor import Editor

NOTES_DIR = (
    Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    / "lovestar"
    / "notes"
)
NOTE_PAGE = 10


@dataclass
class Note:
    path: Path
    title: str
    preview: str
    modified: float
    body: str


def load_notes() -> list[Note]:
    try:
        NOTES_DIR.mkdir(parents=True, exist_ok=True)
        paths = sorted(
            (
                path
                for path in NOTES_DIR.iterdir()
                if path.is_file() and not path.name.startswith(".")
            ),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return []

    notes: list[Note] = []
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
            modified = path.stat().st_mtime
        except (OSError, UnicodeError):
            continue
        lines = text.splitlines()
        non_empty = [line.strip() for line in lines if line.strip()]
        title = non_empty[0] if non_empty else path.stem.replace("_", " ").title()
        preview = non_empty[1] if len(non_empty) > 1 else ""

        body_lines = list(lines)
        for index, line in enumerate(body_lines):
            if line.strip():
                if line.strip() == title:
                    body_lines.pop(index)
                break
        body = "\n".join(body_lines).strip("\n")
        notes.append(Note(path, title, preview, modified, body))
    return notes


def modified_label(timestamp: float, width: int) -> str:
    pattern = "%Y-%m-%d %H:%M" if width >= 48 else "%m-%d %H:%M"
    return datetime.fromtimestamp(timestamp).strftime(pattern)


def wrap_text(text: str, width: int) -> list[str]:
    wrapped: list[str] = []
    for line in text.splitlines() or [""]:
        if line.strip():
            wrapped.extend(textwrap.wrap(line, width=max(1, width)) or [""])
        else:
            wrapped.append("")
    return wrapped


class Notes:
    name = "notes"
    description = "write things down"

    def __init__(self, app) -> None:
        self.app = app
        self.notes: list[Note] = []
        self.selected = 0
        self.top = 0
        self.scroll = 0
        self.open_note: Note | None = None
        self.open_text = ""
        self.editor: Editor | None = None
        self.pending_delete: Note | None = None

    @property
    def capturing_input(self) -> bool:
        return self.editor is not None or self.pending_delete is not None

    def handle_text(self, text: str) -> None:
        if self.editor is not None:
            self.editor.handle_text(text)

    @property
    def footer_hint(self) -> str:
        if self.editor is not None:
            return "ctrl+s save  ctrl+e commands  ctrl+q quit  ctrl+o/p select"
        if self.pending_delete is not None:
            return "y delete  any other key cancels"
        return "↑/↓ move  enter edit  n new  del delete  h home  q quit"

    def on_enter(self) -> None:
        self.notes = load_notes()
        self.selected = 0
        self.top = 0
        self.scroll = 0
        self.open_note = None
        self.open_text = ""
        self.editor = None
        self.pending_delete = None

    def handle_key(self, key: int) -> bool:
        if self.editor is not None:
            action = self.editor.handle_key(key)
            if action == "quit":
                saved_path = self.editor.path
                self.editor = None
                try:
                    curses.curs_set(0)
                except curses.error:
                    pass
                self.notes = load_notes()
                self.status_refresh(saved_path)
            return True
        if self.pending_delete is not None:
            if key in (ord("y"), ord("Y")):
                try:
                    self.pending_delete.path.unlink()
                except OSError:
                    pass
                self.notes = load_notes()
                self.status_refresh()
            self.pending_delete = None
            return True
        return self._handle_list(key)

    def status_refresh(self, preferred: Path | None = None) -> None:
        # keep selection in range after reload; prefer the just-edited note
        if preferred is not None:
            for index, note in enumerate(self.notes):
                if note.path == preferred:
                    self.selected = index
                    break
        if self.notes:
            self.selected = min(self.selected, len(self.notes) - 1)
        else:
            self.selected = 0
        self.top = min(self.top, max(0, len(self.notes) - 1))

    def _handle_list(self, key: int) -> bool:
        if key in (ord("n"),):
            self.editor = Editor(self.app)
            return True
        if key in (curses.KEY_UP, ord("k")) and self.notes:
            self.selected = (self.selected - 1) % len(self.notes)
        elif key in (curses.KEY_DOWN, ord("j")) and self.notes:
            self.selected = (self.selected + 1) % len(self.notes)
        elif key in (curses.KEY_HOME,) and self.notes:
            self.selected = 0
        elif key in (curses.KEY_END,) and self.notes:
            self.selected = len(self.notes) - 1
        elif key == curses.KEY_DC and self.notes:
            self.pending_delete = self.notes[self.selected]
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")) and self.notes:
            note = self.notes[self.selected]
            try:
                text = note.path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                text = ""
            self.editor = Editor(self.app, path=note.path, text=text)
            self.open_note = None
            self.open_text = ""
        else:
            return False
        return True

    def panel_title(self) -> str:
        if self.editor is not None:
            return f"notes / {self.editor.title}"
        return "notes"

    def draw(self, x: int, content_width: int, height: int) -> None:
        if self.editor is not None:
            # editor draws its own full area inside the panel
            top = 4
            editor_height = max(3, height - 7)  # 4..height-4
            self.editor.draw(self.app.screen, top, x, editor_height, content_width)
            return
        self._draw_list(x, content_width, height)

    def _draw_list(self, x: int, content_width: int, height: int) -> None:
        app = self.app
        count = len(self.notes)
        label = "one note" if count == 1 else f"{count} notes"
        if self.pending_delete is not None:
            label = f"delete {self.pending_delete.path.name}? (y/n)"
            app.put(4, x, label[:content_width], app.style(app.COLOR_SELECTED, curses.A_BOLD))
        else:
            app.put(4, x, label, curses.A_DIM)

        if not self.notes:
            app.put(6, x, "no notes yet.", app.style(app.COLOR_ACCENT, curses.A_BOLD))
            app.put(8, x, "press n to create a note.", curses.A_DIM)
            app.put(9, x, f"notes live in {NOTES_DIR}", curses.A_DIM)
            app.put(10, x, "(any utf-8 text file in there shows up)", curses.A_DIM)
            return

        rows = max(1, height - 8)  # y = 5 .. height - 4
        visible = max(1, rows // 2)  # two rows per note
        if self.selected < self.top:
            self.top = self.selected
        elif self.selected >= self.top + visible:
            self.top = self.selected - visible + 1
        self.top = max(0, self.top)

        for offset, note in enumerate(self.notes[self.top : self.top + visible]):
            index = self.top + offset
            y = 5 + offset * 2
            if y + 1 > height - 4:
                break

            active = index == self.selected
            marker = "› " if active else "  "
            attr = app.style(app.COLOR_SELECTED, curses.A_BOLD) if active else curses.A_BOLD
            app.put(y, x, f"{marker}{note.title}"[:content_width], attr)

            modified = modified_label(note.modified, content_width)
            if content_width - len(modified) - 3 >= 6:
                preview = ("  " + note.preview)[: max(0, content_width - len(modified) - 1)]
                preview = preview.ljust(content_width - len(modified)) + modified
            else:
                preview = ("  " + note.preview)[:content_width]
            app.put(y + 1, x, preview, app.style(app.COLOR_SELECTED) if active else curses.A_DIM)

    def _draw_view(self, x: int, content_width: int, height: int) -> None:
        app = self.app
        note = self.open_note
        if note is None:
            return

        lines = wrap_text(self.open_text, content_width) or ["(empty note)"]
        visible = max(1, height - 10)  # y = 7 .. height - 4
        self.scroll = max(0, min(self.scroll, max(0, len(lines) - visible)))

        app.put(4, x, note.title[:content_width], app.style(app.COLOR_ACCENT, curses.A_BOLD))
        position = f" {self.scroll + 1}/{len(lines)} "
        if len(note.title) + len(position) + 2 <= content_width:
            app.put(4, x + content_width - len(position), position, curses.A_DIM)
        app.put(5, x, modified_label(note.modified, content_width), curses.A_DIM)
        app.put(6, x, "─" * min(content_width, len(note.title)), curses.A_DIM)

        for offset, line in enumerate(lines[self.scroll : self.scroll + visible]):
            app.put(7 + offset, x, line, curses.A_NORMAL)
