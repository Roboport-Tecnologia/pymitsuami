"""Writes mitsuami.raw's generated part: the C API one to one, typed.

`_api.py` binds every command from the compiled module under the
header's own name, and gives every constant its value as the registry
does. `_api.pyi` types them, with each command's documentation.
"""

from __future__ import annotations

from .cffi_writer import HEADER_NOTE, core_commands
from .registry import Registry, Variable

INT_TYPES = {
    "int32_t",
    "uint8_t",
    "uint32_t",
    "int64_t",
    "uint64_t",
    "size_t",
    "char",
}
FLOAT_TYPES = {"float", "double"}


def _is_int(registry: Registry, type_name: str) -> bool:
    return (
        type_name in INT_TYPES
        or type_name in registry.basetypes
        or type_name in registry.bitmasks
        or type_name in registry.enum_types
    )


def py_type(registry: Registry, var: Variable) -> str:
    """The Python type a parameter takes."""
    if var.pointers or var.array is not None:
        # cffi passes bytes as a char array; NUL-terminated as C wants.
        return "bytes | CData" if var.is_string else "CData"
    if var.type_name in FLOAT_TYPES:
        return "float"
    if _is_int(registry, var.type_name):
        return "int"
    return "CData"  # Handles, structs by value, function pointers.


def return_type(registry: Registry, type_name: str) -> str:
    if type_name == "void":
        return "None"
    if type_name in FLOAT_TYPES:
        return "float"
    if _is_int(registry, type_name):
        return "int"
    return "CData"


def _doc(text: str, indent: str) -> list[str]:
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


def _constants(registry: Registry) -> list[tuple[str, int | str]]:
    values: list[tuple[str, int | str]] = []
    for group in registry.enums.values():
        values.extend((v.name, v.value) for v in group.values)
    values.extend((v.name, v.value) for v in registry.constants)
    return values


def _literal(value: int | str) -> str:
    return repr(value)


def write_api(registry: Registry) -> str:
    out = [
        f'"""{HEADER_NOTE}"""',
        "",
        "from typing import Final",
        "",
        "from mitsuami._mimi import ffi as _ffi",
        "from mitsuami._mimi import lib as _lib",
        "",
        "# What cffi gives for C's values: pointers, handles, structs.",
        "CData = _ffi.CData",
        "",
        "# The API these bindings were generated for.",
        f"API_VERSION: Final = {registry.api_version()!r}",
        "",
        "# The core's functions, in the order the module's loader takes them.",
        "CORE_FUNCTIONS: Final = (",
    ]
    out.extend(f'    "{c.name}",' for c in core_commands(registry))
    out.append(")")
    out.append("")
    for name, value in _constants(registry):
        out.append(f"{name}: Final = {_literal(value)}")
    out.append("")
    for command in registry.commands.values():
        out.append(f"{command.name} = _lib.{command.name}")
    out.append("")
    for helper in registry.helpers:
        params = ", ".join(p.name for p in helper.params)
        out.append("")
        out.append(f"def {helper.name}({params}):")
        fields: list[str] = []
        for s in helper.sets:
            source = s.param if s.param is not None else s.value
            fields.append(f'"{s.member}": {source}')
        out.append(
            f'    return _ffi.new("{helper.returns} *", {{{", ".join(fields)}}})[0]'
        )
        out.append("")
    return "\n".join(out)


def write_stub(registry: Registry) -> str:
    out = [
        f'"""{HEADER_NOTE}"""',
        "",
        "from typing import Any, Final",
        "",
        "# What cffi gives for C's values: pointers, handles, structs. Their",
        "# fields are C's, which no Python type describes: Any, as in C.",
        "type CData = Any",
        "",
        f"API_VERSION: Final = {registry.api_version()!r}",
        "CORE_FUNCTIONS: Final[tuple[str, ...]]",
        "",
    ]
    for name, value in _constants(registry):
        out.append(f"{name}: Final = {_literal(value)}")
    out.append("")
    for command in registry.commands.values():
        params = [f"{p.name}: {py_type(registry, p)}" for p in command.params]
        if params:
            params.append("/")
        ret = return_type(registry, command.return_type)
        out.append(f"def {command.name}({', '.join(params)}) -> {ret}:")
        doc = _doc(command.comment, "    ")
        out.extend(doc or ["    ..."])
        if doc:
            out.append("    ...")
    for helper in registry.helpers:
        params = [f"{p.name}: {py_type(registry, p)}" for p in helper.params]
        out.append(f"def {helper.name}({', '.join(params)}) -> CData:")
        out.extend(_doc(helper.comment, "    "))
        out.append("    ...")
    out.append("")
    return "\n".join(out)
