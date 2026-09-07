from __future__ import annotations

import hmac
import hashlib
import json as jsonlib
import mimetypes
import os
import uuid
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional, Sequence, Union

DEFAULT_BASE_URL = "https://api.sendimessage.com/v1"
__version__ = "0.1.1"


class ApiError(Exception):
    """Raised for any non-2xx API response."""

    def __init__(self, message: str, status: int, body: Any = None):
        super().__init__(message)
        self.status = status
        self.body = body


def verify_webhook_signature(secret: str, raw_body: Union[bytes, str], signature: str) -> bool:
    """Verify the X-SMSBridge-Signature header of an incoming webhook.

    The signature is the hex HMAC-SHA256 of the raw request body with the
    webhook's secret. Pass the body exactly as received — re-serialized
    JSON differs byte-for-byte.
    """
    if not secret or not signature:
        return False
    if isinstance(raw_body, str):
        raw_body = raw_body.encode()
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    # Compare as bytes: compare_digest() raises on non-ASCII str input, and
    # a malformed header must simply not verify.
    return hmac.compare_digest(expected.encode(), signature.encode("utf-8", "replace"))


class Client:
    """Client for the SendiMessage public API (X-API-Key / X-API-Secret)."""

    def __init__(self, api_key: str, api_secret: str, base_url: str = DEFAULT_BASE_URL, timeout: int = 30):
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret are required")
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    # ---- Messages ---------------------------------------------------------

    def send_message(
        self,
        number: str,
        content: Optional[str] = None,
        media_url: Optional[str] = None,
        line_handle: Optional[str] = None,
        status_callback: Optional[str] = None,
        scheduled_at: Optional[str] = None,
        service: Optional[str] = None,
    ) -> dict:
        """Queue a message; content is optional when media_url is set.

        service: "sms" = plain text message, no iMessage attempt;
        "imessage" = the default path (try iMessage, fall back to SMS).
        Returns the outbound payload with message_handle and status QUEUED.
        """
        return self._request(
            "POST",
            "/send-message",
            json=_prune(
                number=number,
                content=content,
                media_url=media_url,
                line_handle=line_handle,
                status_callback=status_callback,
                scheduled_at=scheduled_at,
                service=service,
            ),
        )

    def me(self) -> dict:
        """The user + company behind these credentials (GET /me)."""
        return self._request("GET", "/me")

    def get_status(self, message_handle: str) -> dict:
        return self._request("GET", "/status", query={"message_handle": message_handle})

    def list_messages(
        self,
        number: Optional[str] = None,
        direction: Optional[str] = None,
        line_handle: Optional[str] = None,
        conversation_handle: Optional[str] = None,
        service: Optional[str] = None,
        since: Optional[str] = None,
        until: Optional[str] = None,
        limit: Optional[int] = None,
        before: Optional[str] = None,
    ) -> dict:
        """Message history. `before` is the cursor: pass next_before from the previous page."""
        return self._request(
            "GET",
            "/v2/messages",
            query=_prune(
                number=number,
                direction=direction,
                line_handle=line_handle,
                conversation_handle=conversation_handle,
                service=service,
                since=since,
                until=until,
                limit=limit,
                before=before,
            ),
        )

    def get_message(self, message_handle: str) -> dict:
        return self._request("GET", f"/v2/messages/{urllib.parse.quote(message_handle, safe='')}")

    # ---- Media ------------------------------------------------------------

    def upload_media(self, file: Union[str, bytes], filename: Optional[str] = None) -> str:
        """Upload a file (image/video/audio/PDF, max 50 MiB); returns the
        public URL to pass as media_url to send_message."""
        if isinstance(file, str):
            filename = filename or os.path.basename(file)
            with open(file, "rb") as fh:
                data = fh.read()
        else:
            data = file
        if not filename:
            raise ValueError("filename is required when uploading raw bytes")

        boundary = uuid.uuid4().hex
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        body = b"".join(
            [
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode(),
                f"Content-Type: {mime}\r\n\r\n".encode(),
                data,
                f"\r\n--{boundary}--\r\n".encode(),
            ]
        )
        result = self._request(
            "POST",
            "/media",
            raw_body=body,
            content_type=f"multipart/form-data; boundary={boundary}",
        )
        return result["url"]

    # ---- Lookup -----------------------------------------------------------

    def lookup(self, number: str) -> dict:
        """Does this number have iMessage? -> {number, service, cached, checked_at}"""
        return self._request("GET", "/lookup", query={"number": number})

    # ---- Contacts ---------------------------------------------------------

    def list_contacts(self, **params: Any) -> dict:
        return self._request("GET", "/contacts", query=_prune(**params))

    def create_contact(self, **props: Any) -> dict:
        return self._request("POST", "/contacts", json=_prune(**props))

    def get_contact(self, number: str) -> dict:
        """`number` is the E.164 number or the contact_handle."""
        return self._request("GET", f"/contacts/{urllib.parse.quote(number, safe='')}")

    def update_contact(self, number: str, **props: Any) -> dict:
        return self._request("PUT", f"/contacts/{urllib.parse.quote(number, safe='')}", json=_prune(**props))

    def delete_contact(self, number: str) -> dict:
        return self._request("DELETE", f"/contacts/{urllib.parse.quote(number, safe='')}")

    def set_opt_out(self, number: str, opted_out: bool = True) -> dict:
        """Opt a number out of (or back into) all messaging."""
        return self._request("POST", "/contacts/opt-out", json={"number": number, "opted_out": opted_out})

    def recheck_contact(self, number: str) -> dict:
        """Re-run the iMessage/SMS service check for a contact right now."""
        return self._request("POST", f"/contacts/{urllib.parse.quote(number, safe='')}/lookup")

    # ---- Lines ------------------------------------------------------------

    def list_lines(self) -> dict:
        return self._request("GET", "/lines")

    def update_line(self, line_handle: str, label: Optional[str] = None, is_active: Optional[bool] = None) -> dict:
        return self._request(
            "PUT",
            f"/lines/{urllib.parse.quote(line_handle, safe='')}",
            json=_prune(label=label, is_active=is_active),
        )

    def get_call_forwarding(self, line_handle: str) -> dict:
        return self._request("GET", f"/lines/{urllib.parse.quote(line_handle, safe='')}/call-forwarding")

    def set_call_forwarding(self, line_handle: str, forwarding_number: Optional[str]) -> dict:
        """Queue a forwarding change for the operator (202); None turns it off."""
        return self._request(
            "PUT",
            f"/lines/{urllib.parse.quote(line_handle, safe='')}/call-forwarding",
            json={"forwarding_number": forwarding_number},
        )

    # ---- Conversations ----------------------------------------------------

    def list_conversations(self, **params: Any) -> dict:
        return self._request("GET", "/conversations", query=_prune(**params))

    def list_conversation_messages(self, conversation_handle: str, **params: Any) -> dict:
        return self._request(
            "GET",
            f"/conversations/{urllib.parse.quote(conversation_handle, safe='')}/messages",
            query=_prune(**params),
        )

    def mark_conversation_read(self, conversation_handle: str) -> dict:
        return self._request("POST", f"/conversations/{urllib.parse.quote(conversation_handle, safe='')}/read")

    # ---- Webhooks ---------------------------------------------------------

    def list_webhooks(self) -> dict:
        return self._request("GET", "/account/webhooks")

    def create_webhook(
        self,
        url: str,
        events: Optional[Sequence[str]] = None,
        secret: Optional[str] = None,
    ) -> dict:
        """events: subset of ['receive', 'outbound', 'line_blocked', 'line_unblocked'] (default: all)."""
        return self._request(
            "POST", "/account/webhooks", json=_prune(url=url, events=list(events) if events else None, secret=secret)
        )

    def replace_webhooks(self, webhooks: Sequence[dict]) -> dict:
        return self._request("PUT", "/account/webhooks", json={"webhooks": list(webhooks)})

    def delete_webhook(self, url: str) -> dict:
        return self._request("DELETE", "/account/webhooks", json={"url": url})

    # ---- Internals --------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        query: Optional[dict] = None,
        json: Optional[dict] = None,
        raw_body: Optional[bytes] = None,
        content_type: Optional[str] = None,
    ) -> Any:
        url = self.base_url + path
        if query:
            # Laravel's boolean rule accepts 1/0, not "True"/"False".
            url += "?" + urllib.parse.urlencode(
                {k: (int(v) if isinstance(v, bool) else v) for k, v in query.items()}
            )

        headers = {
            "X-API-Key": self.api_key,
            "X-API-Secret": self.api_secret,
            "Accept": "application/json",
            "User-Agent": "sendimessage-python/" + __version__,
        }
        body = None
        if raw_body is not None:
            body = raw_body
            headers["Content-Type"] = content_type or "application/octet-stream"
        elif json is not None:
            body = jsonlib.dumps(json).encode()
            headers["Content-Type"] = "application/json"

        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                text = response.read().decode()
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")
            try:
                parsed = jsonlib.loads(text)
            except ValueError:
                parsed = text
            message = parsed.get("message") if isinstance(parsed, dict) else None
            raise ApiError(message or f"HTTP {e.code}", e.code, parsed) from None

        return jsonlib.loads(text) if text else None


def _prune(**kwargs: Any) -> dict:
    return {k: v for k, v in kwargs.items() if v is not None}
