"""Writes the Pythonic layer's generated half: enums, a class per node
kind with that kind's properties and events, and every node's layout.

What a class has comes from the registry's facts: a property's kinds and
default, an event's kinds and what turns it on (enabledby), the property
it reports (reports), the kinds a call takes (kinds on its node
parameter), MimiLayoutInfo's masks and defaults. What the registry can't
say, how a name reads in Python, is the vocabulary below. Hand-written code
(src/mitsuami/_core.py, _classes.py…) goes only where those facts put it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from functools import cached_property

from .cffi_writer import HEADER_NOTE
from .registry import (
    EnumGroup,
    EnumValue,
    Registry,
    RegistryError,
    Struct,
    Variable,
    extension_tag,
)

# ── Vocabulary ──────────────────────────────────────────────────────────────

# The tag of mitsuami's own extensions, Roboport's: their names here drop
# it, as the core's have none (`MimiFileDragROP` is `FileDrag`). Another
# author's keep their tag, so two authors' names can't meet.
HOME_TAG = "ROP"

# Class names that differ from the kind's: `List` is typing's.
KIND_NAMES = {
    "LIST": "ListView",
    "TABLE": "TableView",
    "TREE": "TreeView",
    "DRAWN": "DrawnView",
}

# Property names that differ from the property's, by family and name: two
# families' names that meet on one kind. On a class, a property or event
# that starts with the kind's own word drops it (a button's BUTTON_ROLE is
# its `role`), and the kind's own text (`text=` on the kind) is `text` where
# it's a label or a field's value (KIND_TEXT).
PROPERTY_NAMES = {
    "COLOR.TEXT": "text_color",
    "COLOR.COLOR_WELL": "color",
    # As ScrollView's constructor names it.
    "ENUM.SCROLL_AXES": "axes",
}

# A kind's own text (the property its create info's text sets) that's
# named `text` on its class: a button's label, a field's value. A title,
# an icon's name and a file keep theirs.
KIND_TEXT = {"MIMI_TEXT_PROPERTY_LABEL", "MIMI_TEXT_PROPERTY_VALUE"}

# Events hand-written code handles, which need more than a signal: a node's
# end, menus built as they open, and rows.
HAND_WRITTEN_EVENTS = {
    "MimiEventDataNodeDestroyed",
    "MimiEventDataMenuOpening",
    "MimiEventDataRowSelectionChanged",
    "MimiEventDataRowActivated",
    "MimiEventDataRowsMoved",
    "MimiEventDataTreeRowExpandedChanged",
    "MimiEventDataTableSortChanged",
}

# Event names that differ from the event's.
EVENT_NAMES = {
    "MimiEventDataNodeResized": "size_changed",
    "MimiEventDataDrawnAction": "accessibility_action",
    "MimiEventDataDrawnPointer": "pointer",
}

# C structs passed whole, and their Python classes (src/mitsuami/_values.py).
VALUE_CLASSES = {
    "MimiOffset2Df": "Point",
    "MimiExtent2Df": "Size",
    "MimiRect2Df": "Rect",
    "MimiColor": "Color",
    "MimiSurfaceSize": "SurfaceSize",
}

# Enums the API keeps to itself: the property enums, which its properties
# replace, the structure types and the node kinds, which its classes do.
PRIVATE_ENUM_SUFFIXES = ("Property",)
PRIVATE_ENUMS = {"MimiStructureType", "MimiNodeKind"}

FAMILIES = {
    # family: (enum, Python type, setter)
    "TEXT": ("MimiTextProperty", "str", "_set_text"),
    "BOOL": ("MimiBoolProperty", "bool", "_set_bool"),
    "NUMBER": ("MimiNumberProperty", "float", "_set_number"),
    "ENUM": ("MimiEnumProperty", "", "_set_enum"),
    "COLOR": ("MimiColorProperty", "Color", "_set_color"),
    "STRINGS": ("MimiStringsProperty", "tuple[str, ...]", "_set_strings"),
    "INDEX": ("MimiIndexProperty", "int", "_set_index"),
}

# Hand-written members whose classes are the registry's: each goes on the
# classes of the kinds its call takes (kinds= on its node parameter), so a
# member is only where the library would take the call. What they do is
# src/mitsuami/_features.py's (`features`) or the core's.
FEATURES: dict[str, list[str]] = {
    "mimiAppendChildren": [
        "def add(self, *children: Node) -> None:",
        '    """Adds nodes last in this one, from wherever they were."""',
        "    self._add_children(children)",
        "",
        "def __iter__(self) -> Iterator[NodeCore]:",
        "    return self._iter_children()",
    ],
    "mimiSetChildren": [
        "def set_children(self, *children: Node) -> None:",
        '    """Gives it exactly these children, in order, from wherever they',
        "    were. Those it had that aren't among them are kept in no tree, as",
        '    `detach()` keeps them."""',
        "    self._set_children(children)",
        "",
        "def clear(self) -> None:",
        '    """Destroys every child."""',
        "    self._clear_children()",
    ],
    "mimiInsertChild": [
        "def insert(self, index: int, child: Node) -> None:",
        '    """Puts a node at `index` among this one\'s children."""',
        "    self._insert_child(index, child)",
    ],
    "mimiGetNodeFrame": [
        "@property",
        "def frame(self) -> Rect:",
        '    """Where it was laid out, in points from its parent\'s top left (in',
        "    a scroll view, its content's; in a tab view, its page's), as of the",
        '    last layout. `visible_rect` says where it shows in its window."""',
        "    return features.frame(self)",
    ],
    "mimiGetVisibleRect": [
        "@property",
        "def visible_rect(self) -> Rect:",
        '    """The part of it that shows, in its window\'s coordinates: empty',
        '    if none of it does, as on a tab view\'s page not chosen."""',
        "    return features.visible_rect(self)",
    ],
    "mimiSetNodeDebugName": [
        "@property",
        "def debug_name(self) -> str | None:",
        '    """A name for the library\'s messages, which then say which node."""',
        '    return cast("str | None", self._values.get("debug_name"))',
        "",
        "@debug_name.setter",
        "def debug_name(self, value: str | None) -> None:",
        "    features.set_debug_name(self, value)",
    ],
    "mimiSetA11yRole": [
        "@property",
        "def a11y_role(self) -> A11yRole:",
        '    """What it is to assistive technology, for a control made of others."""',
        "    return features.get_a11y_role(self)",
        "",
        "@a11y_role.setter",
        "def a11y_role(self, value: A11yRole) -> None:",
        "    features.set_a11y_role(self, value)",
    ],
    "mimiSetA11yLabelledBy": [
        "@property",
        "def labelled_by(self) -> NodeCore | None:",
        '    """The node whose text names this one to assistive technology."""',
        "    return features.get_labelled_by(self)",
        "",
        "@labelled_by.setter",
        "def labelled_by(self, value: NodeCore | None) -> None:",
        "    features.set_labelled_by(self, value)",
    ],
    "mimiSetTabIndex": [
        "@property",
        "def tab_index(self) -> int:",
        '    """Its place ahead in the Tab order, lowest first; -1: in tree order."""',
        '    return cast("int", self._values.get("tab_index", -1))',
        "",
        "@tab_index.setter",
        "def tab_index(self, value: int) -> None:",
        "    features.set_tab_index(self, value)",
    ],
    "mimiDetachNode": [
        "def detach(self) -> None:",
        '    """Takes it out of its parent, and keeps it in no tree: to put it',
        "    somewhere else later (`add`, `insert`). It's destroyed only when",
        '    `destroy()` says, or with the app."""',
        "    self._detach()",
    ],
    "mimiAcquireSurface": [
        "def acquire(self) -> surface.NativeSurface:",
        '    """Its native surface, once it\'s ready (its `ready` signal), for a',
        "    renderer of the app's choice: its platform, its handles, its size.",
        "    Release it (or use it as a `with` block) once what was made on it",
        "    is gone. Its platform's surface extension must be enabled",
        '    (`mi.surface_extensions()`)."""',
        "    return surface.acquire(self)",
    ],
    "mimiSetTextCursor": [
        "def set_text_cursor(",
        "    self, rect: Rect | tuple[float, float, float, float] | None",
        ") -> None:",
        '    """Where its caret is, in points from its top left, so an input',
        "    method's candidates open by it; None: nowhere. For a surface that",
        '    takes text."""',
        "    surface.set_text_cursor(self, None if rect is None else Rect.of(rect))",
    ],
    "mimiFocusNode": [
        "def focus(self) -> None:",
        '    """Gives it the keyboard focus, at the end of the turn."""',
        "    features.focus(self)",
    ],
    "mimiSelectText": [
        "def select_text(self, start: int, end: int) -> None:",
        '    """Focuses a text field and selects its text from `start` to `end`,',
        '    in characters as people see them."""',
        "    features.select_text(self, start, end)",
    ],
    "mimiScrollIntoView": [
        "def scroll_into_view(self) -> None:",
        '    """Scrolls what holds it just enough to show it."""',
        "    features.scroll_into_view(self)",
    ],
    "mimiSetNumberRange": [
        "def set_range(self, minimum: float, maximum: float, step: float = 0) -> None:",
        '    """Its range, and its step (0: the platform\'s). Set it before its',
        '    value, which it clamps."""',
        "    features.set_range(self, minimum, maximum, step)",
        "",
        "@property",
        "def range(self) -> tuple[float, float, float]:",
        '    """Its least and most value and its step (0: the platform\'s). As a',
        "    constructor's keyword it's set first, as it clamps",
        '    `value`."""',
        "    return features.get_range(self)",
        "",
        "@range.setter",
        "def range(",
        "    self, value: tuple[float, float] | tuple[float, float, float]",
        ") -> None:",
        "    features.set_range(self, *value)",
    ],
    "mimiScrollTo": [
        "def scroll_to(self, offset: Point | tuple[float, float]) -> None:",
        '    """Scrolls to this offset of its content, in points."""',
        "    features.scroll_to(self, offset)",
    ],
    "mimiGetScrollOffset": [
        "@property",
        "def scroll_offset(self) -> Point:",
        '    """How far it\'s scrolled, in points."""',
        "    return features.scroll_offset(self)",
    ],
    "mimiGetFocusedNode": [
        "@property",
        "def focused_node(self) -> NodeCore | None:",
        '    """The control with keyboard focus in it, if any."""',
        "    return features.focused_node(self)",
    ],
    "mimiSetSuggestions": [
        "def set_suggestions(",
        "    self, suggestions: Sequence[str | tuple[str, str]]",
        ") -> None:",
        '    """What it suggests for its text: titles, each with a detail or not."""',
        "    features.set_suggestions(self, suggestions)",
        "",
        "@property",
        "def suggestions(self) -> tuple[str | tuple[str, str], ...]:",
        '    """What it suggests, as the library holds it: a title, or a title',
        '    and its detail."""',
        "    return features.get_suggestions(self)",
        "",
        "@suggestions.setter",
        "def suggestions(self, value: Sequence[str | tuple[str, str]]) -> None:",
        "    features.set_suggestions(self, value)",
    ],
    "mimiSetImagePixels": [
        "def set_pixels(",
        "    self,",
        "    width: int,",
        "    height: int,",
        "    rgba: bytes | bytearray | memoryview,",
        "    scale: float = 1,",
        "    row_pitch: int = 0,",
        ") -> None:",
        '    """Shows pixels: premultiplied RGBA, row by row, `scale` pixels to the',
        '    point. They\'re copied."""',
        "    features.set_pixels(self, width, height, rgba, scale, row_pitch)",
    ],
    "mimiSetCursorImage": [
        "def set_cursor_image(",
        "    self,",
        "    width: int,",
        "    height: int,",
        "    rgba: bytes | bytearray | memoryview,",
        "    hotspot: Point | tuple[float, float],",
        "    scale: float = 1,",
        ") -> None:",
        '    """Shows an image of the app\'s as the cursor over it: premultiplied',
        "    RGBA, row by row, `scale` pixels to the point; `hotspot` is the point",
        "    that points, in points from its top left. One of the platform's own",
        '    is `cursor`\'s."""',
        "    features.set_cursor_image(",
        "        self, width, height, rgba, Point.of(hotspot), scale",
        "    )",
    ],
    "mimiSetVectorIcon": [
        "def set_vector_icon(self, path_data: str, view_box: Rect) -> None:",
        '    """Shows SVG path data as its icon, in the text\'s colour; `view_box`',
        '    is the path\'s own box."""',
        "    features.set_vector_icon(self, path_data, view_box)",
    ],
    "mimiGetWindowSize": [
        "@property",
        "def content_size(self) -> Size:",
        '    """Its content\'s size, in points."""',
        "    return features.window_size(self)",
        "",
        "@content_size.setter",
        "def content_size(self, value: Size | tuple[float, float]) -> None:",
        "    features.set_window_size(self, value)",
    ],
    "mimiSetWindowMinSize": [
        "@property",
        "def min_size(self) -> Size | None:",
        '    """The least size the user can resize its content to."""',
        '    return cast("Size | None", self._values.get("min_size"))',
        "",
        "@min_size.setter",
        "def min_size(self, value: Size | tuple[float, float]) -> None:",
        "    features.set_window_min_size(self, value)",
    ],
    "mimiGetWindowFrame": [
        "@property",
        "def restored_frame(self) -> features.WindowFrame:",
        '    """Its frame to restore it to: keep it, and `restore_frame` later."""',
        "    return features.window_frame(self)",
    ],
    "mimiSetWindowFrame": [
        "def restore_frame(self, frame: features.WindowFrame) -> None:",
        '    """Puts it where a frame `restored_frame` gave says."""',
        "    features.restore_frame(self, frame)",
    ],
    "mimiSetKeys": [
        "@property",
        "def keys(self) -> tuple[Shortcut, ...]:",
        '    """The keys it takes while it or something in it has the focus and',
        '    the focused control doesn\'t use them: each pressed is `key_pressed`."""',
        "    return features.get_keys(self)",
        "",
        "@keys.setter",
        "def keys(self, value: Sequence[Shortcut]) -> None:",
        "    features.set_keys(self, value)",
        "",
        "@property",
        "def key_pressed(self) -> Signal[[Shortcut]]:",
        '    """One of `keys` was pressed."""',
        '    return cast("Signal[[Shortcut]]", self._signal("key_pressed"))',
    ],
    "mimiSetFileDrop": [
        "def accept_files(",
        "    self,",
        "    flags: FileDropFlags = FileDropFlags.ANY_FILE,",
        "    extensions: Sequence[str] = (),",
        ") -> None:",
        '    """Takes files dropped on it from the file manager: those with one of',
        "    `extensions` (without the dot), any file with `ANY_FILE`, folders with",
        '    `FOLDERS`. They come as `files_dropped`."""',
        "    features.accept_files(self, flags, extensions)",
        "",
        "def refuse_files(self) -> None:",
        '    """Stops taking dropped files."""',
        "    features.refuse_files(self)",
        "",
        "@property",
        "def files_dropped(self) -> Signal[[tuple[Path, ...]]]:",
        '    """Files were dropped on it: their paths."""',
        '    return cast("Signal[[tuple[Path, ...]]]", self._signal("files_dropped"))',
        "",
        "@property",
        "def file_drop_hover_changed(self) -> Signal[[bool]]:",
        '    """Files it takes are dragged over it, or left."""',
        '    return cast("Signal[[bool]]", self._signal("file_drop_hover_changed"))',
    ],
    "mimiSetMenu": [
        "def set_menu(",
        "    self,",
        "    entries: Sequence[MenuEntry],",
        "    target: MenuTarget = MenuTarget.CONTEXT_MENU,",
        ") -> None:",
        '    """Sets its context menu, or a button\'s menu (`BUTTON_MENU`): choosing',
        '    an item calls its action. No entries: none."""',
        "    menus.set_menu(self, entries, target)",
        "",
        "def build_menu(",
        "    self,",
        "    builder: Callable[[], Sequence[MenuEntry]] | None,",
        "    target: MenuTarget = MenuTarget.CONTEXT_MENU,",
        ") -> None:",
        '    """Has its menu built by `builder` each time it opens, for one that',
        '    depends on what\'s selected then; None stops it."""',
        "    menus.build_menu(self, builder, target)",
    ],
    "mimiSetDrawnSize": [
        "def set_natural_size(self, size: Size | tuple[float, float]) -> None:",
        '    """Changes its natural size, as what it shows changed."""',
        "    features.set_drawn_size(self, size)",
    ],
    "mimiRedraw": [
        "def redraw(self) -> None:",
        '    """Has it drawn again before the next frame, as what it shows changed."""',
        "    features.redraw(self)",
    ],
    "mimiSetSidebarSections": [
        "@property",
        "def sections(self) -> tuple[features.SidebarSection, ...]:",
        '    """Its items, in sections, in order. `selected_index` counts items',
        '    across sections."""',
        '    sections = self._values.get("sections", ())',
        '    return cast("tuple[features.SidebarSection, ...]", sections)',
        "",
        "@sections.setter",
        "def sections(self, value: Sequence[features.SidebarSection]) -> None:",
        "    features.set_sidebar_sections(self, value)",
    ],
    "mimiCaptureWindow": [
        "def capture(self, path: str | os.PathLike[str]) -> Request[None]:",
        '    """Captures its content as the platform draws it, offscreen, to a PNG',
        '    at `path`, for tests and tools."""',
        "    return requests.capture(self, path)",
    ],
    "mimiPresentWindow": [
        "def present(self) -> None:",
        '    """Brings it forward and makes it the active window."""',
        "    features.present(self)",
    ],
    "mimiCenterWindow": [
        "def center(self) -> None:",
        '    """Centres it on its screen."""',
        "    features.center(self)",
    ],
    "mimiSetWindowModal": [
        "def set_modal(",
        "    self, owner: NodeCore | None = None, modality: Modality = Modality.OWNER",
        ") -> None:",
        '    """Makes it modal, before it shows: blocking `owner`, or the app."""',
        "    features.set_modal(self, owner, modality)",
    ],
}

# The constructor keywords a call's members give, with what each takes: on
# the classes the call's members go on.
FEATURE_OPTIONS: dict[str, list[tuple[str, str]]] = {
    "mimiSetNodeDebugName": [("debug_name", "str | None")],
    "mimiSetA11yRole": [("a11y_role", "A11yRole")],
    "mimiSetA11yLabelledBy": [("labelled_by", "NodeCore | None")],
    "mimiSetTabIndex": [("tab_index", "int")],
    "mimiSetNumberRange": [
        ("range", "tuple[float, float] | tuple[float, float, float]")
    ],
    "mimiSetKeys": [("keys", "Sequence[Shortcut]")],
    "mimiSetSidebarSections": [("sections", "Sequence[features.SidebarSection]")],
    "mimiSetWindowMinSize": [("min_size", "Size | tuple[float, float]")],
}

INT_TYPES = {"int32_t", "uint32_t", "int64_t", "uint64_t", "uint8_t", "MimiRowKey"}

# ── Names ───────────────────────────────────────────────────────────────────


def snake(name: str) -> str:
    """`rowGap`, `RowGap`: `row_gap`."""
    name = re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name)
    return name.lower()


def without_kind_word(name: str, kinds: list[str]) -> str:
    """`button_style`, which every kind that takes it is a button of:
    `style`. A member's first words are dropped if every kind that has it
    ends with them, so it's named alike on each; `text_style`, which a text
    input has too, stays. Something must be left."""
    if not kinds or "all" in kinds:
        return name
    words = name.split("_")
    kind_words = [k.removeprefix("MIMI_NODE_KIND_").lower().split("_") for k in kinds]
    for n in range(len(words) - 1, 0, -1):
        if all(len(k) >= n and k[-n:] == words[:n] for k in kind_words):
            return "_".join(words[n:])
    return name


def pascal(upper: str) -> str:
    """`TOGGLE_BUTTON`: `ToggleButton`."""
    return "".join(part.capitalize() for part in upper.split("_"))


def enum_class(registry: Registry, c_name: str) -> str:
    """`MimiTextStyle`: `TextStyle`; `MimiFileDragROP`: `FileDrag`."""
    name = c_name.removeprefix("Mimi")
    extension = registry.type_extensions.get(c_name)
    if extension is not None and extension_tag(extension) == HOME_TAG:
        name = name.removesuffix(HOME_TAG)
    return name


def _upper_snake(c_name: str) -> str:
    return snake(c_name.removeprefix("Mimi")).upper()


def enum_prefix(group: EnumGroup) -> str:
    """The prefix its values share: `MIMI_TEXT_STYLE_` for MimiTextStyle."""
    names = [v.name for v in group.values]
    name = group.name
    tag = re.search(r"[A-Z]{2,}$", name.removeprefix("Mimi"))
    if tag:
        # An extension's enum: MimiNodeQueryKindROP's values end in _ROP,
        # and MimiScriptedTrayFlagBitsROP's are its FlagBits' with the tag.
        name = name.removesuffix(tag.group(0))
    if group.kind == "bitmask":
        name = name.removesuffix("FlagBits")
    expected = "MIMI_" + _upper_snake(name) + "_"
    if names and all(n.startswith(expected) for n in names):
        return expected
    common = names[0] if names else ""
    for n in names[1:]:
        while not n.startswith(common):
            common = common[:-1]
    return common[: common.rfind("_") + 1]


def member_name(group: EnumGroup, value_name: str) -> str:
    bare = value_name.removeprefix(enum_prefix(group))
    value = next(v for v in group.values if v.name == value_name)
    if value.extension is not None and extension_tag(value.extension) == HOME_TAG:
        bare = bare.removesuffix(f"_{HOME_TAG}")  # FileDrag.DROP, not DROP_ROP.
    if group.kind == "bitmask":
        bare = bare.removesuffix("_BIT")
    if bare[:1].isdigit():
        bare = "D" + bare
    return bare


# ── Model ───────────────────────────────────────────────────────────────────


@dataclass
class Kind:
    value: str  # MIMI_NODE_KIND_BUTTON
    cls: str  # Button, or _Window for a hand-written class
    create: str
    text: str | None  # The property its create info's text sets.
    comment: str


@dataclass
class Prop:
    family: str
    value: str  # MIMI_TEXT_PROPERTY_LABEL
    name: str  # label
    py_type: str  # What the getter gives.
    set_type: str  # What the setter takes.
    kinds: list[str]
    defaults: dict[str, str]  # kind (or "") to a Python expression
    path: bool
    comment: str
    enables: list[str] = field(default_factory=list)  # events it turns on


@dataclass
class Event:
    struct: Struct
    type_value: str  # MIMI_TYPE_EVENT_DATA_CLICKED
    kinds: list[str]
    enablers: list[str]  # properties that turn it on for other kinds
    fields: list[tuple[str, str, str]]  # name, Python type, reader expression
    reports: list[tuple[int, str]]  # the field's index and the property


def _doc(text: str, indent: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    text = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    lines = text.splitlines()
    if len(lines) == 1:
        return [f'{indent}"""{lines[0]}"""']
    out = [f'{indent}"""{lines[0]}']
    out.extend(f"{indent}{line}" if line else "" for line in lines[1:])
    out.append(f'{indent}"""')
    return out


class ApiWriter:
    def __init__(self, registry: Registry) -> None:
        self.r = registry
        if HOME_TAG not in registry.tags:
            raise RegistryError(f"no <tag name={HOME_TAG!r}> in the registry")
        self.kinds: list[Kind] = []
        self.props: list[Prop] = []
        self.events: list[Event] = []
        self.read_events: list[tuple[Struct, list[tuple[str, str, str]]]] = []
        self._read()

    # ── Documentation ───────────────────────────────────────────────────────

    def doc(self, text: str, indent: str) -> list[str]:
        """A docstring, the registry's C names in it as Python's."""
        return _doc(self.translate(text), indent)

    def translate(self, text: str) -> str:
        """`MimiButtonRole` is `ButtonRole`, `MIMI_BUTTON_ROLE_CANCEL`
        `ButtonRole.CANCEL`, a property's value its attribute, an event's
        structure type its signal. Others stay as they are."""
        names = self._python_names
        return re.sub(
            r"`([A-Za-z_]\w*)`",
            lambda m: f"`{names.get(m.group(1), m.group(1))}`",
            text,
        )

    @cached_property
    def _python_names(self) -> dict[str, str]:
        names: dict[str, str] = {}
        for group in self.public_enums():
            cls = self._group_class(group)
            names[group.name] = cls
            for v in group.values:
                names[v.name] = f"{cls}.{member_name(group, v.name)}"
        for bitmask, bits in self.r.bitmasks.items():
            if bits in names:
                names[bitmask] = enum_class(self.r, bitmask)
        for p in self.props:
            names[p.value] = p.name
        for e in self.events:
            names[e.type_value] = self.event_name(e, None)
        names.update(VALUE_CLASSES)
        names.update(
            {"MimiLength": "Length", "MimiEdges": "Edges", "MimiTrack": "Track"}
        )
        names.update(
            {"MIMI_TRUE": "True", "MIMI_FALSE": "False", "MIMI_NULL_HANDLE": "None"}
        )
        return names

    # ── Reading the registry ────────────────────────────────────────────────

    def public_enums(self) -> list[EnumGroup]:
        out = []
        for group in self.r.enums.values():
            if group.name in PRIVATE_ENUMS or group.name.endswith(
                PRIVATE_ENUM_SUFFIXES
            ):
                continue
            if group.kind == "bitmask" and not group.values:
                continue  # Flags with no bits yet ("Reserved: 0").
            out.append(group)
        return out

    def enum_type_class(self, c_type: str) -> str | None:
        """The Python class of an enum or bitmask type, if it's public."""
        if c_type in self.r.bitmasks:
            bits = self.r.bitmasks[c_type]
            group = self.r.enums.get(bits or "")
            if group is None or not group.values:
                return None
            return enum_class(self.r, c_type)
        group = self.r.enums.get(c_type)
        if group is None or group not in self.public_enums():
            return None
        return enum_class(self.r, c_type)

    def enum_member(self, c_enum: str, value: str) -> str:
        group = self.r.enums[c_enum]
        return f"{enum_class(self.r, c_enum)}.{member_name(group, value)}"

    def _read(self) -> None:
        for v in self.r.enums["MimiNodeKind"].values:
            create = v.attrs.get("create", "")
            if create == "extension":
                continue  # An extension's class makes it.
            bare = v.name.removeprefix("MIMI_NODE_KIND_")
            cls = KIND_NAMES.get(bare, pascal(bare))
            if create != "mimiCreateNode":
                cls = "_" + cls  # Its hand-written class makes it.
            self.kinds.append(Kind(v.name, cls, create, v.attrs.get("text"), v.comment))

        for family, (enum_name, py_type, _) in FAMILIES.items():
            for v in self.r.enums[enum_name].values:
                bare = v.name.removeprefix(f"MIMI_{family}_PROPERTY_")
                name = PROPERTY_NAMES.get(f"{family}.{bare}", bare.lower())
                path = v.attrs.get("path") == "true"
                if v.attrs.get("encoding") == "platform":
                    raise RegistryError(f"{v.name}: platform text isn't bound yet")
                t = py_type
                set_t = py_type
                if family == "ENUM":
                    t = set_t = enum_class(self.r, v.attrs["enum"])
                if family == "STRINGS":
                    set_t = "Sequence[str]"
                if path:
                    t, set_t = "Path", "str | os.PathLike[str]"
                defaults = {"": self._default(family, v.name, v.attrs)}
                for pair in v.attrs.get("defaults", "").split():
                    kind, value = pair.split("=", 1)
                    defaults[kind] = self._default(
                        family, v.name, {**v.attrs, "default": value}
                    )
                self.props.append(
                    Prop(
                        family,
                        v.name,
                        name,
                        t,
                        set_t,
                        v.attrs.get("kinds", "").split(","),
                        defaults,
                        path,
                        v.comment,
                    )
                )

        props = {p.value: p for p in self.props}
        for s in self.r.structs.values():
            if (
                s.attrs.get("parentstruct") == "MimiEventDataBaseHeader"
                and s.extension is None
                and "values" in s.members[0].attrs
            ):
                # The instance's own events: read by hand-written code.
                self.read_events.append((s, self._event_fields(s)[0]))
            if s.attrs.get("parentstruct") != "MimiEventDataNodeHeader":
                continue
            if s.extension is None:
                # Hand-written events are read the same way.
                self.read_events.append((s, self._event_fields(s)[0]))
            enabledby = [e for e in s.attrs.get("enabledby", "").split(",") if e]
            # A property that turns an event on is the event's: its handlers
            # set it, generated or hand-written.
            for e in enabledby:
                if e in props:
                    props[e].enables.append(s.name)
            if s.extension is not None or s.name in HAND_WRITTEN_EVENTS:
                continue
            if any(e.startswith("mimi") for e in enabledby):
                continue  # A call turns it on: hand-written with the call.
            fields, reports = self._event_fields(s)
            self.events.append(
                Event(
                    s,
                    s.members[0].attrs["values"],
                    [k for k in s.attrs.get("kinds", "").split(",") if k],
                    enabledby,
                    fields,
                    reports,
                )
            )

    def _default(self, family: str, name: str, attrs: dict[str, str]) -> str:
        """A property's value before any set, as Python: PLATFORM where the
        platform picks it."""
        value = attrs.get("default")
        if value is None:
            raise RegistryError(f"{name} has no default")
        if value == "platform":
            return "PLATFORM"
        if attrs.get("path") == "true":
            return f"Path({value!r})"
        if family == "TEXT":
            return repr(value)
        if family == "BOOL":
            return "True" if value == "MIMI_TRUE" else "False"
        if family == "NUMBER":
            return repr(float(value))
        if family == "INDEX":
            return repr(int(value))
        if family == "ENUM":
            return self.enum_member(attrs["enum"], value)
        if family == "STRINGS" and value == "":
            return "()"
        raise RegistryError(f"{name}: default={value!r}")

    def _event_fields(
        self, s: Struct
    ) -> tuple[list[tuple[str, str, str]], list[tuple[int, str]]]:
        # After the header it starts as: a node event's or an answer's.
        header = self.r.structs[s.attrs["parentstruct"]]
        own = s.members[len(header.members) :]
        counts = {
            m.attrs["len"]
            for m in own
            if m.attrs.get("len", "null-terminated") != "null-terminated"
        }
        fields: list[tuple[str, str, str]] = []
        reports: list[tuple[int, str]] = []
        for m in own:
            if m.name in counts:
                continue
            py_type, read = self._field(s, m)
            if "reports" in m.attrs:
                reports.append((len(fields), m.attrs["reports"]))
            fields.append((snake(m.name), py_type, read))
        return fields, reports

    def _field(self, s: Struct, m: Variable) -> tuple[str, str]:
        """A field's Python type and the expression that reads it from `ev`."""
        c = f"ev.{m.name}"
        length = m.attrs.get("len")
        if m.is_string and m.is_platform_text:
            # Text as the platform gives it, as Python gives sys.argv.
            if m.optional:
                return "str | None", f"None if {c} == ffi.NULL else read_platform({c})"
            return "str", f"read_platform({c})"
        if m.is_string and m.is_path:
            # An optional path is None where the platform gives none; a
            # string reads NULL as empty.
            if m.optional:
                return "Path | None", f"None if {c} == ffi.NULL else read_path({c})"
            return "Path", f"read_path({c})"
        if m.is_string:
            return "str", f"read_utf8({c})"
        if length is not None and length != "null-terminated":
            # An array's item: a string, if it's an array of them.
            attrs: dict[str, str] = {}
            if m.type_name == "char" and m.pointers == 2:
                attrs = {
                    "len": "null-terminated",
                    "path": m.attrs.get("path", ""),
                    "encoding": m.attrs.get("encoding", ""),
                }
            item = replace(m, pointers=m.pointers - 1, attrs=attrs)
            t, read = self._field(s, item)
            read = read.replace(c, "item")
            if read in ("int(item)", "float(item)"):
                # Numbers, unpacked at once; NULL may come with no items.
                unpack = f"tuple(ffi.unpack({c}, ev.{length})) if ev.{length} else ()"
                return f"tuple[{t}, ...]", unpack
            return f"tuple[{t}, ...]", f"tuple({read} for item in {c}[0 : ev.{length}])"
        t = m.type_name
        if t == "MimiBool32":
            return "bool", f"bool({c})"
        if t in INT_TYPES:
            return "int", f"int({c})"
        if t in ("float", "double"):
            return "float", f"float({c})"
        if t in self.r.handles or (t == "void" and m.pointers):
            return "CData", c
        if t in VALUE_CLASSES:
            cls = VALUE_CLASSES[t]
            return cls, f"{cls}._from_c({c})"
        cls = self.enum_type_class(t)
        if cls is not None:
            return cls, f"{cls}({c})"
        raise RegistryError(f"{s.name}.{m.name}: no Python type for {t}")

    # ── Which class has what ────────────────────────────────────────────────

    def holders(self) -> list[str]:
        """The kinds that hold children: what mimiAppendChildren takes."""
        return self.r.commands["mimiAppendChildren"].params[0].attrs["kinds"].split(",")

    def class_props(self, kind: str | None) -> list[Prop]:
        """A class's own properties: every kind's for Node (kind None)."""
        out = []
        for p in self.props:
            if p.enables:
                continue  # Its events' handlers set it.
            everywhere = "all" in p.kinds
            if (kind is None and everywhere) or (
                kind is not None and not everywhere and kind in p.kinds
            ):
                out.append(replace(p, name=self.prop_name(p, kind)))
        return out

    def prop_name(self, p: Prop, kind: str | None) -> str:
        """A property's name on a kind's class (None: on Node)."""
        if kind is not None and p.value in KIND_TEXT:
            text = next(k.text for k in self.kinds if k.value == kind)
            if text == p.value:
                return "text"
        return without_kind_word(p.name, p.kinds)

    def class_events(self, kind: str | None) -> list[tuple[Event, int | None]]:
        """A class's own events, each with the property that turns it on for
        that class (None when the kind sends it by itself)."""
        props = {p.value: p for p in self.props}
        out: list[tuple[Event, int | None]] = []
        for e in self.events:
            everywhere = "all" in e.kinds or any(
                "all" in props[b].kinds for b in e.enablers
            )
            if kind is None:
                if everywhere:
                    enabler = None if "all" in e.kinds else e.enablers[0]
                    out.append((e, self._value(enabler)))
                continue
            if everywhere:
                continue
            if kind in e.kinds:
                out.append((e, None))
                continue
            for b in e.enablers:
                if kind in props[b].kinds:
                    out.append((e, self._value(b)))
                    break
        return out

    def _value(self, name: str | None) -> int | None:
        if name is None:
            return None
        value = self.r.value(name)
        assert isinstance(value, int)
        return value

    def event_name(self, e: Event, kind: str | None) -> str:
        if e.struct.name in EVENT_NAMES:
            return EVENT_NAMES[e.struct.name]
        name = snake(e.struct.name.removeprefix("MimiEventData"))
        # The kinds that have it: those that send it, and those whose
        # property turns it on.
        props = {p.value: p for p in self.props}
        kinds = list(e.kinds)
        for enabler in e.enablers:
            kinds += props[enabler].kinds
        return without_kind_word(name, kinds)

    # ── Writing ─────────────────────────────────────────────────────────────

    def write_enums(self) -> str:
        out = [
            f'"""mitsuami\'s enums, named for Python. {HEADER_NOTE}"""',
            "",
            "from __future__ import annotations",
            "",
            "from enum import IntEnum, IntFlag",
            "from typing import override",
            "",
            "",
            "class _Enum(IntEnum):",
            '    """An enum that takes a value it doesn\'t know: a newer library',
            '    may give one (mitsuami-ffi\'s DESIGN.md §15)."""',
            "",
            "    @classmethod",
            "    @override",
            "    def _missing_(cls, value: object) -> _Enum | None:",
            "        if not isinstance(value, int):",
            "            return None",
            "        member = int.__new__(cls, value)",
            '        member._name_ = f"UNKNOWN_{value}"',
            "        member._value_ = value",
            "        known = cls._value2member_map_.setdefault(value, member)",
            "        assert isinstance(known, cls)",
            "        return known",
            "",
        ]
        names = []
        for group in self.public_enums():
            if group.kind == "bitmask":
                names.append(
                    enum_class(
                        self.r,
                        next(n for n, b in self.r.bitmasks.items() if b == group.name),
                    )
                )
            else:
                names.append(enum_class(self.r, group.name))
            members = [member_name(group, v.name) for v in group.values]
            if len(set(members)) != len(members):
                raise RegistryError(f"{group.name}: two values have one name here")
        taken = names + [k.cls.lstrip("_") for k in self.kinds]
        if len(set(taken)) != len(taken):
            twice = sorted({n for n in taken if taken.count(n) > 1})
            raise RegistryError(f"two enums or kinds are each of {twice}")
        out.append(f"__all__ = {sorted(names)!r}")
        out.append("")
        for group in self.public_enums():
            out.append("")
            if group.kind == "bitmask":
                flags = next(n for n, b in self.r.bitmasks.items() if b == group.name)
                out.append(f"class {enum_class(self.r, flags)}(IntFlag):")
                comment = group.comment
            else:
                out.append(f"class {enum_class(self.r, group.name)}(_Enum):")
                comment = group.comment
            out.extend(self.doc(comment, "    "))
            if group.kind == "bitmask":
                out.append("    NONE = 0")
            for v in group.values:
                out.append(f"    {member_name(group, v.name)} = {v.value}")
                out.extend(self.doc(v.comment, "    "))
            out.append("")
        return "\n".join(out)

    def _layout_members(self) -> list[Variable]:
        info = self.r.structs["MimiLayoutInfo"]
        counts = {m.attrs["len"] for m in info.members if "len" in m.attrs}
        return [m for m in info.members if "mask" in m.attrs and m.name not in counts]

    def _layout_type(self, m: Variable) -> tuple[str, str, str]:
        """A layout member's getter type, setter type, and how a set value
        becomes the getter's."""
        t = m.type_name
        if t == "MimiLength":
            return "Length", "LengthLike", "Length.of(value)"
        if t == "MimiEdges":
            return "Edges", "EdgesLike", "Edges.of(value)"
        if t == "MimiTrack":
            return (
                "tuple[Track, ...]",
                "Sequence[Track | LengthLike]",
                "tuple(Track.of(t) for t in value)",
            )
        if t == "MimiGridPlacement":
            return "GridPlacement", "GridPlacement | int", "GridPlacement.of(value)"
        if t == "MimiBool32":
            return "bool", "bool", "bool(value)"
        if t == "float":
            return "float", "float", "float(value)"
        cls = self.enum_type_class(t)
        if cls is not None:
            return cls, cls, f"{cls}(value)"
        raise RegistryError(f"MimiLayoutInfo.{m.name}: no Python type for {t}")

    def _layout_read(self, m: Variable) -> str:
        """A layout member read from the library (mimiGetLayout, as `info`,
        and the grid's tracks by their mask bit, mimiGetGridTracks)."""
        t = m.type_name
        field = f"info.{m.name}"
        if t == "MimiTrack":
            return f"self._grid_tracks(lib.{m.attrs['mask']})"
        if t == "MimiLength":
            return f"Length._from_c({field})"
        if t == "MimiEdges":
            return f"Edges._from_c({field})"
        if t == "MimiGridPlacement":
            return f"GridPlacement._from_c({field})"
        if t == "MimiBool32":
            return f"bool({field})"
        if t == "float":
            return f"float({field})"
        cls = self.enum_type_class(t)
        if cls is not None:
            return f"{cls}({field})"
        raise RegistryError(f"MimiLayoutInfo.{m.name}: no Python type for {t}")

    def _layout_default(self, m: Variable) -> str:
        """A layout member's start (default= on it) as Python."""
        value = m.attrs.get("default")
        if value is None:
            raise RegistryError(f"MimiLayoutInfo.{m.name} has no default")
        t = m.type_name

        def length(text: str) -> str:
            unit, _, number = text.partition(",")
            unit_member = self.enum_member("MimiLengthUnit", unit)
            return f"Length({unit_member}, {float(number or 0)!r})"

        if t == "MimiLength":
            return length(value)
        if t == "MimiEdges":
            return f"Edges.all({length(value)})"
        if t == "MimiTrack":
            if value != "":
                raise RegistryError(f"MimiLayoutInfo.{m.name}: default={value!r}")
            return "()"
        if t == "MimiGridPlacement":
            start, span = value.split(",")
            return f"GridPlacement({int(start)}, {int(span)})"
        if t == "MimiBool32":
            return "True" if value == "MIMI_TRUE" else "False"
        if t == "float":
            return repr(float(value))
        return self.enum_member(t, value)

    def write_nodes(self) -> str:
        holders = self.holders()
        out = [
            '"""A class per node kind, with its properties and events.',
            "",
            f'{HEADER_NOTE}"""',
            "",
            "from __future__ import annotations",
            "",
            "import os",
            "from collections.abc import Callable, Iterator, Mapping, Sequence",
            "from pathlib import Path",
            "from typing import Any, ClassVar, TypedDict, Unpack, cast",
            "",
            "from mitsuami.raw import ffi, lib",
            "",
            "from ._core import (",
            "    ANSWER_READERS,",
            "    KIND_CLASSES,",
            "    LAYOUT_MEMBERS,",
            "    MENU_BUILDS,",
            "    READERS,",
            "    REPORTING_EVENTS,",
            "    NodeCore,",
            "READ_IMPORTS",
            ")",
            "ENUM_IMPORTS",
            "from . import _features as features",
            "from . import _menus as menus",
            "from . import _surface as surface",
            "from . import _requests as requests",
            "from ._menus import MenuEntry, Shortcut",
            "from ._requests import Request",
            "from ._signal import Signal",
            "from ._values import (",
            "    Color,",
            "    Edges,",
            "    EdgesLike,",
            "    GridPlacement,",
            "    Length,",
            "    LengthLike,",
            "    Point,",
            "    Rect,",
            "    Size,",
            "    SurfaceSize,",
            "    Track,",
            ")",
            "",
            "type CData = Any",
            "",
        ]
        public = ["Node", "NodeOptions"]
        for kind in self.kinds:
            if not kind.cls.startswith("_"):
                public += [kind.cls, f"{kind.cls}Options"]
        out.append(f"__all__ = {sorted(public)!r}")
        out.append("")
        out.extend(self._readers())
        out.extend(self._layout_table())
        out.extend(self._menu_builds_table())
        out.extend(self._reporting_table())
        out.extend(self._class(None, holders))
        for kind in self.kinds:
            out.extend(self._class(kind, holders))
        out.append("")
        # Kinds start at 1: 0 is the class for a kind without one of its own
        # (an extension's this package doesn't bind), which `adopt` uses.
        out.append("KIND_CLASSES[0] = Node")
        for kind in self.kinds:
            out.append(f"KIND_CLASSES[lib.{kind.value}] = {kind.cls}")
        out.append("")
        text = "\n".join(out)
        # The enums its code names, and only those: docstrings name others.
        code = re.sub(r'"""(?:.|\n)*?"""', "", text)
        used = sorted(
            {
                cls
                for group in self.public_enums()
                for cls in [self._group_class(group)]
                if re.search(rf"\b{cls}\b", code)
            }
        )
        imports = "from ._enums import (\n" + "".join(f"    {c},\n" for c in used) + ")"
        text = text.replace("ENUM_IMPORTS", imports, 1)
        readers = [
            f"    {r},"
            for r in ("read_path", "read_platform", "read_utf8")
            if f"{r}(" in text
        ]
        return text.replace("READ_IMPORTS", "\n".join(readers), 1)

    def _group_class(self, group: EnumGroup) -> str:
        if group.kind == "bitmask":
            return enum_class(
                self.r, next(n for n, b in self.r.bitmasks.items() if b == group.name)
            )
        return enum_class(self.r, group.name)

    def answers(self) -> list[Struct]:
        """The events that answer requests (answer= on the calls that ask)."""
        return [
            s
            for s in self.r.structs.values()
            if s.attrs.get("parentstruct") == "MimiEventDataRequestHeader"
            and s.extension is None
        ]

    def _readers(self) -> list[str]:
        out: list[str] = []
        # An answer's values, after its outcome.
        for s in self.answers():
            fields, _ = self._event_fields(s)
            fn = f"_read_{snake(s.name.removeprefix('MimiEventData'))}"
            out.append("")
            out.append(f"def {fn}(event: CData) -> tuple[object, ...]:")
            if fields:
                out.append(f'    ev: Any = ffi.cast("{s.name} *", event)')
                out.append(
                    f"    return ({''.join(f'{read}, ' for _, _, read in fields)})"
                )
            else:
                out.append("    return ()")
            out.append("")
            out.append("")
            out.append(f"ANSWER_READERS[lib.{s.members[0].attrs['values']}] = {fn}")
        for struct, fields in self.read_events:
            fn = f"_read_{snake(struct.name.removeprefix('MimiEventData'))}"
            out.append("")
            out.append(f"def {fn}(event: CData) -> tuple[object, ...]:")
            if fields:
                # C's fields, which no Python type describes.
                out.append(f'    ev: Any = ffi.cast("{struct.name} *", event)')
                values = "".join(f"{read}, " for _, _, read in fields)
                out.append(f"    return ({values})")
            else:
                out.append("    return ()")
            out.append("")
            out.append("")
            out.append(f"READERS[lib.{struct.members[0].attrs['values']}] = {fn}")
        out.append("")
        return out

    def _layout_table(self) -> list[str]:
        info = self.r.structs["MimiLayoutInfo"]
        out = []
        for m in self._layout_members():
            count = next(
                (c.name for c in info.members if c.name == m.attrs.get("len")), None
            )
            element = f'"{m.type_name}"' if count is not None else "None"
            out.append(
                f'LAYOUT_MEMBERS["{snake(m.name)}"] = ("{m.name}", '
                f"lib.{m.attrs['mask']}, {count and repr(count)}, {element})"
            )
        out.append("")
        return out

    def _reporting_table(self) -> list[str]:
        """The events that report a property's new value (reports=)."""
        types = [
            f"    lib.{struct.members[0].attrs['values']},"
            for struct, _ in self.read_events
            if any("reports" in m.attrs for m in struct.members)
        ]
        return ["REPORTING_EVENTS.update((", *types, "))", ""]

    def _menu_builds_table(self) -> list[str]:
        """The property that has each menu built as it opens (target=)."""
        out = [
            f"MENU_BUILDS[lib.{v.attrs['target']}] = lib.{v.name}"
            for v in self.r.enums[FAMILIES["BOOL"][0]].values
            if "target" in v.attrs
        ]
        if not out:
            raise RegistryError("no property says the menu it builds (target=)")
        return [*out, ""]

    def _class(self, kind: Kind | None, holders: list[str]) -> list[str]:
        k = kind.value if kind else None
        cls = kind.cls if kind else "Node"
        base = "Node" if kind else "NodeCore"
        props = self.class_props(k)
        events = self.class_events(k)
        options = f"{cls.lstrip('_')}Options"
        if cls.startswith("_"):
            options = "_" + options
        base_options = "NodeOptions" if kind else "TypedDict"

        out: list[str] = ["", ""]
        # The constructor's keyword arguments, typed.
        out.append(f"class {options}({base_options}, total=False):")
        entries = [f"    {p.name}: {p.set_type}" for p in props]
        for command, options_given in FEATURE_OPTIONS.items():
            if self._feature_here(command, k):
                entries += [f"    {name}: {t}" for name, t in options_given]
        if kind is None:
            for m in self._layout_members():
                entries.append(f"    {snake(m.name)}: {self._layout_type(m)[1]}")
        for name, _ in self.menu_targets(k):
            entries.append(f"    {name}: Sequence[MenuEntry]")
        for e, _ in events:
            args = ", ".join(t for _, t, _ in e.fields)
            entries.append(
                f"    on_{self.event_name(e, k)}: Callable[[{args}], object]"
            )
        out.extend(entries or ["    pass"])
        out.extend(["", ""])

        out.append(f"class {cls}({base}):")
        doc = (
            kind.comment
            if kind
            else (
                "A node of mitsuami's tree: a widget or a window. What every kind "
                "takes is here; each kind's class adds its own."
            )
        )
        if kind and not doc:
            words = kind.value.removeprefix("MIMI_NODE_KIND_").lower().replace("_", " ")
            doc = f"{'An' if words[0] in 'aeiou' else 'A'} {words}."
        out.extend(self.doc(doc, "    "))
        out.append("")

        names: set[str] = set()

        def claim(name: str, what: str) -> None:
            if name in names or (kind and hasattr_node(name, self)):
                raise RegistryError(f"{cls}: two members named {name!r} ({what})")
            names.add(name)

        # The event table: the class's own, after its base's.
        table = ", ".join(
            f"lib.{e.type_value}: {self.event_name(e, k)!r}" for e, _ in events
        )
        parent = "Node._EVENTS" if kind else "NodeCore._EVENTS"
        out.append(
            f"    _EVENTS: ClassVar[Mapping[int, str]] = {{**{parent}, {table}}}"
        )
        out.append("")

        if kind and kind.create == "mimiCreateNode":
            out.extend(self._constructor(kind, options, holders))

        for p in props:
            claim(p.name, p.value)
            out.extend(self._property(p, k))
        if kind is None:
            for m in self._layout_members():
                claim(snake(m.name), f"MimiLayoutInfo.{m.name}")
                out.extend(self._layout_property(m))
        for e, enabler in events:
            name = self.event_name(e, k)
            claim(name, e.struct.name)
            out.extend(self._event(e, name, enabler))
        for name, value in self.menu_targets(k):
            claim(name, value.name)
            out.extend(self._menu_property(name, value))
        for command, lines in FEATURES.items():
            if not self._feature_here(command, k):
                continue
            # A property's getter and setter are one member.
            defined = {
                m.group(1) for line in lines if (m := re.match(r"def (\w+)\(", line))
            }
            for member in sorted(defined):
                claim(member, command)
            out.append(f"    # {command}")
            # PARAM_DEFAULTS: the call's parameters' defaults (default= on
            # each), as a tuple: what a property reads before it's set.
            defaults = tuple(
                float(p.attrs["default"])
                for p in self.r.commands[command].params
                if "default" in p.attrs
            )
            out.extend(
                f"    {line.replace('PARAM_DEFAULTS', repr(defaults))}" if line else ""
                for line in lines
            )
            out.append("")
        return out

    def menu_targets(self, kind: str | None) -> list[tuple[str, EnumValue]]:
        """The menus mimiSetMenu sets on a kind (None: on every node), by
        their kinds= on MimiMenuTarget: each a property and a keyword
        (`context_menu`, a menu button's `menu`)."""
        out = []
        for v in self.r.enums["MimiMenuTarget"].values:
            if "kinds" not in v.attrs:
                raise RegistryError(f"{v.name}: the registry says no kinds")
            kinds = [k for k in v.attrs["kinds"].split(",") if k]
            everywhere = "all" in kinds
            if (kind is None and everywhere) or (
                kind is not None and not everywhere and kind in kinds
            ):
                bare = member_name(self.r.enums["MimiMenuTarget"], v.name).lower()
                out.append((without_kind_word(bare, kinds), v))
        return out

    def _menu_property(self, name: str, value: EnumValue) -> list[str]:
        target = self.enum_member("MimiMenuTarget", value.name)
        out = ["    @property", f"    def {name}(self) -> tuple[MenuEntry, ...]:"]
        out += self.doc(
            value.comment + " Choosing an item calls its action; none: no menu.",
            "        ",
        )
        out += [
            f"        return menus.menu_of(self, {target})",
            "",
            f"    @{name}.setter",
            f"    def {name}(self, entries: Sequence[MenuEntry]) -> None:",
            f"        menus.set_menu(self, entries, {target})",
            "",
        ]
        return out

    def _feature_here(self, command: str, kind: str | None) -> bool:
        """Whether a call's members go on a kind's class (None: on Node):
        the kinds its node parameter takes (kinds=)."""
        kinds = self.r.commands[command].params[0].attrs.get("kinds", "")
        if not kinds:
            raise RegistryError(f"{command}: the registry says no kinds")
        everywhere = kinds == "all"
        if (kind is None) != everywhere:
            return False
        return kind is None or kind in kinds.split(",")

    def _constructor(self, kind: Kind, options: str, holders: list[str]) -> list[str]:
        params = []
        text = next(
            (p for p in self.class_props(kind.value) if p.value == kind.text), None
        )
        holds = kind.value in holders
        if text is not None and not holds:
            params.append(f"{text.name}: {text.set_type} | None = None")
            params.append("/")
        if holds:
            # A holder's children come first: its text (a group's title) is
            # then one of its keywords, as its other properties are.
            params.append("*children: Node")
        params.append(f"**options: Unpack[{options}]")
        out = [f"    def __init__(self, {', '.join(params)}) -> None:"]
        if holds:
            text = None
        arg = text.name if text else "None"
        if text is not None and text.path:
            arg = f"None if {text.name} is None else os.fspath({text.name})"
        path = ", path=True" if text is not None and text.path else ""
        out.append(
            f"        super().__init__(NodeCore._create(lib.{kind.value}, {arg}{path}))"
        )
        if holds:
            out.append("        self._add_children(children)")
        out.append("        self._configure(options)")
        out.append("")
        return out

    def _property(self, p: Prop, kind: str | None) -> list[str]:
        """A property, read from the library and set through it: the getters
        give what was set, what the user changed since, or the default (§9).
        Where the platform picks the value (default="platform"), the getter
        gives None until it's set."""
        default = p.defaults.get(kind or "", p.defaults[""])
        if kind is None and len(p.defaults) > 1:
            raise RegistryError(f"{p.value}: per-kind defaults on every kind")
        platform = default == "PLATFORM"
        get_type = f"{p.py_type} | None" if platform else p.py_type
        prop = f"lib.{p.value}"
        if p.path:
            get, set_ = f"self._get_path({prop})", f"self._set_path({prop}, value)"
        elif p.family == "ENUM":
            get = f"self._get_enum({prop}, {p.py_type})"
            set_ = f"self._set_enum({prop}, value)"
        elif p.family in ("BOOL", "NUMBER"):
            name = FAMILIES[p.family][2].removeprefix("_set_")
            getter = f"_get_platform_{name}" if platform else f"_get_{name}"
            get = f"self.{getter}({prop})"
            set_ = f"self._set_{name}({prop}, value)"
        else:
            name = FAMILIES[p.family][2].removeprefix("_set_")
            get, set_ = f"self._get_{name}({prop})", f"self._set_{name}({prop}, value)"
        out = [
            "    @property",
            f"    def {p.name}(self) -> {get_type}:",
        ]
        out.extend(self.doc(p.comment, "        "))
        out.append(f"        return {get}")
        out.append("")
        out.append(f"    @{p.name}.setter")
        out.append(f"    def {p.name}(self, value: {p.set_type}) -> None:")
        out.append(f"        {set_}")
        out.append("")
        return out

    def _layout_property(self, m: Variable) -> list[str]:
        get_type, set_type, convert = self._layout_type(m)
        name = snake(m.name)
        comment = m.comment
        if not comment:
            bit = next(
                v
                for v in self.r.enums["MimiLayoutFlagBits"].values
                if v.name == m.attrs["mask"]
            )
            comment = bit.comment
        self._layout_default(m)  # Checks it has one.
        out = ["    @property", f"    def {name}(self) -> {get_type}:"]
        out.extend(self.doc(comment, "        "))
        if m.type_name != "MimiTrack":
            # Held while it's read: a member that is a struct is cffi's view
            # of it, which doesn't keep it.
            out.append("        info = self._layout_info()")
        out.append(f"        return {self._layout_read(m)}")
        out.append("")
        out.append(f"    @{name}.setter")
        out.append(f"    def {name}(self, value: {set_type}) -> None:")
        out.append(f'        self._layout_set("{name}", {convert})')
        out.append("")
        return out

    def _event(self, e: Event, name: str, enabler: int | None) -> list[str]:
        args = ", ".join(t for _, t, _ in e.fields)
        signal = f"Signal[[{args}]]"
        out = ["    @property", f"    def {name}(self) -> {signal}:"]
        doc = e.struct.comment
        if e.fields:
            doc += (
                "\n\nIts handlers take "
                + ", ".join(f"`{n}`" for n, _, _ in e.fields)
                + "."
            )
        out.extend(self.doc(doc, "        "))
        call = f'self._signal("{name}"' + (
            f", {enabler})" if enabler is not None else ")"
        )
        out.append(f'        return cast("{signal}", {call})')
        out.append("")
        return out


def hasattr_node(name: str, writer: ApiWriter) -> bool:
    """Whether Node has a member by this name already: a kind's class can't
    reuse it."""
    if name in {
        "handle",
        "parent",
        "children",
        "window",
        "window_changed",
        "set_native_tweak",
        "destroyed",
        "destroy",
        "is_destroyed",
    }:
        return True
    if any(p.name == name for p in writer.class_props(None)):
        return True
    if any(snake(m.name) == name for m in writer._layout_members()):
        return True
    return any(writer.event_name(e, None) == name for e, _ in writer.class_events(None))
