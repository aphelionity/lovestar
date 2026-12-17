from __future__ import annotations

import curses
import os
import random
import textwrap
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

APP_NAME = "lovestar"
VERSION = "0.1.1"

COLOR_ACCENT = 1
COLOR_SELECTED = 2
NOTE_PAGE = 10

HINT = "↑/↓ move  enter open  h home  q quit"

TIPS = [
    "you can use j and k to move through the module list.",
    "your notes are stored as plain text files on your computer.",
    "press 1 through 7 to jump directly to a module.",
    "lovestar uses your terminal's colors instead of forcing its own theme.",
    "press h from anywhere to return to the home screen.",
    "you can give notes descriptive filenames to find them later.",
    "the archive is a good place for things you might want to revisit.",
    "not every feature needs to be productive. that's what experiments are for.",
    "press q to leave lovestar. your saved notes will still be there.",
    "lovestar is designed to work offline.",
    "you can change the notes directory in settings.",
    "small steps still count as progress.",
    "the star is optional. the love is not. *",
    "there's no rush to fill every module.",
    "try the arrow keys if vim-style navigation isn't your thing.",
    "lovestar is free and open-source, forever.",
]

MODULES = [
    ("home", "your starting point"),
    ("notes", "write things down"),
    ("archive", "keep things worth keeping"),
    ("projects", "organize what you're making"),
    ("tools", "small useful utilities"),
    ("experiments", "things that don't need a purpose"),
    ("settings", "make lovestar yours"),
]

LOGO_PATH = Path(__file__).with_name("logo.txt")
NOTES_DIR = (
    Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    / APP_NAME
    / "notes"
)


def read_logo() -> list[str]:
    try:
        return LOGO_PATH.read_text(encoding="utf-8").rstrip("\n").splitlines()
    except OSError:
        return ["lovestar"]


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
            (path for path in NOTES_DIR.glob("*.txt") if path.is_file()),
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


class Lovestar:
    def __init__(self, screen: curses.window) -> None:
        self.screen = screen
        self.selected = 0
        self.current = "home"
        self.current_index = 0
        self.running = True
        self.has_colors = False
        self.tip = random.choice(TIPS)
        self.logo = read_logo()
        self.notes: list[Note] = []
        self.note_selected = 0
        self.note_top = 0
        self.note_scroll = 0
        self.open_note: Note | None = None
        self.open_note_text = ""

    def run(self) -> None:
        curses.curs_set(0)
        self.screen.keypad(True)
        try:
            curses.use_default_colors()
            curses.start_color()
            curses.init_pair(COLOR_ACCENT, curses.COLOR_CYAN, -1)
            curses.init_pair(COLOR_SELECTED, curses.COLOR_YELLOW, -1)
            self.has_colors = True
        except curses.error:
            self.has_colors = False

        while self.running:
            self.draw()
            key = self.screen.getch()
            self.handle_key(key)

    def handle_key(self, key: int) -> None:
        if key in (ord("q"), 27):
            self.running = False
        elif self.current == "notes" and self.open_note is not None:
            self.handle_note_key(key)
        elif self.current == "notes":
            self.handle_notes_key(key)
        elif key in (curses.KEY_UP, ord("k")):
            self.selected = (self.selected - 1) % len(MODULES)
        elif key in (curses.KEY_DOWN, ord("j")):
            self.selected = (self.selected + 1) % len(MODULES)
        elif key in (curses.KEY_HOME,):
            self.selected = 0
        elif key in (curses.KEY_END,):
            self.selected = len(MODULES) - 1
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")):
            self.open_module(self.selected)
        elif ord("1") <= key <= ord(str(len(MODULES))):
            self.open_module(key - ord("1"))
        elif key in (ord("h"),):
            self.open_module(0)

    def handle_notes_key(self, key: int) -> None:
        if key in (ord("h"),):
            self.open_module(0)
        elif key in (curses.KEY_UP, ord("k")) and self.notes:
            self.note_selected = (self.note_selected - 1) % len(self.notes)
        elif key in (curses.KEY_DOWN, ord("j")) and self.notes:
            self.note_selected = (self.note_selected + 1) % len(self.notes)
        elif key in (curses.KEY_HOME,) and self.notes:
            self.note_selected = 0
        elif key in (curses.KEY_END,) and self.notes:
            self.note_selected = len(self.notes) - 1
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")) and self.notes:
            self.read_note(self.notes[self.note_selected])
        elif ord("1") <= key <= ord(str(len(MODULES))):
            self.open_module(key - ord("1"))

    def handle_note_key(self, key: int) -> None:
        if key in (ord("h"),):
            self.open_module(0)
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")):
            self.open_note = None
            self.open_note_text = ""
        elif key in (curses.KEY_UP, ord("k")):
            self.note_scroll = max(0, self.note_scroll - 1)
        elif key in (curses.KEY_DOWN, ord("j")):
            self.note_scroll += 1
        elif key in (curses.KEY_PPAGE,):
            self.note_scroll = max(0, self.note_scroll - NOTE_PAGE)
        elif key in (curses.KEY_NPAGE,):
            self.note_scroll += NOTE_PAGE
        elif ord("1") <= key <= ord(str(len(MODULES))):
            self.open_module(key - ord("1"))

    def read_note(self, note: Note) -> None:
        self.open_note_text = note.body or "(empty note)"
        self.open_note = note
        self.note_scroll = 0

    def open_module(self, index: int) -> None:
        self.selected = index
        self.current = MODULES[index][0]
        self.current_index = index
        self.open_note = None
        self.open_note_text = ""
        if self.current == "notes":
            self.notes = load_notes()
            self.note_selected = 0
            self.note_top = 0
            self.note_scroll = 0
        if index == 0:
            self.tip = random.choice(TIPS)

    def draw(self) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()

        if height < 18 or width < 58:
            self.centered(1, "lovestar needs a slightly larger terminal.", width)
            self.centered(3, f"current size: {width}x{height}  |  suggested: 58x18", width)
            self.centered(5, "press q to quit", width)
            self.screen.refresh()
            return

        self.draw_header(width)
        self.draw_sidebar(height)
        self.draw_content(height, width)
        self.draw_footer(height, width)
        self.screen.refresh()

    def draw_header(self, width: int) -> None:
        self.put(0, 2, APP_NAME, self.style(COLOR_ACCENT, curses.A_BOLD))
        self.put(0, width - len(VERSION) - 2, VERSION, curses.A_DIM)
        self.put(1, 2, "a little environment of your own.", curses.A_DIM)
        self.put(2, 1, "─" * (width - 2), self.style(COLOR_ACCENT, curses.A_DIM))

    def draw_sidebar(self, height: int) -> None:
        self.put(4, 2, "modules", self.style(COLOR_ACCENT, curses.A_BOLD))
        for index, (name, _) in enumerate(MODULES):
            y = 6 + index
            if y >= height - 3:
                break
            marker = "›" if index == self.selected else " "
            attr = curses.A_REVERSE if index == self.selected else curses.A_NORMAL
            label = f" {marker} {index + 1}. {name} "
            self.put(y, 2, label[:18].ljust(18), attr)
        self.put(5 + len(MODULES) + 1, 2, "↑/↓ or j/k", curses.A_DIM)
        self.put(5 + len(MODULES) + 2, 2, "enter to open", curses.A_DIM)

    def draw_content(self, height: int, width: int) -> None:
        x0, x1 = 22, width - 2
        if x1 - x0 < 24:
            return

        if self.current == "home":
            title = "home"
        elif self.open_note is not None:
            title = f"notes / {self.open_note.title}"
        else:
            title = MODULES[self.current_index][0]
        self.draw_panel(x0, 3, x1, height - 3, title)

        content_x = x0 + 2
        content_width = x1 - x0 - 2
        if self.current == "home":
            self.draw_home(content_x, content_width, height)
        elif self.current == "notes":
            if self.open_note is not None:
                self.draw_note_view(content_x, content_width, height)
            else:
                self.draw_notes_list(content_x, content_width, height)
        else:
            self.draw_module(content_x, content_width, height)

    def draw_panel(self, x0: int, y0: int, x1: int, y1: int, title: str) -> None:
        attr = self.style(COLOR_ACCENT, curses.A_DIM)
        inner = max(0, x1 - x0 - 1)
        label = f"─ {title} "
        self.put(y0, x0, "╭" + (label + "─" * inner)[:inner] + "╮", attr)
        self.put(y1, x0, "╰" + "─" * inner + "╯", attr)
        for y in range(y0 + 1, y1):
            self.put(y, x0, "│", attr)
            self.put(y, x1, "│", attr)

    def draw_home(self, x: int, content_width: int, height: int) -> None:
        shortcuts = [
            ("notes", "write something down"),
            ("archive", "save something for later"),
            ("projects", "see what you're working on"),
            ("tools", "open a useful little tool"),
        ]
        brief = {
            "notes": "write it down",
            "archive": "save for later",
            "projects": "your work",
            "tools": "useful tools",
        }
        narrow = content_width < 44
        available = height - 7  # rows 4 .. height - 4 inside the panel

        def core(logo: bool, subtitle: bool, count: int) -> list[tuple[str, int]]:
            lines: list[tuple[str, int]] = []
            accent = self.style(COLOR_ACCENT, curses.A_BOLD)
            if logo and self.logo and max(len(line) for line in self.logo) <= content_width:
                lines.extend((self.center(line, content_width), accent) for line in self.logo)
            else:
                lines.append((self.center(f"✦ {APP_NAME} ✦", content_width), accent))
            lines.append(("", curses.A_NORMAL))
            lines.append(("welcome to lovestar.", accent))
            if subtitle and not narrow:
                lines.append(("everything in its own little place.", curses.A_DIM))
            lines.append(("", curses.A_NORMAL))
            lines.append(("get started", curses.A_BOLD | curses.A_UNDERLINE))
            lines.append(("", curses.A_NORMAL))
            for index, (name, description) in enumerate(shortcuts[:count]):
                if narrow:
                    description = brief[name]
                label = f"  {index + 1}. {name:<10} {description}"
                if index == self.selected:
                    label = "›" + label[1:]
                    attr = self.style(COLOR_SELECTED, curses.A_BOLD)
                else:
                    attr = curses.A_NORMAL
                lines.append((label, attr))
            return lines

        def tip_lines(budget: int) -> list[tuple[str, int]]:
            if budget < 1:
                return []
            text = f"tip: {self.tip}"
            wrapped = textwrap.wrap(text, width=content_width) or [text]
            if len(wrapped) > budget:
                wrapped = wrapped[:budget]
                wrapped[-1] = wrapped[-1][: max(0, content_width - 1)] + "…"
            return [("", curses.A_NORMAL)] + [(line, curses.A_DIM) for line in wrapped]

        base = core(True, True, 4)
        budget = available - len(base) - 1
        if budget < 1:
            base = core(True, False, 4)
            budget = available - len(base) - 1
        if budget < 1:
            base = core(False, False, 4)
            budget = available - len(base) - 1
        count = 4
        while budget < 1 and count > 2:
            count -= 1
            base = core(False, False, count)
            budget = available - len(base) - 1

        lines = base + tip_lines(min(2, budget))
        start = 4 + max(0, (available - len(lines)) // 2)
        for offset, (text, attr) in enumerate(lines[:available]):
            self.put(start + offset, x, text[:content_width], attr)

    def draw_notes_list(self, x: int, content_width: int, height: int) -> None:
        count = len(self.notes)
        label = "one note" if count == 1 else f"{count} notes"
        self.put(4, x, label, curses.A_DIM)

        if not self.notes:
            self.put(6, x, "no notes yet.", self.style(COLOR_ACCENT, curses.A_BOLD))
            self.put(8, x, "the note writer is coming soon.", curses.A_DIM)
            self.put(9, x, f"notes live in {NOTES_DIR}", curses.A_DIM)
            return

        rows = max(1, height - 8)  # y = 5 .. height - 4
        visible = max(1, rows // 2)  # two rows per note
        if self.note_selected < self.note_top:
            self.note_top = self.note_selected
        elif self.note_selected >= self.note_top + visible:
            self.note_top = self.note_selected - visible + 1
        self.note_top = max(0, self.note_top)

        for offset, note in enumerate(self.notes[self.note_top : self.note_top + visible]):
            index = self.note_top + offset
            y = 5 + offset * 2
            if y + 1 > height - 4:
                break

            active = index == self.note_selected
            marker = "› " if active else "  "
            attr = self.style(COLOR_SELECTED, curses.A_BOLD) if active else curses.A_BOLD
            self.put(y, x, f"{marker}{note.title}"[:content_width], attr)

            modified = modified_label(note.modified, content_width)
            if content_width - len(modified) - 3 >= 6:
                preview = ("  " + note.preview)[: max(0, content_width - len(modified) - 1)]
                preview = preview.ljust(content_width - len(modified)) + modified
            else:
                preview = ("  " + note.preview)[:content_width]
            self.put(y + 1, x, preview, self.style(COLOR_SELECTED) if active else curses.A_DIM)

    def draw_note_view(self, x: int, content_width: int, height: int) -> None:
        note = self.open_note
        if note is None:
            return

        lines = wrap_text(self.open_note_text, content_width) or ["(empty note)"]
        visible = max(1, height - 10)  # y = 7 .. height - 4
        self.note_scroll = max(0, min(self.note_scroll, max(0, len(lines) - visible)))

        self.put(4, x, note.title[:content_width], self.style(COLOR_ACCENT, curses.A_BOLD))
        position = f" {self.note_scroll + 1}/{len(lines)} "
        if len(note.title) + len(position) + 2 <= content_width:
            self.put(4, x + content_width - len(position), position, curses.A_DIM)
        self.put(5, x, modified_label(note.modified, content_width), curses.A_DIM)
        self.put(6, x, "─" * min(content_width, len(note.title)), curses.A_DIM)

        for offset, line in enumerate(lines[self.note_scroll : self.note_scroll + visible]):
            self.put(7 + offset, x, line, curses.A_NORMAL)

    def footer_hint(self) -> str:
        if self.current != "notes":
            return HINT
        if self.open_note is not None:
            return "↑/↓ scroll  enter back  h home  q quit"
        return "↑/↓ move  enter read  h home  q quit"

    def draw_module(self, x: int, content_width: int, height: int) -> None:
        name, description = MODULES[self.current_index]
        rows = [
            (5, name, self.style(COLOR_ACCENT, curses.A_BOLD)),
            (6, "─" * min(content_width, len(name)), curses.A_DIM),
            (8, description, curses.A_DIM),
            (11, "this space is ready for the next part of lovestar.", curses.A_NORMAL),
            (13, "for now, this is a navigation placeholder.", curses.A_DIM),
            (15, "press h to return home.", self.style(COLOR_ACCENT, curses.A_DIM)),
        ]
        for y, text, attr in rows:
            if y <= height - 4:
                self.put(y, x, text[:content_width], attr)

    def draw_footer(self, height: int, width: int) -> None:
        y = height - 2
        self.put(y, 1, "─" * (width - 2), self.style(COLOR_ACCENT, curses.A_DIM))
        status = f" {self.current} "
        self.put(height - 1, 2, status, self.style(COLOR_ACCENT, curses.A_BOLD))
        hint = self.footer_hint()
        self.put(height - 1, max(2, width - len(hint) - 2), hint, curses.A_DIM)

    def put(self, y: int, x: int, text: str, attr: int = curses.A_NORMAL) -> None:
        height, width = self.screen.getmaxyx()
        if y < 0 or y >= height or x < 0 or x >= width:
            return
        clipped = text[: max(0, width - x - 1)]
        try:
            self.screen.addstr(y, x, clipped, attr)
        except curses.error:
            # Some terminals report an error when writing the bottom-right cell.
            pass

    def centered(self, y: int, text: str, width: int) -> None:
        x = max(0, (width - len(text)) // 2)
        self.put(y, x, text)

    def center(self, text: str, width: int) -> str:
        return " " * max(0, (width - len(text)) // 2) + text

    def style(self, pair: int, *attrs: int) -> int:
        result = curses.color_pair(pair) if self.has_colors else curses.A_NORMAL
        for attr in attrs:
            result |= attr
        return result


def main() -> None:
    curses.wrapper(lambda screen: Lovestar(screen).run())


if __name__ == "__main__":
    main()
