"""Reads mitsuami's registry: mimi.xml and the extensions' fragments.

The registry is laid out as OpenXR's xr.xml. A fragment has the same
elements as mimi.xml, and its <extension> says which of them it adds;
values it adds to the core's enums carry `extends`. What a binding may do
with a type, a command or a value comes from the facts here, never from
names (mitsuami-ffi's DESIGN.md §12a).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

# The C type every enum of the API has: the header gives each enum as an
# int32_t typedef with its values beside it (DESIGN.md §7).
ENUM_C_TYPE = "int32_t"


class RegistryError(Exception):
    """The registry lacks something every registry has."""


def _find(element: ET.Element, path: str) -> ET.Element:
    """A child element that must be there."""
    child = element.find(path)
    if child is None:
        text = ET.tostring(element, encoding="unicode")[:200]
        raise RegistryError(f"no <{path}> in {text}")
    return child


def _child(element: ET.Element, tag: str) -> tuple[ET.Element, str]:
    """A child element that must be there, and its text."""
    child = _find(element, tag)
    if child.text is None or child.text == "":
        raise RegistryError(f"an empty <{tag}>")
    return child, child.text


def _text(element: ET.Element) -> str:
    """An element's C text, its <comment> left out."""
    parts = [element.text or ""]
    for child in element:
        if child.tag != "comment":
            parts.append("".join(child.itertext()))
        parts.append(child.tail or "")
    return " ".join("".join(parts).split())


def _comment(element: ET.Element) -> str:
    comment = element.find("comment")
    if comment is not None and comment.text is not None:
        return comment.text.strip()
    return element.get("comment", "").strip()


@dataclass
class Variable:
    """A struct's member, a command's parameter or a helper's parameter."""

    name: str
    type_name: str  # The base type: `char` for `const char*`.
    decl: str  # The C declaration, the name included: `const char* text`.
    pointers: int
    const: bool
    array: str | None  # The array's length, a number or a constant's name.
    attrs: dict[str, str]
    comment: str

    @property
    def optional(self) -> bool:
        return self.attrs.get("optional") == "true"

    @property
    def is_string(self) -> bool:
        return (
            self.type_name == "char"
            and self.pointers == 1
            and self.attrs.get("len") == "null-terminated"
        )

    @property
    def is_path(self) -> bool:
        return self.attrs.get("path") == "true"

    @property
    def is_platform_text(self) -> bool:
        """Text in the platform's own encoding that isn't a path (a launch's
        arguments): on Unix its bytes, on Windows WTF-8."""
        return self.attrs.get("encoding") == "platform"

    @staticmethod
    def parse(element: ET.Element) -> Variable:
        name_el, name = _child(element, "name")
        type_el, type_name = _child(element, "type")
        decl = _text(element)
        before_name = (element.text or "") + type_name + (type_el.tail or "")
        enum_el = element.find("enum")
        array: str | None = None
        if enum_el is not None and enum_el.text is not None:
            array = enum_el.text
        else:
            match = re.search(r"\[(\d+)\]", name_el.tail or "")
            if match:
                array = str(match.group(1))
        return Variable(
            name=name,
            type_name=type_name,
            decl=decl,
            pointers=before_name.count("*"),
            const="const" in (element.text or ""),
            array=array,
            attrs=dict(element.attrib),
            comment=_comment(element),
        )


@dataclass
class Struct:
    name: str
    members: list[Variable]
    comment: str
    attrs: dict[str, str]
    extension: str | None


@dataclass
class FuncPointer:
    name: str
    decl: str  # The whole typedef.
    comment: str


@dataclass
class Handle:
    name: str
    parent: str | None
    comment: str


@dataclass
class EnumValue:
    name: str
    value: int | str  # A string only for a constant that's one (a name).
    comment: str
    attrs: dict[str, str]
    group: str | None  # The enum it's of; None for a lone constant.
    extension: str | None


@dataclass
class EnumGroup:
    """An enum, a bitmask's bits, or the constants of a registry file."""

    name: str
    kind: str  # "enum", "bitmask" or "constants".
    comment: str
    values: list[EnumValue] = field(default_factory=list)


@dataclass
class Command:
    name: str
    return_type: str
    params: list[Variable]
    comment: str
    attrs: dict[str, str]
    extension: str | None  # None for the core's.

    @property
    def any_thread(self) -> bool:
        return self.attrs.get("thread") == "any"

    @property
    def decl(self) -> str:
        params = ", ".join(p.decl for p in self.params) or "void"
        return f"{self.return_type} {self.name}({params})"


@dataclass
class HelperSet:
    member: str
    param: str | None
    value: str | None


@dataclass
class Helper:
    name: str
    returns: str
    params: list[Variable]
    sets: list[HelperSet]
    comment: str


@dataclass
class Extension:
    name: str
    number: int
    source: Path  # The fragment it came from.
    constants: list[EnumValue]
    types: list[str]
    commands: list[str]


def extension_tag(extension: str) -> str:
    """Its author's tag: `ROP` for `MIMI_ROP_extras`."""
    return extension.split("_")[1]


def parse_value(text: str) -> int | str:
    if text.startswith('"'):
        return text.strip('"')
    return int(text, 0)


@dataclass
class Registry:
    basetypes: dict[str, str] = field(default_factory=dict)  # name -> C type
    bitmasks: dict[str, str | None] = field(default_factory=dict)  # -> its bits
    enum_types: list[str] = field(default_factory=list)
    handles: dict[str, Handle] = field(default_factory=dict)
    funcpointers: dict[str, FuncPointer] = field(default_factory=dict)
    structs: dict[str, Struct] = field(default_factory=dict)
    enums: dict[str, EnumGroup] = field(default_factory=dict)
    constants: list[EnumValue] = field(default_factory=list)
    commands: dict[str, Command] = field(default_factory=dict)
    helpers: list[Helper] = field(default_factory=list)
    extensions: list[Extension] = field(default_factory=list)
    reserved: dict[str, int] = field(default_factory=dict)  # name -> number
    defines: dict[str, str] = field(default_factory=dict)  # name -> C text
    tags: list[str] = field(default_factory=list)  # The authors' tags: ROP.
    type_extensions: dict[str, str] = field(default_factory=dict)  # -> its own
    sources: list[Path] = field(default_factory=list)

    @staticmethod
    def load(core: Path, fragments: list[Path]) -> Registry:
        registry = Registry()
        registry._read(core, is_core=True)
        for fragment in sorted(fragments):
            registry._read(fragment, is_core=False)
        return registry

    def value(self, name: str) -> int | str:
        for group in self.enums.values():
            for value in group.values:
                if value.name == name:
                    return value.value
        for value in self.constants:
            if value.name == name:
                return value.value
        raise KeyError(name)

    def _read(self, path: Path, is_core: bool) -> None:
        self.sources.append(path)
        root = ET.parse(path).getroot()
        # A fragment's types and commands are its extension's: there's one
        # per fragment.
        extension: str | None = None
        if not is_core:
            extension = _find(root, "extensions/extension").get("name")

        for el in root.findall("tags/tag"):
            self.tags.append(el.get("name", ""))

        types = root.find("types")
        for el in types if types is not None else []:
            self._read_type(el, extension)

        for el in root.findall("enums"):
            name = el.get("name", "")
            kind = el.get("type", "constants")
            if kind == "constants":
                for value_el in el.findall("enum"):
                    value = self._value(value_el, None, extension)
                    if value is not None:
                        self.constants.append(value)
                continue
            group = self.enums.setdefault(
                name, EnumGroup(name, kind, el.get("comment", ""))
            )
            for value_el in el.findall("enum"):
                value = self._value(value_el, name, extension)
                if value is not None:
                    group.values.append(value)

        commands = root.find("commands")
        for el in commands if commands is not None else []:
            command = self._command(el, extension)
            self.commands[command.name] = command

        helpers = root.find("helpers")
        for el in helpers if helpers is not None else []:
            self.helpers.append(self._helper(el))

        for el in root.findall("extensions/extension"):
            name = el.get("name", "")
            number = int(el.get("number", "0"))
            if is_core:
                # mimi.xml lists every extension reserved, with or without
                # a fragment here.
                self.reserved[name] = number
                continue
            self.extensions.append(self._extension(el, path))

    def _read_type(self, el: ET.Element, extension: str | None) -> None:
        category = el.get("category")
        name_el = el.find("name")
        name = el.get("name") or (name_el.text if name_el is not None else None)
        if name is None or name == "":
            raise RegistryError(f"a type without a name: {ET.tostring(el)!r}")
        if category == "basetype":
            self.basetypes[name] = _child(el, "type")[1]
        elif category == "bitmask":
            self.bitmasks[name] = el.get("bitvalues")
        elif category == "enum":
            self.enum_types.append(name)
        elif category == "handle":
            self.handles[name] = Handle(name, el.get("parent"), _comment(el))
        elif category == "funcpointer":
            self.funcpointers[name] = FuncPointer(name, _text(el), _comment(el))
        elif category == "struct":
            members = [Variable.parse(m) for m in el.findall("member")]
            attrs = {k: v for k, v in el.attrib.items() if k not in ("name",)}
            self.structs[name] = Struct(name, members, _comment(el), attrs, extension)
        elif category == "define":
            # The macros are the binding's to write by hand
            # (MIMI_MAKE_VERSION and the like); their text is kept for the
            # facts in it (MIMI_CURRENT_API_VERSION's numbers).
            self.defines[name] = _text(el)

    def api_version(self) -> tuple[int, int, int]:
        """The API's version, as MIMI_CURRENT_API_VERSION gives it."""
        text = self.defines["MIMI_CURRENT_API_VERSION"]
        match = re.search(
            r"MIMI_MAKE_VERSION\s*\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", text
        )
        if not match:
            raise RegistryError(f"MIMI_CURRENT_API_VERSION isn't a version: {text}")
        major, minor, patch = (int(g) for g in match.groups())
        return major, minor, patch

    def _value(
        self, el: ET.Element, group: str | None, extension: str | None
    ) -> EnumValue | None:
        text = el.get("value")
        if text is None:
            # A fragment names its own enums' values in <require> without
            # a value, as references: they're read with their enum.
            return None
        return EnumValue(
            name=el.get("name", ""),
            value=parse_value(text),
            comment=el.get("comment", ""),
            attrs={
                k: v
                for k, v in el.attrib.items()
                if k not in ("name", "value", "comment")
            },
            group=group,
            extension=extension,
        )

    def _command(self, el: ET.Element, extension: str | None) -> Command:
        proto = _find(el, "proto")
        return Command(
            name=_child(proto, "name")[1],
            return_type=_child(proto, "type")[1],
            params=[Variable.parse(p) for p in el.findall("param")],
            comment=_comment(el),
            attrs=dict(el.attrib),
            extension=extension,
        )

    def _helper(self, el: ET.Element) -> Helper:
        return Helper(
            name=el.get("name", ""),
            returns=el.get("returns", ""),
            params=[Variable.parse(p) for p in el.findall("param")],
            sets=[
                HelperSet(s.get("member", ""), s.get("param"), s.get("value"))
                for s in el.findall("set")
            ],
            comment=el.get("comment", ""),
        )

    def _extension(self, el: ET.Element, path: Path) -> Extension:
        name = el.get("name", "")
        constants: list[EnumValue] = []
        types: list[str] = []
        commands: list[str] = []
        for req in el.findall("require"):
            for item in req:
                item_name = item.get("name", "")
                if item.tag == "type":
                    types.append(item_name)
                    self.type_extensions[item_name] = name
                elif item.tag == "command":
                    commands.append(item_name)
                elif item.tag == "enum":
                    value = self._value(item, item.get("extends"), name)
                    if value is None:
                        continue
                    if value.group is None:
                        constants.append(value)
                        self.constants.append(value)
                    else:
                        self.enums[value.group].values.append(value)
        return Extension(
            name=name,
            number=int(el.get("number", "0")),
            source=path,
            constants=constants,
            types=types,
            commands=commands,
        )
