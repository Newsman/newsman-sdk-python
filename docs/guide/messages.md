# Messages: transactional email, SMS, WhatsApp

These operations deliver messages to real people. Test with addresses and numbers of your own.

The examples use `newsman`, a client, and `list_id`, the id of a list: see
[Getting started](getting-started.md).

## Transactional email

A transactional email (order confirmation, password reset) is sent through the SMTP account of
a list. The message is a plain dict:

```python
from newsman import TransactionalMailer

mailer = TransactionalMailer(newsman, list_id=list_id)

results = mailer.send(
    {
        "from": {"email": "shop@example.org", "name": "My Shop"},
        "to": {"email": "john@example.org", "name": "John", "params": {"order": "1042"}},
        "subject": "Your order {{order}}",
        "html": "<p>Thank you for order {{order}}.</p>",
        "text": "Thank you for order {{order}}.",
        "template_engine": "handlebars",
        "reply_to": {"email": "support@example.org", "name": "Support"},
    }
)

for result in results:
    if result["status"] != "queued":
        print(result["email"], "was refused:", result.get("reason"))
    # result["send_id"] identifies the send in the history and in webhook events
```

- `from` is an address, or a dict with `email` and `name`.
- `to` is one recipient or a list of them. A recipient is an address, or a dict with `email`,
  `name` and `params`. Each recipient gets their own copy, and the answer has one result per
  recipient.
- An address may also be an `Address` of Python's `email.headerregistry`.
- `params` of the message sets values shared by all recipients; `params` of a recipient sets
  values for that recipient only. `template_engine` names the engine that fills them in the
  placeholders of the message.
- The body is `html`, `text` or both. A template stored in NewsMAN replaces the body:
  `"template": "id"`, or `html_template` and `text_template`. A message with both a body and a
  stored template is refused.
- `bcc` is one address or a list of addresses that get a hidden copy. `headers` is a dict of
  extra headers, name and value.
- `reply_to` is an address, or a dict with "email" and "name"; it replaces a `Reply-To` header
  given in `headers`.
- `cc` is one person or a list (at most 50), each an address or a dict with "email" and "name".
  Every copy shows them in its Cc header, and each copy goes to them too: with two recipients
  they get two copies. For a message written for an ordinary mail server,
  `**to_and_cc(to, cc)` makes a real Cc when there is one recipient and adds the people in Cc
  as recipients when there are several, so that nobody gets the message twice.
- Subject, names and header values must be single lines.
- A message that is incomplete or not valid (no sender, no recipient, no subject, no body, an
  address that is not one) raises an `InvalidArgumentError`, and nothing is sent.
- The keys of the message are described by the type `EmailData`, so an editor completes them
  and a type checker finds a misspelled one. When the dict is built in a variable first, say
  what it is: `email: EmailData = {...}`.
- For another timeout, give the mailer a copy of the client:
  `TransactionalMailer(newsman.with_options(timeout=120), list_id=list_id)`.

### Which SMTP account sends

NewsMAN picks the SMTP account from the sender address of the list. When it finds none, the API
answers error 17003 "Could not find the SMTP account"; name the account then. Its id is shown
with the SMTP settings of the NewsMAN account:

```python
from newsman import TransactionalMailer

mailer = TransactionalMailer(newsman, list_id=list_id, account_id="my_smtp_account_id")
```

### "queued" is not "sent"

The answer to a send says only that NewsMAN took the message. What happened next is in the
history, and in the webhook events of the list. A sender address on a domain the SMTP account
may not use is the usual surprise: the answer is "queued", nothing is delivered, and the history
gets a "reject" entry with the reason `notallowed_from_domain example.org`. Send from a domain
that is set up for the SMTP account in NewsMAN.

```python
history = newsman.transactional.email_history(
    list_id=list_id,
    email="john@example.org",
    account_id="my_smtp_account_id",  # leave out when the list leads to the account
)
# [{"action": "send", "timestamp": 1788111915, "data": {"email", "send_id", "meta": {"subject"}}}, ...]
# actions seen: send, view, bounce, reject
```

The entries come newest first. `transactional.accountHistory` gives the same for the whole
account. Both take `count` between 50 and 10000 (50 when left out);
`newsman.paginate("transactional.accountHistory", list_id=list_id)` reads all of it.

### What became of a send

The mailer reads the history for you and answers for one message and one recipient:

```python
from newsman import TransactionalMailer

mailer = TransactionalMailer(newsman, list_id=list_id)

results = mailer.send(
    {
        "from": "shop@example.org",
        "to": "john@example.org",
        "subject": "Your order",
        "text": "Thank you for your order.",
    }
)

# Keep the send ids, for example with the order.
send_ids = {
    result["email"]: result["send_id"] for result in results if result["status"] == "queued"
}

# A little later:
status = mailer.status(send_ids["john@example.org"], "john@example.org")

print(status.state)  # "pending", "sent", "viewed", "clicked", "bounced" or "rejected"
print(status.is_failed)  # rejected by NewsMAN, or given back by the recipient's mail server
print(status.reason)  # why, for example "notallowed_from_domain example.org"
print(status.events)  # the history entries of this message, newest first
```

NewsMAN writes the history a moment after the send (usually about a second), so a
status asked at once is usually `pending`.

| State      | Meaning                                                                    |
| ---------- | -------------------------------------------------------------------------- |
| `pending`  | The history has nothing about the message (yet): ask again a little later. |
| `sent`     | NewsMAN handed it to the recipient's mail server.                          |
| `viewed`   | The recipient opened it.                                                   |
| `clicked`  | The recipient clicked a link.                                              |
| `bounced`  | The recipient's mail server gave it back.                                  |
| `rejected` | NewsMAN did not send it.                                                   |

- The state is the furthest point the message reached. `status.is_sent` and `status.is_viewed`
  stay true after it; there are also `is_pending`, `is_bounced`, `is_rejected` and
  `status.has("view")`. Except `has()`, they are values, not methods: write `status.is_failed`,
  without brackets.
- The constants `SendState.PENDING`, `SendState.SENT` and so on hold the names of the states.
- `mailer.status_of(result)` does the same from one result of `send()`. It raises an
  `InvalidArgumentError` for a result without a send id (a recipient that was refused).
- `status.to_dict()` gives `send_id`, `email`, `state`, `reason` and `events`, ready for a log
  or for `json.dumps()`.
- Each call reads the history of that recipient (one request, more when the address has a long
  history since the send). To follow many messages, take the events from a
  [webhook](webhooks.md) instead.
- NewsMAN records a rejected message without its send id. The mailer recognises it by the
  recipient and the moment of the send (NewsMAN's send ids carry their time), so two messages
  to one address within half a minute, both rejected, are not told apart.
- The `clicked` state follows the name of the other actions ("click").

### Templates stored in NewsMAN

A template lives in the SMTP account under an id you choose, one for HTML and one for text.

```python
from newsman import TransactionalMailer

# Leave account_id out, here and in the mailer, when the list leads to the account.
account_id = "my_smtp_account_id"
templates = newsman.transactional

templates.template_save(
    list_id=list_id,
    account_id=account_id,
    template_id="order_html",
    type="html",
    content="<p>Hello {{name}}, order {{order}}</p>",
)
templates.template_save(
    list_id=list_id,
    account_id=account_id,
    template_id="order_text",
    type="text",
    content="Hello {{name}}, order {{order}}",
)

rendered = templates.template_render(
    list_id=list_id,
    account_id=account_id,
    template_id="order_html",
    template_engine="handlebars",
    params={"name": "Ana", "order": "1042"},
)
print(rendered["content"])  # "<p>Hello Ana, order 1042</p>"

mailer = TransactionalMailer(newsman, list_id=list_id, account_id=account_id)
mailer.send(
    {
        "from": {"email": "shop@example.org", "name": "My Shop"},
        "to": {"email": "ana@example.org", "name": "Ana", "params": {"name": "Ana"}},
        "subject": "Your order",
        "html_template": "order_html",
        "text_template": "order_text",
        "template_engine": "handlebars",
        "params": {"order": "1042"},
    }
)

# {"order_html": {"content", "type", "props"}, ...}
every = templates.template_all(list_id=list_id, account_id=account_id)
templates.template_delete(list_id=list_id, account_id=account_id, template_id="order_html")
```

`transactional.templateRender` answers with `content`, `engine`, `type` and `props`, and
`transactional.templateGet` gives one template as `content`, `type` and `props`. Handlebars
escapes HTML in the values it fills in. A send that names a template the account does not have
is refused (error 17005, "No template found"); a render of an unknown id is error 17006.

### See what would be sent

A send is a send: the mailer has no test mode. To look at a message before it goes, build it
without sending it, or send it into the mock API, which records the request and reaches no
network:

```python
import json

from newsman import EmailData, TransactionalMailer, build_email
from newsman.testing import MockApi

email: EmailData = {
    "from": {"email": "shop@example.org", "name": "My Shop"},
    "to": {"email": "john@example.org", "name": "John", "params": {"order": "1042"}},
    "subject": "Your order {{order}}",
    "html": "<p>Thank you for order {{order}}.</p>",
    "template_engine": "handlebars",
}

built = build_email(email)  # checks the message, as send() does
print(built["operation"])  # "transactional.messageSend"
print(built["message"])  # sender, subject, bodies, headers, attachments
print(built["recipients"])  # one entry per recipient, with their own values

api = MockApi()
api.reply([{"email": "john@example.org", "send_id": "test-1", "status": "queued"}])

mailer = TransactionalMailer(api.client(), list_id=1000)
mailer.send(email)

request = api.last_request
print(request.method, request.url)
print(json.dumps(request.params, indent=2))
```

The queued answer above is the shape NewsMAN gives back: one item per recipient with `email`,
`send_id` and `status` ("queued", or a refusal with a `reason`). More about the mock API:
[Testing your code](testing.md).

### Attachments and images inside the body

```python
from pathlib import Path

from newsman import TransactionalMailer, attachment_from_file

mailer = TransactionalMailer(newsman, list_id=list_id)

mailer.send(
    {
        "from": "shop@example.org",
        "to": "john@example.org",
        "subject": "Your invoice",
        # An image shown inside the HTML: give it an id and refer to it as "cid:" and the id.
        "html": '<p><img src="cid:logo" alt="My Shop"> Your invoice is attached.</p>',
        "images": [
            {
                "cid": "logo",
                "content": Path("logo.png").read_bytes(),
                "content_type": "image/png",
                "name": "logo.png",
            }
        ],
        "attachments": [
            attachment_from_file(
                "invoice-1042.pdf", name="invoice.pdf", content_type="application/pdf"
            ),
            {"name": "notes.txt", "content": "Thank you.", "content_type": "text/plain"},
        ],
    }
)
```

- You hand over the content as it is, and the mailer encodes it. `content` takes bytes or a
  text, which is sent as UTF-8. When you already have the file in base64, give `base64` in place
  of `content`.
- An attachment has `name`, the file name the recipient sees, and `content_type`
  (`application/octet-stream` when left out).
- An image has `cid`, the id the HTML refers to (letters, digits, dots, dashes and underscores),
  and `content_type`. Its file name is the id when `name` is not given.
- `attachment_from_file(path, name=..., content_type=...)` reads a file from disk into an
  attachment. Without `name` the attachment has the name of the file.
- In the request an attachment is `{name, content_type, content}` and an image
  `{name, cid, content_type, content}`, with `content` in base64, and the headers are a list
  of `{name, value}`: the API refuses other shapes (error 17005). The mailer builds all of
  them.

### A message built with Python's `email` package

Python has its own way to build an email: `EmailMessage`, in the standard library. Many
programs already have their messages in that shape. `send_message()` takes one as it is,
attachments included:

```python
from email.message import EmailMessage

from newsman import TransactionalMailer

message = EmailMessage()
message["From"] = "My Shop <shop@example.org>"
message["To"] = "john@example.org"
message["Bcc"] = "accounts@example.org"
message["Subject"] = "Your invoice"
message.set_content("Your invoice is attached.")
message.add_attachment(
    b"%PDF-1.4 ...", maintype="application", subtype="pdf", filename="invoice.pdf"
)

mailer = TransactionalMailer(newsman, list_id=list_id)
results = mailer.send_message(message)
```

- The recipients are read from the `To`, `Cc` and `Bcc` headers. To send to other addresses
  than the headers say, name them: `mailer.send_message(message, recipients=[...])`.
- The `Bcc` header is left out of what is sent, so the hidden recipients stay hidden. Your
  message object is not changed.
- The message goes through `transactional.messageSendRaw`, which hands it over as it is: the
  placeholders and stored templates of `send()` do not apply.

If you already have a MIME message as text (the full text of an email: headers and body),
`send_raw()` hands it over unchanged. Its recipients are plain addresses:

```python
from pathlib import Path

from newsman import TransactionalMailer

mailer = TransactionalMailer(newsman, list_id=list_id)

mime_message = Path("message.eml").read_text("utf-8")
results = mailer.send_raw(mime_message, ["john@example.org"])
```

For Django, Flask and other frameworks there are packages of their own: see "Framework
packages" in the [documentation index](../README.md).

## SMS

```python
from newsman import ListType

lists = newsman.list.all()
sms_list = next(item for item in lists if item["list_type"] == ListType.SMS)

result = newsman.sms.sendone(
    list_id=sms_list["list_id"],
    text="Your code is 1234",
    to="40700000000",
)
print(result["send_id"], result["status"])
```

The list must be an SMS list: `list_type` is `sms` in `list.all`, and `sms.lists` returns only
those. A number written with the country code and without "+" (as above) is the form that is
delivered. `sms.sendone` is not counted against the rate limit of the account.
The SMS credits left: `newsman.sms.get_current_credits_number()`.

The people of an SMS list are subscribed and unsubscribed by phone number:

```python
sms_list_id = 1001

newsman.sms.save_subscribe(
    list_id=sms_list_id,
    telephone="40700000000",
    firstname="John",
    ip="203.0.113.7",  # the address the person subscribed from
)

newsman.sms.save_unsubscribe(list_id=sms_list_id, telephone="40700000000", ip="203.0.113.7")
```

The `sms` namespace also has the operations of SMS campaigns. `newsman list-methods sms` lists
them, and so does the [reference](../reference/sms.md).

## WhatsApp

```python
newsman.whatsapp.send_template(
    list_id=list_id,
    to="40700000000",
    template_name="order_shipped",
    template_language="en",
    body_params=["John", "1042"],
)

newsman.whatsapp.send_message(list_id=list_id, to="40700000000", body="Thank you!")
```

`list_id` is a list with WhatsApp configured. `template_name` is the name of a template
approved in Meta, and `body_params` are the values of its variables, in order. A free text
message is allowed only inside the 24-hour window that opens with the last message of the
customer; outside it the call is refused with error 21001: send an approved template instead.

Next: [Ecommerce](ecommerce.md)
