from __future__ import annotations

import curses
import sys
import termios
from pathlib import Path

from .archive import Archive
from .experiments import Experiments
from .home import Home
from .notes import Notes, NOTES_DIR
from .projects import Projects
from .settings import Settings
from .tools import Tools

APP_NAME = "lovestar"
VERSION = "0.1.1"

COLOR_ACCENT = 1
COLOR_SELECTED = 2

HINT = "↑/↓ move  enter open  h home  q quit"

LOGO_PATH = Path(__file__).with_name("logo.txt")


def read_logo() -> list[str]:
    try:
        lines = LOGO_PATH.read_text(encoding="utf-8").rstrip("\n").splitlines()
    except OSError:
        return ["lovestar"]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines or ["lovestar"]


class Lovestar:
    APP_NAME = APP_NAME
    VERSION = VERSION
    COLOR_ACCENT = COLOR_ACCENT
    COLOR_SELECTED = COLOR_SELECTED
    notes_dir = NOTES_DIR

    def __init__(self, screen: curses.window) -> None:
        self.screen = screen
        self.selected = 0
        self.current = "home"
        self.current_index = 0
        self.running = True
        self.has_colors = False
        self.logo = read_logo()
        self.modules = [
            Home(self),
            Notes(self),
            Archive(self),
            Projects(self),
            Tools(self),
            Experiments(self),
            Settings(self),
        ]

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

        with self._suspend_flow_control():
            while self.running:
                self.draw()
                key = self.screen.getch()
                self.handle_key(key)

    @staticmethod
    def _suspend_flow_control():
        # Disable terminal XON/XOFF so Ctrl+S/Ctrl+Q reach the app instead of
        # freezing/unfreezing terminal output.
        class _FlowControlGuard:
            def __init__(self) -> None:
                self.fd = None
                self.original = None

            def __enter__(self):
                try:
                    if not sys.stdin.isatty():
                        return self
                    self.fd = sys.stdin.fileno()
                    self.original = termios.tcgetattr(self.fd)
                    attrs = termios.tcgetattr(self.fd)
                    attrs[0] &= ~(termios.IXON | termios.IXOFF | termios.IXANY)
                    attrs[6][termios.VSTART] = 0
                    attrs[6][termios.VSTOP] = 0
                    termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
                except (OSError, termios.error, AttributeError):
                    self.fd = None
                    self.original = None
                return self

            def __exit__(self, exc_type, exc, tb):
                if self.fd is not None and self.original is not None:
                    try:
                        termios.tcsetattr(self.fd, termios.TCSANOW, self.original)
                    except (OSError, termios.error):
                        pass
                return False

        return _FlowControlGuard()

    def handle_key(self, key: int) -> None:
        module = self.modules[self.current_index]
        capturing = getattr(module, "capturing_input", False)
        if capturing:
            module.handle_key(key)
            return

        if key in (ord("q"), 27):
            self.running = False
            return

        if module.handle_key(key):
            return

        if key in (ord("h"),):
            self.open_module(0)
        elif key in (curses.KEY_UP, ord("k")):
            self.selected = (self.selected - 1) % len(self.modules)
        elif key in (curses.KEY_DOWN, ord("j")):
            self.selected = (self.selected + 1) % len(self.modules)
        elif key in (curses.KEY_HOME,):
            self.selected = 0
        elif key in (curses.KEY_END,):
            self.selected = len(self.modules) - 1
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")):
            self.open_module(self.selected)
        elif ord("1") <= key <= ord(str(len(self.modules))):
            self.open_module(key - ord("1"))

    def open_module(self, index: int) -> None:
        self.selected = index
        self.current_index = index
        self.current = self.modules[index].name
        self.modules[index].on_enter()

    def draw(self) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()

        if height < 18 or width < 58:
            try:
                curses.curs_set(0)
            except curses.error:
                pass
            self.centered(1, "lovestar needs a slightly larger terminal.", width)
            self.centered(3, f"current size: {width}x{height}  |  suggested: 58x18", width)
            self.centered(5, "press q to quit", width)
            self.screen.refresh()
            return

        self.draw_header(width)
        self.draw_sidebar(height)
        self.draw_footer(height, width)
        self.draw_content(height, width)
        self._set_cursor(getattr(self.modules[self.current_index], "capturing_input", False))
        self.screen.refresh()

    def draw_header(self, width: int) -> None:
        self.put(0, 2, APP_NAME, self.style(COLOR_ACCENT, curses.A_BOLD))
        self.put(0, width - len(VERSION) - 2, VERSION, curses.A_DIM)
        self.put(1, 2, "a little environment of your own.", curses.A_DIM)
        self.put(2, 1, "─" * (width - 2), self.style(COLOR_ACCENT, curses.A_DIM))

    def draw_sidebar(self, height: int) -> None:
        self.put(4, 2, "modules", self.style(COLOR_ACCENT, curses.A_BOLD))
        for index, module in enumerate(self.modules):
            y = 6 + index
            if y >= height - 3:
                break
            marker = "›" if index == self.selected else " "
            attr = curses.A_REVERSE if index == self.selected else curses.A_NORMAL
            label = f" {marker} {index + 1}. {module.name} "
            self.put(y, 2, label[:18].ljust(18), attr)
        self.put(5 + len(self.modules) + 1, 2, "↑/↓ or j/k", curses.A_DIM)
        self.put(5 + len(self.modules) + 2, 2, "enter to open", curses.A_DIM)

    def draw_content(self, height: int, width: int) -> None:
        x0, x1 = 22, width - 2
        if x1 - x0 < 24:
            return

        module = self.modules[self.current_index]
        title = getattr(module, "panel_title", lambda: module.name)()
        self.draw_panel(x0, 3, x1, height - 3, title)
        module.draw(x0 + 2, x1 - x0 - 2, height)

    def draw_panel(self, x0: int, y0: int, x1: int, y1: int, title: str) -> None:
        attr = self.style(COLOR_ACCENT, curses.A_DIM)
        inner = max(0, x1 - x0 - 1)
        label = f"─ {title} "
        self.put(y0, x0, "╭" + (label + "─" * inner)[:inner] + "╮", attr)
        self.put(y1, x0, "╰" + "─" * inner + "╯", attr)
        for y in range(y0 + 1, y1):
            self.put(y, x0, "│", attr)
            self.put(y, x1, "│", attr)

    def draw_footer(self, height: int, width: int) -> None:
        y = height - 2
        self.put(y, 1, "─" * (width - 2), self.style(COLOR_ACCENT, curses.A_DIM))
        status = f" {self.current} "
        self.put(height - 1, 2, status, self.style(COLOR_ACCENT, curses.A_BOLD))
        hint = getattr(self.modules[self.current_index], "footer_hint", HINT)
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

    def _set_cursor(self, visible: bool) -> None:
        for mode in ((2 if visible else 0), (1 if visible else 0)):
            try:
                curses.curs_set(mode)
                return
            except curses.error:
                continue

    def style(self, pair: int, *attrs: int) -> int:
        result = curses.color_pair(pair) if self.has_colors else curses.A_NORMAL
        for attr in attrs:
            result |= attr
        return result


def main() -> None:
    curses.wrapper(lambda screen: Lovestar(screen).run())


if __name__ == "__main__":
    main()
