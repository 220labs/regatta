#!/usr/bin/env python3
"""Exercise urllib's real redirect processor with an in-memory HTTP transport."""
from __future__ import annotations

import importlib.util
import io
import sys
import urllib.request
import urllib.response
from email.message import Message
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
SPEC = importlib.util.spec_from_file_location("gmail_redirect_lib", LIB / "gmaillib.py")
assert SPEC and SPEC.loader
gmail = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gmail)


def main() -> None:
    comms = SimpleNamespace(scrub_pii=lambda text: text)
    for is_local, status, method, scheme in product(
        (True, False), (200, 301, 302, 303, 307, 308), ("GET", "POST", "POST_JSON"), ("http", "https"),
    ):
        calls: list[urllib.request.Request] = []

        def respond(_handler: object, request: urllib.request.Request) -> urllib.response.addinfourl:
            calls.append(request)
            headers = Message()
            headers["Location"] = "http://outside.invalid/steal"
            code = status if len(calls) == 1 else 200
            response = urllib.response.addinfourl(io.BytesIO(b'{"ok": true}'), headers, request.full_url, code)
            response.msg = "Found"
            return response

        # Only the transport is replaced: default redirect/error processors still run.
        with patch.object(urllib.request.HTTPHandler, "http_open", respond), \
             patch.object(urllib.request.HTTPSHandler, "https_open", respond):
            if method == "GET":
                result, data = gmail._http_get_json(
                    f"{scheme}://127.0.0.1/profile", "at0", is_local=is_local, commslib=comms, timeout=1,
                )
            elif method == "POST":
                result, data = gmail._http_post_form(
                    f"{scheme}://127.0.0.1/token", {"refresh_token": "rt0"},
                    is_local=is_local, commslib=comms, timeout=1,
                )
            else:
                result, data, err = gmail._http_post_json(
                    f"{scheme}://127.0.0.1/gmail/v1/users/me/messages/send", "at0", {"raw": "e30"},
                    is_local=is_local, commslib=comms, timeout=1,
                )
                assert err is None, (status, err)
        want_data = {"ok": True} if (method != "POST_JSON" or status == 200) else None
        assert result == status and data == want_data, (method, status, result, data)
        assert len(calls) == 1, (method, status, [c.full_url for c in calls])
        assert calls[0].get_method() == ("GET" if method == "GET" else "POST")
        if method in ("GET", "POST_JSON"):
            assert calls[0].get_header("Authorization") == "Bearer at0"
        else:
            assert calls[0].data == b"refresh_token=rt0"
    print("gmail-rig: credential transport passed (72 cases)")


if __name__ == "__main__":
    main()
