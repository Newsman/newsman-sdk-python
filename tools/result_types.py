"""What an operation answers, where it is known from the real API.

The API description gives only "array" or "object" for most answers. Operation id => a Python
annotation; names starting with a capital letter are imported from src/newsman/types.py.

Add an entry only for an answer that was checked against the real API (here, or during the work
on the PHP and Node.js SDKs, whose types were built from real answers).
"""

from __future__ import annotations

RESULT_TYPES: dict[str, str] = {
    "import.status": "ImportStatus",
    "list.all": "list[MailingList]",
    "newsletter.all": "list[Newsletter]",
    "segment.all": "list[Segment]",
    "subscriber.get": "Subscriber",
    "subscriber.getByEmail": "Subscriber",
    "subscriber.getSubscribersBatch": "list[Subscriber]",
    "subscriber.history": "list[SubscriberEvent]",
    "subscriber.search": "list[SubscriberSearchResult]",
    "transactional.accountHistory": "list[TransactionalEvent]",
    "transactional.emailHistory": "list[TransactionalEvent]",
    "transactional.messageSend": "list[SendResult]",
    "transactional.messageSendRaw": "list[SendResult]",
    "transactional.messageSendTemplate": "list[SendResult]",
}
