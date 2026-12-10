"""Compares the live NewsMAN OpenAPI spec with the snapshot in resources/openapi/.

uv run tools/spec_update.py            reports the differences, exits 1 when there are any
uv run tools/spec_update.py --write    also replaces the snapshot; run tools/generate.py after
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, NoReturn

SPEC_URL = "https://api.newsman.app/docs/spec/en"
SNAPSHOT = Path(__file__).resolve().parent.parent / "resources/openapi/newsman-v2.en.json"
WRITE = "--write" in sys.argv


def fail(message: str) -> NoReturn:
    sys.stderr.write(message + "\n")
    sys.exit(2)


def stable(value: Any) -> str:
    """A value with its object keys sorted, so two values can be compared as text."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def operations_of(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """operation id => what matters to the SDK"""
    out: dict[str, dict[str, Any]] = {}
    for item in spec["paths"].values():
        for op in item.values():
            if not isinstance(op, dict) or "operationId" not in op:
                continue
            params: dict[str, Any] = {}
            for param in op.get("parameters", []):
                as_json = (param.get("content") or {}).get("application/json") or {}
                params[str(param["name"])] = {
                    "required": bool(param.get("required")),
                    "schema": param.get("schema") or as_json.get("schema"),
                }
            body = ((op.get("requestBody") or {}).get("content") or {}).get("application/json")
            schema = (body or {}).get("schema") or {}
            for name, sub in (schema.get("properties") or {}).items():
                rest = {key: value for key, value in sub.items() if key != "description"}
                params[name] = {"required": name in schema.get("required", []), "schema": rest}
            errors = sorted(f"{e['code']} {e['message']}" for e in op.get("x-newsman-errors", []))
            ok = ((op.get("responses") or {}).get("200") or {}).get("content") or {}

            out[str(op["operationId"])] = {
                "http": op.get("x-newsman-accepted-http"),
                "params": params,
                "response": (ok.get("application/json") or {}).get("schema"),
                "errors": errors,
                "rate": op.get("x-newsman-rate-limit"),
                "formats": op.get("x-newsman-output-formats"),
                "deprecated": bool(op.get("deprecated")),
            }

    return out


def main() -> int:
    request = urllib.request.Request(
        SPEC_URL, headers={"User-Agent": "newsman-sdk-python spec check"}
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
            live = response.read().decode("utf-8")
    except (urllib.error.URLError, OSError) as error:
        fail(f"The live spec could not be downloaded ({error}).")

    snapshot = SNAPSHOT.read_text("utf-8")
    try:
        live_spec = json.loads(live)
        snapshot_spec = json.loads(snapshot)
    except ValueError:
        fail("The live spec or the snapshot is not a readable OpenAPI document.")
    if not isinstance(live_spec.get("paths"), dict):
        fail("The live spec or the snapshot is not a readable OpenAPI document.")

    before = operations_of(snapshot_spec)
    after = operations_of(live_spec)
    differences = 0

    for op_id in sorted(set(after) - set(before)):
        print(f"ADDED    {op_id}")
        differences += 1
    for op_id in sorted(set(before) - set(after)):
        print(f"REMOVED  {op_id}")
        differences += 1
    for op_id in sorted(set(after) & set(before)):
        was, now = before[op_id], after[op_id]
        for aspect in now:
            if stable(now[aspect]) == stable(was[aspect]):
                continue
            if aspect == "params":
                added = [name for name in now["params"] if name not in was["params"]]
                removed = [name for name in was["params"] if name not in now["params"]]
                detail = "".join(f" +{name}" for name in added)
                detail += "".join(f" -{name}" for name in removed)
                print(f"CHANGED  {op_id} params{detail or ' (types or required flags)'}")
            else:
                print(f"CHANGED  {op_id} {aspect}")
            differences += 1

    text_only = differences == 0 and live != snapshot
    if text_only:
        print("Only texts or examples changed (descriptions, code samples).")
    if differences == 0 and not text_only:
        print("The live spec and the snapshot are identical.")

        return 0
    if WRITE:
        SNAPSHOT.write_text(live, "utf-8")
        print('Snapshot replaced. Run "uv run tools/generate.py", then review the diff.')

        return 0
    print(
        f'{differences} difference(s). Run "uv run tools/spec_update.py --write" and '
        '"uv run tools/generate.py" to take them in.'
    )

    return 1


if __name__ == "__main__":
    sys.exit(main())
