"""Writes a module per extension that makes controls: a class per call that
makes nodes from a create info without callbacks (`MIMI_ROP_extras`'s
`mimiCreateTextAreaROP` is `mitsuami.extras.TextArea`). The rules are
mitsuamia's (its `ApiWriter.Extensions`):

- the create info's members are the constructor's parameters, required
  ones first; `type`, `next`, `parent` and the user data are the
  binding's, and flags with no bits yet ("Reserved: 0") are no input;
- its first output is the node itself, the others are attributes, of the
  kind's class where the output is always one kind (`kind=`);
- what the call makes inside an output (`parent=`) and moves into one
  (`reparents=`) are that output's children, as the tree sees them;
- a call whose node is the first output (`made=`) and that takes one value
  is a property; a string one that mirrors an output's property
  (`mirrors=`) reads it there, so it follows the user's edits.

Controls made with a callback (a platform's native view) are left to code
that makes them through mitsuami.raw and adopts their node.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .api_writer import HOME_TAG, ApiWriter
from .cffi_writer import HEADER_NOTE
from .registry import (
    Command,
    Extension,
    RegistryError,
    Struct,
    Variable,
    extension_tag,
)

# The create info's members the binding fills itself.
BINDING_MEMBERS = {"type", "next", "parent", "userData"}


@dataclass
class _Input:
    member: Variable
    name: str  # The parameter's Python name.
    py_type: str


def module_name(extension: Extension) -> str:
    """The module's name: `extras` for `MIMI_ROP_extras`, mitsuami's own;
    another author's keeps its tag, `btv_extras` for `MIMI_BTV_extras`."""
    tag, name = extension.name.split("_", 2)[1:]
    if tag == HOME_TAG:
        return name.lower()
    return f"{tag}_{name}".lower()


def _tag(extension: Extension) -> str:
    """The vendor's tag: `ROP` for `MIMI_ROP_extras`."""
    return extension_tag(extension.name)


def _words(name: str) -> list[str]:
    return [m.group(0) for m in re.finditer(r"[A-Z][a-z0-9]*", name)]


def _snake(name: str) -> str:
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).lower()


class ExtensionWriter:
    def __init__(self, api: ApiWriter, extension: Extension) -> None:
        self.api = api
        self.r = api.r
        self.x = extension
        self.tag = _tag(extension)

    # ── What it has ─────────────────────────────────────────────────────────

    def creates(self) -> list[Command]:
        return [
            c
            for c in self.r.commands.values()
            if c.extension == self.x.name and self._is_plain_create(c)
        ]

    def _is_plain_create(self, c: Command) -> bool:
        """A call that makes nodes from a create info without callbacks: an
        instance, the info, then the nodes it writes, each of a kind."""
        params = c.params
        if len(params) < 3 or params[0].type_name != "MimiInstance":
            return False
        info = self.r.structs.get(params[1].type_name)
        if info is None or params[1].pointers != 1:
            return False
        if not all(
            p.type_name == "MimiNode" and p.pointers == 1 and "kind" in p.attrs
            for p in params[2:]
        ):
            return False
        return not any(m.type_name in self.r.funcpointers for m in info.members)

    def _reserved(self, m: Variable) -> bool:
        """Flags with no bits yet: nothing to give."""
        if m.type_name not in self.r.bitmasks:
            return False
        bits = self.r.bitmasks[m.type_name]
        return (
            bits is None or not self.r.enums.get(bits) or not self.r.enums[bits].values
        )

    def _inputs(self, info: Struct) -> list[_Input]:
        out = []
        for m in info.members:
            if m.name in BINDING_MEMBERS or m.name.endswith("UserData"):
                continue
            if self._reserved(m):
                continue
            out.append(_Input(m, _snake(m.name), self._input_type(info, m)))
        # Required ones first.
        return sorted(out, key=lambda i: i.member.optional)

    def _input_type(self, info: Struct, m: Variable) -> str:
        if m.is_platform_text:
            raise RegistryError(f"{m.name}: platform text isn't bound yet")
        if m.is_string:
            t = "str | os.PathLike[str]" if m.is_path else "str"
        elif m.type_name == "MimiNode" and m.pointers == 0:
            t = "Node"
        elif m.type_name == "MimiBool32":
            t = "bool"
        elif m.type_name == "float":
            t = "float"
        elif m.type_name in ("uint32_t", "int32_t"):
            t = "int"
        else:
            raise RegistryError(
                f"{info.name}.{m.name}: no Python type for {m.type_name}"
            )
        return f"{t} | None" if m.optional else t

    def _class_name(self, create: Command) -> str:
        return create.name.removeprefix("mimiCreate").removesuffix(self.tag)

    def _setters(self, create: Command) -> list[Command]:
        made = f"{create.name}.{create.params[2].name}"
        return [
            c
            for c in self.r.commands.values()
            if c.params and c.params[0].attrs.get("made") == made and len(c.params) == 2
        ]

    def _setter_name(self, c: Command, cls: str) -> str:
        """`mimiSetFieldErrorROP` on `FieldWithError`: `error`. The words it
        shares with the class at its start go; something is left."""
        words = _words(c.name.removeprefix("mimiSet").removesuffix(self.tag))
        class_words = _words(cls)
        i = 0
        while (
            i < len(words) - 1 and i < len(class_words) and words[i] == class_words[i]
        ):
            i += 1
        return _snake("".join(words[i:]))

    def _output_class(self, output: Variable) -> str | None:
        kind = output.attrs.get("kind")
        found = next((k for k in self.api.kinds if k.value == kind), None)
        if found is None or found.cls.startswith("_"):
            return None
        return f"nodes.{found.cls}"

    def _mirror(self, setter: Command, cls: str) -> tuple[str, str] | None:
        """Where a setter's value is held (`mirrors=`): the node, as this
        class reaches it, and the expression reading it there by its
        property's family getter. The node is one of the create call's
        outputs (`area.MIMI_TEXT_PROPERTY_VALUE`) or a node its create info
        took (`createInfo.field.MIMI_TEXT_PROPERTY_ERROR`), which the class
        keeps."""
        mirrors = setter.params[1].attrs.get("mirrors")
        if mirrors is None:
            return None
        *where, prop_value = mirrors.split(".")
        create = self.r.commands[setter.params[0].attrs["made"].split(".")[0]]
        if len(where) == 2 and where[0] == create.params[1].name:
            holder = f"self._{_snake(where[1])}"
        elif len(where) == 1 and any(p.name == where[0] for p in create.params[2:]):
            first = create.params[2].name
            holder = "self" if where[0] == first else f"self.{_snake(where[0])}"
        else:
            raise RegistryError(f"{setter.name}: mirrors={mirrors!r} names no node")
        prop = next((p for p in self.api.props if p.value == prop_value), None)
        if prop is None or prop.family != "TEXT":
            raise RegistryError(
                f"{setter.name}: mirrors a text property, not {prop_value}"
            )
        getter = "_get_path" if prop.path else "_get_text"
        return holder, f"{holder}.{getter}(lib.{prop_value})"

    def _kept_inputs(self, create: Command) -> list[str]:
        """The create info's nodes a setter's value mirrors, which the class
        keeps to read it there."""
        kept = []
        for c in self._setters(create):
            mirrors = c.params[1].attrs.get("mirrors", "").split(".")
            if len(mirrors) == 3 and mirrors[0] == create.params[1].name:
                kept.append(_snake(mirrors[1]))
        return kept

    # ── Writing ─────────────────────────────────────────────────────────────

    def write(self) -> str | None:
        creates = self.creates()
        if not creates:
            return None
        for s in self.r.structs.values():
            if (
                s.extension == self.x.name
                and s.attrs.get("parentstruct") == "MimiEventDataNodeHeader"
            ):
                raise RegistryError(
                    f"{s.name}: an extension's control sends events, which "
                    "this writer doesn't bind yet"
                )
        classes = [self._class_name(c) for c in creates]
        out = [
            f'"""{self.x.name}\'s controls: enable it in `run`',
            "(`extensions=[EXTENSION_NAME]`) to make them.",
            "",
            f'{HEADER_NOTE}"""',
            "",
            "from __future__ import annotations",
            "",
            "import os",
            "from typing import Any, Unpack, cast",
            "",
            "from mitsuami.raw import ffi, lib",
            "",
            "from . import _nodes as nodes",
            "from ._core import NodeCore, path_bytes, utf8, verify_access",
            "from ._errors import check",
            "from ._nodes import Node, NodeOptions",
            "",
            "type CData = Any",
            "",
            f"__all__ = {sorted(['EXTENSION_NAME', *classes])!r}",
            "",
            f'EXTENSION_NAME = "{self.x.name}"',
            '"""The name to enable it by."""',
            "",
            "",
            "def _check(result: int, function: str, cls: str) -> None:",
            "    if result == lib.MIMI_ERROR_FUNCTION_UNSUPPORTED:",
            "        raise RuntimeError(",
            '            f"{cls} is {EXTENSION_NAME}\'s: "',
            '            "enable it in run(extensions=...)"',
            "        )",
            "    check(result, function)",
            "",
            "",
            "def _text(value: str | None) -> CData:",
            "    if value is None:",
            "        return ffi.NULL",
            '    return ffi.new("char[]", utf8(value))',
            "",
            "",
            "def _path(value: str | os.PathLike[str] | None) -> CData:",
            "    if value is None:",
            "        return ffi.NULL",
            '    return ffi.new("char[]", path_bytes(value))',
        ]
        for create in creates:
            out += ["", ""]
            out += self._class(create)
        out.append("")
        return "\n".join(out)

    def _class(self, create: Command) -> list[str]:
        cls = self._class_name(create)
        info = self.r.structs[create.params[1].type_name]
        inputs = self._inputs(info)
        outputs = create.params[2:]
        setters = self._setters(create)
        setter_names = {self._setter_name(c, cls): c for c in setters}

        def attr(output_name: str) -> str:
            return (
                "self"
                if output_name == outputs[0].name
                else f"self.{_snake(output_name)}"
            )

        out = [f"class {cls}(Node):"]
        out += self.api.doc(
            info.comment
            + f"\n\nFrom {self.x.name}, which the app enables (`run(extensions=...)`).",
            "    ",
        )
        out.append("")
        for o in outputs[1:]:
            t = self._output_class(o) or "Node"
            out.append(f"    {_snake(o.name)}: {t}")
            out.append(
                f'    """Its `{o.name}`, made with it: set what only it takes there."""'
            )
            out.append("")

        params = ["self"]
        required = [i for i in inputs if not i.member.optional]
        optional = [i for i in inputs if i.member.optional]
        params += [f"{i.name}: {i.py_type}" for i in required]
        if required:
            params.append("/")
        if optional:
            params.append("*")
            params += [f"{i.name}: {i.py_type} = None" for i in optional]
        params.append("**options: Unpack[NodeOptions]")
        out.append(f"    def __init__({', '.join(params)}) -> None:")
        out.append("        instance = verify_access()")
        fields = [f'"type": lib.{info.members[0].attrs["values"]}']
        for i in inputs:
            m = i.member
            if m.is_string:
                fn = "_path" if m.is_path else "_text"
                out.append(f"        {i.name}_c = {fn}({i.name})")
                fields.append(f'"{m.name}": {i.name}_c')
            elif m.type_name == "MimiNode":
                value = (
                    f"ffi.NULL if {i.name} is None else {i.name}.handle"
                    if m.optional
                    else f"{i.name}.handle"
                )
                fields.append(f'"{m.name}": {value}')
            elif m.optional:
                fields.append(f'"{m.name}": 0 if {i.name} is None else {i.name}')
            else:
                fields.append(f'"{m.name}": {i.name}')
        out.append(f'        info = ffi.new("{info.name} *", {{{", ".join(fields)}}})')
        for o in outputs:
            out.append(f'        {_snake(o.name)} = ffi.new("MimiNode *")')
        args = ", ".join(["instance", "info", *(_snake(o.name) for o in outputs)])
        out.append(
            f'        _check(lib.{create.name}({args}), "{create.name}", "{cls}")'
        )
        out.append(f"        super().__init__({_snake(outputs[0].name)}[0])")
        for o in outputs[1:]:
            t = self._output_class(o) or "Node"
            name = _snake(o.name)
            out.append(f'        self.{name} = cast("{t}", NodeCore.adopt({name}[0]))')
        # The tree as the call left it.
        for o in outputs:
            parent = o.attrs.get("parent")
            if parent is not None:
                out.append(f"        {attr(parent)}._took(self.{_snake(o.name)})")
        for i in inputs:
            reparents = i.member.attrs.get("reparents")
            if reparents is None:
                continue
            line = f"{attr(reparents)}._took({i.name})"
            if i.member.optional:
                out.append(f"        if {i.name} is not None:")
                out.append(f"            {line}")
            else:
                out.append(f"        {line}")
        # What the setters read back, as the info set it.
        for i in inputs:
            setter = setter_names.get(i.name)
            if setter is None or not i.member.is_string:
                continue
            if self._mirror(setter, cls) is None:
                # GAP: the extension's setters have no getters; the value is
                # kept here.
                out.append(f'        self._values["{i.name}"] = {i.name} or ""')
        for name in self._kept_inputs(create):
            out.append(f"        self._{name} = {name}")
        out.append("        self._configure(options)")

        for name, setter in setter_names.items():
            out.append("")
            out += self._setter(setter, name, cls)
        return out

    def _setter(self, c: Command, name: str, cls: str) -> list[str]:
        value = c.params[1]
        if value.is_platform_text:
            raise RegistryError(f"{c.name}: platform text isn't bound yet")
        if not value.is_string:
            raise RegistryError(
                f"{c.name}: only string setters are bound yet, not {value.type_name}"
            )
        t = "str | os.PathLike[str]" if value.is_path else "str"
        get_t = "str"
        convert = "path_bytes(value)" if value.is_path else "utf8(value)"
        mirror = self._mirror(c, cls)
        out = ["    @property", f"    def {name}(self) -> {get_t}:"]
        out += self.api.doc(c.comment, "        ")
        if mirror is not None:
            out.append(f"        return {mirror[1]}")
        else:
            out.append(f'        return cast("str", self._values.get("{name}", ""))')
        out += [
            "",
            f"    @{name}.setter",
            f"    def {name}(self, value: {t}) -> None:",
            f'        text = ffi.new("char[]", {convert})',
            f'        _check(lib.{c.name}(self._handle, text), "{c.name}", "{cls}")',
        ]
        if mirror is None:
            out.append(f'        self._values["{name}"] = str(value)')
        return out
