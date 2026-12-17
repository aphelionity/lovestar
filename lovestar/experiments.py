from __future__ import annotations

import curses


class Experiments:
    name = "experiments"
    description = "things that don't need a purpose"

    def __init__(self, app) -> None:
        self.app = app

    def on_enter(self) -> None:
        pass

    def handle_key(self, key: int) -> bool:
        return False

    def draw(self, x: int, content_width: int, height: int) -> None:
        app = self.app
        rows = [
            (5, self.name, app.style(app.COLOR_ACCENT, curses.A_BOLD)),
            (6, "─" * min(content_width, len(self.name)), curses.A_DIM),
            (8, self.description, curses.A_DIM),
            (11, "this space is ready for the next part of lovestar.", curses.A_NORMAL),
            (13, "for now, this is a navigation placeholder.", curses.A_DIM),
            (15, "press h to return home.", app.style(app.COLOR_ACCENT, curses.A_DIM)),
        ]
        for y, text, attr in rows:
            if y <= height - 4:
                app.put(y, x, text[:content_width], attr)
