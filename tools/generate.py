"""Generates the endpoint code and the operation registry from the OpenAPI spec snapshot.

    uv run tools/generate.py            writes the files
    uv run tools/generate.py --check    writes nothing, exits 1 when a file would change

Input:  resources/openapi/newsman-v2.en.json
Output: src/newsman/_generated/registry.py   what the client needs at run time (verb, parameter
                                             types, rate limits)
        src/newsman/_generated/api.py        one class per API namespace, blocking
        src/newsman/_generated/async_api.py  the same classes for the async client
        src/newsman/_generated/docs.json     what the CLI and the AI tools show (texts, errors,
                                             examples)

The generated files are excluded from ruff, so the output of this script is final.
"""

from __future__ import annotations

import json
import keyword
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NoReturn

from result_types import RESULT_TYPES

ROOT = Path(__file__).resolve().parent.parent
CHECK = "--check" in sys.argv

HEADER = (
    "# This file is generated from the NewsMAN OpenAPI spec by tools/generate.py.\n"
    '# Do not edit it by hand: change the generator and run "uv run tools/generate.py".\n'
)


def fail(message: str) -> NoReturn:
    sys.stderr.write(message + "\n")
    sys.exit(2)


@dataclass
class Param:
    required: bool
    types: list[str]
    description: str
    example: Any
    has_example: bool


@dataclass
class Operation:
    id: str
    namespace: str
    method: str
    http: str
    summary: str
    description: str
    params: dict[str, Param]
    return_types: list[str]
    return_description: str
    response_example: Any
    has_response_example: bool
    errors: list[dict[str, Any]]
    rate: dict[str, Any] | None
    csv: bool
    deprecated: bool
    variants: list[tuple[str, bool]] = field(default_factory=list)


# --------------------------------------------------------------------------------------------------
# Read the spec into a flat list of operations.
# --------------------------------------------------------------------------------------------------


def schema_types(schema: Any) -> list[str]:
    """Sorted JSON type names of a schema."""
    types: list[str] = []
    if not isinstance(schema, dict):
        return types
    if isinstance(schema.get("anyOf"), list):
        for sub in schema["anyOf"]:
            types += schema_types(sub)
    if "type" in schema:
        found = schema["type"]
        types += found if isinstance(found, list) else [found]

    return sorted({str(name) for name in types})


def clean_text(text: str) -> str:
    return re.sub(r"\r\n?", "\n", text).strip()


def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", clean_text(text)).strip()


def snake(name: str) -> str:
    """saveSubscribe -> save_subscribe, saveOrdersFromXML -> save_orders_from_xml."""
    out = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()
    out = re.sub(r"[^a-z0-9_]+", "_", out)

    return out + "_" if keyword.iskeyword(out) else out


def pascal(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in re.split(r"[_\-\s]+", name))


def read_spec() -> tuple[dict[str, Any], list[Operation]]:
    spec = json.loads((ROOT / "resources/openapi/newsman-v2.en.json").read_text("utf-8"))
    if not isinstance(spec, dict) or "paths" not in spec:
        fail("The spec snapshot could not be read.")

    operations: dict[str, Operation] = {}
    for path, item in spec["paths"].items():
        for verb, op in item.items():
            if not isinstance(op, dict) or "operationId" not in op:
                continue
            op_id = str(op["operationId"])
            match = re.fullmatch(r"([a-z][a-z0-9]*)\.([A-Za-z][A-Za-z0-9_]*)", op_id)
            if match is None:
                fail(f"Unexpected operation id: {op_id}")
            namespace, method = match.group(1), match.group(2)
            if f"/v2/{namespace}/{method}" != path:
                fail(f"Path {path} does not match operation id {op_id}")

            accepted = [str(v).upper() for v in op.get("x-newsman-accepted-http", [verb])]
            http = "GET" if "GET" in accepted else "POST"

            every: dict[str, Param] = {}
            for param in op.get("parameters", []):
                as_json = (param.get("content") or {}).get("application/json") or {}
                every[str(param["name"])] = Param(
                    required=bool(param.get("required")),
                    types=schema_types(param.get("schema") or as_json.get("schema")),
                    description=one_line(str(param.get("description", ""))),
                    example=param.get("example", as_json.get("example")),
                    has_example="example" in param or "example" in as_json,
                )
            body = ((op.get("requestBody") or {}).get("content") or {}).get("application/json")
            if body is not None:
                body_example = body.get("example")
                schema = body.get("schema") or {}
                required = schema.get("required", [])
                for name, sub in (schema.get("properties") or {}).items():
                    has_example = isinstance(body_example, dict) and name in body_example
                    every[name] = Param(
                        required=name in required,
                        types=schema_types(sub),
                        description=one_line(str(sub.get("description", ""))),
                        example=body_example[name] if has_example else None,
                        has_example=has_example,
                    )

            # Required parameters first, in spec order.
            params = {name: param for name, param in every.items() if param.required}
            params.update({name: param for name, param in every.items() if not param.required})
            for name in params:
                if not name.isidentifier() or keyword.iskeyword(name) or not name.isascii():
                    fail(f"Parameter name of {op_id} that cannot be a Python argument: {name}")
                if name in ("self", "cls"):
                    fail(f"Parameter name of {op_id} that clashes with Python: {name}")

            ok = (op.get("responses") or {}).get("200") or {}
            ok_json = (ok.get("content") or {}).get("application/json") or {}

            errors = [
                {
                    "code": int(error["code"]),
                    "message": one_line(str(error["message"])),
                    "description": one_line(str(error.get("description", ""))),
                }
                for error in op.get("x-newsman-errors", [])
            ]

            rate_in = op.get("x-newsman-rate-limit")
            rate: dict[str, Any] | None = None
            if isinstance(rate_in, dict):
                if rate_in.get("exempt"):
                    rate = {"exempt": True}
                else:
                    rate = {
                        "count": int(rate_in["count"]),
                        "per": str(rate_in["per"]),
                        "shared_with": list(rate_in.get("shared_with", [])),
                    }

            operations[op_id] = Operation(
                id=op_id,
                namespace=namespace,
                method=method,
                http=http,
                summary=one_line(str(op.get("summary", ""))),
                description=clean_text(str(op.get("description", ""))),
                params=params,
                return_types=schema_types(ok_json.get("schema")),
                return_description=one_line(str(ok.get("description", ""))),
                response_example=ok_json.get("example"),
                has_response_example="example" in ok_json,
                errors=errors,
                rate=rate,
                csv="csv" in op.get("x-newsman-output-formats", []),
                deprecated=bool(op.get("deprecated")),
            )

    return spec, [operations[key] for key in sorted(operations)]


# --------------------------------------------------------------------------------------------------
# Render.
# --------------------------------------------------------------------------------------------------

SECONDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}

# JSON type name => Python annotation, in the order they are written.
PY_TYPES = {
    "integer": "int",
    "number": "float",
    "string": "str",
    "boolean": "bool",
    "array": "Sequence[Any]",
    "object": "Mapping[str, Any]",
    "null": "None",
}
PY_RESULT_TYPES = {**PY_TYPES, "array": "list[Any]", "object": "dict[str, Any]"}

#: Parameters that hold a date. The description types them as text; a ``datetime.date`` or a
#: ``datetime.datetime`` is accepted too (the encoder writes it as text), so the hint says so.
DATE_PARAMS = frozenset({"date", "since", "start_date", "stop_date"})


def param_type(name: str, types: list[str]) -> str:
    annotation = py_type(types, PY_TYPES)
    parts = annotation.split(" | ")
    if name in DATE_PARAMS and "str" in parts:
        parts.insert(parts.index("str") + 1, "datetime.date")

    return " | ".join(parts)


def py_type(types: list[str], table: dict[str, str]) -> str:
    out: list[str] = []
    for name, mapped in table.items():
        if name in types and mapped not in out:
            out.append(mapped)
    if "int" in out and "float" in out:
        out.remove("int")

    return " | ".join(out) if out else "Any"


def wrap(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        trimmed = paragraph.rstrip()
        if trimmed == "":
            lines.append("")
            continue
        line = ""
        for word in trimmed.split(" "):
            if line != "" and len(line) + 1 + len(word) > width:
                lines.append(line)
                line = word
            else:
                line = word if line == "" else f"{line} {word}"
        lines.append(line)

    return lines


def docstring(lines: list[str], indent: str) -> str:
    """A docstring that cannot be ended or changed by what the API description holds."""
    safe = [line.replace("\\", "\\\\").replace('"""', '\\"\\"\\"') for line in lines]
    while safe and safe[-1] == "":
        safe.pop()
    if len(safe) == 1 and not safe[0].endswith('"'):
        return f'{indent}"""{safe[0]}"""\n'
    body = "\n".join(f"{indent}{line}".rstrip() for line in safe)

    return f'{indent}"""{body.lstrip()}\n{indent}"""\n'


def render_registry(spec: dict[str, Any], operations: list[Operation]) -> str:
    default_rate = (spec.get("x-newsman-rate-limits") or {}).get(
        "default", {"count": 1000, "per": "minute"}
    )
    if default_rate["per"] not in SECONDS:
        fail(f"Unknown rate limit period: {default_rate['per']}")

    out = HEADER + "\n"
    out += "from __future__ import annotations\n\n"
    out += "from typing import Final\n\n"
    out += (
        '#: operation id => (HTTP verb, parameter => JSON types joined by "|", number of required\n'
        "#: parameters (they come first))\n"
    )
    out += "OPERATIONS: Final[dict[str, tuple[str, dict[str, str], int]]] = {\n"
    for op in operations:
        types = ", ".join(f'"{name}": "{"|".join(p.types)}"' for name, p in op.params.items())
        required = sum(1 for p in op.params.values() if p.required)
        out += f'    "{op.id}": ("{op.http}", {{{types}}}, {required}),\n'
    out += "}\n\n"

    out += "#: operation id => the Python method name (the same for both clients)\n"
    out += "METHOD_NAMES: Final[dict[str, str]] = {\n"
    for op in operations:
        out += f'    "{op.id}": "{namespace_attribute(op.namespace)}.{snake(op.method)}",\n'
    out += "}\n\n"

    out += "#: (calls, seconds) for all operations together\n"
    out += (
        f"ACCOUNT_RATE_LIMIT: Final = ({default_rate['count']}, {SECONDS[default_rate['per']]})\n\n"
    )
    out += (
        "#: operation id => (bucket shared by the listed operations, calls, seconds); replaces the\n"
        "#: account limit\n"
    )
    out += "METHOD_RATE_LIMITS: Final[dict[str, tuple[str, int, int]]] = {\n"
    exempt: list[str] = []
    for op in operations:
        if op.rate is None:
            continue
        if op.rate.get("exempt"):
            exempt.append(op.id)
            continue
        per = SECONDS.get(op.rate["per"])
        if per is None:
            fail(f"Unknown rate limit period in {op.id}: {op.rate['per']}")
        group = sorted({op.id, *op.rate["shared_with"]})
        out += f'    "{op.id}": ("{",".join(group)}", {op.rate["count"]}, {per}),\n'
    out += "}\n\n"
    out += "#: operations that count against no limit\n"
    out += "RATE_LIMIT_EXEMPT: Final[frozenset[str]] = frozenset({\n"
    for op_id in exempt:
        out += f'    "{op_id}",\n'
    out += "})\n\n"
    out += "#: operations that can answer with CSV text\n"
    out += "CSV_OPERATIONS: Final[frozenset[str]] = frozenset({\n"
    for op in operations:
        if op.csv:
            out += f'    "{op.id}",\n'
    out += "})\n"

    return out


def render_docs(operations: list[Operation]) -> str:
    docs: dict[str, Any] = {}
    for op in operations:
        params: dict[str, Any] = {}
        for name, param in op.params.items():
            params[name] = (
                {"description": param.description, "example": param.example}
                if param.has_example
                else {"description": param.description}
            )
        returns: dict[str, Any] = {
            "types": "|".join(op.return_types),
            "description": op.return_description,
        }
        if op.has_response_example:
            returns["example"] = op.response_example
        entry: dict[str, Any] = {
            "summary": op.summary,
            "description": "" if op.description == op.summary else op.description,
            "params": params,
            "returns": returns,
            "errors": op.errors,
        }
        if op.rate is not None:
            entry["rate_limit"] = op.rate
        if op.csv:
            entry["csv"] = True
        if op.deprecated:
            entry["deprecated"] = True
        docs[op.id] = entry

    return json.dumps(docs, ensure_ascii=False, indent=1) + "\n"


def namespace_attribute(namespace: str) -> str:
    """The attribute of the client: "import" is a reserved word in Python, so it is import_."""
    return namespace + "_" if keyword.iskeyword(namespace) else namespace


def result_type(op: Operation, used: set[str]) -> str:
    override = RESULT_TYPES.get(op.id)
    if override is not None:
        used.update(re.findall(r"\b[A-Z][A-Za-z0-9]*\b", override))

        return override

    return py_type(op.return_types, PY_RESULT_TYPES)


def method_doc(op: Operation, csv: bool, is_async: bool) -> list[str]:
    doc: list[str] = []
    summary = re.sub(r"\.$", "", op.summary)
    doc += wrap(summary + (", as CSV text." if csv else "."), 92)
    if op.description not in ("", op.summary):
        doc += ["", *wrap(op.description, 92)]
    doc += ["", f"API operation: {op.id} ({op.http})" + (", CSV output" if csv else "")]
    if op.rate is not None:
        if op.rate.get("exempt"):
            doc.append("Rate limit: not counted against the account limit.")
        else:
            shared = op.rate["shared_with"]
            doc.append(
                f"Rate limit: {op.rate['count']} calls per {op.rate['per']}"
                + ("." if not shared else f", shared with {', '.join(shared)}.")
            )
    doc.append("")
    for name, param in op.params.items():
        text = param.description or name
        if param.required and "null" in param.types:
            text += " NewsMAN requires it; the SDK sends null when it is left out."
        lines = wrap(f":param {name}: {text}", 90)
        doc += [lines[0], *(f"    {line}" for line in lines[1:])]
    if csv:
        doc.append(":returns: The CSV text")
    elif op.return_description != "":
        lines = wrap(f":returns: {op.return_description}", 90)
        doc += [lines[0], *(f"    {line}" for line in lines[1:])]

    codes: dict[int, list[str]] = {}
    for error in op.errors:
        if error["code"] == 407:
            continue
        messages = codes.setdefault(error["code"], [])
        if error["message"] not in messages:
            messages.append(error["message"])
    if not codes:
        doc.append(":raises ApiError: When NewsMAN refuses the call")
    else:
        doc.append(":raises ApiError: When NewsMAN refuses the call. Codes of this operation:")
        doc.append("")
        for code, messages in codes.items():
            text = f"{code}: {' / '.join(messages[:3])}" + (" / ..." if len(messages) > 3 else "")
            for index, line in enumerate(wrap(text, 86)):
                doc.append(f"    {'- ' if index == 0 else '  '}{line}")
        doc.append("")
    doc.append(
        ":raises NewsmanError: For every other failure (network, unexpected response, bad input)"
    )
    if op.deprecated:
        doc += ["", ".. deprecated:: Marked as deprecated by NewsMAN"]

    return doc


def render_api(spec: dict[str, Any], operations: list[Operation], is_async: bool) -> str:
    tag_descriptions = {
        str(tag["name"]): one_line(str(tag.get("description", ""))) for tag in spec.get("tags", [])
    }
    by_namespace: dict[str, list[Operation]] = {}
    for op in operations:
        by_namespace.setdefault(op.namespace, []).append(op)

    used: set[str] = set()
    prefix = "Async" if is_async else ""
    classes = ""
    attributes = ""
    assignments = ""

    for namespace, ops in by_namespace.items():
        class_name = f"{prefix}{pascal(namespace)}Api"
        names: set[str] = set()
        methods = ""

        for op in ops:
            result = result_type(op, used)
            variants = [(snake(op.method), False)]
            if op.csv:
                variants.append((snake(op.method).rstrip("_") + "_csv", True))
            op.variants = variants

            for name, csv in variants:
                if name in names:
                    fail(f"Method name clash in {class_name}: {name}")
                if name in ("list", "dict", "int", "float", "str", "bool"):
                    fail(
                        f"Method name of {class_name} that hides a type used in annotations: {name}"
                    )
                names.add(name)

                arguments = ""
                items = ""
                for param_name, param in op.params.items():
                    annotation = param_type(param_name, param.types)
                    if not param.required:
                        arguments += f"        {param_name}: {annotation} | NotGiven = NOT_GIVEN,\n"
                    elif "null" in param.types:
                        arguments += f"        {param_name}: {annotation} = None,\n"
                    else:
                        arguments += f"        {param_name}: {annotation},\n"
                    items += f'                "{param_name}": {param_name},\n'

                returns = "str" if csv else result
                caller = "call_csv" if csv else "call"
                signature = (
                    "(self)"
                    if arguments == ""
                    else f"(\n        self,\n        *,\n{arguments}    )"
                )
                methods += (
                    f"    {'async ' if is_async else ''}def {name}{signature} -> {returns}:\n"
                )
                methods += docstring(method_doc(op, csv, is_async), "        ")
                call = f"self._caller.{caller}("
                if items == "":
                    call += f'"{op.id}")'
                else:
                    call += f'\n            "{op.id}",\n            {{\n{items}            }},\n        )'
                if is_async:
                    call = f"await {call}"
                if csv:
                    methods += f"        return {call}\n\n"
                else:
                    methods += f"        result: {returns} = {call}\n\n        return result\n\n"

        class_doc = tag_descriptions.get(namespace, "")
        attribute = namespace_attribute(namespace)
        first = f'The "{namespace}" namespace of the NewsMAN API' + (
            "." if class_doc == "" else f": {class_doc[:1].lower()}{class_doc[1:].rstrip('.')}."
        )
        classes += f"class {class_name}:\n"
        classes += docstring(
            [*wrap(first, 92), "", f"Reached through ``newsman.{attribute}``."], "    "
        )
        classes += '\n    __slots__ = ("_caller",)\n\n'
        classes += f"    def __init__(self, caller: {prefix}ApiCaller) -> None:\n"
        classes += "        self._caller = caller\n\n"
        classes += methods.rstrip() + "\n\n\n"

        note = class_doc if class_doc != "" else f'The "{namespace}" namespace.'
        attributes += f"    #: {note}\n    {attribute}: {class_name}\n"
        assignments += f"        self.{attribute} = {class_name}(caller)\n"

    out = HEADER + "\n"
    out += "from __future__ import annotations\n\n"
    out += "import datetime\n"
    out += "from collections.abc import Mapping, Sequence\n"
    out += "from typing import TYPE_CHECKING, Any, Protocol\n\n"
    out += "from .._not_given import NOT_GIVEN, NotGiven\n\n"
    out += "if TYPE_CHECKING:\n"
    if used:
        out += "    from ..types import (\n"
        for name in sorted(used):
            out += f"        {name},\n"
        out += "    )\n"
    else:
        out += "    pass\n"
    out += "\n\n"
    out += f"class {prefix}ApiCaller(Protocol):\n"
    out += '    """What the generated classes need from the client."""\n\n'
    if is_async:
        out += "    async def call(self, operation: str, params: Mapping[str, Any] | None = None, /) -> Any: ...\n\n"
        out += "    async def call_csv(self, operation: str, params: Mapping[str, Any] | None = None, /) -> str: ...\n"
    else:
        out += "    def call(self, operation: str, params: Mapping[str, Any] | None = None, /) -> Any: ...\n\n"
        out += "    def call_csv(self, operation: str, params: Mapping[str, Any] | None = None, /) -> str: ...\n"
    out += "\n\n"
    out += classes
    out += f"class {prefix}Apis:\n"
    out += '    """One object per API namespace. The client carries them all."""\n\n'
    out += attributes
    out += f"\n    def _init_apis(self, caller: {prefix}ApiCaller) -> None:\n"
    out += assignments

    return out


def main() -> None:
    spec, operations = read_spec()
    for op_id in RESULT_TYPES:
        if op_id not in {op.id for op in operations}:
            fail(f"tools/result_types.py names an operation the spec does not have: {op_id}")

    files = {
        "src/newsman/_generated/registry.py": render_registry(spec, operations),
        "src/newsman/_generated/docs.json": render_docs(operations),
        "src/newsman/_generated/api.py": render_api(spec, operations, is_async=False),
        "src/newsman/_generated/async_api.py": render_api(spec, operations, is_async=True),
        "src/newsman/_generated/__init__.py": HEADER,
    }

    changed = 0
    for relative, content in files.items():
        target = ROOT / relative
        current = target.read_text("utf-8") if target.exists() else None
        if current == content:
            continue
        changed += 1
        if CHECK:
            print(f"would change {relative}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, "utf-8")

    namespaces = len({op.namespace for op in operations})
    print(
        f"{len(operations)} operations in {namespaces} namespaces; {changed}"
        + (" file(s) would change" if CHECK else " file(s) written")
    )
    sys.exit(1 if CHECK and changed > 0 else 0)


if __name__ == "__main__":
    main()
