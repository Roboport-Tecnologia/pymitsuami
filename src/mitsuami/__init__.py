"""mitsuami for Python: native controls on every desktop platform.

    import mitsuami as mi

    def ready() -> None:
        label = mi.Text("Not clicked yet")
        button = mi.Button("Click me")
        ...
        mi.Window("Counter", mi.Column(label, button), size=(320, 0))

    mi.run("com.example.Counter", "Counter", ready)

A class per node kind, with that kind's properties and events, generated
from mitsuami's registry. mitsuami.raw is the C API one to one.
"""

from . import _enums, _nodes
from ._app import Timer, after, every, exit, invoke, messages, post, run
from ._classes import Column, Grid, Row, ScrollView, Window
from ._core import unhandled_exception
from ._drawing import Canvas, DrawnView, VectorPath
from ._enums import *  # noqa: F403
from ._errors import DebugMessage, MitsuamiError
from ._features import SidebarItem, SidebarSection, WindowFrame
from ._instance import (
    Insets,
    PlatformMetrics,
    TranslationArg,
    count_graphemes,
    extensions,
    format_datetime,
    format_number,
    instance_time,
    language,
    language_changed,
    load_extension,
    notification_activated,
    platform_metrics,
    remove_tray,
    reopened,
    set_language,
    set_locales,
    set_tray,
    show_fatal_error,
    text_area_insets,
    toolkit,
    translate,
    tray_shown,
    withdraw_notification,
    work_area,
)
from ._menus import (
    SEPARATOR,
    Live,
    MenuEntry,
    MenuItem,
    MenuSeparator,
    Shortcut,
    Submenu,
    refresh_menus,
    set_menu_bar,
)
from ._native import NativeTweak, native_extensions
from ._nodes import *  # noqa: F403
from ._requests import (
    AlertButton,
    FileFilter,
    Request,
    RequestCancelledError,
    RequestError,
    get_clipboard_text,
    launch,
    launch_url,
    move_to_trash,
    open_files,
    save_file,
    set_clipboard_text,
    show_alert,
    show_notification,
)
from ._rows import ListView, TableColumn, TableView, TreeView
from ._signal import Signal
from ._surface import (
    AppKitSurface,
    NativeSurface,
    SurfaceHandles,
    WaylandSurface,
    Win32Surface,
    XcbSurface,
    XlibSurface,
    surface_extensions,
)
from ._values import (
    Color,
    Edges,
    GridPlacement,
    Length,
    Point,
    Rect,
    Size,
    SurfaceSize,
    Track,
)

__all__ = [
    "Insets",
    "PlatformMetrics",
    "TranslationArg",
    "count_graphemes",
    "text_area_insets",
    "launch_url",
    "SidebarItem",
    "SidebarSection",
    "language",
    "language_changed",
    "notification_activated",
    "platform_metrics",
    "remove_tray",
    "reopened",
    "set_language",
    "set_locales",
    "set_tray",
    "show_fatal_error",
    "toolkit",
    "translate",
    "format_datetime",
    "format_number",
    "tray_shown",
    "withdraw_notification",
    "work_area",
    "extensions",
    "instance_time",
    "load_extension",
    "NativeTweak",
    "AppKitSurface",
    "NativeSurface",
    "SurfaceHandles",
    "WaylandSurface",
    "Win32Surface",
    "XcbSurface",
    "XlibSurface",
    "surface_extensions",
    "native_extensions",
    "ListView",
    "TableColumn",
    "TableView",
    "TreeView",
    "Canvas",
    "DrawnView",
    "VectorPath",
    "SEPARATOR",
    "Live",
    "refresh_menus",
    "MenuEntry",
    "MenuItem",
    "MenuSeparator",
    "Shortcut",
    "Submenu",
    "set_menu_bar",
    "AlertButton",
    "FileFilter",
    "Request",
    "RequestCancelledError",
    "RequestError",
    "get_clipboard_text",
    "launch",
    "move_to_trash",
    "open_files",
    "save_file",
    "set_clipboard_text",
    "show_alert",
    "show_notification",
    "Color",
    "Column",
    "Grid",
    "DebugMessage",
    "Edges",
    "GridPlacement",
    "Length",
    "MitsuamiError",
    "Point",
    "Rect",
    "Row",
    "ScrollView",
    "Signal",
    "Size",
    "SurfaceSize",
    "Timer",
    "Track",
    "Window",
    "WindowFrame",
    "after",
    "every",
    "exit",
    "invoke",
    "messages",
    "post",
    "run",
    "unhandled_exception",
    *_enums.__all__,
    *_nodes.__all__,
]
