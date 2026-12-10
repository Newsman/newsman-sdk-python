"""Imports any number of subscribers into a list and follows the imports until they are done.

    from newsman import Newsman, SubscriberImporter

    importer = SubscriberImporter(Newsman("<user_id>-<api_key>"))
    import_ids = importer.import_(1000, rows)        # rows: a list, a generator, a cursor
    statuses = importer.wait_until_done(import_ids)
    if not SubscriberImporter.all_finished(statuses):
        ...

For async code: :class:`AsyncSubscriberImporter` with an :class:`~newsman.AsyncNewsman`, and
``await`` before the two calls.

NewsMAN accepts at most 100000 lines and 20 MB per call, and 30 import calls per hour.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterable, Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Any, Final, TypedDict

from . import _flow, _source
from ._encoding import _plain
from ._flow import Call, Sleep
from ._js import trim
from ._not_given import NotGiven
from .client import AsyncNewsman, Newsman
from .errors import ImportInterruptedError, InvalidArgumentError
from .types import ImportState

if TYPE_CHECKING:
    from ._flow import Flow
    from .types import ImportStatus

__all__ = ["AsyncSubscriberImporter", "ImportSubscriber", "SubscriberImporter"]


class _ImportSubscriberRequired(TypedDict):
    email: str


class ImportSubscriber(_ImportSubscriberRequired, total=False):
    """One subscriber of an import.

    "email" is required. Any key that is not a standard field is saved as a property of the
    subscriber, so a row can carry more keys than the ones named here:

        {"email": "ana@newsman.dev", "firstname": "Ana", "city": "Cluj"}
    """

    firstname: str | None
    lastname: str | None
    ip: str | None


_DONE = (ImportState.FINISHED, ImportState.ERROR)
#: Bytes kept free in a call for what surrounds the lines in the request body (list, segments,
#: delay).
_BODY_OVERHEAD = 1024


class _Importer:
    """What the two importers share: the limits, and how a set of statuses is read."""

    #: The most lines NewsMAN accepts in one call.
    MAX_LINES_PER_CALL: Final = 100_000
    #: The most bytes NewsMAN accepts in one call.
    MAX_BYTES_PER_CALL: Final = 20_000_000

    _lines_per_call: int
    _bytes_per_call: int
    _now: Callable[[], float]

    def _setup(
        self, lines_per_call: int, bytes_per_call: int, now: Callable[[], float] | None
    ) -> None:
        if not _is_whole(lines_per_call) or not 1 <= lines_per_call <= self.MAX_LINES_PER_CALL:
            raise InvalidArgumentError(
                f"Lines per call must be between 1 and {self.MAX_LINES_PER_CALL}."
            )
        if not _is_whole(bytes_per_call) or not 1024 <= bytes_per_call <= self.MAX_BYTES_PER_CALL:
            raise InvalidArgumentError(
                f"Bytes per call must be between 1024 and {self.MAX_BYTES_PER_CALL}."
            )
        self._lines_per_call = lines_per_call
        self._bytes_per_call = bytes_per_call
        self._now = now or time.monotonic

    @staticmethod
    def all_finished(statuses: Mapping[str, ImportStatus]) -> bool:
        """True when every status of ``wait_until_done()`` says the import finished well.

            statuses = importer.wait_until_done(import_ids)
            if not SubscriberImporter.all_finished(statuses):
                ...  # one failed, or the time ran out

        :param statuses: Import id => status, as ``wait_until_done()`` returns it
        """
        return all(status.get("status") == ImportState.FINISHED for status in statuses.values())


class SubscriberImporter(_Importer):
    """Imports subscribers into a list in as few API calls as possible, and follows the imports.

        importer = SubscriberImporter(newsman)
        import_ids = importer.import_(1000, rows)
        statuses = importer.wait_until_done(import_ids)

    NewsMAN imports in the background: ``import_()`` returns as soon as the subscribers are
    handed over, and ``wait_until_done()`` asks for the status of the imports until they are done.

    :param newsman: The blocking client. Give ``newsman.with_options(timeout=120)`` to let the
        calls of the importer take longer than the other calls of the client.
    :param lines_per_call: The most subscribers sent in one API call. Default 50000; NewsMAN
        accepts 100000.
    :param bytes_per_call: The most bytes of one API call, counted as the request body is sent.
        Default 15 MB; NewsMAN accepts 20 MB.
    :raises InvalidArgumentError: When a limit is outside what NewsMAN accepts, or the client is
        not a :class:`~newsman.Newsman`
    """

    def __init__(
        self,
        newsman: Newsman,
        *,
        lines_per_call: int = 50_000,
        bytes_per_call: int = 15_000_000,
        _now: Callable[[], float] | None = None,
    ) -> None:
        if not isinstance(newsman, Newsman):
            raise InvalidArgumentError(
                "SubscriberImporter takes a Newsman client. For an AsyncNewsman client use "
                "AsyncSubscriberImporter."
            )
        self._setup(lines_per_call, bytes_per_call, _now)
        self._newsman = newsman

    def import_(
        self,
        list_id: int | str,
        subscribers: Iterable[ImportSubscriber | Mapping[str, Any]],
        *,
        segments: Iterable[int | str] | None = None,
        delay_seconds: int = 0,
    ) -> list[str]:
        """Sends the subscribers to NewsMAN, which imports them in the background.

            import_ids = importer.import_(
                1000,
                [{"email": "ana@newsman.dev", "firstname": "Ana", "city": "Cluj"}],
                segments=[7, "tag_vip"],
            )

        The subscribers are read one at a time and sent in several calls when they do not fit
        in one, so a generator or a database cursor of any length can be given.

        :param list_id: The list to import into
        :param subscribers: One dict per subscriber (see :class:`ImportSubscriber`): a list, a
            generator, a database cursor, anything a ``for`` loop reads
        :param segments: Segment ids to add the subscribers to; a tag is set with the "tag_"
            prefix, for example "tag_vip"
        :param delay_seconds: Start the imports after this many seconds; 0 for now
        :returns: The ids of the imports NewsMAN queued, for :meth:`wait_until_done` or
            ``newsman.import_.status()``
        :raises InvalidArgumentError: When a subscriber has no email or cannot be encoded, and
            nothing was sent yet
        :raises NewsmanError: When the first call fails
        :raises ImportInterruptedError: When anything fails after earlier calls went through: it
            carries the ids of the imports already queued, and its ``__cause__`` is what failed
        """
        flow = _import(list_id, segments, delay_seconds, self._lines_per_call, self._bytes_per_call)

        return _flow.run(flow, _source.reader(subscribers, self._newsman._handle, "subscribers"))

    def wait_until_done(
        self, import_ids: Iterable[str], *, timeout: float = 600.0, interval: float = 5.0
    ) -> dict[str, ImportStatus]:
        """Asks for the status of the imports until all are finished or failed, or time is up.

            statuses = importer.wait_until_done(import_ids, timeout=1800)
            for import_id, status in statuses.items():
                print(import_id, status.get("status"))

        :param import_ids: The ids ``import_()`` returned
        :param timeout: Seconds to wait at most. Default 600 (ten minutes).
        :param interval: Seconds between two rounds of status calls. Default 5.
        :returns: Import id => the last status NewsMAN reported. Check "status" yourself (or use
            :meth:`all_finished`) when the time may have run out.
        :raises NewsmanError: When a status call fails
        """
        flow = _wait(import_ids, timeout, interval, self._now)

        return _flow.run(flow, self._newsman._handle)


class AsyncSubscriberImporter(_Importer):
    """The async twin of :class:`SubscriberImporter`, for an :class:`~newsman.AsyncNewsman`.

        importer = AsyncSubscriberImporter(newsman)
        import_ids = await importer.import_(1000, rows)   # rows may be an async source too
        statuses = await importer.wait_until_done(import_ids)

    :param newsman: The async client
    :param lines_per_call: The most subscribers sent in one API call. Default 50000; NewsMAN
        accepts 100000.
    :param bytes_per_call: The most bytes of one API call, counted as the request body is sent.
        Default 15 MB; NewsMAN accepts 20 MB.
    :raises InvalidArgumentError: When a limit is outside what NewsMAN accepts, or the client is
        not an :class:`~newsman.AsyncNewsman`
    """

    def __init__(
        self,
        newsman: AsyncNewsman,
        *,
        lines_per_call: int = 50_000,
        bytes_per_call: int = 15_000_000,
        _now: Callable[[], float] | None = None,
    ) -> None:
        if not isinstance(newsman, AsyncNewsman):
            raise InvalidArgumentError(
                "AsyncSubscriberImporter takes an AsyncNewsman client. For a Newsman client use "
                "SubscriberImporter."
            )
        self._setup(lines_per_call, bytes_per_call, _now)
        self._newsman = newsman

    async def import_(
        self,
        list_id: int | str,
        subscribers: (
            Iterable[ImportSubscriber | Mapping[str, Any]]
            | AsyncIterable[ImportSubscriber | Mapping[str, Any]]
        ),
        *,
        segments: Iterable[int | str] | None = None,
        delay_seconds: int = 0,
    ) -> list[str]:
        """Sends the subscribers to NewsMAN. See :meth:`SubscriberImporter.import_`.

            async def rows():
                async for user in users:          # an async database cursor
                    yield {"email": user.email, "firstname": user.first_name}

            import_ids = await importer.import_(1000, rows())

        :param subscribers: One dict per subscriber: anything a ``for`` loop or an ``async for``
            loop reads
        """
        flow = _import(list_id, segments, delay_seconds, self._lines_per_call, self._bytes_per_call)
        handle = _source.async_reader(subscribers, self._newsman._handle, "subscribers")

        return await _flow.arun(flow, handle)

    async def wait_until_done(
        self, import_ids: Iterable[str], *, timeout: float = 600.0, interval: float = 5.0
    ) -> dict[str, ImportStatus]:
        """Follows the imports until they are done. See :meth:`SubscriberImporter.wait_until_done`.

            statuses = await importer.wait_until_done(import_ids, timeout=1800)

        :returns: Import id => the last status NewsMAN reported
        """
        flow = _wait(import_ids, timeout, interval, self._now)

        return await _flow.arun(flow, self._newsman._handle)


# -- the flows: what both importers do -------------------------------------------------------------


def _import(
    list_id: int | str,
    segments: Iterable[int | str] | None,
    delay_seconds: int,
    lines_per_call: int,
    bytes_per_call: int,
) -> Flow[list[str]]:
    if not _is_whole(delay_seconds) or delay_seconds < 0:
        raise InvalidArgumentError("The delay must be a whole number of seconds, zero or more.")
    chosen = _read_segments(segments)

    import_ids: list[str] = []
    lines: list[str] = []
    size = _BODY_OVERHEAD
    row = 0
    sent = 0

    try:
        while True:
            subscriber = yield _source.Next()
            if subscriber is _source.END:
                break
            row += 1
            line, length = _encode_line(subscriber, row)
            if lines and (len(lines) >= lines_per_call or size + length > bytes_per_call):
                yield from _queue(list_id, chosen, delay_seconds, lines, import_ids)
                sent += len(lines)
                lines = []
                size = _BODY_OVERHEAD
            lines.append(line)
            size += length
        if lines:
            yield from _queue(list_id, chosen, delay_seconds, lines, import_ids)
    except Exception as error:
        # Whatever stopped it (a bad row, a failed call, the source of the rows): the imports
        # already queued must not be lost with it.
        if sent == 0:
            raise
        raise ImportInterruptedError(import_ids, sent, error) from error

    return import_ids


def _queue(
    list_id: int | str,
    segments: list[int | str] | None,
    delay_seconds: int,
    lines: list[str],
    import_ids: list[str],
) -> Flow[None]:
    """One import call; the ids NewsMAN answers with are added to ``import_ids``."""
    params: dict[str, Any] = {
        "list_id": list_id,
        "segments": segments,
        "json_lines": "\n".join(lines),
    }
    if delay_seconds > 0:
        result = yield Call("import.schedulejsonl", {**params, "delay": delay_seconds})
    else:
        result = yield Call("import.jsonl", params)

    for import_id in result if isinstance(result, list) else [result]:
        if isinstance(import_id, str) and import_id != "" and import_id not in import_ids:
            import_ids.append(import_id)


def _wait(
    import_ids: Iterable[str], timeout: float, interval: float, now: Callable[[], float]
) -> Flow[dict[str, ImportStatus]]:
    if isinstance(import_ids, (str, bytes, Mapping)):
        raise InvalidArgumentError("The import ids must be a list of import ids.")
    statuses: dict[str, ImportStatus] = {}
    pending = list(dict.fromkeys(import_ids))
    deadline = now() + timeout

    while True:
        still: list[str] = []
        for import_id in pending:
            answer = yield Call("import.status", {"import_id": import_id})
            status: ImportStatus
            if isinstance(answer, Mapping):
                status = dict(answer)  # type: ignore[assignment]
            elif isinstance(answer, str):
                status = {"status": answer}
            else:
                status = {}
            statuses[import_id] = status
            if status.get("status") not in _DONE:
                still.append(import_id)
        pending = still
        if not pending or now() + interval > deadline:
            break
        yield Sleep(interval)

    return statuses


def _is_whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _read_segments(segments: Iterable[int | str] | None) -> list[int | str] | None:
    if segments is None:
        return None
    if isinstance(segments, (str, bytes, Mapping)):
        raise InvalidArgumentError(
            'The segments must be a list of segment ids, for example [7, "tag_vip"].'
        )
    try:
        chosen = list(segments)
    except TypeError:
        raise InvalidArgumentError(
            'The segments must be a list of segment ids, for example [7, "tag_vip"].'
        ) from None

    return chosen or None


def _encode_line(subscriber: object, row: int) -> tuple[str, int]:
    """The JSON line of one subscriber, and the bytes it takes in the request body.

    The lines travel inside one JSON text, where every quote and backslash of a line is escaped,
    and so is the line break after it.
    """
    if not isinstance(subscriber, Mapping):
        raise InvalidArgumentError(f"Subscriber {row} must be a dict.")
    email = subscriber.get("email")
    if not isinstance(email, str) or trim(email) == "":
        raise InvalidArgumentError(f"Subscriber {row} has no email.")
    try:
        line = json.dumps(
            {name: value for name, value in subscriber.items() if not isinstance(value, NotGiven)},
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            default=_plain,
        )
        # The line between its quotes, plus the two bytes of the escaped line break.
        length = len(json.dumps(line, ensure_ascii=False).encode("utf-8")) - 2 + 2
    except (TypeError, ValueError, RecursionError) as error:
        raise InvalidArgumentError(
            f"Subscriber {row} cannot be encoded as JSON: {error}."
        ) from error

    return line, length
