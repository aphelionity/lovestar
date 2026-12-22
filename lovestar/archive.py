from __future__ import annotations

import base64
import curses
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from .editor import LANGUAGE_BY_EXT, Editor
from .notes import NOTES_DIR, modified_label, wrap_text

ARCHIVE_PATH = NOTES_DIR.parent / "archive.json"
FORMAT_VERSION = 1
MAX_COPY_BYTES = 70_000  # osc 52 payloads much larger than this get dropped by terminals

ENTER_KEYS = (curses.KEY_ENTER, 10, 13)
BACKSPACE_KEYS = (curses.KEY_BACKSPACE, 127, 8)


# --- entry types -----------------------------------------------------------


@dataclass(frozen=True)
class EntryType:
    key: str
    label: str
    badge: str  # four columns wide in the list
    description: str
    content_label: str  # single-line types ask for their content up front
    multiline: bool  # multi-line types are written in the writer


TYPES = [
    EntryType("link", "link", "link", "websites, articles, resources", "url", False),
    EntryType("snippet", "snippet", "snip", "small pieces of text or code", "", True),
    EntryType("reference", "reference", "ref ", "useful info, sources, documentation", "", True),
    EntryType("file", "file", "file", "paths to files worth keeping track of", "path", False),
    EntryType("other", "other", "misc", "anything that doesn't fit elsewhere", "", True),
]
TYPE_BY_KEY = {entry_type.key: entry_type for entry_type in TYPES}
KNOWN_LANGUAGES = set(LANGUAGE_BY_EXT.values())


# --- entries and storage ---------------------------------------------------


@dataclass
class Entry:
    id: str
    type: str
    content: str
    title: str = ""  # blank means "work it out from the content"
    description: str = ""
    tags: list[str] = field(default_factory=list)
    language: str = ""  # snippets only; anything the writer can highlight
    created: float = 0.0

    def shown_title(self) -> str:
        return self.title.strip() or default_title(self)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "Entry":
        kind = raw.get("type")
        tags = raw.get("tags")
        created = raw.get("created")
        return cls(
            id=str(raw.get("id") or uuid.uuid4().hex[:8]),
            type=kind if kind in TYPE_BY_KEY else "other",
            content=str(raw.get("content", "")),
            title=str(raw.get("title", "")),
            description=str(raw.get("description", "")),
            tags=[str(tag) for tag in tags] if isinstance(tags, list) else [],
            language=str(raw.get("language", "")),
            created=float(created) if isinstance(created, (int, float)) else 0.0,
        )


def load_archive(path: Path | None = None) -> tuple[list[Entry], str | None]:
    """returns (entries, error). on any error nothing may be written back."""
    path = path or ARCHIVE_PATH
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return [], None
    except (OSError, UnicodeError) as exc:
        return [], f"couldn't read {path.name}: {getattr(exc, 'strerror', None) or exc}"
    try:
        data = json.loads(raw)
    except ValueError as exc:
        return [], f"{path.name} isn't valid json ({exc})"
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        return [], f"{path.name} has an unexpected layout"
    version = data.get("version", 1)
    if not isinstance(version, int) or version > FORMAT_VERSION:
        return [], f"{path.name} was made by a newer lovestar"
    entries: list[Entry] = []
    for index, item in enumerate(data["entries"], start=1):
        if not isinstance(item, dict):
            return [], f"entry {index} in {path.name} isn't an object"
        entries.append(Entry.from_dict(item))
    return entries, None


def save_archive(entries: list[Entry], path: Path | None = None) -> str | None:
    """write atomically so a crash can never leave a half-written archive."""
    path = path or ARCHIVE_PATH
    payload = {"version": FORMAT_VERSION, "entries": [entry.to_dict() for entry in entries]}
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        return f"couldn't save: {exc.strerror or exc}"
    return None


# --- small helpers ---------------------------------------------------------


def parse_tags(text: str) -> list[str]:
    tags: list[str] = []
    for part in text.replace(",", " ").split():
        tag = part.lstrip("#").lower()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def normalize_url(text: str) -> str:
    text = text.strip()
    if not text or "://" in text or text.startswith(("mailto:", "tel:")):
        return text
    return "https://" + text


def normalize_path(text: str) -> str:
    text = text.strip()
    if not text:
        return text
    return os.path.abspath(os.path.expanduser(text))


def shorten_home(path: str) -> str:
    home = str(Path.home())
    if path == home:
        return "~"
    if path.startswith(home + os.sep):
        return "~" + path[len(home) :]
    return path


def resolve_language(name: str) -> str:
    name = name.strip().lower().lstrip(".")
    if not name:
        return "text"
    if name in KNOWN_LANGUAGES:
        return name
    return LANGUAGE_BY_EXT.get("." + name, "text")


def default_title(entry: Entry) -> str:
    content = entry.content.strip()
    if entry.type == "link":
        parsed = urlparse(content)
        host = parsed.netloc.removeprefix("www.")
        return (host + parsed.path.rstrip("/")) if host else (content or "untitled")
    if entry.type == "file":
        return Path(content).name or content or "untitled"
    for line in content.splitlines():
        if line.strip():
            return line.strip()[:60]
    return "untitled"


def new_id(entries: list[Entry]) -> str:
    taken = {entry.id for entry in entries}
    while True:
        candidate = uuid.uuid4().hex[:8]
        if candidate not in taken:
            return candidate


def open_external(target: str) -> str | None:
    """hand a url or path to the desktop's opener without touching the terminal."""
    opener = shutil.which("xdg-open") or shutil.which("open")
    if opener is None:
        return "no opener found (xdg-open is part of xdg-utils)"
    try:
        process = subprocess.Popen(
            [opener, target],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        return f"couldn't open: {exc.strerror or exc}"
    threading.Thread(target=process.wait, daemon=True).start()  # reap it, no zombies
    return None


def copy_to_terminal_clipboard(text: str) -> str | None:
    """osc 52: asks the terminal itself to set the system clipboard."""
    data = text.encode("utf-8")
    if len(data) > MAX_COPY_BYTES:
        return "too large to copy"
    sys.stdout.write("\x1b]52;c;" + base64.b64encode(data).decode("ascii") + "\x07")
    sys.stdout.flush()
    return None


class LineInput:
    """a tiny single-line text field."""

    def __init__(self, text: str = "") -> None:
        self.text = text
        self.cursor = len(text)

    def insert(self, text: str) -> None:
        self.text = self.text[: self.cursor] + text + self.text[self.cursor :]
        self.cursor += len(text)

    def handle_key(self, key: int) -> None:
        if key in BACKSPACE_KEYS:
            if self.cursor > 0:
                self.text = self.text[: self.cursor - 1] + self.text[self.cursor :]
                self.cursor -= 1
        elif key == curses.KEY_DC:
            self.text = self.text[: self.cursor] + self.text[self.cursor + 1 :]
        elif key == curses.KEY_LEFT:
            self.cursor = max(0, self.cursor - 1)
        elif key == curses.KEY_RIGHT:
            self.cursor = min(len(self.text), self.cursor + 1)
        elif key == curses.KEY_HOME or key == 1:  # home, ctrl+a
            self.cursor = 0
        elif key == curses.KEY_END or key == 5:  # end, ctrl+e
            self.cursor = len(self.text)
        elif key == 21:  # ctrl+u
            self.text = self.text[self.cursor :]
            self.cursor = 0
        elif 32 <= key <= 126:
            self.insert(chr(key))

    def view(self, width: int) -> tuple[str, int]:
        width = max(1, width)
        start = max(0, self.cursor - width + 1)
        return self.text[start : start + width], self.cursor - start


@dataclass
class Field:
    key: str
    label: str
    required: bool = False
    hint: str = ""


def fields_for(entry_type: EntryType) -> list[Field]:
    fields: list[Field] = []
    if entry_type.key == "link":
        fields.append(Field("content", "url", required=True, hint="paste or type a link"))
    elif entry_type.key == "file":
        fields.append(Field("content", "path", required=True, hint="~ is expanded; the file stays where it is"))
    fields.append(Field("title", "title", hint="leave blank to work it out automatically"))
    if entry_type.key == "snippet":
        fields.append(Field("language", "language", hint="py, lua, rs, md ... (blank = plain text)"))
    fields.append(Field("description", "note", hint="why you saved it (optional)"))
    fields.append(Field("tags", "tags", hint="separate with commas (optional)"))
    return fields


class ArchiveEditor(Editor):
    """the writer, pointed at an archive entry instead of a file on disk."""

    def __init__(self, app, entry: Entry, on_save) -> None:
        self._label = f"{entry.type}: {entry.shown_title()}"
        self._language_name = resolve_language(entry.language) if entry.type == "snippet" else "text"
        self._on_save = on_save
        super().__init__(app, path=Path(self._label), text=entry.content)

    @property
    def filename(self) -> str:
        return self._label

    @property
    def language(self) -> str:
        return self._language_name

    def relabel(self, entry: Entry) -> None:
        self._label = f"{entry.type}: {entry.shown_title()}"
        self.path = Path(self._label)

    def save(self, path: Path | None = None) -> str | None:
        error = self._on_save("\n".join(self.lines))
        if error:
            return error
        self.dirty = False
        return None


# --- the module ------------------------------------------------------------


class Archive:
    name = "archive"
    description = "keep things worth keeping"

    def __init__(self, app) -> None:
        self.app = app
        self.entries: list[Entry] = []
        self.load_error: str | None = None
        self.missing: set[str] = set()  # ids of file entries whose path is gone
        self.mode = "list"  # list | pick_type | form | detail
        self.filter: str | None = None  # an entry type key, or None for everything
        self.selected = 0
        self.top = 0
        self.scroll = 0
        self.message = ""
        self.pending_delete: Entry | None = None
        self.editor: ArchiveEditor | None = None
        self.pick_index = 0
        self.form_type: EntryType = TYPES[0]
        self.form_fields: list[Field] = []
        self.form_index = 0
        self.form_values: dict[str, str] = {}
        self.form_input = LineInput()
        self.form_entry: Entry | None = None

    # -- state ---------------------------------------------------------------

    @property
    def capturing_input(self) -> bool:
        return self.mode != "list" or self.editor is not None or self.pending_delete is not None

    @property
    def shows_cursor(self) -> bool:
        return self.mode == "form" or self.editor is not None

    @property
    def footer_hint(self) -> str:
        if self.editor is not None:
            return "ctrl+s save  ctrl+e commands  ctrl+q quit"
        if self.pending_delete is not None:
            return "y delete  any other key cancels"
        if self.mode == "pick_type":
            return "↑/↓ choose  enter select  esc cancel"
        if self.mode == "form":
            return "enter next  ctrl+s finish  esc cancel"
        if self.mode == "detail":
            return "o open  c copy  e edit  del delete  esc back"
        return "a add  enter open  space view  f filter"

    def panel_title(self) -> str:
        if self.editor is not None:
            return f"archive / {self.editor.title}"
        return "archive"

    def on_enter(self) -> None:
        self.entries, self.load_error = load_archive()
        self._refresh_missing()
        self.mode = "list"
        self.filter = None
        self.selected = 0
        self.top = 0
        self.scroll = 0
        self.message = ""
        self.pending_delete = None
        self.editor = None

    def visible(self) -> list[Entry]:
        entries = [entry for entry in self.entries if self.filter in (None, entry.type)]
        return sorted(entries, key=lambda entry: entry.created, reverse=True)

    def current(self) -> Entry | None:
        entries = self.visible()
        if entries and 0 <= self.selected < len(entries):
            return entries[self.selected]
        return None

    def _focus(self, entry_id: str) -> None:
        for _ in range(2):
            for index, entry in enumerate(self.visible()):
                if entry.id == entry_id:
                    self.selected = index
                    return
            if self.filter is None:
                break
            self.filter = None  # the entry is hidden by the filter, so drop it
        self.selected = max(0, min(self.selected, len(self.visible()) - 1))

    def _refresh_missing(self) -> None:
        self.missing = {
            entry.id
            for entry in self.entries
            if entry.type == "file" and not os.path.exists(os.path.expanduser(entry.content))
        }

    def _commit(self, entry: Entry) -> str | None:
        if self.load_error:
            return "archive is read-only until archive.json is fixed"
        if all(existing.id != entry.id for existing in self.entries):
            self.entries.append(entry)
        error = save_archive(self.entries)
        self._refresh_missing()
        return error

    def _read_only(self) -> bool:
        if self.load_error:
            self.message = "read-only until archive.json is fixed or moved"
            return True
        return False

    # -- keys ----------------------------------------------------------------

    def handle_text(self, text: str) -> None:
        if self.editor is not None:
            self.editor.handle_text(text)
        elif self.mode == "form" and text.isprintable():
            self.form_input.insert(text)

    def handle_key(self, key: int) -> bool:
        self.message = ""
        if self.editor is not None:
            if self.editor.handle_key(key) == "quit":
                self.editor = None
                self.mode = "list"
            return True
        if self.pending_delete is not None:
            return self._handle_delete_key(key)
        if self.mode == "pick_type":
            return self._handle_pick_key(key)
        if self.mode == "form":
            return self._handle_form_key(key)
        if self.mode == "detail":
            return self._handle_detail_key(key)
        return self._handle_list_key(key)

    def _handle_delete_key(self, key: int) -> bool:
        entry = self.pending_delete
        self.pending_delete = None
        if entry is not None and key in (ord("y"), ord("Y")):
            self.entries = [other for other in self.entries if other.id != entry.id]
            error = save_archive(self.entries)
            self._refresh_missing()
            self.message = error or "deleted"
            self.mode = "list"
            self.selected = max(0, min(self.selected, len(self.visible()) - 1))
        return True

    def _handle_list_key(self, key: int) -> bool:
        entries = self.visible()
        if key == ord("a"):
            if not self._read_only():
                self.mode = "pick_type"
                self.pick_index = 0
        elif key in (curses.KEY_UP, ord("k")) and entries:
            self.selected = (self.selected - 1) % len(entries)
        elif key in (curses.KEY_DOWN, ord("j")) and entries:
            self.selected = (self.selected + 1) % len(entries)
        elif key == curses.KEY_HOME and entries:
            self.selected = 0
        elif key == curses.KEY_END and entries:
            self.selected = len(entries) - 1
        elif key in ENTER_KEYS and entries and entries[self.selected].type == "link":
            self._open_current()  # reading a url is pointless, so enter just opens it
        elif key in ENTER_KEYS + (ord(" "),) and entries:
            self.mode = "detail"
            self.scroll = 0
        elif key == ord("o") and entries:
            self._open_current()
        elif key == ord("c") and entries:
            self._copy_current()
        elif key == ord("e") and entries:
            self._start_edit()
        elif key == curses.KEY_DC and entries:
            if not self._read_only():
                self.pending_delete = entries[self.selected]
        elif key == ord("f"):
            keys = [None] + [entry_type.key for entry_type in TYPES]
            self.filter = keys[(keys.index(self.filter) + 1) % len(keys)]
            self.selected = 0
            self.top = 0
        else:
            return False
        return True

    def _handle_pick_key(self, key: int) -> bool:
        if key == 27:
            self.mode = "list"
        elif key in (curses.KEY_UP, ord("k")):
            self.pick_index = (self.pick_index - 1) % len(TYPES)
        elif key in (curses.KEY_DOWN, ord("j")):
            self.pick_index = (self.pick_index + 1) % len(TYPES)
        elif ord("1") <= key < ord("1") + len(TYPES):
            self._start_form(TYPES[key - ord("1")])
        elif key in ENTER_KEYS:
            self._start_form(TYPES[self.pick_index])
        return True

    def _handle_detail_key(self, key: int) -> bool:
        entry = self.current()
        if entry is None or key in (27, ord("q"), curses.KEY_LEFT) or key in BACKSPACE_KEYS:
            self.mode = "list"
        elif key == ord("h"):
            self.mode = "list"
            self.app.open_module(0)
        elif key in (curses.KEY_UP, ord("k")):
            self.scroll = max(0, self.scroll - 1)
        elif key in (curses.KEY_DOWN, ord("j")):
            self.scroll += 1
        elif key == curses.KEY_PPAGE:
            self.scroll = max(0, self.scroll - 10)
        elif key == curses.KEY_NPAGE:
            self.scroll += 10
        elif key == curses.KEY_HOME:
            self.scroll = 0
        elif key == ord("o"):
            self._open_current()
        elif key == ord("c"):
            self._copy_current()
        elif key == ord("e"):
            self._start_edit()
        elif key == curses.KEY_DC:
            if not self._read_only():
                self.pending_delete = entry
        return True

    # -- actions -------------------------------------------------------------

    def _open_current(self) -> None:
        entry = self.current()
        if entry is None:
            return
        if entry.type == "link":
            target = entry.content
        elif entry.type == "file":
            target = os.path.expanduser(entry.content)
            if not os.path.exists(target):
                self.message = "that file is missing"
                return
        else:
            self.message = "only links and files can be opened (enter to read)"
            return
        self.message = open_external(target) or "opened"

    def _copy_current(self) -> None:
        entry = self.current()
        if entry is None:
            return
        error = copy_to_terminal_clipboard(entry.content)
        self.message = error or "sent to your terminal's clipboard"

    # -- add / edit ----------------------------------------------------------

    def _start_form(self, entry_type: EntryType, entry: Entry | None = None) -> None:
        self.form_type = entry_type
        self.form_fields = fields_for(entry_type)
        self.form_entry = entry
        self.form_values = {}
        if entry is not None:
            self.form_values = {
                "content": entry.content,
                "title": entry.title,
                "language": entry.language,
                "description": entry.description,
                "tags": ", ".join(entry.tags),
            }
        self.form_index = 0
        self.form_input = LineInput(self.form_values.get(self.form_fields[0].key, ""))
        self.mode = "form"

    def _start_edit(self) -> None:
        entry = self.current()
        if entry is not None and not self._read_only():
            self._start_form(TYPE_BY_KEY[entry.type], entry)

    def _handle_form_key(self, key: int) -> bool:
        current = self.form_fields[self.form_index]
        if key == 27:
            self.mode = "list"
            self.message = "cancelled"
            return True
        if key in ENTER_KEYS or key == 19:  # enter, ctrl+s
            value = self.form_input.text
            if current.required and not value.strip():
                self.message = f"{current.label} is required"
                return True
            self.form_values[current.key] = value
            if key == 19 or self.form_index == len(self.form_fields) - 1:
                self._finish_form()
            else:
                self.form_index += 1
                following = self.form_fields[self.form_index]
                self.form_input = LineInput(self.form_values.get(following.key, ""))
            return True
        self.form_input.handle_key(key)
        return True

    def _finish_form(self) -> None:
        entry_type = self.form_type
        values = self.form_values
        entry = self.form_entry
        is_new = entry is None
        if entry is None:
            entry = Entry(id=new_id(self.entries), type=entry_type.key, content="", created=time.time())
        if entry_type.content_label:
            raw = values.get("content", "")
            entry.content = normalize_url(raw) if entry_type.key == "link" else normalize_path(raw)
        entry.title = values.get("title", "").strip()
        entry.description = values.get("description", "").strip()
        entry.tags = parse_tags(values.get("tags", ""))
        if entry_type.key == "snippet":
            entry.language = values.get("language", "").strip()

        if entry_type.multiline:
            if not is_new:
                error = self._commit(entry)  # details are saved now, the text when you save
                if error:
                    self.message = error
            self._open_writer(entry)
            return
        error = self._commit(entry)
        self.mode = "list"
        self.message = error or "saved"
        self._focus(entry.id)

    def _open_writer(self, entry: Entry) -> None:
        def save_body(text: str) -> str | None:
            if not text.strip() and not entry.title.strip():
                return "write something first (or give it a title)"
            entry.content = text
            error = self._commit(entry)
            if self.editor is not None:
                self.editor.relabel(entry)
            self._focus(entry.id)
            return error

        self.editor = ArchiveEditor(self.app, entry, save_body)
        self.mode = "list"

    # -- drawing -------------------------------------------------------------

    def draw(self, x: int, content_width: int, height: int) -> None:
        if self.editor is not None:
            editor_height = max(3, height - 7)
            self.editor.draw(self.app.screen, 4, x, editor_height, content_width)
            return
        if self.mode == "pick_type":
            self._draw_pick(x, content_width, height)
        elif self.mode == "form":
            self._draw_form(x, content_width, height)
        elif self.mode == "detail" and self.current() is not None:
            self._draw_detail(x, content_width, height)
        else:
            self._draw_list(x, content_width, height)

    def _status_text(self, default: str) -> tuple[str, bool]:
        """what to show on the top status row, and whether it deserves emphasis."""
        if self.pending_delete is not None:
            return f"delete {self.pending_delete.shown_title()}? (y/n)", True
        if self.message:
            return self.message, True
        return default, False

    def _put_status(self, y: int, x: int, content_width: int, default: str) -> None:
        app = self.app
        text, strong = self._status_text(default)
        attr = app.style(app.COLOR_SELECTED, curses.A_BOLD) if strong else curses.A_DIM
        app.put(y, x, text[:content_width], attr)

    def _draw_list(self, x: int, content_width: int, height: int) -> None:
        app = self.app
        entries = self.visible()
        total = len(self.entries)
        if self.filter is not None:
            label = f"{len(entries)} of {total} · showing {self.filter}"
        else:
            label = "one entry" if total == 1 else f"{total} entries"
        self._put_status(4, x, content_width, label)

        if self.load_error:
            app.put(6, x, "couldn't load the archive.", app.style(app.COLOR_ACCENT, curses.A_BOLD))
            for offset, line in enumerate(wrap_text(self.load_error, content_width)[:3]):
                app.put(8 + offset, x, line)
            app.put(12, x, f"it's in {ARCHIVE_PATH}"[:content_width], curses.A_DIM)
            app.put(13, x, "lovestar won't touch it until it's fixed or moved.", curses.A_DIM)
            return

        if not entries:
            if self.filter is not None:
                app.put(6, x, f"no {self.filter} entries.", app.style(app.COLOR_ACCENT, curses.A_BOLD))
                app.put(8, x, "press f to change the filter.", curses.A_DIM)
            else:
                app.put(6, x, "nothing archived yet.", app.style(app.COLOR_ACCENT, curses.A_BOLD))
                app.put(8, x, "press a to save something for later.", curses.A_DIM)
                app.put(9, x, f"entries live in {ARCHIVE_PATH}"[:content_width], curses.A_DIM)
            return

        self.selected = max(0, min(self.selected, len(entries) - 1))
        visible = max(1, max(1, height - 8) // 2)
        if self.selected < self.top:
            self.top = self.selected
        elif self.selected >= self.top + visible:
            self.top = self.selected - visible + 1
        self.top = max(0, self.top)

        for offset, entry in enumerate(entries[self.top : self.top + visible]):
            index = self.top + offset
            y = 5 + offset * 2
            if y + 1 > height - 4:
                break
            active = index == self.selected
            entry_type = TYPE_BY_KEY[entry.type]
            marker = "› " if active else "  "
            attr = app.style(app.COLOR_SELECTED, curses.A_BOLD) if active else curses.A_BOLD
            gone = "  (missing)" if entry.id in self.missing else ""
            app.put(y, x, f"{marker}{entry_type.badge} {entry.shown_title()}{gone}"[:content_width], attr)

            # on narrow terminals the preview matters more than the date
            when = modified_label(entry.created, content_width) if entry.created and content_width >= 46 else ""
            tags = ("  " + " ".join("#" + tag for tag in entry.tags)) if entry.tags else ""
            room = max(0, content_width - len(when) - 2)
            if when:
                line = ("       " + self._preview(entry) + tags)[:room].ljust(room) + " " + when
            else:
                line = "       " + self._preview(entry) + tags
            row_attr = app.style(app.COLOR_SELECTED) if active else curses.A_DIM
            app.put(y + 1, x, line[:content_width], row_attr)

    def _preview(self, entry: Entry) -> str:
        if entry.description.strip():
            return entry.description.strip()
        if entry.type == "link":
            return entry.content
        if entry.type == "file":
            return shorten_home(entry.content)
        title = entry.shown_title()
        lines = [line.strip() for line in entry.content.splitlines() if line.strip()]
        if lines and lines[0] == title:
            lines = lines[1:]
        return lines[0] if lines else ""

    def _draw_pick(self, x: int, content_width: int, height: int) -> None:
        app = self.app
        app.put(4, x, "save something new. what is it?", app.style(app.COLOR_ACCENT, curses.A_BOLD))
        for index, entry_type in enumerate(TYPES):
            active = index == self.pick_index
            marker = "› " if active else "  "
            line = f"{marker}{index + 1}. {entry_type.label:<10} {entry_type.description}"
            attr = app.style(app.COLOR_SELECTED, curses.A_BOLD) if active else curses.A_NORMAL
            app.put(6 + index, x, line[:content_width], attr)

    def _draw_form(self, x: int, content_width: int, height: int) -> None:
        app = self.app
        verb = "edit" if self.form_entry is not None else "add"
        app.put(4, x, f"{verb} {self.form_type.label}", app.style(app.COLOR_ACCENT, curses.A_BOLD))
        label_width = 11
        available = max(1, content_width - label_width - 1)
        y = 6
        for index, form_field in enumerate(self.form_fields):
            active = index == self.form_index
            label = f"{form_field.label}:".ljust(label_width)
            app.put(y, x, label, curses.A_BOLD if active else curses.A_DIM)
            if active:
                shown, offset = self.form_input.view(available)
                app.put(y, x + label_width, shown, app.style(app.COLOR_SELECTED))
                try:
                    app.screen.move(y, x + label_width + offset)
                except curses.error:
                    pass
            else:
                value = self.form_values.get(form_field.key, "")
                app.put(y, x + label_width, value[:available], curses.A_NORMAL)
            y += 1
        hint = self.form_fields[self.form_index].hint
        if hint:
            app.put(y + 1, x, hint[:content_width], curses.A_DIM)
        if self.message:
            app.put(y + 3, x, self.message[:content_width], app.style(app.COLOR_SELECTED, curses.A_BOLD))
        elif self.form_type.multiline:
            app.put(y + 3, x, "the writer opens next for the text itself."[:content_width], curses.A_DIM)

    def _detail_lines(self, entry: Entry, width: int) -> list[str]:
        text = entry.content.replace("\t", "    ")
        if entry.type == "snippet":
            return [line[:width] for line in text.split("\n")]  # code isn't re-wrapped
        lines = wrap_text(text, width)
        if entry.type == "file" and entry.id in self.missing:
            lines += ["", "(this file is missing)"]
        return lines

    def _draw_detail(self, x: int, content_width: int, height: int) -> None:
        app = self.app
        entry = self.current()
        if entry is None:
            return
        title = entry.shown_title()
        app.put(4, x, title[:content_width], app.style(app.COLOR_ACCENT, curses.A_BOLD))

        saved = datetime.fromtimestamp(entry.created).strftime("%Y-%m-%d %H:%M") if entry.created else "unknown"
        meta = f"{entry.type} · saved {saved}"
        if entry.type == "snippet" and entry.language.strip():
            meta += f" · {resolve_language(entry.language)}"
        if entry.tags:
            meta += " · " + " ".join("#" + tag for tag in entry.tags)
        self._put_status(5, x, content_width, meta)

        if entry.description.strip():
            app.put(6, x, entry.description.strip()[:content_width], curses.A_NORMAL)
        app.put(7, x, "─" * min(content_width, max(10, len(title))), curses.A_DIM)

        lines = self._detail_lines(entry, content_width)
        rows = max(1, height - 11)  # y = 8 .. height - 4
        self.scroll = max(0, min(self.scroll, max(0, len(lines) - rows)))
        for offset, line in enumerate(lines[self.scroll : self.scroll + rows]):
            app.put(8 + offset, x, line, curses.A_NORMAL)
        if len(lines) > rows:
            position = f" {self.scroll + 1}-{min(len(lines), self.scroll + rows)}/{len(lines)} "
            if len(title) + len(position) + 2 <= content_width:
                app.put(4, x + content_width - len(position), position, curses.A_DIM)
