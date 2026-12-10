# OAuth: connecting a customer's account

When your application works with the NewsMAN accounts of your customers, do not ask them to
copy an API key. Send them to NewsMAN, where they approve your application and choose the
lists it may use; your application then receives a key for their account.

You need a **client id** (and usually a **client secret**) for your application. NewsMAN issues
them by hand, for each application, together with the callback URL you register: the address of
your application that NewsMAN sends the customer back to.

```python
import os

from newsman import OAuthClient

oauth = OAuthClient(
    "my-app",
    client_secret=os.environ["NEWSMAN_OAUTH_SECRET"],
    redirect_uri="https://my-app.example.org/newsman/callback",
)
```

`os.environ["NEWSMAN_OAUTH_SECRET"]` reads an environment variable: a named value the system
hands to a program when it starts. The client secret is kept there so that it is not written in
the code. All of this runs on your server: the client secret must never reach a browser.

Each example below builds the same client first, so that it can be copied on its own.

| Setting         | Meaning                                                                  |
| --------------- | ------------------------------------------------------------------------ |
| `client_id`     | Required; the first argument                                             |
| `client_secret` | Leave it out for a client that was registered without one                |
| `redirect_uri`  | Required: the callback URL, the same to start the flow and to finish it  |
| `base_url`      | NewsMAN's OAuth address. Default `https://newsman.app/admin/oauth/`      |
| `timeout`       | Seconds one HTTP call may take. Default 30                               |
| `transport`     | The object that makes the HTTP calls; see [Configuration](configuration.md) |

In async code use `AsyncOAuthClient`: the same settings and methods, with `await` in front of
`exchange_code()` and `revoke()`.

## 1. Send the customer to NewsMAN

```python
import os

from newsman import OAuthClient

oauth = OAuthClient(
    "my-app",
    client_secret=os.environ["NEWSMAN_OAUTH_SECRET"],
    redirect_uri="https://my-app.example.org/newsman/callback",
)

state = OAuthClient.generate_state()
# Keep `state` in the session of the customer, then redirect the browser to this URL:
url = oauth.authorization_url(state)
```

`generate_state()` gives a random value. It travels to NewsMAN and comes back with the
callback, which is how step 2 knows that the callback answers the request you started. The
session is whatever your framework keeps on the server for one visitor between two requests
(`request.session` in Django, `session` in Flask).

`authorization_url()` raises an `InvalidArgumentError` when the state is empty. A second
argument takes more query parameters, when NewsMAN asked you to send some:
`oauth.authorization_url(state, {"name": "value"})`.

## 2. The callback

NewsMAN sends the browser of the customer to your callback URL, with the answer in the query
string (the part of the URL after `?`).

```python
import os

from newsman import Newsman, OAuthClient, OAuthError

oauth = OAuthClient(
    "my-app",
    client_secret=os.environ["NEWSMAN_OAUTH_SECRET"],
    redirect_uri="https://my-app.example.org/newsman/callback",
)


# callback_url: the URL of the request that arrived; state_from_session: the value kept in step 1.
def connect_customer(callback_url: str, state_from_session: str):
    try:
        code = oauth.code_from_callback(callback_url, state_from_session)
        token = oauth.exchange_code(code)
    except OAuthError as error:
        if error.is_declined_by_user:
            return None  # the customer pressed "decline": not an error
        raise  # error.error says what went wrong

    # Store these for the customer:
    stored = {
        "user_id": token.user_id,
        "api_key": token.access_token,  # the API key
        "endpoint": token.api_endpoint,
        "lists": token.lists,  # the ids of the lists the key may use
    }

    newsman: Newsman = token.client()

    return stored, newsman


connected = connect_customer(
    "https://my-app.example.org/newsman/callback?code=4f9a&state=7c1e", "7c1e"
)
```

- `code_from_callback()` checks that the callback belongs to the request you started (the
  `state`); never skip it. An empty expected state (the session expired, or the flow was not
  started here) is refused like a wrong one.
- It takes the callback in any of these forms: the full URL, the query string, or the query
  parameters as a dict or as the object of a framework (`request.GET` in Django, `request.args`
  in Flask, `request.query_params` in FastAPI).
- Exchange the code as soon as it arrives, and once: a code lives five hours, and NewsMAN
  answers every exchange of the same code with another new key (seen on 2026-12-08). A key
  your application did not store stays valid in the customer's account, and whoever reads a
  callback URL within those hours can get a key: keep callback URLs out of logs.
- The key does not expire. It stops working when the customer deletes it in their account or
  your application revokes it.

### What the token holds

| Property                            | Meaning                                                    |
| ----------------------------------- | ---------------------------------------------------------- |
| `access_token`                      | The API key of the customer's account                      |
| `user_id`                           | The user id of the account; store it together with the key |
| `api_endpoint`                      | The API base URL of the account; store it too              |
| `lists`                             | The ids of the lists the key may work with                 |
| `lists_data`                        | List id to a dict with `list_id`, `name`, `type`; may be empty |
| `username`, `firstname`, `lastname` | These fields of NewsMAN's answer; empty when it sent none  |
| `raw`                               | The whole answer of NewsMAN, the key included              |
| `client()`, `async_client()`        | A client for the account: `newsman = token.client()`       |
| `to_options()`                      | The same as settings: `Newsman(**token.to_options())`      |

Store `api_endpoint` because it may differ from the default one. `lists_data` may be empty:
rely on `lists`.

The key is kept out of `print(token)` and of `token.to_dict()`: both show `***` in its place.
A token cannot be pickled either. Read `token.access_token` to store it.

Later, build the client for a customer from what you stored:

```python
from newsman import Newsman


# stored: the user_id, api_key and endpoint kept in step 2.
def newsman_for(stored: dict) -> Newsman:
    return Newsman(
        user_id=stored["user_id"],
        api_key=stored["api_key"],
        # An empty endpoint is refused: pass None when NewsMAN gave none.
        endpoint=stored["endpoint"] or None,
    )


newsman = newsman_for({"user_id": "4711", "api_key": "0123456789abcdef", "endpoint": ""})
```

### When it fails

`code_from_callback()` and `exchange_code()` raise an `OAuthError`. Its `error` attribute says
what went wrong and `error_description` holds the text that came with it, if any. The constant
`OAuthErrorCode` holds the values:

| `error`            | Meaning                                                                |
| ------------------ | ---------------------------------------------------------------------- |
| `access_denied`    | The customer did not approve, or cannot approve yet                    |
| `missing_lists`    | There is no list the customer can grant access to                      |
| `server_error`     | NewsMAN could not complete the step; nothing was stored, try it again  |
| `invalid_grant`    | The code is unknown, older than five hours, or its grant is gone       |
| `invalid_client`   | The client secret is missing or wrong, or the code is another client's |
| `invalid_request`  | Set by the SDK when the callback carries no code                       |
| `state_mismatch`   | Set by the SDK: the `state` of the callback is not the one you kept    |
| `invalid_response` | Set by the SDK: the answer of NewsMAN could not be read                |

After `invalid_grant`, run the flow again from step 1. `OAuthErrorCode` also names
`unsupported_grant_type`, `redirect_uri_mismatch`, `invalid_token` and `unsupported_token_type`.

`error.is_declined_by_user` is true when the customer pressed the decline button, which is a
normal outcome. When no HTTP answer arrives at all, `exchange_code()` and `revoke()` raise a
`TransportError` instead.

## 3. When the customer disconnects

```python
import os

from newsman import OAuthClient

oauth = OAuthClient(
    "my-app",
    client_secret=os.environ["NEWSMAN_OAUTH_SECRET"],
    redirect_uri="https://my-app.example.org/newsman/callback",
)

stored_api_key = "the key stored for the customer"
revoked_now = oauth.revoke(stored_api_key)
```

`revoke()` returns false when the key was already revoked or is not known, which is fine. It
raises an `OAuthError` when the key cannot be revoked here, for example with the error
`unsupported_token_type` for a key that belongs to the NewsMAN mobile app.

Next: [The command line tool](cli.md)
