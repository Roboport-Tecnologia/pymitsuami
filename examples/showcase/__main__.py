"""Every example in one window, as mitsuami's Rust showcase has them.

    uv run python examples/showcase

The sidebar lists the examples, and the page chosen beside it is that
example's, from showcase/pages/. Every page scrolls when it's taller than
the window, and fills it when it's shorter. Leaving a page destroys it and
its state, as closing its window would: a page that set the app's menus or
language puts them back as it goes (its root's `destroyed`).
"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    # Run as a folder: its parent holds the package.
    sys.path.insert(0, str(Path(__file__).parent.parent))
    __package__ = "showcase"

import mitsuami as mi
from showcase.pages import EXAMPLES, SECTIONS


def showcase(start: str = "Button") -> mi.Window:
    sidebar = mi.Sidebar(
        sections=[
            mi.SidebarSection(title, [mi.SidebarItem(e.title) for e in examples])
            for title, examples in SECTIONS
        ],
    )
    # A page is at least as tall as the scroll view, so pages that fill
    # their window fill it, and scroll once they need more.
    scroll = mi.ScrollView(grow=1)
    host = mi.Column(grow=1, min_height=0)
    host.add(scroll)
    window = mi.Window(
        "mitsuami showcase",
        host,
        size=(1080, 640),
    )
    window.add(sidebar)

    def show(index: int) -> None:
        scroll.clear()
        body = mi.Column(EXAMPLES[index].build())
        body.min_height = scroll.frame.height
        scroll.add(body)

    @scroll.size_changed.connect
    def fill(size: mi.Size) -> None:
        for body in scroll.content.children:
            if isinstance(body, mi.Column):
                body.min_height = size.height

    sidebar.selection_changed.connect(show)
    first = next(i for i, e in enumerate(EXAMPLES) if e.title == start)
    sidebar.selected = first
    show(first)
    return window


def main() -> None:
    start = sys.argv[1] if len(sys.argv) > 1 else "Button"
    mi.run(
        "br.com.roboport.mitsuami.Showcase",
        "mitsuami showcase",
        lambda: showcase(start),
        # The pages' platform options are native tweaks; the GPU surface
        # page renders to its surface's native handles.
        extensions=[*mi.native_extensions(), *mi.surface_extensions()],
    )


if __name__ == "__main__":
    main()
