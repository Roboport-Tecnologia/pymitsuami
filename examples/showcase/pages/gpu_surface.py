"""GPU surface: mitsuami's examples/gpu-surface, rendered with wgpu-py.

A `GpuSurface` presented to from a thread of its own, at the display's
pace, while the window's own controls run on the UI thread.

- mitsuami names no renderer: `GpuSurface.acquire()` gives the native
  surface's platform and handles, which this page hands to wgpu-py as
  its present info. Any other renderer takes the same handles. wgpu-py
  is the showcase's own dependency (`uv sync --group showcase`); without
  it the page says so.
- The scene (`gpu_surface.wgsl`, the Rust example's shader as it is) is
  traced per pixel: a cube with glowing, iridescent panels floats before
  stars, a nebula, a sun and a ringed planet.
- The pointer leaves a trail of ink that swirls, fades and bends the view
  behind it. Dragging the cube spins it the way it was pushed, and it
  keeps spinning.
- A click elsewhere captures the pointer and the keyboard: the mouse then
  looks around, WASD flies (Space and Q, E up and down). Control+Option
  (Control+Alt) lets go.
- A slider sets how fast it flies; a menu picks the cursor over the
  surface (the arrow, none, or a cross drawn here); a checkbox puts the
  window in full screen.
"""

from __future__ import annotations

import importlib.util
import math
import os
import struct
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import mitsuami as mi
from showcase.common import caption

type Vec3 = tuple[float, float, float]
type Quat = tuple[float, float, float, float]  # x, y, z, w

FRAME = 1 / 60
"""How long to wait while there's nothing to present to."""

TAN_HALF_FOV = 0.5773503
"""Tan of half the vertical field of view, 60°."""

PLANET: tuple[Vec3, float] = ((-40.0, -12.0, -90.0), 14.0)
"""The ringed planet, far off: its centre and radius."""

INK = "rgba16float"
"""The trail's format: it holds more than 1 where strokes cross."""

SHADER = Path(__file__).with_name("gpu_surface.wgsl")

RENDERERS: list[Renderer] = []
"""Each page's renderer, newest last: what a test reads its frames from."""


# ── A little vector maths, as glam has it ──────────────────────────────────


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a: Vec3, k: float) -> Vec3:
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def length(a: Vec3) -> float:
    return math.sqrt(dot(a, a))


def normalize(a: Vec3, fallback: Vec3 = (0.0, 0.0, 0.0)) -> Vec3:
    n = length(a)
    return mul(a, 1 / n) if n > 1e-9 else fallback


def lerp(a: Vec3, b: Vec3, t: float) -> Vec3:
    return add(a, mul(sub(b, a), t))


def quat_axis_angle(axis: Vec3, angle: float) -> Quat:
    s = math.sin(angle / 2)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(angle / 2))


def quat_mul(a: Quat, b: Quat) -> Quat:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def quat_normalize(q: Quat) -> Quat:
    n = math.sqrt(sum(c * c for c in q))
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def quat_rotate(q: Quat, v: Vec3) -> Vec3:
    u = (q[0], q[1], q[2])
    t = mul(cross(u, v), 2)
    return add(add(v, mul(t, q[3])), cross(u, t))


def quat_inverse(q: Quat) -> Quat:
    return (-q[0], -q[1], -q[2], q[3])


def quat_euler_xyz(x: float, y: float, z: float) -> Quat:
    qx = quat_axis_angle((1, 0, 0), x)
    qy = quat_axis_angle((0, 1, 0), y)
    qz = quat_axis_angle((0, 0, 1), z)
    return quat_mul(quat_mul(qx, qy), qz)


# ── The world, shared by the UI thread's input and the render thread ───────


@dataclass
class Grab:
    at: tuple[float, float]
    when: float
    arm: Vec3
    """Where on the cube, from its centre."""


@dataclass
class World:
    """The scene. The cube is 2 across at the origin. Input changes it on
    the UI thread; frames move it on and draw it, under `lock`."""

    eye: Vec3 = (0.0, 0.0, 5.0)
    yaw: float = 0.0
    pitch: float = 0.0
    velocity: Vec3 = (0.0, 0.0, 0.0)
    spin: Quat = field(default_factory=lambda: quat_euler_xyz(0.5, 0.7, 0.0))
    turn: Vec3 = (0.1, 0.25, 0.04)
    """How fast the cube turns: radians a second, about the vector's axis."""
    grab: Grab | None = None
    hover: bool = False
    glow: float = 0.0
    captured: bool = False
    held: set[mi.KeyCode] = field(default_factory=set)
    raw: bool = False
    """Once raw moves come, they look, not `motion`."""
    speed: float = 6.0
    view: tuple[float, float] = (1.0, 1.0)
    """The surface's size, in points."""
    pointer: tuple[float, float] | None = None
    drawn: tuple[float, float] | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def basis(self) -> tuple[Vec3, Vec3, Vec3]:
        """Forward, right and up."""
        cp = math.cos(self.pitch)
        forward = (
            cp * math.sin(self.yaw),
            math.sin(self.pitch),
            -cp * math.cos(self.yaw),
        )
        right = normalize(cross(forward, (0.0, 1.0, 0.0)))
        return forward, right, cross(right, forward)

    def ray(self, at: tuple[float, float]) -> Vec3:
        """The ray through a point of the surface, as the shader casts it."""
        forward, right, up = self.basis()
        half = self.view[1] * 0.5
        nx = (at[0] - self.view[0] * 0.5) / half
        ny = (at[1] - self.view[1] * 0.5) / half
        side = sub(mul(right, nx), mul(up, ny))
        return normalize(add(forward, mul(side, TAN_HALF_FOV)))

    def hit(self, at: tuple[float, float]) -> Vec3 | None:
        """Where the ray through a point meets the cube."""
        direction = self.ray(at)
        inverse = quat_inverse(self.spin)
        origin = quat_rotate(inverse, self.eye)
        local = quat_rotate(inverse, direction)
        enter, leave = -math.inf, math.inf
        for o, d in zip(origin, local, strict=True):
            if abs(d) < 1e-9:
                if abs(o) > 1:
                    return None
                continue
            t0, t1 = (-1 - o) / d, (1 - o) / d
            enter, leave = max(enter, min(t0, t1)), min(leave, max(t0, t1))
        if enter <= leave and enter > 0:
            return add(self.eye, mul(direction, enter))
        return None

    def look(self, dx: float, dy: float) -> None:
        self.yaw += dx * 0.0025
        self.pitch = min(max(self.pitch - dy * 0.0025, -1.5), 1.5)

    def capture(self, captured: bool) -> None:
        self.captured = captured
        self.held.clear()
        self.grab, self.hover, self.pointer, self.drawn = None, False, None, None

    def pointer_moved(self, at: tuple[float, float]) -> None:
        if self.captured:
            return
        self.pointer = at
        hit = self.hit(at)
        self.hover = hit is not None
        grab = self.grab
        if grab is None:
            return
        # The pointer's move where the cube was held, in the world, over the
        # time it took: the push, which turns the cube about its centre.
        now = time.monotonic()
        seconds = max(now - grab.when, 1 / 240)
        forward, right, up = self.basis()
        depth = dot(sub(grab.arm, self.eye), forward)
        moved = (at[0] - grab.at[0], at[1] - grab.at[1])
        scale = 2 * TAN_HALF_FOV * depth / self.view[1] / seconds
        push = mul(sub(mul(right, moved[0]), mul(up, moved[1])), scale)
        arm = hit if hit is not None else grab.arm
        turn = mul(cross(arm, push), 1 / dot(arm, arm))
        turn = lerp(self.turn, turn, 0.5)
        n = length(turn)
        self.turn = mul(turn, 30 / n) if n > 30 else turn
        self.grab = Grab(at, now, arm)

    def press(self, at: tuple[float, float]) -> bool:
        """A press on the cube grabs it; False when it missed."""
        arm = self.hit(at)
        if arm is None:
            return False
        self.grab = Grab(at, time.monotonic(), arm)
        return True

    def step(self, dt: float) -> None:
        """Moves the world on by `dt` seconds."""
        # Held still, the cube is held back.
        if self.grab is not None and time.monotonic() - self.grab.when > 0.05:
            self.turn = mul(self.turn, math.exp(-dt * 8))
        angle = length(self.turn)
        if angle > 1e-5:
            q = quat_axis_angle(mul(self.turn, 1 / angle), angle * dt)
            self.spin = quat_normalize(quat_mul(q, self.spin))
        # Space barely holds it back.
        self.turn = mul(self.turn, math.exp(-dt * 0.05))
        lit = 1.0 if self.hover or self.grab is not None else 0.0
        self.glow += (lit - self.glow) * (1 - math.exp(-dt * 10))

        def key(code: mi.KeyCode) -> float:
            return 1.0 if self.captured and code in self.held else 0.0

        forward, right, _ = self.basis()
        k = mi.KeyCode
        wish = add(
            add(
                mul(forward, key(k.KEY_W) - key(k.KEY_S)),
                mul(right, key(k.KEY_D) - key(k.KEY_A)),
            ),
            (0.0, max(key(k.SPACE), key(k.KEY_E)) - key(k.KEY_Q), 0.0),
        )
        target = mul(normalize(wish), self.speed)
        self.velocity = lerp(self.velocity, target, 1 - math.exp(-dt * 5))
        self.eye = add(self.eye, mul(self.velocity, dt))
        # Flying into the cube or the planet only slides past them.
        for centre, radius in (((0.0, 0.0, 0.0), 2.0), (PLANET[0], PLANET[1] + 0.5)):
            off = sub(self.eye, centre)
            if length(off) < radius:
                self.eye = add(centre, mul(normalize(off, (0.0, 0.0, 1.0)), radius))

    def params(self, size: mi.SurfaceSize, seconds: float, dt: float) -> bytes:
        """The shader's `Params` for a frame `size` pixels large."""
        forward, right, up = self.basis()
        columns = [
            quat_rotate(self.spin, axis) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        ]
        stroke = None
        if self.drawn is not None and self.pointer is not None:
            s = size.scale
            stroke = (
                self.drawn[0] * s,
                self.drawn[1] * s,
                self.pointer[0] * s,
                self.pointer[1] * s,
            )
        self.drawn = self.pointer
        rows = [
            (*self.eye, seconds),
            (*right, TAN_HALF_FOV),
            (*up, dt),
            (*forward, 1.0 if stroke else 0.0),
            (*columns[0], 0.0),
            (*columns[1], self.glow),
            (*columns[2], 0.0),
            (float(size.width), float(size.height), size.scale, 0.0),
            stroke or (0.0, 0.0, 0.0, 0.0),
            (*PLANET[0], PLANET[1]),
        ]
        return struct.pack("40f", *(v for row in rows for v in row))


# ── The render thread ─────────────────────────────────────────────────────


def _wgpu() -> Any:
    """wgpu-py: the showcase's own (`uv sync --group showcase`), which
    `page` checks for, imported by name as it may not be installed."""
    return importlib.import_module("wgpu")


def present_info(native: mi.NativeSurface) -> dict[str, object]:
    """The native surface as wgpu-py's present info, the dict it takes from
    any windowing library. wgpu-py takes Xlib on X11, not xcb."""
    h = native.handles
    if isinstance(h, mi.WaylandSurface):
        return {
            "method": "screen",
            "platform": "wayland",
            "window": h.surface,
            "display": h.display,
        }
    if isinstance(h, mi.XlibSurface):
        return {
            "method": "screen",
            "platform": "x11",
            "window": h.window,
            "display": h.display,
        }
    if isinstance(h, mi.AppKitSurface):
        return {"method": "screen", "platform": "cocoa", "window": h.view}
    if isinstance(h, mi.Win32Surface):
        return {"method": "screen", "platform": "windows", "window": h.hwnd}
    raise RuntimeError(f"wgpu-py takes no {native.platform.name} surface")


class Renderer:
    """Draws on a thread of its own until stopped, as the Rust example's
    render loop does: it reads the surface's size before each frame."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.native: mi.NativeSurface | None = None
        self.frames = 0

    def start(self, native: mi.NativeSurface) -> None:
        wgpu = _wgpu()

        self.native = native
        # On the UI thread: wgpu's Metal backend reads the view here.
        context = wgpu.gpu.get_canvas_context(present_info(native))
        self.thread = threading.Thread(
            target=self.run, args=(context,), name="gpu-surface", daemon=True
        )
        self.thread.start()

    def finish(self) -> None:
        """Stops drawing, then lets the native surface go."""
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
        if self.native is not None:
            self.native.release()

    def run(self, context: Any) -> None:
        wgpu = _wgpu()

        assert self.native is not None
        adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        device = adapter.request_device_sync()
        # The shader gives linear colour: an sRGB format encodes it.
        fmt = context.get_preferred_format(adapter)
        if not fmt.endswith("-srgb"):
            fmt = f"{fmt}-srgb"
        module = device.create_shader_module(code=SHADER.read_text())

        def pipeline(fragment: str, target: str) -> Any:
            return device.create_render_pipeline(
                layout="auto",
                vertex={"module": module, "entry_point": "vs"},
                fragment={
                    "module": module,
                    "entry_point": fragment,
                    "targets": [{"format": target}],
                },
            )

        trail_pipeline, scene_pipeline = pipeline("trail", INK), pipeline("scene", fmt)
        params = device.create_buffer(
            size=160, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST
        )
        sampler = device.create_sampler(mag_filter="linear", min_filter="linear")

        def group(pipe: Any, view: Any) -> Any:
            return device.create_bind_group(
                layout=pipe.get_bind_group_layout(0),
                entries=[
                    {"binding": 0, "resource": {"buffer": params}},
                    {"binding": 1, "resource": view},
                    {"binding": 2, "resource": sampler},
                ],
            )

        def trail_for(size: mi.SurfaceSize) -> tuple[list[Any], list[Any], list[Any]]:
            views = [
                device.create_texture(
                    size=((size.width + 1) // 2, (size.height + 1) // 2, 1),
                    format=INK,
                    usage=wgpu.TextureUsage.RENDER_ATTACHMENT
                    | wgpu.TextureUsage.TEXTURE_BINDING,
                ).create_view()
                for _ in range(2)
            ]
            draw = [group(trail_pipeline, views[1]), group(trail_pipeline, views[0])]
            show = [group(scene_pipeline, views[0]), group(scene_pipeline, views[1])]
            return views, draw, show

        def draw_pass(encoder: Any, view: Any, pipe: Any, bind: Any) -> None:
            render = encoder.begin_render_pass(
                color_attachments=[
                    {
                        "view": view,
                        "load_op": "clear",
                        "store_op": "store",
                        "clear_value": (0, 0, 0, 1),
                    }
                ]
            )
            render.set_pipeline(pipe)
            render.set_bind_group(0, bind)
            render.draw(3)
            render.end()

        configured: tuple[int, int, float] | None = None
        trail: tuple[list[Any], list[Any], list[Any]] | None = None
        newest = 0
        start = last = time.monotonic()
        log = os.environ.get("GPU_SURFACE_LOG") is not None
        since = start
        while not self.stop.is_set():
            size = self.native.size
            if size.width == 0 or size.height == 0:
                time.sleep(FRAME)
                continue
            key = (size.width, size.height, size.scale)
            if key != configured:
                context.set_physical_size(size.width, size.height)
                context.configure(device=device, format=fmt)
                trail = trail_for(size)
                configured = key
            assert trail is not None
            views, draw, show = trail
            now = time.monotonic()
            # A long pause (hidden, or dragged) doesn't jump the world on.
            dt = min(now - last, 0.1)
            last = now
            with self.world.lock:
                self.world.step(dt)
                values = self.world.params(size, now - start, dt)
            device.queue.write_buffer(params, 0, values)
            newest = 1 - newest
            frame = context.get_current_texture().create_view()
            encoder = device.create_command_encoder()
            draw_pass(encoder, views[newest], trail_pipeline, draw[newest])
            draw_pass(encoder, frame, scene_pipeline, show[newest])
            device.queue.submit([encoder.finish()])
            context.present()
            self.frames += 1
            if log and self.frames % 120 == 0:
                fps = 120 / (time.monotonic() - since)
                frame_size = f"{size.width} x {size.height} @{size.scale}x"
                print(f"{frame_size}: {fps:.1f} frames a second")
                since = time.monotonic()


def cross_cursor() -> tuple[int, int, bytes, tuple[float, float]]:
    """A 17 x 17 cross, black on white, pointing with its middle."""
    side = 17
    rgba = bytearray(side * side * 4)
    for i in range(side):
        for x, y in ((i, side // 2), (side // 2, i)):
            for dx, dy, shade in (
                (-1, 0, 255),
                (1, 0, 255),
                (0, -1, 255),
                (0, 1, 255),
                (0, 0, 0),
            ):
                px, py = x + dx, y + dy
                if not (0 <= px < side and 0 <= py < side):
                    continue
                at = (py * side + px) * 4
                # The black line wins over its neighbours' white edge.
                if rgba[at + 3] == 0 or shade == 0:
                    rgba[at : at + 4] = bytes((shade, shade, shade, 255))
    middle = side // 2 + 0.5
    return side, side, bytes(rgba), (middle, middle)


# ── The page ───────────────────────────────────────────────────────────────


def page() -> mi.Node:
    if importlib.util.find_spec("wgpu") is None:
        return mi.Column(
            caption(
                "This page renders with wgpu-py, which mitsuami doesn't depend "
                "on: any renderer takes a GpuSurface's native handles. Install "
                "it to see it (uv sync --group showcase)."
            ),
            padding=mi.Spacing.XL,
        )
    world = World()
    renderer = Renderer(world)
    status = mi.Text("Waiting for the surface")
    hint = mi.Text("Drag the cube to spin it; click space to fly")
    view = mi.GpuSurface(label="A cube in space", grow=1, takes_input=True)
    held: set[mi.KeyCode] = set()

    def set_captured(captured: bool) -> None:
        with world.lock:
            world.capture(captured)
        view.pointer_lock = captured
        view.keyboard_grab = captured
        hint.text = (
            "WASD flies, the mouse looks; Control+Option lets go"
            if captured
            else "Drag the cube to spin it; click space to fly"
        )

    @view.ready.connect
    def ready(size: mi.SurfaceSize) -> None:
        renderer.start(view.acquire())

    @view.resized.connect
    def resized(size: mi.SurfaceSize) -> None:
        with world.lock:
            world.view = (size.width / size.scale, size.height / size.scale)
        status.text = f"{size.width} x {size.height} pixels at {size.scale}x"

    @view.pointer_moved.connect
    def moved(position: mi.Point, modifiers: mi.KeyModifierFlags) -> None:
        with world.lock:
            world.pointer_moved((position.x, position.y))

    @view.motion.connect
    def motion(delta: mi.Point) -> None:
        with world.lock:
            if world.captured and not world.raw:
                world.look(delta.x, delta.y)

    @view.raw_motion.connect
    def raw_motion(delta: mi.Point) -> None:
        with world.lock:
            world.raw = True
            if world.captured:
                world.look(delta.x, delta.y)
        status.text = f"Raw motion {delta.x:+.0f} {delta.y:+.0f}"

    @view.button.connect
    def button(
        which: mi.MouseButton,
        clicks: int,
        pressed: bool,
        position: mi.Point,
        modifiers: mi.KeyModifierFlags,
    ) -> None:
        status.text = f"{which.name.title()} {'down' if pressed else 'up'}"
        with world.lock:
            capture = (
                pressed
                and not world.captured
                and which == mi.MouseButton.PRIMARY
                and not world.press((position.x, position.y))
            )
            if not pressed:
                world.grab = None
        if capture:
            set_captured(True)

    @view.key.connect
    def key(
        code: mi.KeyCode,
        native: int,
        pressed: bool,
        repeat: bool,
        modifiers: mi.KeyModifierFlags,
        text: str,
        unmodified: int,
    ) -> None:
        with world.lock:
            (held.add if pressed else held.discard)(code)
            (world.held.add if pressed else world.held.discard)(code)
            captured = world.captured
        k = mi.KeyCode
        control = k.CONTROL_LEFT in held or k.CONTROL_RIGHT in held
        alt = k.ALT_LEFT in held or k.ALT_RIGHT in held
        if control and alt and captured:
            set_captured(False)
        what = "repeats" if repeat else "down" if pressed else "up"
        status.text = f"{code.name} {what}"

    @view.scroll.connect
    def scroll(
        unit: mi.ScrollUnit, delta: mi.Point, modifiers: mi.KeyModifierFlags
    ) -> None:
        status.text = f"Scroll {delta.x:+.0f} {delta.y:+.0f}"

    @view.pointer_left.connect
    def left() -> None:
        with world.lock:
            world.pointer = None
            world.hover = False

    # The platform's own way out of a capture (Escape, a focus change).
    view.pointer_lock_ended.connect(lambda: set_captured(False))

    def speed(value: float) -> None:
        with world.lock:
            world.speed = value

    def cursor(index: int) -> None:
        if index == 2:
            width, height, rgba, hotspot = cross_cursor()
            view.set_cursor_image(width, height, rgba, hotspot)
        else:
            view.cursor = mi.Cursor.DEFAULT if index == 0 else mi.Cursor.HIDDEN

    full = mi.Checkbox("Full screen")

    @full.toggled.connect
    def full_screen(on: bool) -> None:
        window = view.window
        if isinstance(window, mi.Window):
            window.full_screen = on

    root = mi.Column(
        view,
        mi.Row(
            status,
            hint,
            mi.Slider(
                a11y_label="Flying speed",
                range=(1, 20),
                value=6,
                grow=1,
                on_number_changed=speed,
            ),
            mi.Select(
                a11y_label="Cursor",
                options=["Arrow", "None", "Cross"],
                selected=0,
                on_selection_changed=cursor,
            ),
            full,
            padding=mi.Spacing.MD,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        grow=1,
    )
    # The view goes with the page: drawing stops, then the surface goes.
    root.destroyed.connect(renderer.finish)
    RENDERERS.append(renderer)
    return root
