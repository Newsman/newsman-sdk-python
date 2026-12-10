"""The remarketing script for a page made on the server."""

from __future__ import annotations

import datetime
import json
import re
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from newsman import NOT_GIVEN, InvalidArgumentError
from newsman.tracking import DEFAULT_SCRIPT_HOST, TrackingScript

from .helpers import contract

ID = "12345-1234-000000000000000000000000-0123456789abcdef0123456789abcdef"

CONTRACT = contract()
CASES: list[dict[str, Any]] = CONTRACT["tracking"]

#: The step names of the contract (the method names of the PHP and Node.js SDKs) => ours.
METHODS = {
    "nonce": "nonce",
    "scriptHost": "script_host",
    "currency": "currency",
    "config": "config",
    "withoutPageview": "without_pageview",
    "identify": "identify",
    "viewProduct": "view_product",
    "viewList": "view_list",
    "addToCart": "add_to_cart",
    "removeFromCart": "remove_from_cart",
    "purchase": "purchase",
    "track": "track",
    "run": "run",
}

LINE_SEPARATOR = chr(0x2028)
PARAGRAPH_SEPARATOR = chr(0x2029)


def statements(script: TrackingScript) -> list[str]:
    """The lines of the script that report something, without the loader."""
    return [line for line in script.render_js().split("\n") if line.startswith("_nzm.")]


def only(script: TrackingScript) -> str:
    """The one statement of a script made with without_pageview()."""
    (line,) = statements(script)

    return line


def run_of(*values: Any) -> str:
    return only(TrackingScript(ID).without_pageview().run(*values))


def _case_name(index: int) -> str:
    steps = ", ".join(step[0] for step in CASES[index]["steps"]) or "nothing"

    return f"case {index} ({steps})"


def test_the_contract_has_tracking_cases_and_only_steps_this_sdk_knows() -> None:
    assert len(CASES) >= 9
    assert {step[0] for case in CASES for step in case["steps"]} <= set(METHODS)
    assert all(hasattr(TrackingScript, method) for method in METHODS.values())


@pytest.mark.parametrize("index", range(len(CASES)), ids=_case_name)
def test_the_script_is_rendered_as_by_the_other_sdks(index: int) -> None:
    expected = CASES[index]
    script = TrackingScript(expected["id"])
    for method, *values in expected["steps"]:
        getattr(script, METHODS[method])(*values)

    assert script.render_js() == expected["js"]
    assert script.render() == expected["html"]
    assert str(script) == expected["html"]
    assert script.render_js().encode("utf-8") == expected["js"].encode("utf-8")


def test_the_script_cannot_be_closed_or_broken_out_of_by_a_value() -> None:
    line = f"a{LINE_SEPARATOR}b{PARAGRAPH_SEPARATOR}c"
    script = (
        TrackingScript(ID)
        .identify("a@example.org", "</script><script>alert(1)</script>", '"; alert(2); //')
        .track("it's", {"html": "<!-- <b>&amp;</b> -->", "line": line})
    )
    js = script.render_js()

    assert re.search(r"</script|<!--|-->", js, re.IGNORECASE) is None
    assert "'" not in js
    assert re.search(r"[^\x20-\x7e\n]", js) is None
    # Still the same data once the browser reads it: what is between the brackets of a call
    # is JSON.
    calls = [
        json.loads("[" + line[line.index("(") + 1 : -2] + "]")
        for line in statements(script)
        if not line.startswith("_nzm.run(")
    ]
    assert calls == [
        [
            {
                "email": "a@example.org",
                "first_name": "</script><script>alert(1)</script>",
                "last_name": '"; alert(2); //',
            }
        ],
        ["it's", {"html": "<!-- <b>&amp;</b> -->", "line": line}],
    ]


def test_every_dangerous_character_is_written_as_the_other_sdks_write_it() -> None:
    assert run_of("<>&'") == '_nzm.run("\\u003C\\u003E\\u0026\\u0027");'
    assert run_of('a"b') == '_nzm.run("a\\u0022b");'
    assert run_of("a\\b") == '_nzm.run("a\\\\b");'
    assert run_of('a\\"b') == '_nzm.run("a\\\\\\u0022b");'
    assert run_of("a\nb\tc\rd\x08e\x0cf") == '_nzm.run("a\\nb\\tc\\rd\\be\\ff");'
    assert run_of("\x00\x1f") == '_nzm.run("\\u0000\\u001f");'
    assert run_of(LINE_SEPARATOR + PARAGRAPH_SEPARATOR) == '_nzm.run("\\u2028\\u2029");'
    assert run_of("ă" + chr(0xFEFF) + chr(0x1F600)) == '_nzm.run("\\u0103\\ufeff\\ud83d\\ude00");'
    assert run_of(chr(0xD800)) == '_nzm.run("\\ud800");'
    # JavaScript leaves this control character as it is, and so do the other SDKs.
    assert run_of("a\x7fb") == '_nzm.run("a\x7fb");'
    assert run_of("\\u007f") == '_nzm.run("\\\\u007f");'
    assert run_of("a/b") == '_nzm.run("a/b");'
    assert run_of({"<k>": ["'"]}) == '_nzm.run({"\\u003Ck\\u003E":["\\u0027"]});'


@pytest.mark.parametrize(
    ("value", "written"),
    [
        (1, "1"),
        (-7, "-7"),
        (1.0, "1"),
        (12.5, "12.5"),
        (-0.0, "0"),
        (0.1 + 0.2, "0.30000000000000004"),
        (1e20, "100000000000000000000"),
        (1e21, "1e+21"),
        (-1e21, "-1e+21"),
        (123456789012345680000.0, "123456789012345680000"),
        (0.000001, "0.000001"),
        (0.000001234, "0.000001234"),
        (1e-7, "1e-7"),
        (1.5e-7, "1.5e-7"),
        (-2.5e-9, "-2.5e-9"),
        (5e-324, "5e-324"),
        (1.7976931348623157e308, "1.7976931348623157e+308"),
        (float("nan"), "null"),
        (float("inf"), "null"),
        (float("-inf"), "null"),
        (True, "true"),
        (False, "false"),
        (None, "null"),
        (10**30, "1000000000000000000000000000000"),
        (Decimal("249.50"), "249.5"),
        (Decimal("3"), "3"),
        (datetime.date(2026, 12, 8), '"2026-12-08"'),
        ([], "[]"),
        ({}, "{}"),
        ((1, "a"), '[1,"a"]'),
        ([1.0, [2.50, None]], "[1,[2.5,null]]"),
        ({"a": 1.0, "b": {"c": [True]}}, '{"a":1,"b":{"c":[true]}}'),
        ({1: "a", 2.5: "b", None: "d"}, '{"1":"a","2.5":"b","null":"d"}'),
        ({True: "c", "é": False}, '{"true":"c","\\u00e9":false}'),
    ],
)
def test_a_value_is_written_as_javascript_writes_it(value: object, written: str) -> None:
    assert run_of(value) == f"_nzm.run({written});"


def test_a_value_that_was_not_given_is_left_out() -> None:
    script = TrackingScript(ID).without_pageview().track("e", {"a": NOT_GIVEN, "b": [NOT_GIVEN]})

    assert only(script) == '_nzm.track("e", {"b":[null]});'
    with pytest.raises(InvalidArgumentError, match="cannot be encoded: it is not data"):
        TrackingScript(ID).run("set", NOT_GIVEN)


def test_the_script_is_built_from_the_remarketing_settings_of_the_api() -> None:
    script = TrackingScript.from_settings(
        {"site_id": 12345, "list_id": "1234", "form_id": "abc", "control_list_hash": "def"}
    )

    assert script.remarketing_id == "12345-1234-abc-def"
    assert isinstance(script, TrackingScript)
    with pytest.raises(InvalidArgumentError) as raised:
        TrackingScript.from_settings({"site_id": 1, "list_id": 2, "form_id": 3})
    assert raised.value.message == "The remarketing settings have no control_list_hash."
    with pytest.raises(InvalidArgumentError) as raised:
        TrackingScript.from_settings(None)
    assert raised.value.message == "The remarketing settings have no site_id."
    for bad in ("", None, True, [1], {"a": 1}):
        with pytest.raises(InvalidArgumentError) as raised:
            TrackingScript.from_settings(
                {"site_id": 1.0, "list_id": bad, "form_id": 3, "control_list_hash": "h"}
            )
        assert raised.value.message == "The remarketing settings have no list_id."
    assert (
        TrackingScript.from_settings(
            {"site_id": 1.0, "list_id": 2, "form_id": "3", "control_list_hash": "h"}
        ).remarketing_id
        == "1-2-3-h"
    )


@pytest.mark.parametrize(
    ("build", "message"),
    [
        pytest.param(
            lambda s: s.script_host("http://t.example"),
            "script host must be",
            id="a script host that is not https",
        ),
        pytest.param(
            lambda s: s.script_host("https://t.example/?a=1"),
            "script host must be",
            id="a script host with a query",
        ),
        pytest.param(
            lambda s: s.script_host("https://t.example\n"),
            "script host must be",
            id="a script host with a line end",
        ),
        pytest.param(
            lambda s: s.script_host(None), "script host must be", id="a script host that is none"
        ),
        pytest.param(
            lambda s: s.config("a]; alert(1); [", 1),
            "option name is not valid",
            id="an option name that is not a name",
        ),
        pytest.param(
            lambda s: s.config("name\n", 1),
            "option name is not valid",
            id="an option name with a line end",
        ),
        pytest.param(
            lambda s: s.config("name", object()),
            "cannot be encoded",
            id="an option value that is not data",
        ),
        pytest.param(
            lambda s: s.view_product({"name": "x"}),
            "product needs an id",
            id="a product without an id",
        ),
        pytest.param(
            lambda s: s.view_list([{"id": 1}, {"name": "x"}]),
            "product needs an id",
            id="a list with a product without an id",
        ),
        pytest.param(
            lambda s: s.view_list(None), "must be a list of products", id="a list that is none"
        ),
        pytest.param(
            lambda s: s.view_list({"id": 1}),
            "must be a list of products",
            id="one product in place of a list",
        ),
        pytest.param(
            lambda s: s.purchase({"revenue": 1}, [{"id": 1}]),
            "needs the order id",
            id="a purchase without an order id",
        ),
        pytest.param(
            lambda s: s.purchase({"id": ""}, [{"id": 1}]),
            "needs the order id",
            id="a purchase with an empty order id",
        ),
        pytest.param(
            lambda s: s.purchase(None, [{"id": 1}]),
            "needs the order id",
            id="a purchase without an order",
        ),
        pytest.param(
            lambda s: s.purchase({"id": 1}, []),
            "at least one product",
            id="a purchase without products",
        ),
        pytest.param(
            lambda s: s.purchase({"id": 1}, None),
            "at least one product",
            id="a purchase whose products are none",
        ),
        pytest.param(
            lambda s: s.purchase({"id": 1}, {"id": 2}),
            "at least one product",
            id="a purchase with one product in place of a list",
        ),
        pytest.param(
            lambda s: s.purchase({"id": 1}, [{"id": 2}, {}]),
            "product needs an id",
            id="a purchase with a product without an id",
        ),
        pytest.param(lambda s: s.run(), "at least its name", id="a command without a name"),
        pytest.param(
            lambda s: s.run("set", "x", {1, 2}), "cannot be encoded", id="a value that is not data"
        ),
        pytest.param(
            lambda s: s.run("set", lambda: 1), "cannot be encoded", id="a function as a value"
        ),
        pytest.param(lambda s: s.run("set", b"bytes"), "cannot be encoded", id="bytes as a value"),
        pytest.param(
            lambda s: s.track("e", {"a": [object()]}),
            "cannot be encoded",
            id="a value that is not data, deep inside",
        ),
        pytest.param(
            lambda s: s.track("e", {("a", "b"): 1}), "cannot be encoded", id="a key that is no name"
        ),
        pytest.param(
            lambda s: s.identify("a@example.org", object()),
            "cannot be encoded",
            id="a name that is not data",
        ),
        pytest.param(lambda s: s.nonce(5), "nonce must be text", id="a nonce that is not text"),
    ],
)
def test_the_script_refuses(build: Callable[[TrackingScript], Any], message: str) -> None:
    script = TrackingScript(ID)
    before = script.render()

    with pytest.raises(InvalidArgumentError, match=message):
        build(script)

    # What was refused left nothing behind.
    assert script.render() == before


def test_a_value_that_contains_itself_is_refused() -> None:
    circular: dict[str, Any] = {}
    circular["self"] = circular
    ring: list[Any] = []
    ring.append([ring])
    twice = {"a": 1}

    for value in (circular, ring):
        with pytest.raises(InvalidArgumentError, match="cannot be encoded: it contains itself"):
            TrackingScript(ID).run("set", "x", value)
    # The same value in two places is not a value inside itself.
    assert run_of([twice, twice]) == '_nzm.run([{"a":1},{"a":1}]);'


@pytest.mark.parametrize(
    "id", ["", "abc", "a-b-c", "a-b-c-d-e", 'a-b-c-d"', "a-b--d", "a-b-c-d e", None, 5]
)
def test_the_script_refuses_the_remarketing_id(id: Any) -> None:
    with pytest.raises(InvalidArgumentError) as raised:
        TrackingScript(id)

    assert raised.value.message == (
        "The remarketing id must have four parts joined by dashes: site-list-form-hash."
    )


def test_the_remarketing_id_is_trimmed_and_cannot_be_changed() -> None:
    script = TrackingScript(" 1-2-3-4 ")

    assert script.remarketing_id == "1-2-3-4"
    assert repr(script) == "TrackingScript('1-2-3-4')"
    with pytest.raises(AttributeError):
        script.remarketing_id = "5-6-7-8"  # type: ignore[misc]


def test_a_product_of_the_tracking_script_must_be_a_dict_with_an_id() -> None:
    script = TrackingScript("1-2-3-4")

    for product in (None, "p1", ["p1"], {}, {"id": ""}, {"id": None}, {"id": True}, {"id": [1]}):
        with pytest.raises(InvalidArgumentError) as raised:
            script.view_product(product)  # type: ignore[arg-type]
        assert raised.value.message == "A product needs an id."
    script.view_product({"id": 23, "name": "Shirt"})
    script.view_product({"id": 0})

    assert statements(script)[1] == '_nzm.run("ec:addProduct", {"id":23,"name":"Shirt"});'


def test_the_script_asks_for_the_ecommerce_part_for_a_cart_event_alone() -> None:
    for script in (
        TrackingScript(ID).add_to_cart({"id": "S-003"}),
        TrackingScript(ID).remove_from_cart({"id": "S-003"}),
        TrackingScript(ID).view_product({"id": "S-003"}),
        TrackingScript(ID).view_list([{"id": "S-003"}]),
        TrackingScript(ID).purchase({"id": 1}, [{"id": "S-003"}]),
    ):
        assert '_nzm.run("require", "ec");' in script.render_js()
    assert '_nzm.run("require", "ec");' not in TrackingScript(ID).render_js()
    assert '_nzm.run("require", "ec");' not in TrackingScript(ID).track("e").render_js()
    assert '_nzm.run("require", "ec");' not in TrackingScript(ID).identify("a@b.c").render_js()


def test_every_method_that_adds_something_gives_the_script_back() -> None:
    script = TrackingScript(ID)

    assert script.nonce("n") is script
    assert script.script_host("https://t.shop.example") is script
    assert script.currency("EUR") is script
    assert script.config("no_tracking", 1) is script
    assert script.without_pageview() is script
    assert script.identify("a@example.org") is script
    assert script.view_product({"id": 1}) is script
    assert script.view_list([{"id": 1}]) is script
    assert script.add_to_cart({"id": 1}) is script
    assert script.remove_from_cart({"id": 1}) is script
    assert script.purchase({"id": 1}, [{"id": 1}]) is script
    assert script.track("e") is script
    assert script.run("send", "event") is script


def test_the_products_can_come_from_anything_that_gives_them_one_by_one() -> None:
    products = [{"id": 1}, {"id": 2}]
    script = (
        TrackingScript(ID)
        .without_pageview()
        .view_list(product for product in products)
        .purchase({"id": "A1"}, tuple(products))
    )

    assert statements(script) == [
        '_nzm.run("require", "ec");',
        '_nzm.run("ec:addImpression", {"id":1});',
        '_nzm.run("ec:addImpression", {"id":2});',
        '_nzm.run("ec:addProduct", {"id":1});',
        '_nzm.run("ec:addProduct", {"id":2});',
        '_nzm.run("ec:setAction", "purchase", {"id":"A1"});',
    ]
    assert statements(TrackingScript(ID).without_pageview().view_list([])) == [
        '_nzm.run("require", "ec");'
    ]


def test_the_names_of_the_visitor_are_left_out_when_empty() -> None:
    def identified(*names: Any) -> str:
        return only(TrackingScript(ID).without_pageview().identify("a@example.org", *names))

    assert identified() == '_nzm.identify({"email":"a@example.org"});'
    assert identified("", "") == '_nzm.identify({"email":"a@example.org"});'
    assert identified(None, None) == '_nzm.identify({"email":"a@example.org"});'
    assert identified("", "Pop") == '_nzm.identify({"email":"a@example.org","last_name":"Pop"});'
    assert identified("Ana") == '_nzm.identify({"email":"a@example.org","first_name":"Ana"});'


def test_the_nonce_is_written_on_the_element_and_only_there() -> None:
    script = TrackingScript(ID).nonce("abc\"'<&>")

    assert script.render().startswith('<script nonce="abc&quot;&#039;&lt;&amp;&gt;">\n')
    assert script.render().endswith("\n</script>")
    assert "nonce" not in script.render_js()
    assert script.nonce("").render().startswith("<script>\n")
    assert script.nonce("r4nd0m").nonce(None).render().startswith("<script>\n")


def test_the_script_host_and_the_options_are_written_before_the_loader() -> None:
    script = (
        TrackingScript(ID)
        .script_host("https://t.shop.example:8443/nzm//")
        .config("b", "</script>")
        .config("a", [1.0])
        .config("b", 2)
        .currency("RON")
        .currency(None)
    )
    lines = script.render_js().split("\n")

    assert DEFAULT_SCRIPT_HOST == "https://t.newsmanapp.com"
    assert lines[1:3] == ['_nzm_config["b"] = 2;', '_nzm_config["a"] = [1];']
    assert '(w[c].js_prefix || "https://t.shop.example:8443/nzm") + "/jt/t.js"' in lines[3]
    assert f'l.setAttribute("data-site-id", "{ID}");' in lines[3]
    assert lines[4:] == ['_nzm.run("send", "pageview");']
    assert "currencyCode" not in script.render_js()
    assert script.currency("</RON>").render_js().split("\n")[4] == (
        '_nzm.run("set", "currencyCode", "\\u003C/RON\\u003E");'
    )


def test_a_value_changed_after_it_was_given_does_not_change_the_script() -> None:
    product = {"id": 1, "name": "Shirt"}
    option = [1]
    script = TrackingScript(ID).config("list", option).view_product(product)
    before = script.render()

    product["name"] = "Hat"
    option.append(2)

    assert script.render() == before
