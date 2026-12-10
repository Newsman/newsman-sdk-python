"""The settings of a client: what is accepted, the defaults, and where the token never shows."""

from __future__ import annotations

import copy
import json
import logging
import pickle
import re
from typing import Any

import pytest

import newsman
from newsman import (
    AsyncNewsman,
    Config,
    InMemoryRateLimiter,
    InvalidArgumentError,
    Newsman,
    _version,
)

TOKEN = "12345-abcdef0123456789abcdef0123456789"
KEY = TOKEN.partition("-")[2]

# -- configuration -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "token",
    [
        "",
        "abc",
        "12345",
        "12345-",
        "-abc",
        "12345-ab cd",
        "x12345-abc",
        "12345-abc-def!",
        "12345-ab\ncd",
        "١٢٣٤٥-abc",
        "12345-clé",
    ],
)
def test_refuses_the_bad_token(token: str) -> None:
    with pytest.raises(InvalidArgumentError, match="numeric user id and the API key"):
        Config(token)


def test_trims_the_token() -> None:
    assert Config(f"  {TOKEN}\n").token == TOKEN


def test_builds_the_token_from_the_user_id_and_the_api_key() -> None:
    assert Config(user_id=12, api_key=" abc ").token == "12-abc"
    assert Config(user_id=" 12 ", api_key="abc").token == "12-abc"


def test_prefers_the_token_to_the_user_id_and_the_api_key() -> None:
    assert Config(TOKEN, user_id=7, api_key="other").token == TOKEN


def test_asks_for_a_token_or_for_the_user_id_and_the_key() -> None:
    not_text: Any = 12345
    for settings in ({}, {"user_id": 1}, {"api_key": "abc"}, {"token": not_text}):
        with pytest.raises(InvalidArgumentError, match="Give the NewsMAN authorization token"):
            Config(**settings)


def test_takes_the_user_id_from_the_token() -> None:
    assert Config(TOKEN).user_id == "12345"


def test_gives_the_endpoint_a_trailing_slash() -> None:
    assert Config(TOKEN, endpoint="https://api.example.test/v2").endpoint == (
        "https://api.example.test/v2/"
    )
    assert Config(TOKEN, endpoint="https://api.example.test/v2///").endpoint == (
        "https://api.example.test/v2/"
    )
    assert Config(TOKEN, endpoint="  https://api.example.test/v2/\n").endpoint == (
        "https://api.example.test/v2/"
    )
    assert Config(TOKEN).endpoint == "https://api.newsman.app/v2/"


@pytest.mark.parametrize(
    "endpoint", ["http://localhost:8080/v2", "http://127.0.0.1/v2/", "http://[::1]:9000/"]
)
def test_allows_the_http_endpoint_on_a_loopback_host(endpoint: str) -> None:
    assert Config(TOKEN, endpoint=endpoint).endpoint.startswith("http://")


@pytest.mark.parametrize(
    "endpoint",
    [
        "api.newsman.app/v2",
        "ftp://api.newsman.app/v2",
        "http://api.newsman.app/v2",
        "http://localhost.example.test/v2",
        "https://user:secret@api.newsman.app/v2",
        "https://user@api.newsman.app/v2",
        "https://api.newsman.app/v2?x=1",
        "https://api.newsman.app/v2#top",
        "https://api.newsman.app:99999/v2",
        "https://api.newsman.app/v 2",
        "https://api.newsman.app/v2\x00",
        "https:///v2",
        "",
        5,
    ],
)
def test_refuses_the_bad_endpoint(endpoint: Any) -> None:
    with pytest.raises(InvalidArgumentError, match="The NewsMAN API endpoint must"):
        Config(TOKEN, endpoint=endpoint)


def test_says_why_an_http_endpoint_is_refused() -> None:
    with pytest.raises(InvalidArgumentError, match="would travel unencrypted over http"):
        Config(TOKEN, endpoint="http://api.newsman.app/v2")


def test_checks_the_numbers() -> None:
    with pytest.raises(InvalidArgumentError, match="The timeout must be greater than zero"):
        Config(TOKEN, timeout=0)
    with pytest.raises(InvalidArgumentError, match="The timeout must be greater than zero"):
        Config(TOKEN, timeout=-5)
    with pytest.raises(InvalidArgumentError, match="whole number, zero or more"):
        Config(TOKEN, max_retries=-1)
    with pytest.raises(InvalidArgumentError, match="whole number, zero or more"):
        Config(TOKEN, max_retries=1.5)  # type: ignore[arg-type]
    with pytest.raises(InvalidArgumentError, match="The retry delay cannot be negative"):
        Config(TOKEN, retry_delay=-1)
    with pytest.raises(InvalidArgumentError, match="must not contain control characters"):
        Config(TOKEN, user_agent_suffix="a\nb")


@pytest.mark.parametrize(
    "settings",
    [
        {"timeout": "5"},
        {"timeout": True},
        {"timeout": float("nan")},
        {"timeout": float("inf")},
        {"retry_delay": "100"},
        {"retry_delay": True},
        {"retry_delay": float("nan")},
        {"retry_delay": float("inf")},
        {"max_retries": "2"},
        {"max_retries": True},
        {"max_retries": 2.0},
        {"user_agent_suffix": 5},
        {"user_agent_suffix": "Magazin/2.1 (București)"},
    ],
)
def test_refuses_a_setting_of_the_wrong_kind_and_does_not_convert_it(
    settings: dict[str, Any],
) -> None:
    with pytest.raises(InvalidArgumentError):
        Config(TOKEN, **settings)


def test_has_the_documented_defaults() -> None:
    config = Config(TOKEN)

    # Seconds, not milliseconds.
    assert config.timeout == 30.0
    assert config.max_retries == 2
    assert config.retry_delay == 0.5
    assert config.text_protection is True
    assert config.wait_on_rate_limit is False
    assert config.rate_limiter is None
    assert config.user_agent_suffix == ""


def test_keeps_the_seconds_as_floats_and_the_switches_as_booleans() -> None:
    switches: Any = 1
    config = Config(
        TOKEN,
        timeout=5,
        retry_delay=0,
        max_retries=0,
        text_protection=not switches,
        wait_on_rate_limit=switches,
    )

    assert (config.timeout, type(config.timeout)) == (5.0, float)
    assert (config.retry_delay, type(config.retry_delay)) == (0.0, float)
    assert config.max_retries == 0
    assert config.text_protection is False
    assert config.wait_on_rate_limit is True


def test_cannot_be_changed() -> None:
    config = Config(TOKEN)
    anything: Any = config

    with pytest.raises(AttributeError, match="cannot be changed; make a new client"):
        anything.timeout = 1
    with pytest.raises(AttributeError, match="cannot be changed"):
        anything.something_new = 1
    with pytest.raises(AttributeError, match="cannot be changed"):
        del anything.timeout
    assert config.timeout == 30.0
    assert not hasattr(config, "__dict__")


def test_gives_a_copy_with_some_settings_changed() -> None:
    limiter = InMemoryRateLimiter()
    config = Config(
        TOKEN, endpoint="http://localhost:8377/v2", user_agent_suffix="MyShop/2.1", timeout=7
    )

    changed = config.replace(timeout=120, max_retries=0, rate_limiter=limiter)

    assert changed is not config
    assert (changed.timeout, changed.max_retries, changed.rate_limiter) == (120.0, 0, limiter)
    assert (changed.token, changed.endpoint, changed.user_agent_suffix) == (
        TOKEN,
        "http://localhost:8377/v2/",
        "MyShop/2.1",
    )
    assert (config.timeout, config.max_retries, config.rate_limiter) == (7.0, 2, None)


def test_checks_the_settings_of_a_copy() -> None:
    config = Config(TOKEN)

    with pytest.raises(InvalidArgumentError, match="greater than zero"):
        config.replace(timeout=0)
    with pytest.raises(InvalidArgumentError, match="Unknown client setting: color, token"):
        config.replace(token="1-other", color="red")


def test_keeps_the_token_out_of_print_of_json_and_of_the_client() -> None:
    for client in (Newsman(TOKEN), AsyncNewsman(TOKEN)):
        config = client.config
        for text in (
            repr(config),
            str(config),
            f"{config}",
            json.dumps(config.to_dict()),
            repr(client),
            str(client),
            repr(vars(client)),
        ):
            assert KEY not in text
        assert "12345-***" in repr(config)
        assert config.to_dict()["token"] == "12345-***"
        # The client still has it for the Authorization header.
        assert config.token == TOKEN


def test_gives_the_settings_as_a_dict_with_the_key_masked() -> None:
    config = Config(TOKEN, rate_limiter=InMemoryRateLimiter(), user_agent_suffix="MyShop/2.1")

    assert config.to_dict() == {
        "token": "12345-***",
        "endpoint": "https://api.newsman.app/v2/",
        "timeout": 30.0,
        "user_agent_suffix": "MyShop/2.1",
        "text_protection": True,
        "max_retries": 2,
        "retry_delay": 0.5,
        "wait_on_rate_limit": False,
        "rate_limiter": "InMemoryRateLimiter",
    }
    assert Config(TOKEN).to_dict()["rate_limiter"] is None
    assert repr(Config(TOKEN)).startswith("Config(token='12345-***', endpoint='https://")


def test_cannot_be_pickled_or_copied_because_the_key_would_go_along() -> None:
    config = Config(TOKEN)

    for write in (pickle.dumps, copy.copy, copy.deepcopy):
        with pytest.raises(TypeError, match="hold the API key and cannot be pickled"):
            write(config)
    for client in (Newsman(TOKEN), AsyncNewsman(TOKEN)):
        for write in (pickle.dumps, copy.copy, copy.deepcopy):
            with pytest.raises(TypeError, match="holds the API key and cannot be pickled"):
                write(client)


def test_keeps_the_token_out_of_the_error_of_a_bad_token() -> None:
    with pytest.raises(InvalidArgumentError) as refused:
        Config("12345-secret key")

    assert "secret" not in str(refused.value)
    assert "secret" not in repr(refused.value)


def test_a_refused_setting_is_also_a_value_error() -> None:
    with pytest.raises(ValueError, match="authorization token"):
        Config("abc")


def test_names_the_sdk_python_and_the_suffix_in_the_user_agent() -> None:
    config = Config(TOKEN, user_agent_suffix=" MyShop/2.1 ")

    assert config.user_agent_suffix == "MyShop/2.1"
    assert re.fullmatch(
        rf"newsman-sdk-python/{re.escape(newsman.__version__)} python/3\.\d+ MyShop/2\.1",
        config.user_agent,
    )
    assert re.fullmatch(r"newsman-sdk-python/\S+ python/3\.\d+", Config(TOKEN).user_agent)


def test_has_the_version_of_the_package() -> None:
    assert newsman.__version__ == _version.__version__
    assert re.fullmatch(r"\d+\.\d+\.\d+((a|b|rc)\d+|\.dev\d+|\.post\d+)?", newsman.__version__)


# -- the client constructor ----------------------------------------------------------------------


def test_takes_the_token_alone_the_token_with_settings_or_the_user_id_and_the_key() -> None:
    for client in (Newsman, AsyncNewsman):
        assert client(TOKEN).config.user_id == "12345"
        assert client(TOKEN, timeout=5).config.timeout == 5.0
        assert client(user_id="7", api_key="k").config.user_id == "7"
        assert client(token=TOKEN).config.token == TOKEN
        with pytest.raises(InvalidArgumentError):
            client()


def test_hands_every_setting_to_the_configuration() -> None:
    limiter = InMemoryRateLimiter()
    for client in (Newsman, AsyncNewsman):
        config = client(
            TOKEN,
            endpoint="http://localhost:8377/v2",
            timeout=7,
            user_agent_suffix="MyShop/2.1",
            text_protection=False,
            max_retries=5,
            retry_delay=1.5,
            wait_on_rate_limit=True,
            rate_limiter=limiter,
        ).config

        assert config.to_dict() == {
            "token": "12345-***",
            "endpoint": "http://localhost:8377/v2/",
            "timeout": 7.0,
            "user_agent_suffix": "MyShop/2.1",
            "text_protection": False,
            "max_retries": 5,
            "retry_delay": 1.5,
            "wait_on_rate_limit": True,
            "rate_limiter": "InMemoryRateLimiter",
        }
        assert config.rate_limiter is limiter


def test_refuses_a_logger_that_is_not_a_logger() -> None:
    odd: Any = print

    with pytest.raises(InvalidArgumentError, match=r"must be a logging\.Logger"):
        Newsman(TOKEN, logger=odd)
    with pytest.raises(InvalidArgumentError, match=r"must be a logging\.Logger"):
        AsyncNewsman(TOKEN, logger=odd)
    assert Newsman(TOKEN, logger=logging.getLogger("myapp")).config.user_id == "12345"
