# lovestar

*a personal terminal environment.*

---

lovestar is a small TUI (terminal UI) workspace built with Python and `curses`. it’s meant to feel like a calm, minimal home for simple personal tools, experiments, and more.

> STATUS: early work in progress (v0.1.2a2). only the home screen and notes module are functional right now.

## features

- **home menu** — a simple start screen with module navigation and a rotating tip.
- **notes module**
  - browse saved notes (newest first), with title, preview, and last-modified time.
  - create new notes and edit existing notes in a built-in terminal editor.
  - delete notes from the list (with confirmation).
- **built-in note editor**
  - plain-text editing with cursor movement, scrolling, and selection.
  - save to any path, with a default notes directory for quick saves.
  - basic syntax highlighting by file extension (`.txt`, `.md`, `.py`, `.rs`, `.lua`, `.c`/`.cpp`/`.h`/`.hpp`, `.json`, `.toml`, `.js`, `.ts`).
  - undo/redo, copy/cut/paste, and a small command palette.
- **no third-party dependencies** — uses the Python standard library.

planned modules (placeholders for now): *archive, projects, tools, experiments, settings.*

## platform support

- **Linux:** supported.
- **Windows / macOS:** not supported for now. there are no plans to support them at this time, though this may change later.

## requirements

- Python 3.10+
- a terminal with `curses` support (Linux)

## run

from the project directory:

```bash
python -m lovestar.main
```

## usage

### global navigation

- `up` / `down` or `j` / `k`: move through the module list
- `enter` / `space`: open the selected module
- `1`–`7`: jump to a module
- `h`: go home
- `q` / `esc` / `ctrl+c`: quit (from the main menu)

### notes

- `up` / `down` or `j` / `k`: move through notes
- `enter`: open the selected note in the editor
- `n`: create a new note
- `delete`: delete the selected note (press `y` to confirm)
- `h`: go home
- `q` / `esc`: quit

notes are stored as plain files in:

```text
~/.local/share/lovestar/notes
```

(`$XDG_DATA_HOME/lovestar/notes` is used if `XDG_DATA_HOME` is set.)

### editor

the editor shows the filename and detected language at the top. unsaved changes are marked with `*`.

- type to edit
- arrow keys: move cursor
- `home` / `end`: start/end of line
- `page up` / `page down`: scroll
- `backspace` / `delete`: delete text
- `tab`: insert 4 spaces
- `ctrl+s`: save (if the note is new, you’ll be prompted for a filename/path)
- `ctrl+q`: quit the editor (asks first if there are unsaved changes)
- `ctrl+e`: open command palette
- `ctrl+z`: undo
- `ctrl+y`: redo
- `ctrl+a`: select all
- `ctrl+c` / `Ctrl+X` / `Ctrl+V`: copy / cut / paste
- `ctrl+o`: set selection marker
- `ctrl+p`: select from marker to cursor

#### command palette (`ctrl+e`)

type a command, then press `enter` (`esc` to cancel):

- `s` — save
- `sq` — save and quit
- `q` — quit without saving
- `c` — copy selection
- `x` — cut selection
- `v` — paste

when saving a new note, entering just a filename saves it in the default notes directory (`~/.local/share/lovestar/notes`). you can also enter a full or relative path to save somewhere else.

## install

install instructions will be added later.

## project layout

```text
lovestar/
  main.py        # app shell, navigation, rendering
  home.py        # home screen
  notes.py       # notes list + note loading
  editor.py      # text editor
  archive.py     # placeholder module
  projects.py    # placeholder module
  tools.py       # placeholder module
  experiments.py # placeholder module
  settings.py    # placeholder module
  logo.txt       # home screen logo
```

## license

MIT. copyright (c) 2026 citrine. see [`LICENSE`](LICENSE) for details.
