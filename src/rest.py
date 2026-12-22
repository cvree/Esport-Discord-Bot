"""Minimal Discord v10 REST transport for the staging builder."""

import json
import mimetypes
import re
import os
from threading import Lock
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
import uuid

from src.model import API


class APIError(RuntimeError):
    def __init__(self, method, route, status, code=None, fields=()):
        self.status = status
        self.code = code
        fields_text = f"; check fields {', '.join(fields)}" if fields else ""
        super().__init__(f"Discord {method} {route} returned HTTP {status} (code {code}){fields_text}.")


def validation_fields(tree, path=()):
    if not isinstance(tree, dict):
        return []
    fields = []
    for key, value in tree.items():
        if key == "_errors" and isinstance(value, list):
            label = ".".join(path) or "request"
            for entry in value:
                code = entry.get("code", "") if isinstance(entry, dict) else ""
                if re.fullmatch(r"[A-Z0-9_]{3,70}", code):
                    fields.append(f"{label} [{code}]")
        elif re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,63}|[0-9]{1,4}", key):
            fields.extend(validation_fields(value, (*path, key)))
    return fields[:12]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def multipart(body, asset, attachment_id="0"):
    boundary = uuid.uuid4().hex
    content = json.dumps(body, ensure_ascii=False).encode()
    payload = (f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\n'
               'Content-Type: application/json\r\n\r\n').encode() + content + b"\r\n"
    assets = asset if isinstance(asset, list) else [asset]
    for index, path in enumerate(assets, int(attachment_id)):
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        payload += (f'--{boundary}\r\nContent-Disposition: form-data; name="files[{index}]"; '
                    f'filename="{path.name}"\r\nContent-Type: {mime}\r\n\r\n').encode()
        payload += path.read_bytes() + b"\r\n"
    payload += f"--{boundary}--\r\n".encode()
    return f"multipart/form-data; boundary={boundary}", payload


def sticker_multipart(body, asset):
    boundary = uuid.uuid4().hex
    fields = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
        for key, value in body.items()
    )
    file_header = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                   f'filename="{asset.name}"\r\nContent-Type: image/png\r\n\r\n').encode()
    return (f"multipart/form-data; boundary={boundary}",
            fields + file_header + asset.read_bytes() + f"\r\n--{boundary}--\r\n".encode())


class Rest:
    def __init__(self, token, *, writable=False, opener=None, sleep=time.sleep):
        self._authorization = "Bot " + token
        self.writable = writable
        self.opener = opener or build_opener(NoRedirect())
        self.sleep = sleep
        self._lock = Lock()

    def request(self, method, route, body=None, *, file=None, sticker=False, nonce_safe=False):
        if not route.startswith("/") or route.startswith("//") or ".." in route:
            raise ValueError("Invalid Discord API route.")
        if method != "GET" and not self.writable:
            raise RuntimeError("Dry run attempted a write.")
        # An ambiguous POST may have succeeded. A fresh snapshot is safer than blindly retrying it.
        can_retry = method != "POST" or nonce_safe
        headers = {"Authorization": self._authorization,
                   "User-Agent": "DiscordBot (https://www.csuci.edu/, 1.0)"}
        if method != "GET":
            headers["X-Audit-Log-Reason"] = "CSUCI Esport 2027 approved staging build"
        data = None
        if body is not None:
            if file:
                content_type, data = (sticker_multipart if sticker else multipart)(body, file)
            else:
                content_type, data = "application/json", json.dumps(body).encode()
            headers["Content-Type"] = content_type
        request = Request(API + route, headers=headers, data=data, method=method)
        with self._lock:
            for attempt in range(5):
                try:
                    with self.opener.open(request, timeout=20) as response:
                        raw = response.read()
                        return json.loads(raw) if raw else None
                except HTTPError as error:
                    try:
                        raw = json.loads(error.read())
                    except (ValueError, OSError):
                        raw = {}
                    if not isinstance(raw, dict):
                        raw = {}
                    if error.code == 429 and attempt < 4:
                        delay = float(raw.get("retry_after", error.headers.get("Retry-After", 1)))
                        if not 0 <= delay <= 90:
                            raise APIError(method, route, 429, raw.get("code")) from None
                        self.sleep(max(delay, 0.1))
                        continue
                    if 500 <= error.code < 600 and can_retry and attempt < 4:
                        self.sleep(2 ** attempt)
                        continue
                    fields = validation_fields(raw.get("errors"))
                    raise APIError(method, route, error.code, raw.get("code"), fields) from None
                except (TimeoutError, URLError, ConnectionError, OSError):
                    if can_retry and attempt < 4:
                        self.sleep(2 ** attempt)
                        continue
                    raise RuntimeError(f"Discord connection failed for {method} {route}. "
                                       "Make a new live preview before resuming.") from None
        raise RuntimeError("Discord retry budget exhausted.")
