from __future__ import annotations

import random
import textwrap

import curses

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
    "lovestar is free and open-source, forever. <3",
]


class Home:
    name = "home"
    description = "your starting point"

    def __init__(self, app) -> None:
        self.app = app
        self.tip = random.choice(TIPS)

    def on_enter(self) -> None:
        self.tip = random.choice(TIPS)

    def handle_key(self, key: int) -> bool:
        return False

    def draw(self, x: int, content_width: int, height: int) -> None:
        app = self.app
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
            accent = app.style(app.COLOR_ACCENT, curses.A_BOLD)
            if logo and app.logo and max(len(line) for line in app.logo) <= content_width:
                logo_width = max(len(line) for line in app.logo)
                pad = " " * max(0, (content_width - logo_width) // 2)
                lines.extend((pad + line, accent) for line in app.logo)
            else:
                lines.append((app.center(f"✦ {app.APP_NAME} ✦", content_width), accent))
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
                if index == app.selected:
                    label = "›" + label[1:]
                    attr = app.style(app.COLOR_SELECTED, curses.A_BOLD)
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
            app.put(start + offset, x, text[:content_width], attr)
