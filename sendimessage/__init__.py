"""SendiMessage SDK — send iMessage/SMS through the SendiMessage API.

Stdlib-only client (urllib). Server-side use: the key pair grants full
messaging access.

    from sendimessage import Client

    client = Client(api_key="...", api_secret="...")
    msg = client.send_message(number="+15551234567", content="Hello!")
    print(msg["message_handle"], msg["status"])  # QUEUED
"""

from .client import ApiError, Client, verify_webhook_signature

__all__ = ["Client", "ApiError", "verify_webhook_signature"]
__version__ = "0.1.1"
