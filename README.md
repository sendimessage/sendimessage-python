# SendiMessage SDK for Python

Stdlib-only client (Python ≥ 3.9, no dependencies) for the SendiMessage API.
Server-side use — the key pair grants full messaging access.

## Install

```bash
pip install sendimessage
```

## Quick start

```python
from sendimessage import Client

client = Client(api_key="...", api_secret="...")  # from the account portal

# Text
msg = client.send_message(number="+15551234567", content="Hello!")
print(msg["message_handle"], msg["status"])  # QUEUED

# Photo / video: upload first, then send the returned URL
url = client.upload_media("photo.jpg")
client.send_message(number="+15551234567", media_url=url)

# Delivery status
status = client.get_status(msg["message_handle"])
```

## Webhooks

```python
from sendimessage import verify_webhook_signature

client.create_webhook(
    url="https://example.com/hooks/sendimessage",
    events=["receive", "outbound"],
    secret="my-shared-secret",
)

# In your webhook handler (raw_body = bytes exactly as received):
ok = verify_webhook_signature("my-shared-secret", raw_body,
                              request.headers["X-SMSBridge-Signature"])
```

## Errors

Any non-2xx response raises `sendimessage.ApiError` with `.status` (HTTP
code), the API's error text as the message, and `.body` (parsed response).

```python
from sendimessage import ApiError

try:
    client.send_message(number="+15551234567", content="hi")
except ApiError as e:
    if e.status == 422:
        print(e)  # e.g. "Contact has opted out of messages"
```

## Surface

Messages: `send_message`, `get_status`, `list_messages`, `get_message`, `upload_media`.
Lookup: `lookup(number)` — iMessage or SMS.
Contacts: `list_contacts`, `create_contact`, `get_contact`, `update_contact`,
`delete_contact`, `set_opt_out`, `recheck_contact`.
Lines: `list_lines`, `update_line`, `get_call_forwarding`, `set_call_forwarding`.
Conversations: `list_conversations`, `list_conversation_messages`, `mark_conversation_read`.
Webhooks: `list_webhooks`, `create_webhook`, `replace_webhooks`, `delete_webhook`.

Full API reference: the Postman collection at
`https://sendimessage.com/postman_collection.json`.
