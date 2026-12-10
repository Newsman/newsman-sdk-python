"""login, logout, profiles, the profile file, and doctor."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from newsman import __version__
from newsman.cli import ProfileStore
from newsman.testing import MockApi

from .helpers import TOKEN, cli, decoded, last


@pytest.fixture
def path(tmp_path: Path) -> str:
    """Where the profile file of a test is: never in the real home folder."""
    return str(tmp_path / "home" / "config.json")


@pytest.fixture
def env(path: str) -> dict[str, str]:
    return {"NEWSMAN_CONFIG": path}


def lists() -> MockApi:
    return MockApi().always(lambda request: [{"list_id": 5}, {"list_id": 6}])


def stored(path: str) -> Any:
    return json.loads(Path(path).read_text("utf-8"))


# -- newsman login ---------------------------------------------------------------------------------


def test_login_checks_the_token_and_saves_the_default_profile(
    env: dict[str, str], path: str
) -> None:
    api = lists()
    run = cli(["login", f"--token={TOKEN}"], env=env, api=api)

    assert run.code == 0
    assert run.out == f'NewsMAN accepted the token (2 lists). Profile "default" saved in {path}.\n'
    assert last(api).operation == "list.all"
    assert stored(path) == {
        "default_profile": "default",
        "profiles": {"default": {"token": TOKEN, "endpoint": "", "read_only": False}},
    }


def test_login_saves_a_named_profile_with_an_endpoint_and_read_only(
    env: dict[str, str], path: str
) -> None:
    api = lists()
    cli(["login", f"--token={TOKEN}"], env=env, api=api)
    run = cli(
        [
            "login",
            "--profile=shop",
            "--token=7-second",
            "--endpoint=https://eu.example.org/v2/",
            "--read-only",
            "--json",
        ],
        env=env,
        api=api,
    )

    assert decoded(run.out) == {"profile": "shop", "path": path, "lists": 2, "read_only": True}
    assert last(api).url == "https://eu.example.org/v2/list/all"
    assert stored(path)["default_profile"] == "default"
    assert stored(path)["profiles"]["shop"] == {
        "token": "7-second",
        "endpoint": "https://eu.example.org/v2/",
        "read_only": True,
    }


def test_login_makes_a_profile_the_default_one_with_make_default(
    env: dict[str, str], path: str
) -> None:
    api = lists()
    cli(["login", f"--token={TOKEN}"], env=env, api=api)
    cli(["login", "--profile=shop", "--token=7-second", "--make-default"], env=env, api=api)

    assert ProfileStore(path).default_name == "shop"


def test_login_keeps_the_file_private(env: dict[str, str], path: str) -> None:
    cli(["login", f"--token={TOKEN}"], env=env, api=lists())

    assert os.stat(path).st_mode & 0o777 == 0o600
    assert os.stat(os.path.dirname(path)).st_mode & 0o777 == 0o700


def test_login_keeps_every_folder_it_makes_private_and_leaves_no_other_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "a" / "b" / "config.json"
    cli(["login", f"--token={TOKEN}"], env={"NEWSMAN_CONFIG": str(path)}, api=lists())

    assert os.stat(tmp_path / "a").st_mode & 0o777 == 0o700
    assert os.stat(tmp_path / "a" / "b").st_mode & 0o777 == 0o700
    assert os.listdir(tmp_path / "a" / "b") == ["config.json"]


def test_login_writes_the_file_as_the_other_tools_do(env: dict[str, str], path: str) -> None:
    cli(["login", "--token=7-second", "--read-only"], env=env, api=lists())

    assert Path(path).read_text("utf-8") == (
        "{\n"
        '    "default_profile": "default",\n'
        '    "profiles": {\n'
        '        "default": {\n'
        '            "token": "7-second",\n'
        '            "endpoint": "",\n'
        '            "read_only": true\n'
        "        }\n"
        "    }\n"
        "}\n"
    )


def test_login_reads_the_token_from_the_standard_input_when_it_is_piped(
    env: dict[str, str], path: str
) -> None:
    run = cli(["login"], env=env, api=lists(), stdin=f"{TOKEN}\n")

    assert run.code == 0
    assert run.err == ""
    profile = ProfileStore(path).get("default")
    assert profile is not None
    assert profile["token"] == TOKEN


def test_login_asks_a_person_for_the_token(env: dict[str, str]) -> None:
    run = cli(["login"], env=env, api=lists(), stdin=f"{TOKEN}\n", interactive=True)

    assert run.code == 0
    assert "NewsMAN token (user id, a dash, the API key): " in run.err
    assert TOKEN not in run.out + run.err


def test_login_takes_the_token_typed_where_the_terminal_hides_the_typing(
    env: dict[str, str], path: str
) -> None:
    run = cli(["login"], env=env, api=lists(), interactive=True, secret=TOKEN)

    assert run.code == 0
    assert TOKEN not in run.out + run.err
    assert stored(path)["profiles"]["default"]["token"] == TOKEN


def test_login_saves_nothing_when_newsman_refuses_the_token(env: dict[str, str], path: str) -> None:
    api = MockApi().reply_error(403, "Invalid API Key")
    run = cli(["login", f"--token={TOKEN}"], env=env, api=api)

    assert run.code == 3
    assert not os.path.exists(path)


def test_login_tries_again_when_the_first_check_of_the_token_cannot_connect(
    env: dict[str, str], path: str
) -> None:
    api = MockApi().fail("down", connection_failed=True).always(lambda request: [{"list_id": 5}])
    run = cli(["login", f"--token={TOKEN}"], env=env, api=api)

    assert run.code == 0
    assert len(api.requests) == 2
    assert stored(path)["profiles"]["default"]["token"] == TOKEN


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        pytest.param(
            ["login", "--profile=../x", f"--token={TOKEN}"],
            "A profile name has letters",
            id="an invalid profile name",
        ),
        pytest.param(["login"], "No token was given.", id="no token and no input"),
    ],
)
def test_login_usage_errors(env: dict[str, str], path: str, argv: list[str], message: str) -> None:
    run = cli(argv, env=env)

    assert run.code == 2
    assert message in run.err
    assert not os.path.exists(path)


# -- saved profiles --------------------------------------------------------------------------------


@pytest.fixture
def saved(env: dict[str, str]) -> dict[str, str]:
    """The environment of a computer with two profiles: "default" and the read-only "shop"."""
    api = lists()
    cli(["login", f"--token={TOKEN}"], env=env, api=api)
    cli(
        [
            "login",
            "--profile=shop",
            "--token=7-second",
            "--endpoint=https://eu.example.org/v2/",
            "--read-only",
        ],
        env=env,
        api=api,
    )

    return env


def test_saved_profiles_are_printed_as_a_table_without_the_tokens(
    saved: dict[str, str], path: str
) -> None:
    run = cli(["profiles"], env=saved)

    assert run.code == 0
    assert run.out == (
        "   NAME     USER ID  MODE            ENDPOINT\n"
        "*  default  12345    read and write  https://api.newsman.app/v2/\n"
        "   shop     7        read-only       https://eu.example.org/v2/\n"
    )
    assert f"Saved in {path}. * is the default profile." in run.err
    assert "abcdef" not in run.out + run.err


def test_saved_profiles_are_listed_as_json_without_the_tokens(
    saved: dict[str, str], path: str
) -> None:
    run = cli(["profiles", "--json"], env=saved)

    assert decoded(run.out) == {
        "path": path,
        "profiles": [
            {
                "name": "default",
                "default": True,
                "user_id": "12345",
                "read_only": False,
                "endpoint": "https://api.newsman.app/v2/",
            },
            {
                "name": "shop",
                "default": False,
                "user_id": "7",
                "read_only": True,
                "endpoint": "https://eu.example.org/v2/",
            },
        ],
    }
    assert "second" not in run.out


def test_the_default_profile_is_used_when_there_is_no_token_in_the_environment(
    saved: dict[str, str],
) -> None:
    api = lists()
    cli(["api", "list.all"], env=saved, api=api)

    assert last(api).headers["authorization"] == f"Bearer {TOKEN}"


def test_profile_beats_the_token_in_the_environment_and_uses_the_endpoint_of_the_profile(
    saved: dict[str, str],
) -> None:
    api = lists()
    cli(
        ["api", "list.all", "--profile=shop"],
        env={**saved, "NEWSMAN_API_TOKEN": "9-fromenv"},
        api=api,
    )

    assert last(api).headers["authorization"] == "Bearer 7-second"
    assert last(api).url == "https://eu.example.org/v2/list/all"


def test_newsman_profile_names_the_profile_to_use(saved: dict[str, str]) -> None:
    api = lists()
    cli(["api", "list.all"], env={**saved, "NEWSMAN_PROFILE": "shop"}, api=api)

    assert last(api).headers["authorization"] == "Bearer 7-second"


def test_a_read_only_profile_refuses_a_write_command(saved: dict[str, str]) -> None:
    run = cli(["subscribe", "5", "a@newsman.dev", "--profile=shop"], env=saved)

    assert run.code == 7
    assert len(run.api.requests) == 0


def test_an_unknown_profile_is_an_authentication_error(saved: dict[str, str]) -> None:
    run = cli(["api", "list.all", "--profile=nope"], env=saved)

    assert run.code == 3
    assert (
        'There is no profile "nope". Run "newsman profiles", or "newsman login --profile=nope".'
        in run.err
    )


def test_logout_removes_the_default_profile_says_the_key_stays_valid_and_another_is_default(
    saved: dict[str, str], path: str
) -> None:
    run = cli(["logout"], env=saved)

    assert run.code == 0
    assert 'Profile "default" removed from this computer. The API key is still valid' in run.out
    store = ProfileStore(path)
    assert store.get("default") is None
    assert store.default_name == "shop"


def test_logout_of_a_profile_that_is_gone_is_a_usage_error(saved: dict[str, str]) -> None:
    run = cli(["logout", "--profile=nope"], env=saved)

    assert run.code == 2
    assert 'There is no profile "nope".' in run.err


# -- the profile file ------------------------------------------------------------------------------


def test_the_profile_file_is_the_one_the_other_tools_write_same_place_same_format(
    path: str,
) -> None:
    assert (
        ProfileStore.default_path({"NEWSMAN_CONFIG": "/x/c.json", "HOME": "/home/u"}) == "/x/c.json"
    )
    assert (
        ProfileStore.default_path({"XDG_CONFIG_HOME": "/cfg/", "HOME": "/home/u"})
        == "/cfg/newsman/config.json"
    )
    assert ProfileStore.default_path({"HOME": "/home/u"}) == "/home/u/.config/newsman/config.json"
    assert (
        ProfileStore.default_path({"APPDATA": "C:\\Users\\u\\AppData\\Roaming"})
        == "C:\\Users\\u\\AppData\\Roaming/newsman/config.json"
    )
    assert ProfileStore.default_path({}) is None

    # As PHP writes it: json_encode with JSON_PRETTY_PRINT.
    os.makedirs(os.path.dirname(path))
    Path(path).write_text(
        '{\n    "default_profile": "shop",\n    "profiles": {\n        "shop": {\n'
        '            "token": "7-second",\n            "endpoint": "",\n'
        '            "read_only": true\n        },\n        "broken": {\n'
        '            "endpoint": ""\n        }\n    }\n}\n',
        encoding="utf-8",
    )
    store = ProfileStore(path)

    assert store.default_name == "shop"
    assert store.all() == {"shop": {"token": "7-second", "endpoint": "", "read_only": True}}


@pytest.mark.parametrize(
    "default",
    [pytest.param({}, id="no default profile"), pytest.param({"default_profile": ""}, id="empty")],
)
def test_the_profile_file_without_a_default_profile_uses_the_one_named_default(
    path: str, default: dict[str, str]
) -> None:
    os.makedirs(os.path.dirname(path))
    profiles = {"shop": {"token": "7-second", "endpoint": "", "read_only": False}}
    Path(path).write_text(json.dumps({**default, "profiles": profiles}), encoding="utf-8")

    assert ProfileStore(path).default_name == "default"


def test_saving_a_second_profile_leaves_the_default_one_unless_asked(path: str) -> None:
    store = ProfileStore(path)
    store.set("shop", "7-first")
    store.set("blog", "8-second")

    assert store.default_name == "shop"

    store.set("blog", "8-second", make_default=True)

    assert store.default_name == "blog"


def test_the_profile_file_that_is_not_json_is_a_configuration_error(
    env: dict[str, str], path: str
) -> None:
    os.makedirs(os.path.dirname(path))
    Path(path).write_text("not json", encoding="utf-8")
    run = cli(["profiles"], env=env)

    assert run.code == 3
    assert f"The configuration file {path} cannot be read as JSON." in run.err


def test_the_profile_file_needs_a_known_place() -> None:
    run = cli(["profiles"], env={})

    assert run.code == 3
    assert "Set NEWSMAN_CONFIG to the path of the file." in run.err


def test_the_profile_file_is_looked_for_under_the_home_folder_the_program_gives(
    tmp_path: Path,
) -> None:
    home = str(tmp_path / "person")
    path = f"{home}/.config/newsman/config.json"
    saved = cli(["login", f"--token={TOKEN}"], env={}, api=lists(), home=home)
    assert saved.code == 0
    assert stored(path)["profiles"]["default"]["token"] == TOKEN

    api = lists()
    # In place of the home folder the environment names.
    cli(["api", "list.all"], env={"HOME": str(tmp_path / "other")}, api=api, home=home)
    assert last(api).headers["authorization"] == f"Bearer {TOKEN}"


def test_says_so_when_no_profile_is_saved(env: dict[str, str], path: str) -> None:
    run = cli(["profiles"], env=env)

    assert run.out == f'No profile is saved in {path}. Run "newsman login".\n'


# -- newsman doctor --------------------------------------------------------------------------------


def test_doctor_reports_every_check_as_json_without_the_token() -> None:
    run = cli(["doctor", "--json"], env={"NEWSMAN_API_TOKEN": TOKEN}, api=lists())
    report = decoded(run.out)

    assert run.code == 0
    assert report["ok"] is True
    assert [check["name"] for check in report["checks"]] == [
        "Python",
        "httpx",
        "SDK",
        "Token",
        "Endpoint",
        "Mode",
        "NewsMAN",
    ]
    assert re.fullmatch(
        r"3\.\d+\.\d+\S* \(3\.10 or above is needed\)", report["checks"][0]["detail"]
    )
    assert re.fullmatch(
        r"httpx2?( \S+)?(, httpx( \S+)?)? installed, for the async client \(AsyncNewsman\)"
        r"|not installed; only the async client \(AsyncNewsman\) needs it: .+",
        report["checks"][1]["detail"],
    )
    assert report["checks"][2]["detail"] == f"newsman-sdk-python {__version__}, 212 API operations"
    assert (
        report["checks"][3]["detail"] == "from the environment (NEWSMAN_API_TOKEN), user id 12345"
    )
    assert re.fullmatch(
        r"accepted the token: 2 lists, answer in \d+ ms", report["checks"][6]["detail"]
    )
    assert "abcdef" not in run.out


def test_doctor_says_whether_httpx_is_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    real = importlib.util.find_spec
    found: set[str] = set()

    def find_spec(name: str, package: str | None = None) -> Any:
        if name in ("httpx", "httpx2"):
            return real("json") if name in found else None

        return real(name, package)

    monkeypatch.setattr(importlib.util, "find_spec", find_spec)
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "9.9")

    def detail() -> str:
        run = cli(["doctor", "--json"], env={"NEWSMAN_API_TOKEN": TOKEN}, api=lists())
        checks = decoded(run.out)["checks"]

        return str(next(check["detail"] for check in checks if check["name"] == "httpx"))

    assert detail().startswith("not installed; only the async client (AsyncNewsman) needs it")

    found.add("httpx")

    assert detail() == "httpx 9.9 installed, for the async client (AsyncNewsman)"


def test_doctor_measures_the_answer_with_the_clock_it_is_given() -> None:
    now = [10.0]

    def clock() -> float:
        now[0] += 0.25

        return now[0]

    run = cli(["doctor"], env={"NEWSMAN_API_TOKEN": TOKEN}, api=lists(), clock=clock)

    assert "ok    NewsMAN              accepted the token: 2 lists, answer in 250 ms\n" in run.out


def test_doctor_prints_the_checks_for_people() -> None:
    run = cli(["doctor", "--read-only"], env={"NEWSMAN_API_TOKEN": TOKEN}, api=lists())

    assert "ok    Mode                 read-only\n" in run.out
    assert "ok    Endpoint             https://api.newsman.app/v2/\n" in run.out


def test_doctor_names_the_place_a_program_that_embeds_the_tool_gives_for_its_token() -> None:
    run = cli(
        ["doctor"],
        env={
            "NEWSMAN_API_TOKEN": TOKEN,
            "NEWSMAN_TOKEN_SOURCE": "the configuration of the application",
        },
        api=lists(),
    )

    assert "from the configuration of the application, user id 12345" in run.out


def test_doctor_fails_when_newsman_refuses_the_token() -> None:
    api = MockApi().reply_error(403, "Invalid API Key")
    run = cli(["doctor"], env={"NEWSMAN_API_TOKEN": TOKEN}, api=api)

    assert run.code == 3
    assert "FAIL  NewsMAN              refused the token: Invalid API Key" in run.out


def test_doctor_fails_with_the_api_exit_code_for_an_api_error_and_the_network_one_for_a_fault() -> (
    None
):
    refused = cli(
        ["doctor", "--no-retry"],
        env={"NEWSMAN_API_TOKEN": TOKEN},
        api=MockApi().reply_error(0, "Something is not right", 400),
    )
    assert refused.code == 4
    assert "FAIL  NewsMAN" in refused.out

    down = cli(
        ["doctor", "--no-retry"],
        env={"NEWSMAN_API_TOKEN": TOKEN},
        api=MockApi().reply_error(0, "Out of order", 503),
    )
    assert down.code == 6


def test_doctor_fails_with_the_network_exit_code_when_newsman_cannot_be_reached() -> None:
    api = MockApi().fail("connect ECONNREFUSED", connection_failed=True)
    run = cli(["doctor", "--no-retry", "--json"], env={"NEWSMAN_API_TOKEN": TOKEN}, api=api)

    assert run.code == 6
    assert decoded(run.out)["ok"] is False


def test_doctor_fails_when_there_is_no_token_and_calls_nothing() -> None:
    run = cli(["doctor"], env={})

    assert run.code == 3
    assert "FAIL  Token                No NewsMAN token is configured." in run.out
    assert len(run.api.requests) == 0
