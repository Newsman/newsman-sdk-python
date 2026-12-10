"""The marker for "this parameter was not passed"."""

from __future__ import annotations

from typing import Final, final


@final
class NotGiven:
    """The type of :data:`NOT_GIVEN`.

    ``None`` cannot mean "not passed": for the API it is a value (null), and some parameters
    behave differently when they are null and when they are absent. So an optional parameter
    that is left out has this marker as its default, and is not sent.
    """

    __slots__ = ()
    _instance: NotGiven | None = None

    def __new__(cls) -> NotGiven:
        if cls._instance is None:
            cls._instance = super().__new__(cls)

        return cls._instance

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "NOT_GIVEN"

    def __reduce__(self) -> str:
        return "NOT_GIVEN"


#: Pass it (or pass nothing) for an optional parameter that must not be sent.
NOT_GIVEN: Final = NotGiven()
