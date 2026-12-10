"""The "newsman" command line tool, as a class."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import platform
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Final

from .. import operations
from .. import pagination as paging
from .._js import is_number, number_text, to_number
from .._version import __version__
from ..client import Newsman
from ..config import DEFAULT_ENDPOINT
from ..email import TransactionalMailer
from ..errors import (
    AccessDeniedError,
    ApiError,
    AuthenticationError,
    ImportInterruptedError,
    InvalidArgumentError,
    NewsmanError,
    RateLimitError,
)
from ..importer import SubscriberImporter
from ..reference import describe_operation
from ..transport import HttpRequest, HttpResponse
from .exit_code import ConfigurationError, ExitCode, RefusedError, UsageError
from .files import FileCounters, subscribers_from_file
from .help import HELP
from .input import Input
from .output import Output, TextSink, cell, encode, shell_quote, wrap
from .params import build_params, closest, read_data
from .profiles import DEFAULT_PROFILE, ProfileStore
from .stdin import StreamSource, TextSource

__all__ = ["TOKEN_SOURCE", "Application"]

#: Sent when the IP address of the person is not known: NewsMAN refuses an empty value and
#: 127.0.0.1.
_UNKNOWN_IP: Final = "0.0.0.0"  # noqa: S104 - a value sent to the API, nothing listens on it

#: Where the tool reads, in the environment it is given, what to call the place its token comes
#: from ("newsman doctor" shows it). Set by a program that runs the tool for its own account; not
#: a setting for people.
TOKEN_SOURCE: Final = "NEWSMAN_TOKEN_SOURCE"  # noqa: S105 - the name of a variable

_SDK: Final = "newsman-sdk-python"

_EFFECTS: Final = {
    "send": "makes NewsMAN send messages to people",
    "delete": "removes data, unsubscribes or cancels, and may not be undoable",
    "unknown": "is not an operation this version knows, so what it does is not known",
}


@dataclass(frozen=True)
class _Settings:
    token: str | None
    #: Where the token comes from, in words.
    source: str
    endpoint: str
    read_only: bool
    #: Seconds.
    timeout: int | None
    no_retry: bool


class _Recorder:
    """The transport of a dry run: records the request and sends nothing."""

    def __init__(self) -> None:
        self.request: HttpRequest | None = None

    def send(self, request: HttpRequest, timeout: float) -> HttpResponse:
        self.request = request

        return HttpResponse(200, {"content-type": "application/json"}, "null")


class Application:
    """The "newsman" command line tool.

        sys.exit(Application().run(sys.argv[1:]))

    Results go to the standard output, messages to the standard error, and the exit code says how
    the command ended (see :class:`ExitCode`). Nothing is asked when the standard input is not a
    terminal.

    :param env: The environment; default: the real one
    :param stdout: Where the results go; default: the standard output
    :param stderr: Where the messages go; default: the standard error
    :param stdin: Where answers and piped data are read from; default: the standard input
    :param create_client: Builds the API client from the settings the tool worked out; it is
        called with the keyword arguments of :class:`~newsman.Newsman`. For tests and for
        embedding.
    :param interactive: Whether questions may be asked; default: only when the standard input is
        a terminal
    :param home: The home folder of the user, in place of the one the environment names (HOME).
        The profile file is looked for under it.
    :param clock: Gives the time in seconds, for what the tool measures and waits for; default:
        ``time.monotonic``
    """

    def __init__(
        self,
        *,
        env: Mapping[str, str] | None = None,
        stdout: TextSink | None = None,
        stderr: TextSink | None = None,
        stdin: TextSource | None = None,
        create_client: Callable[..., Newsman] | None = None,
        interactive: bool | None = None,
        home: str | os.PathLike[str] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        environment: Mapping[str, str] = os.environ if env is None else env
        if home is not None:
            environment = {**environment, "HOME": os.fspath(home)}
        self._env = environment
        self._output = Output(
            sys.stdout if stdout is None else stdout, sys.stderr if stderr is None else stderr
        )
        self._stdin: TextSource = StreamSource(sys.stdin) if stdin is None else stdin
        self._create_client: Callable[..., Newsman] = create_client or Newsman
        self._interactive = self._stdin.is_terminal if interactive is None else interactive
        self._clock = clock or time.monotonic
        self._json = False
        self._compact = False

    def run(self, argv: Sequence[str]) -> int:
        """Runs one command.

        :param argv: The command line without the program name
        :returns: The exit code: one of the :class:`ExitCode` values
        """
        self._json = "--json" in argv
        self._compact = "--compact" in argv

        try:
            input = Input(argv)
            self._output.quiet = input.flag("quiet")
            self._json = input.flag("json")
            self._compact = input.flag("compact")

            return self._dispatch(input)
        except BrokenPipeError:
            # Whoever read the output left ("newsman list-methods | head"): nothing to report,
            # and nobody to report it to.
            raise
        except Exception as error:  # noqa: BLE001 - every failure ends with a message and a code
            return self._fail_for(error)

    def _fail_for(self, error: Exception) -> int:
        message = str(error)
        if isinstance(error, UsageError):
            return self._fail(ExitCode.USAGE, "usage", message)
        if isinstance(error, RefusedError):
            return self._fail(ExitCode.REFUSED, "refused", message)
        if isinstance(error, ConfigurationError):
            return self._fail(ExitCode.AUTH, "configuration", message)
        if isinstance(error, ApiError):
            if isinstance(error, RateLimitError):
                return self._fail(ExitCode.RATE_LIMIT, "rate_limit", message, error)
            if isinstance(error, (AuthenticationError, AccessDeniedError)):
                return self._fail(ExitCode.AUTH, "auth", message, error)
            # A server error (HTTP 5xx) is NewsMAN being unwell, not the call being wrong.
            if error.status >= 500:
                return self._fail(ExitCode.NETWORK, "server", message, error)

            return self._fail(ExitCode.API, "api", message, error)
        if isinstance(error, InvalidArgumentError):
            return self._fail(ExitCode.USAGE, "usage", message)
        if isinstance(error, NewsmanError):
            return self._fail(ExitCode.NETWORK, "network", message)

        return self._fail(ExitCode.FAILURE, "failure", f"{type(error).__name__}: {message}")

    def _dispatch(self, input: Input) -> int:
        command = input.command
        if command == "version" or (command is None and input.flag("version")):
            self._output.line(f"{_SDK} {__version__}")

            return ExitCode.OK
        if command is None or command == "help" or input.flag("help"):
            return self._help(input.argument(0) if command == "help" else command)

        commands: dict[str, Callable[[Input], int]] = {
            "api": self._command_api,
            "describe": self._command_describe,
            "list-methods": self._command_list_methods,
            "methods": self._command_list_methods,
            "lists": self._command_lists,
            "subscriber": self._command_subscriber,
            "subscribe": self._command_subscribe,
            "unsubscribe": self._command_unsubscribe,
            "import": self._command_import,
            "send-status": self._command_send_status,
            "login": self._command_login,
            "logout": self._command_logout,
            "profiles": self._command_profiles,
            "doctor": self._command_doctor,
            "mcp": self._command_mcp,
        }
        if command in commands:
            return commands[command](input)

        if operations.has(command):
            raise UsageError(f'"{command}" is an API operation: run "newsman api {command}".')
        raise UsageError(
            f'Unknown command "{command}".{_did_you_mean(command, HELP)} Run "newsman help".'
        )

    def _help(self, topic: str | None) -> int:
        if topic is not None and topic in HELP:
            self._output.line(HELP[topic])
            self._output.line()
            self._output.line('Run "newsman help" for the options every command takes.')

            return ExitCode.OK
        if topic is not None and topic != "help":
            raise UsageError(f'There is no command "{topic}". Run "newsman help".')

        self._output.line(
            f"""NewsMAN command line tool ({_SDK} {__version__})

Usage: newsman <command> [arguments] [options]
       newsman help <command>

Explore the API
  list-methods [namespace]      List the {len(operations.ids())} operations of the API
  describe <namespace.method>   Show the parameters, the answer and the errors of an operation
  api <namespace.method>        Call any operation: newsman api list.all

Common jobs
  lists                         The lists of the account
  subscriber <list> <email>     Look up a subscriber
  subscribe <list> <email>      Subscribe an address
  unsubscribe <list> <email>    Unsubscribe an address
  import <list> <file>          Import subscribers from a CSV or JSON Lines file
  send-status <list> <send_id> <email>   What became of a transactional email

Account
  login                         Save a token as a profile on this computer
  logout                        Remove a saved profile
  profiles                      List the saved profiles
  doctor                        Check the setup and the connection

For AI agents
  mcp                           Run as an MCP server on the standard input and output

Options for every command
  --token=TOKEN       The token: user id, a dash, the API key. Other users of this computer can
                      see a command line, so prefer the environment or a profile
  --profile=NAME      Use a saved profile
  --endpoint=URL      The API base URL (default {DEFAULT_ENDPOINT})
  --timeout=SECONDS   Give up on a call after this long (default 30)
  --no-retry          Do not repeat a call that failed
  --read-only         Refuse every operation that changes something
  --json              Print results and errors as JSON
  --compact           Print JSON on one line
  --quiet, -q         Print no notes, only results and errors
  --help, -h          Show the help of a command
  --version, -V       Show the version

Where the token comes from, first match wins
  1. --token                       3. NEWSMAN_API_TOKEN, or NEWSMAN_USER_ID with NEWSMAN_API_KEY
  2. --profile                     4. the profile named by NEWSMAN_PROFILE, or the default profile
Also read from the environment: NEWSMAN_API_ENDPOINT, NEWSMAN_READ_ONLY=1, NEWSMAN_CONFIG (the profile file).

Exit codes
  0 done    2 wrong command line    4 NewsMAN answered with an error    6 NewsMAN not reachable
  1 failed  3 token missing/refused 5 rate limit reached                7 refused: read-only, or not confirmed"""  # noqa: E501
        )

        return ExitCode.OK

    def _command_api(self, input: Input) -> int:
        operation = input.argument(0)
        if operation is None:
            raise UsageError(
                "Give the operation to call: newsman api <namespace.method>. "
                'Run "newsman list-methods" to see them.'
            )
        if input.argument_count > 1:
            names = list(operations.param_types(operation))
            hint = (
                f" {operation} takes --{', --'.join(names)}. "
                f'Run "newsman describe {operation}" for what each one is.'
                if names
                else ""
            )
            raise UsageError(
                f'Unexpected argument "{input.argument(1) or ""}". '
                f"Parameters are given as --name=value.{hint}"
            )
        force = input.flag("force")
        if not operations.has(operation) and not force:
            raise UsageError(
                f'Unknown operation "{operation}".{_did_you_mean(operation, operations.ids())} '
                'Run "newsman list-methods", or add --force to call it anyway.'
            )

        settings = self._settings(input)
        dry_run = input.flag("dry-run")
        confirmed = input.flag("yes")
        csv = input.flag("csv")
        every = input.flag("all")
        jsonl = input.flag("jsonl")
        page_size = self._positive_int(input, "page-size")
        max_items = self._positive_int(input, "max-items")
        data = input.value("data")

        pairs: list[tuple[str, str]] = []
        for pair in input.values("param"):
            name, equals, value = pair.partition("=")
            if not equals or name == "":
                raise UsageError(f'-p takes name=value; "{pair}" is not.')
            pairs.append((name, value))
        pairs.extend(input.remaining())

        if every and not paging.supports(operation):
            raise UsageError(
                f"{operation} is not a paged operation. "
                f"--all works with: {', '.join(paging.operations())}."
            )

        base = {} if data is None else read_data(data, self._stdin.read_all)
        # With --all the tool sets the paging parameters itself.
        pages = paging.describe(operation) if every else None
        params = build_params(
            operation,
            pairs,
            base,
            [] if pages is None else [pages.position_param, pages.size_param],
        )

        self._guard(operation, settings.read_only and not dry_run, confirmed or dry_run)

        if dry_run:
            return self._dry_run(operation, params, settings, csv)

        client = self._client(settings)
        if csv:
            self._output.write(client.call_csv(operation, params))

            return ExitCode.OK

        if every:
            items: list[Any] = []
            pages_of_items = client.paginate(operation, params, page_size=page_size)
            for count, item in enumerate(pages_of_items, 1):
                if jsonl:
                    self._output.json(item, True)
                else:
                    items.append(item)
                if max_items is not None and count >= max_items:
                    break
            if not jsonl:
                self._output.json(items, self._compact)

            return ExitCode.OK

        result = client.call(operation, params)
        if jsonl and isinstance(result, list):
            for item in result:
                self._output.json(item, True)
        else:
            self._output.json(result, self._compact or jsonl)

        return ExitCode.OK

    def _dry_run(
        self, operation: str, params: dict[str, Any], settings: _Settings, csv: bool
    ) -> int:
        recorder = _Recorder()

        def create(**options: Any) -> Newsman:
            return Newsman(**{**options, "max_retries": 0, "transport": recorder})

        token = "0-dryrun" if settings.token is None else settings.token
        client = self._new_client(replace(settings, token=token), create)

        try:
            if csv:
                client.call_csv(operation, params)
            else:
                client.call(operation, params)
        except Exception:
            # An answer that is not CSV is expected here; a request that was never built is not.
            if recorder.request is None:
                raise

        sent = recorder.request
        body = None if sent is None or not sent.body else json.loads(sent.body)
        self._output.json(
            {
                "dry_run": True,
                "operation": operation,
                "effect": operations.risk(operation),
                "http_method": "" if sent is None else sent.method,
                "url": "" if sent is None else sent.url,
                "body": body,
            },
            self._compact,
        )
        self._output.note("Dry run: nothing was sent.")

        return ExitCode.OK

    def _command_describe(self, input: Input) -> int:
        operation = input.argument(0)
        input.reject_remaining()
        if operation is None:
            raise UsageError("Give the operation to describe: newsman describe <namespace.method>.")
        info = describe_operation(operation)
        if info is None:
            raise UsageError(
                f'Unknown operation "{operation}".{_did_you_mean(operation, operations.ids())} '
                'Run "newsman list-methods".'
            )

        if self._json:
            self._output.json(info, self._compact)

            return ExitCode.OK

        out = self._output
        deprecated = "   DEPRECATED" if info["deprecated"] else ""
        out.line(f"{info['id']}   {info['http']}   {info['effect']}{deprecated}")
        if info["summary"] != "":
            out.line(wrap(info["summary"], ""))
        if info["description"] != "" and info["description"] != info["summary"]:
            out.line()
            out.line(wrap(info["description"], ""))
        if info["notes"]:
            out.line()
            out.line("Notes (seen in practice, not in NewsMAN's reference)")
            for note in info["notes"]:
                out.line(wrap(f"- {note}", "  "))

        out.line()
        out.line("Parameters")
        if not info["params"]:
            out.line("  none")
        example = f"newsman api {operation}"
        for name, param in info["params"].items():
            required = "required" if param["required"] else "optional"
            out.line(f"  --{name}   {param['types'].replace('|', ' | ')}   {required}")
            if param["description"] != "":
                out.line(wrap(param["description"], "      "))
            if "example" in param:
                sample = param["example"]
                out.line(f"      Example: {encode(sample, True)}")
                if param["required"] and sample is not None:
                    value = sample if isinstance(sample, str) else encode(sample, True)
                    example += f" --{name}={shell_quote(value)}"

        returns = info["returns"]
        out.line()
        out.line("Answer")
        out.line(f"  {str(returns.get('types', '')).replace('|', ' | ')}")
        if returns.get("description", "") != "":
            out.line(wrap(str(returns["description"]), "  "))
        if "example" in returns:
            out.line(f"  Example: {encode(returns['example'], True)}")

        pages = info["paging"]
        if pages is not None:
            sizes = f"{pages['min_size']} to " if pages["min_size"] > 1 else "up to "
            out.line()
            out.line(f"Paged: add --all to get every item ({sizes}{pages['max_size']} per call).")
        if info["csv"]:
            out.line()
            out.line("Also answers as CSV: add --csv.")
        # The limit of the whole account holds for every operation: only an own limit is worth
        # a line.
        limit = info["rate_limit"]
        if limit is not None and limit["bucket"] != "account":
            out.line()
            out.line(
                f"Rate limit: {limit['calls']} calls per {limit['seconds']} seconds "
                f"({limit['bucket']})"
            )
        if info["errors"]:
            out.line()
            out.line("Errors")
            for error in info["errors"]:
                out.line(f"  {str(error.get('code', '')).ljust(6)} {cell(error.get('message'))}")

        out.line()
        out.line("Example")
        out.line(f"  {example}")

        return ExitCode.OK

    def _command_list_methods(self, input: Input) -> int:
        namespace = input.argument(0)
        only_read = input.flag("read")
        only_write = input.flag("write")
        names = input.flag("names")
        search = input.value("search")
        input.reject_remaining()

        if namespace is not None and namespace not in operations.namespaces():
            raise UsageError(
                f'Unknown namespace "{namespace}". '
                f"The namespaces: {', '.join(operations.namespaces())}."
            )

        rows: list[dict[str, str]] = []
        for operation in operations.ids():
            if namespace is not None and not operation.startswith(f"{namespace}."):
                continue
            effect = operations.risk(operation)
            if (only_read and effect != "read") or (only_write and effect == "read"):
                continue
            info = describe_operation(operation)
            summary = "" if info is None else info["summary"]
            if search and search.lower() not in f"{operation} {summary}".lower():
                continue
            rows.append(
                {
                    "operation": operation,
                    "http_method": operations.http_method(operation) or "",
                    "effect": effect,
                    "summary": summary,
                }
            )

        if names:
            for row in rows:
                self._output.line(row["operation"])
        elif self._json:
            self._output.json(rows, self._compact)
        else:
            table: list[list[str]] = []
            for row in rows:
                summary = cell(row["summary"])
                table.append(
                    [
                        row["operation"],
                        row["http_method"],
                        row["effect"],
                        f"{summary[:87]}..." if len(summary) > 90 else summary,
                    ]
                )
            self._output.table(["OPERATION", "HTTP", "EFFECT", "SUMMARY"], table)
            self._output.note(
                f'{len(rows)} operations. "newsman describe <operation>" shows one in full.'
            )

        return ExitCode.OK

    def _command_lists(self, input: Input) -> int:
        settings = self._settings(input)
        input.reject_remaining()

        lists = self._client(settings).call("list.all")
        if self._json:
            self._output.json(lists, self._compact)

            return ExitCode.OK

        rows = [
            [cell(row.get("list_id")), cell(row.get("list_type")), cell(row.get("list_name"))]
            for row in (lists if isinstance(lists, list) else [])
            if isinstance(row, dict)
        ]
        self._output.table(["ID", "TYPE", "NAME"], rows)

        return ExitCode.OK

    def _command_subscriber(self, input: Input) -> int:
        list_id, email = self._list_and_email(input, "subscriber")
        settings = self._settings(input)
        input.reject_remaining()

        subscriber = self._client(settings).call(
            "subscriber.getByEmail", {"list_id": list_id, "email": email}
        )
        if self._json or not isinstance(subscriber, (dict, list)):
            self._output.json(subscriber, self._compact)

            return ExitCode.OK

        fields = (
            subscriber.items()
            if isinstance(subscriber, dict)
            else ((str(index), value) for index, value in enumerate(subscriber))
        )
        self._output.table(["FIELD", "VALUE"], [[field, cell(value)] for field, value in fields])

        return ExitCode.OK

    def _command_subscribe(self, input: Input) -> int:
        list_id, email = self._list_and_email(input, "subscribe")
        settings = self._settings(input)
        double_opt_in = input.flag("double-opt-in")
        confirmed = input.flag("yes")
        form_id = input.value("form-id")

        props: dict[str, str] = {}
        for pair in input.values("prop"):
            name, equals, value = pair.partition("=")
            if not equals or name == "":
                raise UsageError(f'--prop takes name=value; "{pair}" is not.')
            props[name] = value

        ip = input.value("ip")
        params: dict[str, Any] = {
            "list_id": list_id,
            "email": email,
            "firstname": input.value("firstname"),
            "lastname": input.value("lastname"),
            "ip": _UNKNOWN_IP if ip is None else ip,
            "props": props or None,
        }
        input.reject_remaining()

        if form_id is not None and not double_opt_in:
            raise UsageError("--form-id is used with --double-opt-in.")

        operation = "subscriber.saveSubscribe"
        if double_opt_in:
            operation = "subscriber.initSubscribe"
            params["options"] = {"form_id": form_id} if form_id else None

        self._guard(operation, settings.read_only, confirmed)
        result = self._client(settings).call(operation, params)

        if self._json:
            self._output.json({"operation": operation, "result": result}, self._compact)
        elif double_opt_in:
            self._output.line(
                f"A confirmation email is on its way to {email}. "
                "The address is subscribed after the click."
            )
        else:
            self._output.line(
                f"{email} is subscribed to list {list_id} (subscriber id {cell(result)})."
            )

        return ExitCode.OK

    def _command_unsubscribe(self, input: Input) -> int:
        list_id, email = self._list_and_email(input, "unsubscribe")
        settings = self._settings(input)
        confirmed = input.flag("yes")
        ip = input.value("ip")
        input.reject_remaining()

        operation = "subscriber.saveUnsubscribe"
        self._guard(
            operation,
            settings.read_only,
            confirmed,
            f"Unsubscribe {email} from list {list_id}?",
        )
        result = self._client(settings).call(
            operation,
            {"list_id": list_id, "email": email, "ip": _UNKNOWN_IP if ip is None else ip},
        )

        if self._json:
            self._output.json({"operation": operation, "result": result}, self._compact)
        else:
            self._output.line(f"{email} is unsubscribed from list {list_id}.")

        return ExitCode.OK

    def _command_import(self, input: Input) -> int:
        list_argument = input.argument(0)
        path = input.argument(1)
        if list_argument is None or path is None or input.argument_count > 2:
            raise UsageError('Usage: newsman import <list_id> <file>. Run "newsman help import".')
        list_id = _id(list_argument)
        settings = self._settings(input)
        segments = [_id(segment) for segment in input.values("segment")]
        delay = self._positive_int(input, "delay") or 0
        wait = input.flag("wait")
        wait_timeout = self._positive_int(input, "wait-timeout") or 600
        input.reject_remaining()

        if not os.path.isfile(path) or not os.access(path, os.R_OK):
            raise UsageError(f"The file {path} cannot be read.")

        self._guard("import.jsonl", settings.read_only, True)

        importer = SubscriberImporter(self._client(settings), _now=self._clock)
        counters = FileCounters()
        try:
            import_ids = importer.import_(
                list_id,
                subscribers_from_file(path, counters),
                segments=segments,
                delay_seconds=delay,
            )
        except ImportInterruptedError as error:
            # Part of the file is already with NewsMAN: say which imports, then fail as the
            # cause would.
            self._output.error(
                f"The import stopped part-way. The first {error.subscribers_sent} subscribers "
                f"were sent; NewsMAN is importing them as: {', '.join(error.import_ids)}. "
                "Do not send them again."
            )
            cause = error.__cause__
            if isinstance(cause, Exception):
                raise cause from None
            raise

        read, skipped = counters.read, counters.skipped
        without_email = f", {skipped} line(s) without an email skipped" if skipped > 0 else ""
        self._output.note(f"{read} subscribers sent in {len(import_ids)} call(s){without_email}.")

        if not wait:
            if self._json:
                self._output.json(
                    {"import_ids": import_ids, "subscribers": read, "skipped": skipped},
                    self._compact,
                )
            else:
                for import_id in import_ids:
                    self._output.line(import_id)
                self._output.note(
                    "NewsMAN imports in the background. "
                    "Follow one with: newsman api import.status --import_id=ID"
                )

            return ExitCode.OK

        statuses = importer.wait_until_done(import_ids, timeout=float(wait_timeout))
        failed = False
        rows: list[list[str]] = []
        for import_id, status in statuses.items():
            answer: Mapping[str, Any] = status
            state = answer.get("status")
            if not isinstance(state, str):
                state = ""
            data = answer.get("data")
            counts: Mapping[str, Any] = data if isinstance(data, Mapping) else {}
            failed = failed or state != "finished"
            rows.append(
                [
                    import_id,
                    "unknown" if state == "" else state,
                    _count(counts.get("new")),
                    _count(counts.get("updated")),
                    _count(counts.get("invalid")),
                ]
            )

        if self._json:
            self._output.json(
                {
                    "import_ids": import_ids,
                    "subscribers": read,
                    "skipped": skipped,
                    "statuses": statuses,
                },
                self._compact,
            )
        else:
            self._output.table(["IMPORT", "STATUS", "NEW", "UPDATED", "INVALID"], rows)
        if failed:
            self._output.error("Not every import finished: see the status above.")

            return ExitCode.API

        return ExitCode.OK

    def _command_send_status(self, input: Input) -> int:
        list_id = input.argument(0)
        send_id = input.argument(1)
        email = input.argument(2)
        if list_id is None or send_id is None or email is None or input.argument_count > 3:
            raise UsageError(
                "Usage: newsman send-status <list_id> <send_id> <email>. "
                'Run "newsman help send-status".'
            )
        if "@" not in email:
            raise UsageError(
                f'"{email}" is not an email address. '
                "The order is: newsman send-status <list_id> <send_id> <email>."
            )
        account_id = input.value("account-id")
        settings = self._settings(input)
        input.reject_remaining()

        mailer = TransactionalMailer(
            self._client(settings), list_id=_id(list_id), account_id=account_id or None
        )
        status = mailer.status(send_id, email)
        events = [_event(event) for event in status.events]

        if self._json:
            self._output.json(
                {
                    "send_id": status.send_id,
                    "email": status.email,
                    "state": status.state,
                    "reason": status.reason,
                    "events": events,
                },
                self._compact,
            )

            return ExitCode.OK

        self._output.line(f"{status.send_id} to {status.email}: {status.state}")
        if status.reason != "":
            self._output.line(f"Reason: {cell(status.reason)}")
        if not events:
            self._output.line("The history has nothing about this message yet.")

            return ExitCode.OK
        self._output.line()
        self._output.table(
            ["TIME", "EVENT", "REASON"],
            [[event["time"], cell(event["action"]), cell(event["reason"])] for event in events],
        )

        return ExitCode.OK

    def _command_login(self, input: Input) -> int:
        name = _first(input.value("profile"), self._env.get("NEWSMAN_PROFILE"), DEFAULT_PROFILE)
        given = input.value("token")
        endpoint = input.value("endpoint") or ""
        read_only = input.flag("read-only")
        make_default = input.flag("make-default")
        timeout = self._positive_int(input, "timeout")
        input.reject_remaining()

        if not ProfileStore.is_valid_name(name):
            raise UsageError(
                "A profile name has letters, digits, dots, dashes and underscores, and starts "
                "with a letter or a digit."
            )
        store = self._store()

        if given is None:
            given = self._ask_secret("NewsMAN token (user id, a dash, the API key): ")
        token = given.strip()
        if token == "":
            raise UsageError(
                "No token was given. Pass --token, or pipe the token on the standard input."
            )

        settings = _Settings(
            token=token,
            source="the token given",
            endpoint=endpoint,
            read_only=read_only,
            timeout=timeout,
            no_retry=False,
        )
        lists = self._client(settings).call("list.all")
        store.set(name, token, endpoint, read_only, make_default)

        count = len(lists) if isinstance(lists, list) else 0
        if self._json:
            self._output.json(
                {"profile": name, "path": store.path, "lists": count, "read_only": read_only},
                self._compact,
            )
        else:
            self._output.line(
                f'NewsMAN accepted the token ({count} lists). Profile "{name}" saved in '
                f"{store.path}."
            )

        return ExitCode.OK

    def _command_logout(self, input: Input) -> int:
        store = self._store()
        name = _first(input.value("profile"), self._env.get("NEWSMAN_PROFILE"))
        if name is None:
            name = store.default_name
        input.reject_remaining()

        if not store.remove(name):
            raise UsageError(f'There is no profile "{name}". Run "newsman profiles".')
        if self._json:
            self._output.json({"removed": name}, self._compact)
        else:
            self._output.line(
                f'Profile "{name}" removed from this computer. The API key is still valid: '
                "delete it in the NewsMAN account (Account > API) to revoke it."
            )

        return ExitCode.OK

    def _command_profiles(self, input: Input) -> int:
        input.reject_remaining()
        store = self._store()
        default_name = store.default_name

        rows: list[list[str]] = []
        listed: list[dict[str, Any]] = []
        for name, profile in store.all().items():
            user_id, dash, _ = profile["token"].partition("-")
            if not dash:
                user_id = ""
            endpoint = profile["endpoint"] or DEFAULT_ENDPOINT
            rows.append(
                [
                    "*" if name == default_name else "",
                    name,
                    user_id,
                    "read-only" if profile["read_only"] else "read and write",
                    endpoint,
                ]
            )
            listed.append(
                {
                    "name": name,
                    "default": name == default_name,
                    "user_id": user_id,
                    "read_only": profile["read_only"],
                    "endpoint": endpoint,
                }
            )

        if self._json:
            self._output.json({"path": store.path, "profiles": listed}, self._compact)
        elif not rows:
            self._output.line(f'No profile is saved in {store.path}. Run "newsman login".')
        else:
            self._output.table(["", "NAME", "USER ID", "MODE", "ENDPOINT"], rows)
            self._output.note(f"Saved in {store.path}. * is the default profile.")

        return ExitCode.OK

    def _command_doctor(self, input: Input) -> int:
        exit_code: int = ExitCode.OK
        checks: list[dict[str, Any]] = [
            {
                "name": "Python",
                "ok": sys.version_info[:2] >= (3, 10),
                "detail": f"{platform.python_version()} (3.10 or above is needed)",
            },
            _httpx_check(),
            {
                "name": "SDK",
                "ok": True,
                "detail": f"{_SDK} {__version__}, {len(operations.ids())} API operations",
            },
        ]

        client: Newsman | None = None
        try:
            settings = self._settings(input)
            input.reject_remaining()
            client = self._client(settings)
            checks.append(
                {
                    "name": "Token",
                    "ok": True,
                    "detail": f"from {settings.source}, user id {client.config.user_id}",
                }
            )
            checks.append({"name": "Endpoint", "ok": True, "detail": client.config.endpoint})
            checks.append(
                {
                    "name": "Mode",
                    "ok": True,
                    "detail": "read-only" if settings.read_only else "read and write",
                }
            )
        except ConfigurationError as error:
            exit_code = ExitCode.AUTH
            checks.append({"name": "Token", "ok": False, "detail": str(error)})

        if client is not None:
            try:
                started = self._clock()
                lists = client.call("list.all")
                took = round((self._clock() - started) * 1000)
                count = len(lists) if isinstance(lists, list) else 0
                checks.append(
                    {
                        "name": "NewsMAN",
                        "ok": True,
                        "detail": f"accepted the token: {count} lists, answer in {took} ms",
                    }
                )
            except NewsmanError as error:
                detail = str(error)
                if isinstance(error, (AuthenticationError, AccessDeniedError)):
                    exit_code = ExitCode.AUTH
                    detail = f"refused the token: {detail}"
                elif isinstance(error, ApiError) and error.status < 500:
                    exit_code = ExitCode.API
                else:
                    exit_code = ExitCode.NETWORK
                checks.append({"name": "NewsMAN", "ok": False, "detail": detail})

        if exit_code == ExitCode.OK and not all(check["ok"] for check in checks):
            exit_code = ExitCode.FAILURE
        if self._json:
            self._output.json({"ok": exit_code == ExitCode.OK, "checks": checks}, self._compact)
        else:
            for check in checks:
                mark = "ok" if check["ok"] else "FAIL"
                self._output.line(f"{mark.ljust(5)} {check['name'].ljust(20)} {check['detail']}")

        return exit_code

    def _command_mcp(self, input: Input) -> int:
        # Read here: no other command needs the server.
        from ..mcp import McpServer, pattern_matches

        settings = self._settings(input)
        allow_writes = input.flag("allow-writes")
        allow = input.values("allow")
        input.reject_remaining()

        # A pattern that covers nothing is a typing mistake; started anyway, the agent would
        # silently miss the operations the pattern was meant to offer.
        for given in allow:
            pattern = given.strip()
            if any(pattern_matches(pattern, operation) for operation in operations.ids()):
                continue
            near = closest(pattern, operations.ids())
            raise UsageError(
                f"--allow={pattern} matches no operation."
                f"{'' if near is None else f' Did you mean {near}?'} A pattern is an operation "
                "(list.all) or a namespace with a star (subscriber.*). "
                'Run "newsman list-methods" to see the operations.'
            )

        server = McpServer(
            self._client(settings),
            allow_writes=allow_writes and not settings.read_only,
            allow=tuple(allow),
        )
        # One message per line, read as the agent sends them.
        server.run(iter(self._stdin.read_line, None), self._output.stdout)

        return ExitCode.OK

    def _settings(self, input: Input) -> _Settings:
        """Where the token and the other connection settings come from.

        See the main help for the order.
        """
        env = self._env
        token = input.value("token")
        profile_name = input.value("profile")
        endpoint = _first(input.value("endpoint"), env.get("NEWSMAN_API_ENDPOINT"), "")
        read_only = input.flag("read-only") or _yes(env.get("NEWSMAN_READ_ONLY"))
        timeout = self._positive_int(input, "timeout")
        no_retry = input.flag("no-retry")
        source = "--token"

        if token is None and profile_name is None:
            if env.get("NEWSMAN_API_TOKEN"):
                token = env["NEWSMAN_API_TOKEN"]
                # A program that runs the tool for its own account names the place the token
                # really comes from.
                source = env.get(TOKEN_SOURCE) or "the environment (NEWSMAN_API_TOKEN)"
            elif env.get("NEWSMAN_USER_ID") and env.get("NEWSMAN_API_KEY"):
                token = f"{env['NEWSMAN_USER_ID']}-{env['NEWSMAN_API_KEY']}"
                source = "the environment (NEWSMAN_USER_ID, NEWSMAN_API_KEY)"

        if token is None:
            path = ProfileStore.default_path(env)
            store = None if path is None else ProfileStore(path)
            from_env = env.get("NEWSMAN_PROFILE") or None
            name = _first(profile_name, from_env)
            if name is None:
                name = DEFAULT_PROFILE if store is None else store.default_name
            profile = None if store is None else store.get(name)
            if profile is None and (profile_name is not None or from_env is not None):
                raise ConfigurationError(
                    f'There is no profile "{name}". Run "newsman profiles", or '
                    f'"newsman login --profile={name}".'
                )
            if profile is not None and store is not None:
                token = profile["token"]
                source = f'the profile "{name}" ({store.path})'
                read_only = read_only or profile["read_only"]
                if endpoint == "":
                    endpoint = profile["endpoint"]

        return _Settings(token, source, endpoint, read_only, timeout, no_retry)

    def _client(self, settings: _Settings) -> Newsman:
        return self._new_client(settings, self._create_client)

    def _new_client(self, settings: _Settings, create: Callable[..., Newsman]) -> Newsman:
        if settings.token is None or settings.token == "":
            raise ConfigurationError(
                "No NewsMAN token is configured. Set NEWSMAN_API_TOKEN (user id, a dash, the API "
                'key), run "newsman login", or pass --token.'
            )
        options: dict[str, Any] = {"token": settings.token, "user_agent_suffix": "cli"}
        if settings.endpoint != "":
            options["endpoint"] = settings.endpoint
        if settings.timeout is not None:
            options["timeout"] = float(settings.timeout)
        if settings.no_retry:
            options["max_retries"] = 0

        try:
            return create(**options)
        except InvalidArgumentError as error:
            raise ConfigurationError(
                f"The settings from {settings.source} cannot be used: {error}"
            ) from None

    def _store(self) -> ProfileStore:
        path = ProfileStore.default_path(self._env)
        if path is None:
            raise ConfigurationError(
                "No home directory is known for the profile file. "
                "Set NEWSMAN_CONFIG to the path of the file."
            )

        return ProfileStore(path)

    def _guard(
        self, operation: str, read_only: bool, confirmed: bool, question: str = "Run it?"
    ) -> None:
        """Stops an operation that must not run.

        Any change in read-only mode, and a send or a delete that nobody confirmed.

        :raises RefusedError: When the operation is not to run
        """
        risk = operations.risk(operation)
        if risk == "read":
            return
        if read_only:
            raise RefusedError(f"Read-only mode: {operation} changes data, so it was not run.")
        if confirmed or risk == "write":
            return

        effect = _EFFECTS[risk]
        if not self._interactive:
            raise RefusedError(
                f"{operation} {effect}. Nothing was done. "
                "Add --yes to run it, or --dry-run to see the request."
            )

        self._output.error(f"{operation} {effect}.")
        self._output.error(f'{question} Type "yes" to go on:')
        answer = self._stdin.read_line()
        if answer is None or answer.strip().lower() not in ("yes", "y"):
            raise RefusedError("Not confirmed. Nothing was done.")

    def _list_and_email(self, input: Input, command: str) -> tuple[int | str, str]:
        list_id = input.argument(0)
        email = input.argument(1)
        if list_id is None or email is None or input.argument_count > 2:
            raise UsageError(
                f'Usage: newsman {command} <list_id> <email>. Run "newsman help {command}".'
            )
        if "@" not in email:
            raise UsageError(
                f'"{email}" is not an email address. '
                f"The list id comes first: newsman {command} <list_id> <email>."
            )

        return _id(list_id), email

    def _positive_int(self, input: Input, name: str) -> int | None:
        value = input.value(name)
        if value is None:
            return None
        if not _is_whole(value, 9):
            raise UsageError(f"--{name} takes a whole number above 0.")

        return int(value)

    def _ask_secret(self, prompt: str) -> str:
        """Asks for a value that must not stay on the screen; read as a plain line when piped."""
        if not self._interactive:
            return self._stdin.read_line() or ""

        self._output.error(prompt)
        read_secret = getattr(self._stdin, "read_secret", None)
        if not callable(read_secret):
            return self._stdin.read_line() or ""
        try:
            secret = read_secret()

            return secret if isinstance(secret, str) else ""
        finally:
            # The Enter key was not shown either.
            self._output.error("")

    def _fail(self, exit_code: int, type: str, message: str, error: ApiError | None = None) -> int:
        if self._json:
            details: dict[str, Any] = {"type": type, "message": message, "exit_code": exit_code}
            if error is not None:
                details["code"] = error.code
                details["operation"] = error.operation
            self._output.error(encode({"error": details}, True))
        else:
            where = "" if error is None else f" ({error.operation}, code {error.code})"
            self._output.error(f"Error: {message}{where}")

        return exit_code


def _yes(value: str | None) -> bool:
    return (value or "").lower() in ("1", "true", "yes", "on")


def _first(*values: str | None) -> Any:
    """The first value that was given, or None."""
    return next((value for value in values if value is not None), None)


def _did_you_mean(word: str, candidates: Any) -> str:
    near = closest(word, candidates)

    return "" if near is None else f' Did you mean "{near}"?'


def _is_whole(value: str, digits: int) -> bool:
    """True for a whole number above zero written with plain digits, of at most so many."""
    return (
        value.isascii() and value.isdigit() and not value.startswith("0") and len(value) <= digits
    )


def _id(value: str) -> int | str:
    """A whole number as a number, anything else as it is."""
    return int(value) if _is_whole(value, 18) and int(value) <= 2**53 - 1 else value


def _count(value: object) -> str:
    return cell(0 if value is None else value)


def _text(value: object) -> str:
    if isinstance(value, str):
        return value

    return number_text(value) if is_number(value) else ""


def _event(event: object) -> dict[str, Any]:
    """One history entry as "newsman send-status" shows it."""
    entry: Mapping[str, Any] = event if isinstance(event, Mapping) else {}
    data = entry.get("data")
    meta = data.get("meta") if isinstance(data, Mapping) else None
    if not isinstance(meta, Mapping):
        meta = {}

    return {
        "action": entry.get("action"),
        "timestamp": entry.get("timestamp"),
        "time": _utc(entry.get("timestamp")),
        "reason": _text(meta.get("reason")) or _text(meta.get("bounce_error_message")),
        "subject": _text(meta.get("subject")),
    }


def _utc(timestamp: object) -> str:
    """Seconds since 1970 as "2025-12-07 09:35:00 UTC"; empty for what is not a moment."""
    seconds = to_number(timestamp) if isinstance(timestamp, str) else timestamp
    if not is_number(seconds):
        return ""
    try:
        moment = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)
    except (OverflowError, ValueError):
        return ""

    return f"{moment:%Y-%m-%d %H:%M:%S} UTC"


def _httpx_check() -> dict[str, Any]:
    """Whether httpx2 or httpx, which only the async client needs, is installed."""
    found = []
    for name in ("httpx2", "httpx"):
        try:
            if importlib.util.find_spec(name) is None:
                continue
        except (ImportError, ValueError):
            continue
        try:
            found.append(f"{name} {importlib.metadata.version(name)}")
        except importlib.metadata.PackageNotFoundError:
            found.append(name)
    if not found:
        return {
            "name": "httpx",
            "ok": True,
            "detail": "not installed; only the async client (AsyncNewsman) needs it: "
            'pip install "newsman-sdk[async]"',
        }

    return {
        "name": "httpx",
        "ok": True,
        "detail": f"{', '.join(found)} installed, for the async client (AsyncNewsman)",
    }
