# Webhooks

NewsMAN can call a URL of yours when something happens on a list: a subscription, an
unsubscribe, a bounce, a spam complaint. That is how your own database stays in step.

Such a URL is called a webhook. The program that answers it runs on your server. This page
shows it with what comes with Python, then in Django, Flask and FastAPI.

## Setting the URL

In the NewsMAN account (list settings), or through the API:

```python
import os

from newsman import WebhookEventType

secret = os.environ["NEWSMAN_WEBHOOK_SECRET"]

newsman.webhook.set_list_webhook(
    list_id=1000,
    webhook_url=f"https://example.org/newsman/webhook?key={secret}",
    events=[
        WebhookEventType.SUBSCRIBE,
        WebhookEventType.UNSUBSCRIBE,
        WebhookEventType.BOUNCE,
        WebhookEventType.SPAM,
    ],
)
```

`os.environ["NEWSMAN_WEBHOOK_SECRET"]` reads an environment variable: a named value the system
hands to a program when it starts. Secrets are kept there so that they are not written in the
code.

A list has one webhook: setting it replaces the one it had.
`newsman.webhook.get_list_webhook()` reads the current one and
`newsman.webhook.remove_list_webhook()` removes it.

`events` takes the names NewsMAN accepts for this operation: `import`, `subscribe`,
`newsletter_status`, `unsub`, `spam`, `bounce`, `view`, `click`, `whatsapp`. The constant
`LIST_WEBHOOK_EVENTS` (in `newsman.webhook`) holds this list and `WebhookEventType` holds each
name.

NewsMAN does not sign these calls, so put a long
random secret in the URL and check it before you trust what arrives. You can also let only
NewsMAN's own addresses reach that URL, in your web server or firewall: ask NewsMAN for the IP
addresses its webhooks come from. This prints a secret you can use (`python -c` runs one line
of Python):

```sh
python -c "import secrets; print(secrets.token_hex(24))"
```

## Receiving the events

NewsMAN sends a form POST with one field, `newsman_events`, that holds a JSON list of events.
Each event has a `type` and its fields under `data`:

```json
[
    { "type": "subscribe", "data": { "email": "john@example.org" } },
    { "type": "unsub", "data": { "email": "mary@example.org" } },
    { "type": "bounce", "data": { "email": "old@example.org", "hard_bounce": true } }
]
```

### With Python alone (WSGI)

WSGI is the standard way a Python web server hands a request to a program: the server calls a
function of yours with the request (a dict named `environ`) and a function that starts the
answer. gunicorn, uWSGI and mod_wsgi all speak it, and Python has a small server of its own,
for trying things out. This is a complete endpoint, registered at NewsMAN as
`https://example.org/newsman/webhook?key=...`:

```python
import os
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server

from newsman import InvalidArgumentError, is_webhook_secret_valid, webhook_events_from_wsgi

EXPECTED_SECRET = os.environ["NEWSMAN_WEBHOOK_SECRET"]


def application(environ, start_response):
    def answer(status):
        start_response(status, [("Content-Length", "0")])

        return [b""]

    if environ["REQUEST_METHOD"] != "POST" or environ.get("PATH_INFO") != "/newsman/webhook":
        return answer("404 Not Found")
    key = parse_qs(environ.get("QUERY_STRING", "")).get("key", [""])[0]
    if not is_webhook_secret_valid(EXPECTED_SECRET, key):
        return answer("404 Not Found")

    try:
        events = webhook_events_from_wsgi(environ)
    except InvalidArgumentError:
        # The body is too large, or it does not hold a list of events.
        return answer("400 Bad Request")

    for event in events:
        if event.should_stop_sending:
            pass  # an unsubscribe, a spam complaint or a hard bounce: stop writing to event.email
        elif event.is_subscribe:
            pass  # mark event.email as subscribed

    return answer("200 OK")


if __name__ == "__main__":
    make_server("", 8000, application).serve_forever()
```

Save it as `webhook_server.py` and start it with `python webhook_server.py`: the last two lines
make Python's own server wait for requests on port 8000 of the computer. On a real server, run
the same file with a WSGI server, for example `gunicorn webhook_server:application`.

### In Django

Django has already read the form. Pass it to `webhook_events_from_form()`:

```python no-run
from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseNotFound
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from newsman import InvalidArgumentError, is_webhook_secret_valid, webhook_events_from_form


@csrf_exempt
@require_POST
def newsman_webhook(request):
    if not is_webhook_secret_valid(settings.NEWSMAN_WEBHOOK_SECRET, request.GET.get("key")):
        return HttpResponseNotFound()

    try:
        events = webhook_events_from_form(request.POST)
    except InvalidArgumentError:
        return HttpResponseBadRequest()

    for event in events:
        if event.should_stop_sending:
            pass  # stop writing to event.email
        elif event.is_subscribe:
            pass  # mark event.email as subscribed

    return HttpResponse(status=200)
```

`csrf_exempt` switches off Django's check for a form token on this view: NewsMAN cannot send
one, and the secret in the URL does that job here.

### In Flask

```python no-run
import os

from flask import Flask, request

from newsman import InvalidArgumentError, is_webhook_secret_valid, webhook_events_from_form

app = Flask(__name__)


@app.post("/newsman/webhook")
def newsman_webhook():
    expected = os.environ["NEWSMAN_WEBHOOK_SECRET"]
    if not is_webhook_secret_valid(expected, request.args.get("key")):
        return "", 404

    try:
        events = webhook_events_from_form(request.form)
    except InvalidArgumentError:
        return "", 400

    for event in events:
        if event.should_stop_sending:
            pass  # stop writing to event.email

    return "", 200
```

### In FastAPI and Starlette

These frameworks are async, and they read the form when you ask for it:

```python no-run
import os

from fastapi import FastAPI, Request, Response

from newsman import InvalidArgumentError, is_webhook_secret_valid, webhook_events_from_form

app = FastAPI()


@app.post("/newsman/webhook")
async def newsman_webhook(request: Request) -> Response:
    expected = os.environ["NEWSMAN_WEBHOOK_SECRET"]
    if not is_webhook_secret_valid(expected, request.query_params.get("key")):
        return Response(status_code=404)

    try:
        events = webhook_events_from_form(await request.form())
    except InvalidArgumentError:
        return Response(status_code=400)

    for event in events:
        if event.should_stop_sending:
            pass  # stop writing to event.email

    return Response(status_code=200)
```

`request.form()` needs the package `python-multipart` installed. Without it, read the body
yourself and pass it on: `webhook_events_from_body(await request.body())`.

For Django, Flask, FastAPI and Litestar there are packages of their own: see "Framework
packages" in the [documentation index](../README.md).

### The functions

| Function                                     | Give it                                                      |
| -------------------------------------------- | ------------------------------------------------------------ |
| `webhook_events_from_form(form)`             | The form fields, already read (see below)                    |
| `webhook_events_from_body(body)`             | The body of the request, as bytes or text                    |
| `webhook_events_from_wsgi(environ)`          | The `environ` of a WSGI request; it reads the body           |
| `webhook_events_from_asgi(scope, receive)`   | The two values of an ASGI request; it must be awaited        |
| `parse_webhook_events(events)`               | The value of `newsman_events`: JSON text or the decoded list |
| `is_webhook_secret_valid(expected, given)`   | The secret you registered and the one the request carries    |

- `webhook_events_from_form()` takes the fields as a dict or as the form object of a framework
  (`request.POST` of Django, `request.form` of Flask, the result of `await request.form()` in
  Starlette and FastAPI).
- ASGI is the async sibling of WSGI, the one uvicorn and the async frameworks speak.
  `webhook_events_from_asgi()` is for code written at that level, such as a middleware.
- Each of the first five gives a list of `WebhookEvent` objects. An item of the list that has
  no `type` is left out.
- A request without the field `newsman_events` gives an empty list: it is not a NewsMAN webhook
  call.
- They raise an `InvalidArgumentError` when the field does not hold a list of events.
- The three that take a body also raise it when the body is larger than 5 MB (5,000,000
  bytes). `max_bytes` changes the limit: `webhook_events_from_wsgi(environ, max_bytes=1_000_000)`.
- The body of a WSGI or ASGI request can be read once, and these functions read it.
- `is_webhook_secret_valid()` compares in constant time, so the time it takes does not give the
  secret away. It is false when the expected secret is empty or when the request carries none.

## The event

Every value below is a property, read without brackets: `event.email`, not `event.email()`.
Only `meta()`, `get()` and `to_dict()` are methods.

| Property               | Meaning                                                                 |
| ---------------------- | ----------------------------------------------------------------------- |
| `type`                 | The type as NewsMAN names it: `subscribe`, `unsub`, `bounce`, `spam`... |
| `email`                | The address the event is about; `""` when it carries none               |
| `is_subscribe`         | A direct subscription or a confirmed one                                |
| `is_unsubscribe`       | The person unsubscribed                                                 |
| `is_hard_bounce`       | A bounce NewsMAN marks as hard, or gives a reason for that is not soft  |
| `should_stop_sending`  | Unsubscribe, spam complaint or hard bounce                              |
| `send_id`              | On transactional mail: the `send_id` the send answered with             |
| `timestamp`, `date`    | When it happened: seconds since 1970, and the same as a `datetime` in UTC |
| `newsletter_id`        | On view, click and newsletter_status: the id of the newsletter          |
| `subscriber_id`        | On view and click: the id of the subscriber                             |
| `subject`              | The subject of the newsletter, or of the transactional message          |
| `link`                 | On click: the link that was clicked                                     |
| `view_online_url`      | On view and click: the newsletter's "view online" page                  |
| `firstname`, `lastname` | The name of the subscriber, on view and click                          |
| `newsletter_status`    | On newsletter_status: the new status, a number (5 is sent)              |
| `meta(name)`           | One value of the `meta` part of the data: `subject`, `reason`, `ip`     |
| `get(name)`, `data`    | Any other field of the event                                            |
| `raw`                  | The whole event as it was received                                      |

The types are `subscribe`, `subscribe_confirm`, `unsub`, `import`, `bounce`, `spam`, `view`,
`click`, `newsletter_status`, `whatsapp` and `reject`; `WebhookEventType` holds these names.

The payloads are not part of the published API reference. The properties above cover the fields
NewsMAN's own plugins and other integrations read, and the view, click and newsletter_status
events as NewsMAN describes them:

```json
[
    {
        "type": "view",
        "timestamp": 1765195320,
        "data": {
            "newsletter_id": 512345,
            "subject": "Winter sale",
            "view_online_url": "https://<short link domain>/aB3xY",
            "subscriber_id": 98765432,
            "email": "ana@example.org",
            "firstname": "Ana",
            "lastname": "Popescu"
        }
    },
    {
        "type": "click",
        "timestamp": 1765195377,
        "data": {
            "newsletter_id": 512345,
            "subject": "Winter sale",
            "view_online_url": "https://<short link domain>/aB3xY",
            "subscriber_id": 98765432,
            "email": "ana@example.org",
            "firstname": "Ana",
            "lastname": "Popescu",
            "link": "https://shop.example.org/promo?utm_source=newsman"
        }
    },
    { "type": "newsletter_status", "timestamp": 1765190400, "data": { "newsletter_id": 512345, "status": 5 } }
]
```

The status of a newsletter is the number `newsletter.all` gives (5 is sent). NewsMAN does not
send `whatsapp` events for now, though the event can be chosen. For anything else read the data
with `data` or `get()` and log a few real events before you build on them. `event.to_dict()`
gives the event as it was received. The type `reject` comes with transactional mail: the
message was refused before it was sent.

An event without the field a property reads gives an empty value, not an error: the texts
(`email`, `send_id`, `newsletter_id`, `subject`, `link`...) are `""`, and `timestamp`, `date`,
`newsletter_status`, `get()` and `meta()` give `None`.

Answer with a 2xx status as soon as you can, and do slow work after the answer, for example in
a task queue.

## Trying the endpoint

Post the same form NewsMAN would, with events of your own. `curl` is a command line program
that makes HTTP requests; `--data-urlencode` makes it send a form POST:

```sh
curl 'http://localhost:8000/newsman/webhook?key=SECRET' \
    --data-urlencode 'newsman_events=[{"type":"unsub","data":{"email":"mary@example.org"}}]'
```

In a test of your own code no server is needed. Build the form and read it:

```python
import json

from newsman import webhook_events_from_form

form = {"newsman_events": json.dumps([{"type": "unsub", "data": {"email": "mary@example.org"}}])}

[event] = webhook_events_from_form(form)
print(event.type, event.email, event.should_stop_sending)  # unsub mary@example.org True
```

Next: [OAuth: connecting a customer's account](oauth.md)
