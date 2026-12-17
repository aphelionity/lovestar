from __future__ import annotations

import curses
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


def clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


LANGUAGE_BY_EXT = {
    ".txt": "text",
    ".md": "markdown",
    ".markdown": "markdown",
    ".py": "python",
    ".rs": "rust",
    ".lua": "lua",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".json": "json",
    ".toml": "toml",
    ".js": "javascript",
    ".ts": "typescript",
}

KEYWORDS = {
    "python": {
        "False", "None", "True", "and", "as", "assert", "async", "await", "break",
        "class", "continue", "def", "del", "elif", "else", "except", "finally",
        "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
        "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
        "match", "case",
    },
    "rust": {
        "as", "async", "await", "break", "const", "continue", "crate", "dyn", "else",
        "enum", "extern", "false", "fn", "for", "if", "impl", "in", "let", "loop",
        "match", "mod", "move", "mut", "pub", "ref", "return", "self", "Self",
        "static", "struct", "super", "trait", "true", "type", "unsafe", "use",
        "where", "while",
    },
    "lua": {
        "and", "break", "do", "else", "elseif", "end", "false", "for", "function",
        "goto", "if", "in", "local", "nil", "not", "or", "repeat", "return", "then",
        "true", "until", "while",
    },
    "c": {
        "auto", "break", "case", "char", "const", "continue", "default", "do",
        "double", "else", "enum", "extern", "float", "for", "goto", "if", "inline",
        "int", "long", "register", "restrict", "return", "short", "signed", "sizeof",
        "static", "struct", "switch", "typedef", "union", "unsigned", "void",
        "volatile", "while", "_Bool", "_Alignof", "_Alignas", "NULL", "true", "false",
    },
    "cpp": {
        "alignas", "alignof", "and", "auto", "break", "case", "catch", "class",
        "const", "constexpr", "continue", "decltype", "default", "delete", "do",
        "double", "else", "enum", "explicit", "export", "extern", "false", "float",
        "for", "friend", "goto", "if", "inline", "int", "long", "mutable",
        "namespace", "new", "noexcept", "nullptr", "operator", "or", "private",
        "protected", "public", "return", "short", "signed", "sizeof", "static",
        "struct", "switch", "template", "this", "throw", "true", "try", "typedef",
        "typename", "union", "unsigned", "using", "virtual", "void", "volatile",
        "while", "bool", "concept", "requires", "co_await", "co_return", "co_yield",
    },
    "json": {"true", "false", "null"},
    "toml": {"true", "false"},
    "javascript": {
        "async", "await", "break", "case", "catch", "class", "const", "continue",
        "debugger", "default", "delete", "do", "else", "export", "extends", "false",
        "finally", "for", "function", "if", "import", "in", "instanceof", "let",
        "new", "null", "return", "static", "super", "switch", "this", "throw",
        "true", "try", "typeof", "undefined", "var", "void", "while", "with", "yield",
    },
    "typescript": {
        "any", "as", "async", "await", "boolean", "break", "case", "catch", "class",
        "const", "continue", "debugger", "default", "delete", "do", "else", "enum",
        "export", "extends", "false", "finally", "for", "function", "if", "import",
        "in", "instanceof", "interface", "let", "new", "null", "number", "return",
        "static", "string", "super", "switch", "this", "throw", "true", "try",
        "type", "typeof", "undefined", "var", "void", "while", "with", "yield",
    },
}
KEYWORDS["javascript"] = KEYWORDS["javascript"]
KEYWORDS["typescript"] = KEYWORDS["typescript"]


def detect_language(name: str | None) -> str:
    if not name:
        return "text"
    return LANGUAGE_BY_EXT.get(Path(name).suffix.lower(), "text")


TAB_SIZE = 4


def char_cells(ch: str, column: int) -> str:
    """what a character looks like on screen when it starts at `column`."""
    if ch == "\t":
        return " " * (TAB_SIZE - column % TAB_SIZE)
    if unicodedata.combining(ch) or not ch.isprintable():
        return "?"
    return ch


def cell_width(cells: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in cells)


def display_column(line: str, index: int) -> int:
    column = 0
    for ch in line[:index]:
        column += cell_width(char_cells(ch, column))
    return column


@dataclass
class Span:
    start: int
    end: int
    kind: str


def highlight_line(line: str, language: str) -> list[Span]:
    if not line or language == "text":
        return []

    spans: list[Span] = []

    def add(match: re.Match[str], kind: str) -> None:
        spans.append(Span(match.start(), match.end(), kind))

    if language == "markdown":
        if re.match(r"^#{1,6}\s", line):
            spans.append(Span(0, len(line), "keyword"))
        for m in re.finditer(r"`[^`]+`", line):
            add(m, "string")
        for m in re.finditer(r"\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_", line):
            add(m, "keyword")
        return spans

    comment = None
    if language in {"python", "toml"}:
        comment = r"#.*$"
    elif language == "lua":
        comment = r"--.*$"
    elif language in {"c", "cpp", "rust", "javascript", "typescript", "json"}:
        comment = r"//.*$"

    string_patterns = [
        r'"(?:\\.|[^"\\])*"',
        r"'(?:\\.|[^'\\])*'",
    ]
    if language in {"python", "toml"}:
        string_patterns.insert(0, r'"""[\s\S]*?"""')
        string_patterns.insert(1, r"'''[\s\S]*?'''")

    # Mark strings and comments first; keywords/numbers only outside them.
    occupied: list[tuple[int, int]] = []
    for pattern in string_patterns:
        for m in re.finditer(pattern, line):
            spans.append(Span(m.start(), m.end(), "string"))
            occupied.append((m.start(), m.end()))
    if comment:
        for m in re.finditer(comment, line):
            if not any(s <= m.start() < e for s, e in occupied):
                spans.append(Span(m.start(), m.end(), "comment"))
                occupied.append((m.start(), m.end()))

    def inside(pos: int) -> bool:
        return any(s <= pos < e for s, e in occupied)

    keywords = KEYWORDS.get(language, set())
    if keywords:
        for m in re.finditer(r"\b[A-Za-z_][A-Za-z0-9_]*\b", line):
            if not inside(m.start()) and m.group(0) in keywords:
                spans.append(Span(m.start(), m.end(), "keyword"))

    for m in re.finditer(r"\b\d+(?:\.\d+)?\b", line):
        if not inside(m.start()):
            spans.append(Span(m.start(), m.end(), "number"))

    if language in {"c", "cpp", "rust"}:
        for m in re.finditer(r"^\s*#\s*\w+", line):
            if not inside(m.start()):
                spans.append(Span(m.start(), m.end(), "keyword"))

    spans.sort(key=lambda s: (s.start, -(s.end - s.start)))
    return spans


class Editor:
    def __init__(self, app, path: Path | None = None, text: str = "") -> None:
        self.app = app
        self.path = path
        self.lines = text.split("\n") if text else [""]
        self.cursor_row = 0
        self.cursor_col = 0
        self.scroll_y = 0
        self.scroll_x = 0
        self.dirty = path is None and bool(text)
        self.clipboard = ""
        self.marker: tuple[int, int] | None = None
        self.selection_anchor: tuple[int, int] | None = None
        self.undo_stack: list[tuple[list[str], int, int]] = []
        self.redo_stack: list[tuple[list[str], int, int]] = []
        self.mode = "edit"  # edit | command | save_as | confirm_quit
        self.prompt = ""
        self.prompt_cursor = 0
        self.status = "ctrl+e command palette  ctrl+s save"
        self._init_colors()

    def _init_colors(self) -> None:
        self.color_keyword = 0
        self.color_string = 0
        self.color_comment = 0
        self.color_number = 0
        if not self.app.has_colors:
            return
        try:
            curses.init_pair(10, curses.COLOR_MAGENTA, -1)
            curses.init_pair(11, curses.COLOR_GREEN, -1)
            curses.init_pair(12, curses.COLOR_BLUE, -1)
            curses.init_pair(13, curses.COLOR_YELLOW, -1)
            self.color_keyword = curses.color_pair(10)
            self.color_string = curses.color_pair(11)
            self.color_comment = curses.color_pair(12)
            self.color_number = curses.color_pair(13)
        except curses.error:
            pass

    @property
    def filename(self) -> str:
        if self.path is None:
            return "untitled"
        return str(self.path)

    @property
    def language(self) -> str:
        name = self.path.name if self.path else None
        return detect_language(name)

    @property
    def title(self) -> str:
        mark = "*" if self.dirty else ""
        return f"{mark}{self.filename}"

    def snapshot(self) -> None:
        self.undo_stack.append((list(self.lines), self.cursor_row, self.cursor_col))
        if len(self.undo_stack) > 200:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.clear_selection()

    def restore(self, state: tuple[list[str], int, int]) -> None:
        self.lines, self.cursor_row, self.cursor_col = list(state[0]), state[1], state[2]
        self.clamp_cursor()
        self.clear_selection()
        self.dirty = True

    def clamp_cursor(self) -> None:
        self.cursor_row = clamp(self.cursor_row, 0, len(self.lines) - 1)
        self.cursor_col = clamp(self.cursor_col, 0, len(self.lines[self.cursor_row]))

    def current_line(self) -> str:
        return self.lines[self.cursor_row]

    def selection_range(self) -> tuple[tuple[int, int], tuple[int, int]] | None:
        if self.selection_anchor is None:
            return None
        a = self.selection_anchor
        b = (self.cursor_row, self.cursor_col)
        if a == b:
            return None
        return (a, b) if a < b else (b, a)

    def clear_selection(self) -> None:
        self.selection_anchor = None

    def selected_text(self) -> str:
        rng = self.selection_range()
        if rng is None:
            return ""
        (sr, sc), (er, ec) = rng
        if sr == er:
            return self.lines[sr][sc:ec]
        parts = [self.lines[sr][sc:]]
        for row in range(sr + 1, er):
            parts.append(self.lines[row])
        parts.append(self.lines[er][:ec])
        return "\n".join(parts)

    def delete_selection(self) -> bool:
        rng = self.selection_range()
        if rng is None:
            return False
        self.snapshot()
        (sr, sc), (er, ec) = rng
        before = self.lines[sr][:sc]
        after = self.lines[er][ec:]
        del self.lines[sr : er + 1]
        self.lines.insert(sr, before + after)
        self.cursor_row, self.cursor_col = sr, sc
        self.clear_selection()
        self.dirty = True
        return True

    def insert_text(self, text: str) -> None:
        if not text:
            return
        if self.selection_range() is not None:
            self.delete_selection()
        else:
            self.snapshot()
        parts = text.split("\n")
        line = self.lines[self.cursor_row]
        before = line[: self.cursor_col]
        after = line[self.cursor_col :]
        if len(parts) == 1:
            self.lines[self.cursor_row] = before + parts[0] + after
            self.cursor_col += len(parts[0])
        else:
            new_lines = [before + parts[0]]
            for middle in parts[1:-1]:
                new_lines.append(middle)
            new_lines.append(parts[-1] + after)
            self.lines[self.cursor_row : self.cursor_row + 1] = new_lines
            self.cursor_row += len(parts) - 1
            self.cursor_col = len(parts[-1])
        self.dirty = True

    def backspace(self) -> None:
        if self.selection_range() is not None:
            self.delete_selection()
            return
        if self.cursor_col > 0:
            self.snapshot()
            line = self.lines[self.cursor_row]
            self.lines[self.cursor_row] = line[: self.cursor_col - 1] + line[self.cursor_col :]
            self.cursor_col -= 1
            self.dirty = True
        elif self.cursor_row > 0:
            self.snapshot()
            prev = self.lines[self.cursor_row - 1]
            cur = self.lines[self.cursor_row]
            self.cursor_col = len(prev)
            self.lines[self.cursor_row - 1] = prev + cur
            del self.lines[self.cursor_row]
            self.cursor_row -= 1
            self.dirty = True

    def delete_forward(self) -> None:
        if self.selection_range() is not None:
            self.delete_selection()
            return
        line = self.lines[self.cursor_row]
        if self.cursor_col < len(line):
            self.snapshot()
            self.lines[self.cursor_row] = line[: self.cursor_col] + line[self.cursor_col + 1 :]
            self.dirty = True
        elif self.cursor_row < len(self.lines) - 1:
            self.snapshot()
            self.lines[self.cursor_row] = line + self.lines[self.cursor_row + 1]
            del self.lines[self.cursor_row + 1]
            self.dirty = True

    def newline(self) -> None:
        self.insert_text("\n")

    def move(self, row_delta: int, col_delta: int, extend: bool = False) -> None:
        if extend and self.selection_anchor is None:
            self.selection_anchor = (self.cursor_row, self.cursor_col)
        elif not extend:
            self.clear_selection()
        if row_delta:
            self.cursor_row = clamp(self.cursor_row + row_delta, 0, len(self.lines) - 1)
            self.cursor_col = min(self.cursor_col, len(self.lines[self.cursor_row]))
        if col_delta:
            new_col = self.cursor_col + col_delta
            if new_col < 0:
                if self.cursor_row > 0:
                    self.cursor_row -= 1
                    self.cursor_col = len(self.lines[self.cursor_row])
                else:
                    self.cursor_col = 0
            elif new_col > len(self.lines[self.cursor_row]):
                if self.cursor_row < len(self.lines) - 1:
                    self.cursor_row += 1
                    self.cursor_col = 0
                else:
                    self.cursor_col = len(self.lines[self.cursor_row])
            else:
                self.cursor_col = new_col

    def resolve_save_path(self, value: str) -> Path | None:
        raw = value.strip()
        if not raw:
            return None
        expanded = Path(os.path.expanduser(raw))
        if expanded.is_absolute() or expanded.parent != Path("."):
            return expanded.resolve()
        base = self.app.notes_dir if hasattr(self.app, "notes_dir") else Path.cwd()
        return (base / expanded).resolve()

    def save(self, path: Path | None = None) -> str | None:
        target = path or self.path
        if target is None:
            return "no filename (use command palette: s)"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(self.lines), encoding="utf-8")
        except OSError as exc:
            return f"save failed: {exc.strerror or exc}"
        self.path = target
        self.dirty = False
        return None

    def handle_key(self, key: int) -> str | None:
        # returns action: None, "quit", "saved_quit"
        if self.mode == "confirm_quit":
            return self._handle_confirm_key(key)
        if self.mode in ("command", "save_as"):
            return self._handle_prompt_key(key)
        return self._handle_edit_key(key)

    def handle_text(self, text: str) -> None:
        if not text.isprintable():
            return
        if self.mode == "edit":
            self.insert_text(text)
        elif self.mode in ("command", "save_as"):
            self._insert_prompt(text)

    def _insert_prompt(self, text: str) -> None:
        self.prompt = self.prompt[: self.prompt_cursor] + text + self.prompt[self.prompt_cursor :]
        self.prompt_cursor += len(text)

    def _handle_confirm_key(self, key: int) -> str | None:
        if key in (ord("y"), ord("Y")):
            return "quit"
        if key in (ord("s"), ord("S")):
            self.mode = "command"
            self.prompt = "sq"
            return self._execute_prompt()
        if key in (ord("n"), ord("N"), 27):
            self.mode = "edit"
            self.status = "cancelled"
        return None

    def _handle_prompt_key(self, key: int) -> str | None:
        if key == 27:
            self.mode = "edit"
            self.prompt = ""
            self._quit_after_save = False
            self.status = "cancelled"
            return None
        if key in (curses.KEY_ENTER, 10, 13):
            return self._execute_prompt()
        if key in (curses.KEY_BACKSPACE, 127, 8):
            if self.prompt_cursor > 0:
                self.prompt = self.prompt[: self.prompt_cursor - 1] + self.prompt[self.prompt_cursor :]
                self.prompt_cursor -= 1
            return None
        if key == curses.KEY_LEFT:
            self.prompt_cursor = max(0, self.prompt_cursor - 1)
            return None
        if key == curses.KEY_RIGHT:
            self.prompt_cursor = min(len(self.prompt), self.prompt_cursor + 1)
            return None
        if key == curses.KEY_HOME:
            self.prompt_cursor = 0
            return None
        if key == curses.KEY_END:
            self.prompt_cursor = len(self.prompt)
            return None
        if key == curses.KEY_DC:
            if self.prompt_cursor < len(self.prompt):
                self.prompt = self.prompt[: self.prompt_cursor] + self.prompt[self.prompt_cursor + 1 :]
            return None
        if 32 <= key <= 126:
            self._insert_prompt(chr(key))
        return None

    def _execute_prompt(self) -> str | None:
        cmd = self.prompt.strip()
        if self.mode == "save_as":
            path = self.resolve_save_path(cmd)
            self.mode = "edit"
            self.prompt = ""
            if path is None:
                self.status = "save cancelled"
                return None
            err = self.save(path)
            if err:
                self.status = err
                return None
            self.status = f"saved to {self.path}"
            if getattr(self, "_quit_after_save", False):
                self._quit_after_save = False
                return "quit"
            return None

        self.mode = "edit"
        self.prompt = ""
        if cmd == "s":
            if self.path is None:
                self.mode = "save_as"
                self.prompt = ""
                self.prompt_cursor = 0
                base = self.app.notes_dir if hasattr(self.app, "notes_dir") else Path.cwd()
                self.status = f"save as (in {base}): filename or path"
            else:
                err = self.save()
                self.status = err or f"saved to {self.path}"
        elif cmd == "sq":
            if self.path is None:
                self.mode = "save_as"
                self.prompt = ""
                self.prompt_cursor = 0
                self._quit_after_save = True
                base = self.app.notes_dir if hasattr(self.app, "notes_dir") else Path.cwd()
                self.status = f"save as then quit (in {base}): filename or path"
            else:
                err = self.save()
                if err:
                    self.status = err
                else:
                    return "quit"
        elif cmd == "q":
            return "quit"  # quit without saving, as requested
        elif cmd == "c":
            text = self.selected_text()
            if text:
                self.clipboard = text
                self.status = "copied selection"
            else:
                self.status = "nothing selected"
        elif cmd == "x":
            text = self.selected_text()
            if text:
                self.clipboard = text
                self.delete_selection()
                self.status = "cut selection"
            else:
                self.status = "nothing selected"
        elif cmd == "v":
            if self.clipboard:
                self.insert_text(self.clipboard)
                self.status = "pasted"
            else:
                self.status = "clipboard is empty"
        elif cmd == "":
            self.status = "cancelled"
        else:
            self.status = f"unknown command: {cmd}"
        return None

    def _handle_edit_key(self, key: int) -> str | None:
        # ctrl keys
        if key == 17:  # ctrl+q
            if not self.dirty:
                return "quit"
            self.mode = "confirm_quit"
            self.status = "unsaved! y discard  s save  n cancel"
            return None
        if key == 5:  # ctrl+e
            self.mode = "command"
            self.prompt = ""
            self.prompt_cursor = 0
            self.status = "command: s save  sq save+quit  q quit  c copy  x cut  v paste"
            return None
        if key == 19:  # ctrl+s
            if self.path is None:
                self.mode = "save_as"
                self.prompt = ""
                self.prompt_cursor = 0
                base = self.app.notes_dir if hasattr(self.app, "notes_dir") else Path.cwd()
                self.status = f"save as (in {base}): filename or path"
            else:
                err = self.save()
                self.status = err or f"saved to {self.path}"
            return None
        if key == 1:  # ctrl+a
            self.selection_anchor = (0, 0)
            self.cursor_row = len(self.lines) - 1
            self.cursor_col = len(self.lines[self.cursor_row])
            self.status = "selected all"
            return None
        if key == 26:  # ctrl+z
            if self.undo_stack:
                state = self.undo_stack.pop()
                self.redo_stack.append((list(self.lines), self.cursor_row, self.cursor_col))
                self.restore(state)
                self.status = "undone"
            else:
                self.status = "nothing to undo"
            return None
        if key == 25:  # ctrl+y
            if self.redo_stack:
                state = self.redo_stack.pop()
                self.undo_stack.append((list(self.lines), self.cursor_row, self.cursor_col))
                self.restore(state)
                self.status = "redone"
            else:
                self.status = "nothing to redo"
            return None
        if key == 3:  # ctrl+c
            text = self.selected_text()
            if text:
                self.clipboard = text
                self.status = "copied selection"
            else:
                self.status = "nothing selected"
            return None
        if key == 22:  # ctrl+v
            if self.clipboard:
                self.insert_text(self.clipboard)
                self.status = "pasted"
            else:
                self.status = "clipboard is empty"
            return None
        if key == 24:  # ctrl+x
            text = self.selected_text()
            if text:
                self.clipboard = text
                self.delete_selection()
                self.status = "cut selection"
            else:
                self.status = "nothing selected"
            return None
        if key == 15:  # ctrl+o
            self.marker = (self.cursor_row, self.cursor_col)
            self.status = f"marker set at {self.cursor_row + 1}:{self.cursor_col + 1}"
            return None
        if key == 16:  # ctrl+p
            if self.marker is None:
                self.status = "no marker set (ctrl+o to set one)"
            else:
                row = clamp(self.marker[0], 0, len(self.lines) - 1)
                col = clamp(self.marker[1], 0, len(self.lines[row]))
                self.selection_anchor = (row, col)
                self.status = "selection updated"
            return None

        # navigation / editing
        if key == curses.KEY_UP:
            self.move(-1, 0)
        elif key == curses.KEY_DOWN:
            self.move(1, 0)
        elif key == curses.KEY_LEFT:
            self.move(0, -1)
        elif key == curses.KEY_RIGHT:
            self.move(0, 1)
        elif key == curses.KEY_HOME:
            self.clear_selection()
            self.cursor_col = 0
        elif key == curses.KEY_END:
            self.clear_selection()
            self.cursor_col = len(self.current_line())
        elif key == curses.KEY_PPAGE:
            self.move(-10, 0)
        elif key == curses.KEY_NPAGE:
            self.move(10, 0)
        elif key in (curses.KEY_BACKSPACE, 127, 8):
            self.backspace()
        elif key == curses.KEY_DC:
            self.delete_forward()
        elif key in (curses.KEY_ENTER, 10, 13):
            self.newline()
        elif key == 9:
            self.insert_text("    ")
        elif 32 <= key <= 126:
            self.insert_text(chr(key))
        return None

    def draw(self, stdscr, top: int, left: int, height: int, width: int) -> None:
        if height < 3 or width < 10:
            return
        try:
            curses.curs_set(1)
        except curses.error:
            pass

        # keep scroll in view
        visible_rows = height - 2  # header + status line
        self.clamp_cursor()
        if self.cursor_row < self.scroll_y:
            self.scroll_y = self.cursor_row
        elif self.cursor_row >= self.scroll_y + visible_rows:
            self.scroll_y = self.cursor_row - visible_rows + 1
        gutter = len(str(len(self.lines))) + 2
        visible_cols = max(1, width - gutter - 1)
        # scroll_x and cursor_x are screen columns, not string indexes
        cursor_x = display_column(self.current_line(), self.cursor_col)
        if cursor_x < self.scroll_x:
            self.scroll_x = cursor_x
        elif cursor_x >= self.scroll_x + visible_cols:
            self.scroll_x = cursor_x - visible_cols + 1

        # header
        header = f" {self.title}  [{self.language}] "
        try:
            stdscr.addnstr(top, left, header.ljust(width)[:width], width, curses.A_REVERSE)
        except curses.error:
            pass

        selection = self.selection_range()
        for i in range(visible_rows):
            row = self.scroll_y + i
            y = top + 1 + i
            if row >= len(self.lines):
                try:
                    stdscr.addnstr(y, left, "~".ljust(width)[:width], width, curses.A_DIM)
                except curses.error:
                    pass
                continue
            lineno = str(row + 1).rjust(gutter - 1) + " "
            try:
                stdscr.addnstr(y, left, lineno[:width], min(len(lineno), width), curses.A_DIM)
            except curses.error:
                pass
            line = self.lines[row]
            spans = highlight_line(line, self.language)
            origin = left + gutter - self.scroll_x
            max_x = left + width - 1
            column = 0
            for col, ch in enumerate(line):
                cells = char_cells(ch, column)
                size = cell_width(cells)
                x = origin + column
                if x + size > max_x:
                    break
                if column >= self.scroll_x:
                    attr = self._attr_for(col, spans)
                    if self._in_selection(row, col, selection):
                        attr = curses.A_REVERSE
                    try:
                        stdscr.addstr(y, x, cells, attr)
                    except curses.error:
                        pass
                column += size
            # show selection on empty line / line end
            x = origin + display_column(line, len(line))
            if self._in_selection(row, len(line), selection) and left + gutter <= x < max_x:
                try:
                    stdscr.addnstr(y, x, " ", 1, curses.A_REVERSE)
                except curses.error:
                    pass

        # status / prompt
        status_y = top + height - 1
        if self.mode in ("command", "save_as"):
            label = ":" if self.mode == "command" else "save as: "
            prompt = label + self.prompt
            try:
                stdscr.addnstr(status_y, left, prompt.ljust(width)[:width], width, curses.A_REVERSE)
            except curses.error:
                pass
            cursor_x = min(left + width - 1, left + len(label) + self.prompt_cursor)
            try:
                stdscr.move(status_y, cursor_x)
            except curses.error:
                pass
        else:
            pos = f" ln {self.cursor_row + 1}, col {self.cursor_col + 1} "
            status_left = f" {self.status}"
            room = width - len(pos) - 1
            status = (status_left[:room].ljust(room) + pos)
            try:
                stdscr.addnstr(status_y, left, status[:width], width, curses.A_REVERSE)
            except curses.error:
                pass
            # place cursor in text area
            cy = top + 1 + (self.cursor_row - self.scroll_y)
            cx = left + gutter + (cursor_x - self.scroll_x)
            if top + 1 <= cy < status_y and left + gutter <= cx < left + width:
                try:
                    stdscr.move(cy, cx)
                except curses.error:
                    pass

    def _attr_for(self, col: int, spans: list[Span]) -> int:
        for span in spans:
            if span.start <= col < span.end:
                if span.kind == "keyword":
                    return self.color_keyword or curses.A_BOLD
                if span.kind == "string":
                    return self.color_string
                if span.kind == "comment":
                    return self.color_comment or curses.A_DIM
                if span.kind == "number":
                    return self.color_number
        return curses.A_NORMAL

    def _in_selection(self, row: int, col: int, selection) -> bool:
        if selection is None:
            return False
        (sr, sc), (er, ec) = selection
        if row < sr or row > er:
            return False
        if sr == er:
            return sc <= col < ec
        if row == sr:
            return col >= sc
        if row == er:
            return col < ec
        return True
