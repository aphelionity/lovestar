# lovestar

*a personal terminal environment.*

---

<img width="941" height="508" alt="lovestar home screen" src="https://github.com/user-attachments/assets/5f4f8ae6-68cf-45ff-981a-489b9f021064" />

lovestar is a small TUI (terminal UI) workspace built with Python and `curses`. it’s meant to feel like a calm, minimal home for simple personal tools, experiments, and more.

rather than being a single-purpose app, lovestar is a set of modules behind one shell: a home screen, a notes module, an archive, a built-in editor, and a handful of placeholders waiting for ideas. it works entirely offline, keeps your notes and archive as plain files on your computer, and uses your terminal’s own colors instead of forcing a theme.

> STATUS: early work in progress (v0.1.3-alpha). the home screen, notes module, writer, and archive are functional; everything else is a navigation placeholder for now.

## features

<img width="941" height="508" alt="lovestar text editor, showing syntax highlighting" src="https://github.com/user-attachments/assets/fbb57b83-391a-4c50-8f8d-735f19205bb7" />

- **home screen** — an ASCII logo, a “get started” list, and a rotating tip picked from a small collection each time you visit. the layout adapts to narrow terminals.
- **notes module**
  - browse saved notes (newest first), with title, preview, and last-modified time.
  - any UTF-8 text file in the notes directory shows up, whatever its extension; hidden files (names starting with `.`) are skipped.
  - the first non-empty line becomes the title (otherwise it falls back to the filename), and the second non-empty line becomes the preview.
  - create new notes and edit existing notes in a built-in terminal editor.
  - delete notes from the list, with a confirmation step.
- **archive module**
  - save links, file paths, snippets, references, and other bits for later.
  - entries live in a single `archive.json` next to your notes and are written atomically, so a crash can't leave a half-written archive.
  - filter the list by type, view entry details, and delete entries with confirmation.
  - open links and files with your system opener (`xdg-open`/`open`), and copy an entry's content to the terminal clipboard via OSC 52.
  - snippets and references are written in the writer; snippets can be tagged with a language for syntax highlighting.
  - file entries show when their target is missing, and a broken or newer `archive.json` is opened read-only instead of being overwritten.
- **built-in editor (the writer)**
  - plain-text editing with line numbers, a status line, and a visible cursor position.
  - cursor movement, scrolling, and multi-line selection and editing.
  - save to any path, with a default notes directory for quick saves; missing parent directories are created automatically.
  - basic syntax highlighting: keywords, strings, comments, and numbers, plus markdown headings/emphasis and C-style preprocessor lines.
  - language detection by extension (`.txt`, `.md`/`.markdown`, `.py`, `.rs`, `.lua`, `.c`/`.h`, `.cpp`/`.cc`/`.cxx`/`.hpp`/`.hh`, `.json`, `.toml`, `.js`, `.ts`); anything else is treated as plain text.
  - undo/redo (up to 200 states), copy/cut/paste with an internal clipboard, a marker-based selection helper, and a small command palette.
  - handles non-ASCII text, tabs, and wide characters; `~` is expanded in paths.
- **module shell** — seven numbered modules, keyboard navigation, a sidebar, a titled content panel, and a contextual hint line.
- **no third-party dependencies** — uses the Python standard library only, and works offline.

planned modules (placeholders for now): *projects, tools, experiments, settings.* they are reachable and show a name and one-line description, but no functionality yet.

## platform support

- **Linux:** supported.
- **Windows / macOS:** not supported for now. there are no plans to support them at this time, though this may change later.

lovestar relies on `curses` and is developed with Linux terminals in mind; other platforms would need changes to input handling and terminal setup before they’re worth supporting.

## requirements

- Python 3.10+
- Linux
- a terminal with `curses` support and UTF-8 handling
- at least 58 columns by 18 rows. smaller windows show a size warning with the current and suggested size instead of the interface.

no external packages are needed. if your terminal supports colors, lovestar uses them; otherwise it falls back to attributes such as bold and dim.

## run

from the project directory:

```bash
python -m lovestar.main
```

if you installed the project (see [install](#install)), you can also just run:

```bash
lovestar
```

with a virtual environment, activate it first (`source .venv/bin/activate`); a `pipx` install works from any directory.

## usage

### global navigation

- `up` / `down` or `j` / `k`: move through the module list
- `home` / `end`: jump to the first / last module
- `enter` / `space`: open the selected module
- `1`–`7`: jump directly to a module (numbers match the sidebar)
- `h`: go home
- `q` / `esc` / `ctrl+c`: quit (from the main menu)

when a module is capturing input (the editor, a form, or a delete confirmation), keys go to that module first; global shortcuts wait until you leave it. non-ASCII text is passed to the active module as text, so it can be typed into the editor. `ctrl+c` is delivered to the app instead of killing it.
- `esc` is handled quickly (no long escape-key delay).

### notes

- `up` / `down` or `j` / `k`: move through notes; `home` / `end` jump to the first / last
- `enter`: open the selected note in the editor
- `n`: create a new note
- `delete`: delete the selected note (press `y` to confirm, any other key cancels)
- `h`: go home
- `q` / `esc`: quit

notes are stored as plain files in:

```text
~/.local/share/lovestar/notes
```

(`$XDG_DATA_HOME/lovestar/notes` is used if `XDG_DATA_HOME` is set.)

the directory is created automatically if it doesn’t exist. files are read as UTF-8 and sorted by modification time, newest first. a note’s title comes from its first non-empty line, with the second non-empty line used as the preview; when a note is empty, the title falls back to the filename. unreadable files are skipped, and names starting with `.` are ignored.

### archive

- `up` / `down` or `j` / `k`: move through entries; `home` / `end` jump to the first / last
- `a`: add a new entry (pick a type, fill in the fields)
- `enter` / `space`: view entry details (`enter` opens a link directly)
- `o`: open a link or file with your system opener
- `c`: copy the entry's content to the terminal clipboard
- `e`: edit an entry
- `delete`: delete the selected entry (press `y` to confirm, any other key cancels)
- `f`: cycle the type filter (all, link, snippet, reference, file, other)
- `h`: go home (from the list)
- `q` / `esc`: back / quit

entry types are **link**, **snippet**, **reference**, **file**, and **other**. links and files ask for a single value up front (URLs get `https://` added if you leave it out, and file paths expand `~`). snippets and references open in the writer for their content; snippets can also take a language name for highlighting.

entries are stored in one file:

```text
~/.local/share/lovestar/archive.json
```

(next to the notes directory; `$XDG_DATA_HOME/lovestar/archive.json` is used if `XDG_DATA_HOME` is set.) the file is written atomically. if it can't be read or was made by a newer lovestar, the archive opens read-only so nothing gets overwritten.

### editor (the writer)

the editor shows the filename and detected language at the top, line numbers in the left gutter, and a status line at the bottom. unsaved changes are marked with `*`.

- type to edit; non-ASCII text works too
- arrow keys: move cursor
- `home` / `end`: start/end of line
- `page up` / `page down`: scroll (10 lines at a time)
- `backspace` / `delete`: delete text
- `tab`: insert 4 spaces
- `enter`: insert a new line
- `ctrl+s`: save (if the note is new, you’ll be prompted for a filename/path)
- `ctrl+q`: quit the editor (asks first if there are unsaved changes)
- `ctrl+e`: open command palette
- `ctrl+z`: undo
- `ctrl+y`: redo
- `ctrl+a`: select all
- `ctrl+c` / `ctrl+x` / `ctrl+v`: copy / cut / paste (internal clipboard — not your system clipboard)
- `ctrl+o`: set selection marker
- `ctrl+p`: select from marker to cursor

selection is anchored between two positions, so copying and cutting work across lines, and the marker is handy for selecting a larger block. undo history is capped at 200 states. tabs and wide characters are positioned by screen column, and long lines scroll horizontally.

when saving a new note, entering just a filename saves it in the default notes directory (`~/.local/share/lovestar/notes`). you can also enter a full or relative path to save somewhere else; `~` is expanded and missing parent directories are created.

if you quit with unsaved changes, the editor asks first: `y` discards, `s` saves (and quits), `n` or `esc` cancels.

#### command palette (`ctrl+e`)

type a command, then press `enter` (`esc` to cancel):

- `s` — save
- `sq` — save and quit
- `q` — quit without saving
- `c` — copy selection
- `x` — cut selection
- `v` — paste

most of these also have direct shortcuts (`ctrl+s`, `ctrl+q`, `ctrl+c`, `ctrl+x`, `ctrl+v`). an unrecognized command just prints a message in the status line.

### placeholders

`projects`, `tools`, `experiments`, and `settings` are numbered and openable, but for now they only show a short description and a note that the space is ready for the next part of lovestar. press `h` to return home.

## display and terminal behavior

the shell draws a header with the app name and version, a sidebar of modules, a bordered content panel, and a footer showing the current module plus a context-sensitive hint. below 58x18, it shows a centered size warning instead.

color is optional: cyan marks accents, the sidebar shows the selected module in reverse video, and yellow highlights the active note or home shortcut. the editor uses magenta keywords, green strings, blue comments, and yellow numbers. without color support, the same information is conveyed with bold, dim, and reverse-video attributes.

input is read with `curses` in raw mode and `get_wch()`, which is why control keys reach the app as ordinary keys and non-ASCII text can be typed into the editor. the screen is redrawn after each key. when you copy from the archive, lovestar asks your terminal to set the system clipboard (OSC 52); support depends on the terminal.

## install

the package is named `lovestar-tui` and provides a `lovestar` command, but it isn’t published anywhere yet, so you install it from a local checkout.

first, clone the repo and enter it:

```bash
git clone https://github.com/citrinITIS/lovestar.git
cd lovestar
```

on Arch (and other PEP 668 distros), the system Python is externally managed, so a bare `pip install -e .` fails with an `externally-managed-environment` error. pick one of the options below instead.

### for users (pipx)

`pipx` gives the app its own environment and puts `lovestar` on your path without touching system packages:

```bash
sudo pacman -S python-pipx
pipx install .
```

then run `lovestar` from anywhere. to update later, pull the latest changes and reinstall:

```bash
git pull
pipx install --force .
```

### for development (virtual environment)

an editable install inside a venv picks up source changes immediately:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

run `lovestar` (or `python -m lovestar.main`) while the venv is active, and leave it with `deactivate`.

## development

planned work is tracked in [`TODO.md`](TODO.md), including persistent settings, note search and tags, system clipboard support, find and replace, autosave, and filling in the placeholder modules. past changes and release notes are in [`CHANGELOG.md`](CHANGELOG.md).

## project layout

```text
lovestar/
  README.md            # this file
  CHANGELOG.md         # development history and release notes
  TODO.md              # planned work, grouped by module
  LICENSE              # MIT license
  pyproject.toml       # package metadata, Python version, lovestar command
  .gitignore           # ignores __pycache__/
  lovestar/
    __init__.py        # version string (0.1.3a)
    main.py            # app shell, navigation, rendering, key handling
    home.py            # home screen: logo, shortcuts, rotating tips
    notes.py           # notes list, loading, and delete confirmation
    editor.py          # the writer: editing, highlighting, commands
    archive.py         # archive: saved links, snippets, references, files
    projects.py        # placeholder module
    tools.py           # placeholder module
    experiments.py     # placeholder module
    settings.py        # placeholder module
    logo.txt           # ASCII logo shown on the home screen
  tests/
    test_archive.py    # automated tests for the archive
```

## license

MIT. copyright (c) 2026 citrine. see [`LICENSE`](LICENSE) for details.
