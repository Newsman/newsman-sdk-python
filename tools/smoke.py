"""Checks an INSTALLED newsman-sdk: run it with the Python the wheel was installed in.

    python tools/smoke.py            # the async client must work (httpx or httpx2 installed)
    python tools/smoke.py --no-async # the async client must say that httpx is missing

It makes no network call: the fake API of the package answers. CI runs it against the built
wheel on the oldest and the newest supported Python, with and without the async extra.
"""

from __future__ import annotations

import asyncio
import importlib.util
import pathlib
import subprocess
import sys


def main() -> int:
    import newsman
    from newsman.testing import MockApi

    without_async = "--no-async" in sys.argv
    source = pathlib.Path(__file__).resolve().parent.parent / "src"
    installed = pathlib.Path(newsman.__file__).resolve()
    if source in installed.parents:
        print(f"newsman was imported from the source tree ({installed}), not from an install.")
        return 1

    # The blocking client, with nothing but the standard library.
    api = MockApi().reply([{"list_id": 1000, "list_name": "Shop"}])
    lists = api.client().list.all()
    assert lists == [{"list_id": 1000, "list_name": "Shop"}], lists
    assert api.last_request is not None
    assert api.last_request.operation == "list.all"

    # The data files travel in the wheel.
    from newsman import operations
    from newsman.reference import describe_operation

    assert len(operations.ids()) > 100
    described = describe_operation("subscriber.saveSubscribe")
    assert described is not None
    assert described["python"]
    files = importlib.util.find_spec("newsman")
    assert files is not None
    assert files.origin is not None
    assert (pathlib.Path(files.origin).parent / "py.typed").is_file()

    has_httpx = any(importlib.util.find_spec(name) for name in ("httpx2", "httpx"))
    if without_async:
        assert not has_httpx, "httpx is installed, but --no-async was asked"
        said = ""
        try:
            newsman.AsyncNewsman("1-testkey")
        except newsman.InvalidArgumentError as error:
            said = error.message
        assert "newsman-sdk[async]" in said, "AsyncNewsman did not say that httpx is missing"
    else:
        assert has_httpx, 'neither httpx2 nor httpx is installed: pip install "newsman-sdk[async]"'

        async def work() -> object:
            fake = MockApi().reply([{"list_id": 2000}])

            return await fake.async_client().list.all()

        assert asyncio.run(work()) == [{"list_id": 2000}]

    # The command line tool is installed with the package.
    answer = subprocess.run(
        [sys.executable, "-m", "newsman", "--version"], capture_output=True, text=True, check=False
    )
    assert answer.returncode == 0, answer.stderr
    assert newsman.__version__ in answer.stdout, answer.stdout

    kind = "no async" if without_async else "async"
    version = ".".join(str(part) for part in sys.version_info[:3])
    print(f"newsman-sdk {newsman.__version__} works on Python {version} ({kind}).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
