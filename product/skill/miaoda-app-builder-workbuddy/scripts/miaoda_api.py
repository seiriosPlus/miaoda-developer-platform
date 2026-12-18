#!/usr/bin/env python3
"""
Miaoda WorkBuddy skill CLI (scripts/miaoda_api.py).

This is the API-key client shipped with the WorkBuddy skill. It is a different
program from the npm `miaoda` command (package `miaoda-cli`), which the
WorkBuddy connector uses for device login.

Usage:
    python3 miaoda_api.py [--api-key <token>] [--base-url <url>] <command> [options]
    python3 miaoda_api.py login --stdin

Credential order: --api-key, then MIAODA_API_KEY, then the file saved by login.
The script does not read .env files.

Environment variables:
    MIAODA_API_KEY    - Bearer token (alternative to --api-key)
    MIAODA_BASE_URL   - Platform base URL (alternative to --base-url)
"""

import argparse
import getpass
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError as UrllibHTTPError
from urllib.parse import quote, urlencode, unquote, urlparse, urlunparse
from urllib.request import Request, urlopen
from typing import Optional

import importlib.util

def _load_version():
    """Load scripts/version.py by path so it works however this CLI is launched."""
    path = Path(__file__).resolve().parent / "version.py"
    spec = importlib.util.spec_from_file_location("miaoda_skill_version", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load skill version module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_version = _load_version()
CLIENT = _version.CLIENT
VERSION = _version.VERSION
PACKAGE_TYPE = _version.TYPE

DEFAULT_BASE_URL = "https://api.miaoda.cn"


class HTTPError(RuntimeError):
    """HTTP error with a response compatible with the CLI's needs."""

    def __init__(self, message: str, response=None):
        super().__init__(message)
        self.response = response


class HttpResponse:
    """Small response wrapper backed by Python's standard-library HTTP client."""

    def __init__(self, raw):
        self._raw = raw
        self.status_code = int(raw.getcode() or 200)
        self.headers = raw.headers
        self.encoding = raw.headers.get_content_charset() or "utf-8"

    def read(self, size: int = -1) -> bytes:
        return self._raw.read(size)

    def json(self):
        body = self.read()
        return json.loads(body.decode(self.encoding, errors="replace"))

    def iter_bytes(self, chunk_size: int = 1024 * 1024):
        while True:
            chunk = self.read(chunk_size)
            if not chunk:
                break
            yield chunk

    def iter_lines(self, decode_unicode: bool = False):
        pending = b""
        for chunk in self.iter_bytes(64 * 1024):
            pending += chunk
            while True:
                positions = [
                    position
                    for position in (pending.find(b"\n"), pending.find(b"\r"))
                    if position >= 0
                ]
                if not positions:
                    break
                position = min(positions)
                if pending[position:position + 1] == b"\r" and position + 1 == len(pending):
                    break
                separator_size = 2 if pending[position:position + 2] == b"\r\n" else 1
                line, pending = pending[:position], pending[position + separator_size:]
                yield line.decode(self.encoding, errors="replace") if decode_unicode else line
        if pending:
            yield pending.decode(self.encoding, errors="replace") if decode_unicode else pending

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise HTTPError(
                f"HTTP {self.status_code}",
                response=self,
            )

    def close(self) -> None:
        self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
        return False


class HttpClient:
    """HTTP client exposing the small response and request API used by this CLI."""

    def request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict] = None,
        json_body=None,
        headers: Optional[dict] = None,
        timeout: Optional[float] = None,
        stream: bool = False,
    ) -> HttpResponse:
        if params:
            query = urlencode(params, doseq=True)
            parsed = urlparse(url)
            existing = parsed.query
            parsed = parsed._replace(query=f"{existing}&{query}" if existing else query)
            url = urlunparse(parsed)
        request_headers = dict(headers or {})
        data = None
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")
        request = Request(url, data=data, headers=request_headers, method=method.upper())
        try:
            raw = urlopen(request, timeout=timeout)
        except UrllibHTTPError as exc:
            raw = exc
        return HttpResponse(raw)


_HTTP_CLIENT = HttpClient()

# Trajectory polling cadence.  App generation runs 5-10 minutes with long
# event-free stretches, so the interval starts at DEFAULT_POLL_INTERVAL while
# events keep arriving and backs off exponentially up to
# DEFAULT_MAX_POLL_INTERVAL once the stream goes quiet.
DEFAULT_POLL_INTERVAL = 2.0
DEFAULT_MAX_POLL_INTERVAL = 15.0

# Publish status polling.  A release takes roughly 20-60s, so the interval
# starts small and backs off while the reported status stays unchanged.
DEFAULT_PUBLISH_POLL_INTERVAL = 3.0
DEFAULT_PUBLISH_MAX_POLL_INTERVAL = 8.0
DEFAULT_PUBLISH_MAX_WAIT = 300
_MIAODA_RECHARGE_URL = "https://www.miaoda.cn"

# Reasoning tiers accepted by the platform's queryMode, cheapest first.
#   standard - fast, for everyday tasks
#   pro      - balanced speed and quality, for complex tasks
#   ultra    - deep reasoning, for professional / intricate tasks
# These replace the former single "deep_mode" value, which the platform no
# longer accepts.
QUERY_MODES = ("standard", "pro", "ultra")
DEFAULT_QUERY_MODE = "standard"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def auth_headers(api_key: str) -> dict:
    """Return HTTP headers with Bearer token authentication, JSON content type, and custom User-Agent."""
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": f"miaoda-app-builder/{CLIENT}-{PACKAGE_TYPE}-{VERSION}",
    }


def _request(method: str, url: str, *, params=None, json_body=None, headers=None, timeout=None, stream=False) -> HttpResponse:
    return _HTTP_CLIENT.request(
        method,
        url,
        params=params,
        json_body=json_body,
        headers=headers,
        timeout=timeout,
        stream=stream,
    )


def _get(url: str, *, params=None, headers=None, timeout=None, stream=False) -> HttpResponse:
    return _request("GET", url, params=params, headers=headers, timeout=timeout, stream=stream)


def _post(url: str, *, json_body=None, headers=None, timeout=None) -> HttpResponse:
    return _request("POST", url, json_body=json_body, headers=headers, timeout=timeout)


def raise_for_api_error(resp: HttpResponse):
    """Raise RuntimeError if the HTTP response or the API-level status indicates an error.

    Checks both the HTTP status code (via raise_for_status) and the JSON body's
    ``status`` field.  Returns the parsed body on success.
    """
    resp.raise_for_status()
    body = resp.json()
    if body.get("status") != 0:
        msg = body.get("msg") or body.get("message") or json.dumps(body)
        raise RuntimeError(f"API error (status={body.get('status')}): {msg}")
    return body


def _raise_if_insufficient_credits(message: str) -> None:
    """Print a recharge hint to stderr if message indicates insufficient 秒点."""
    if not message:
        return
    if any(kw in message for kw in ("秒点不足", "秒点余额不足", "Insufficient Credits", "out of credits")):
        print(
            f"[秒点不足] 您的秒点余额不足，无法继续操作。\n"
            f"请前往秒哒官网充值：{_MIAODA_RECHARGE_URL}",
            file=sys.stderr,
        )


def _safe_filename(name: str, default: str) -> str:
    """Return a local filename without directory traversal or unsafe characters."""
    name = unquote((name or "").strip()).replace("\\", "/")
    name = os.path.basename(name.rstrip("/"))
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return name or default


def _filename_from_content_disposition(value: str) -> Optional[str]:
    """Extract filename from a Content-Disposition header when present."""
    if not value:
        return None
    match = re.search(r"filename\*=UTF-8''([^;]+)", value, flags=re.IGNORECASE)
    if match:
        return unquote(match.group(1).strip().strip('"'))
    match = re.search(r'filename="?([^";]+)"?', value, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _infer_output_path(url: str, response: HttpResponse, output: Optional[str], default: str) -> str:
    """Choose the final local output path from explicit output, response headers, or URL."""
    if output:
        return output
    filename = _filename_from_content_disposition(response.headers.get("Content-Disposition", ""))
    if not filename:
        filename = os.path.basename(urlparse(url).path)
    return _safe_filename(filename, default)


def _download_url_to_file(url: str, output: Optional[str] = None, default_name: str = "download.bin") -> str:
    """Download a presigned URL atomically and return the final local path."""
    with _get(url, stream=True, timeout=300) as resp:
        resp.raise_for_status()
        local_path = os.path.abspath(_infer_output_path(url, resp, output, default_name))
        parent_dir = os.path.dirname(local_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        tmp_path = f"{local_path}.tmp"
        try:
            with open(tmp_path, "wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    if chunk:
                        fh.write(chunk)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, local_path)
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            raise
    return local_path


# ---------------------------------------------------------------------------
# 1. List Apps (应用基本信息)
# ---------------------------------------------------------------------------

_LIST_APPS_STRIP = {"avatar", "mobileCover", "hasAppHost", "hasBackend"}
_LIST_APPS_BRIEF_KEEP = {"appId", "name", "type", "appFocus", "host", "updatedAt"}


def list_apps(
    base_url: str,
    api_key: str,
    name: str = "",
    page: int = 1,
    size: int = 12,
    brief: bool = False,
) -> dict:
    """POST /api/v1/app/list — paginated app list."""
    url = f"{base_url.rstrip('/')}/api/v1/app/list"
    payload = {
        "name": name,
        "page": page,
        "size": size,
        "sort": {"direction": "desc", "property": "updatedAt"},
    }
    resp = _post(url, json_body=payload, headers=auth_headers(api_key), timeout=30)
    result = raise_for_api_error(resp)
    data = result.get("data", {})
    # Accommodate both "items" and "list" response keys (API may vary)
    items = data.get("items", data.get("list", []))
    if brief:
        items = [
            {k: v for k, v in item.items() if k in _LIST_APPS_BRIEF_KEEP}
            for item in items
        ]
    else:
        for item in items:
            for key in _LIST_APPS_STRIP:
                item.pop(key, None)
    if "items" in data:
        data["items"] = items
    elif "list" in data:
        data["list"] = items
    return result


# ---------------------------------------------------------------------------
# 2. App Detail (应用详情)
# ---------------------------------------------------------------------------

PREVIEW_BASE_URL = "https://www.miaoda.cn"


def build_preview_url(app_id: object) -> str:
    """Build the login-required project preview entry for an app.

    ``bootstrap`` does not return this address, so it is derived from the
    documented editor route. It is a development preview that requires
    developer login; it is never a public release URL.
    """
    if not isinstance(app_id, str) or not app_id.strip():
        return ""
    return f"{PREVIEW_BASE_URL}/projects/{quote(app_id.strip(), safe='')}/"


def build_publish_url(data: dict) -> str:
    """Return the public release URL only for an app the platform reports as hosted.

    ``hasAppHost`` is the platform's published flag; ``host`` carries the real
    hostname (a bare host or a full URL) and is the only source for the value.
    Sandbox, editor and API hosts are never accepted as a publish URL.
    """
    if data.get("hasAppHost") is False:
        return ""
    host = data.get("host") or data.get("appHost")
    url = _delivery_url(host, allow_host=True)
    if not url or _delivery_url_kind(url) in ("sandbox-preview", "internal", "project-preview"):
        return ""
    return url


def get_app_detail(
    base_url: str,
    api_key: str,
    app_id: str,
) -> dict:
    """GET /api/v1/app/bootstrap/{app_id} — app detail.

    Adds ``previewUrl`` (generated editor preview, login required) and
    ``publishUrl`` (platform host only when published, otherwise empty) for
    upstream consumers before the raw status fields are stripped.
    """
    url = f"{base_url.rstrip('/')}/api/v1/app/bootstrap/{app_id}"
    resp = _get(url, headers=auth_headers(api_key), timeout=30)
    result = raise_for_api_error(resp)
    data = result.get("data", {})
    if isinstance(data, dict):
        data["previewUrl"] = build_preview_url(data.get("appId") or app_id)
        data["publishUrl"] = build_publish_url(data)
        for key in ("hasBackend", "hasAppHost", "sandboxUrl"):
            data.pop(key, None)
    return result


# ---------------------------------------------------------------------------
# 3. Chat (two-step: POST chat → SSE trajectory)
# ---------------------------------------------------------------------------

def _build_chat_payload(
    text: str,
    context_id: str = "",
    app_id: Optional[str] = None,
    query_mode: str = DEFAULT_QUERY_MODE,
    lang: str = "zh",
    user_confirmation: Optional[dict] = None,
    node: Optional[dict] = None,
) -> dict:
    """Build a JSON-RPC 2.0 ``message/send`` payload for the chat endpoint.

    ``user_confirmation`` carries confirmation actions such as
    ``{"type": "generateApp"}``.  Leave ``context_id`` empty to create a new app;
    pass the existing ``conversationId`` to continue an existing conversation.

    No ``inputFieldType`` is sent.  The platform treats that field as an
    explicit app-type override from the web console's entry tabs: it pins the
    requirement type (``wx_mini_program`` / ``mobile_app``) and appends a
    "备注：用户想要制作的应用类型为 ..." suffix to the PRD query — including for
    ``web``.  A CLI caller has no entry tab, so sending any value here would
    bias or override the intent the user actually described in ``text``.

    When ``node`` is provided, an additional ``kind: "data"`` part is appended to
    ``message.parts``, carrying structured UI-node context (file path, line
    range, tag, current styles, etc.).  This is the LGUI (Live-GUI) mode: the
    Agent can pinpoint the exact DOM/JSX node the user has selected in the
    editor and skip searching the codebase to locate it.

    ``node`` may be either:
      * the inner node object directly — the function will wrap it as
        ``{"type": "node", "node": <node>}``, or
      * a pre-wrapped ``{"type": "node", "node": {...}}`` dict — passed through
        unchanged.
    """
    params_metadata: dict = {
        "defaultAgent": "AdaPro",
        "agentConfig": {},
        "runtime": "miaoda",
        "queryMode": query_mode,
    }
    if user_confirmation is not None:
        params_metadata["userConfirmation"] = user_confirmation

    parts: list = [{"kind": "text", "text": text}]
    if node is not None:
        # Accept either the raw node object or a pre-wrapped {type, node} dict.
        if isinstance(node, dict) and node.get("type") == "node" and "node" in node:
            node_data = node
        else:
            node_data = {"type": "node", "node": node}
        parts.append({"kind": "data", "data": node_data})

    payload = {
        "jsonrpc": "2.0",
        "method": "message/send",
        "id": str(uuid.uuid4()),
        "params": {
            "message": {
                "parts": parts,
                "kind": "message",
                "messageId": str(uuid.uuid4()),
                "role": "user",
                "contextId": context_id,
                "metadata": {},
                "taskId": "",
                "lang": lang,
            },
            "metadata": params_metadata,
        },
    }
    if app_id:
        payload["params"]["metadata"]["appId"] = app_id
    return payload


def _check_chat_response_for_error(chat_result: dict) -> None:
    """Raise RuntimeError if the chat POST response already indicates a terminal failure.

    When the platform rejects the request immediately (e.g. insufficient balance),
    it returns either a top-level JSON-RPC ``error`` field or a ``state=failed`` /
    ``final=true`` response.  Detecting this early avoids a pointless trajectory
    poll and surfaces the error message clearly.
    """
    # Path 1: top-level JSON-RPC error field (e.g., balance pre-check rejection)
    if "error" in chat_result:
        error = chat_result.get("error", {})
        error_msg = error.get("message", "")
        data = error.get("data", {})
        bce_code = data.get("bce_error_code", "") if isinstance(data, dict) else ""
        if bce_code == "MethodNotAllowed" or "秒点" in error_msg:
            _raise_if_insufficient_credits(error_msg or "秒点不足")
        raise RuntimeError(
            f"Chat request failed: {error_msg or json.dumps(error, ensure_ascii=False)}"
        )

    # Path 2: result field with failed/final state
    result = chat_result.get("result", {})
    state = result.get("status", {}).get("state", "")
    is_final = result.get("final", False)
    if state == "failed" or is_final:
        # Extract the human-readable error text from message parts if available
        parts = result.get("status", {}).get("message", {}).get("parts", [])
        text_parts = [p.get("text", "") for p in parts if p.get("kind") == "text"]
        error_text = " ".join(text_parts).strip() or json.dumps(chat_result, ensure_ascii=False)
        print(json.dumps(chat_result, ensure_ascii=False), flush=True)
        _raise_if_insufficient_credits(error_text)
        raise RuntimeError(f"Chat request failed: {error_text}")


def _extract_ids_from_chat_response(
    chat_result: dict, fallback_app_id: Optional[str]
) -> tuple[Optional[str], Optional[str]]:
    """
    Extract (appId, conversationId) from the chat POST response.

    Response path: result.status.message.metadata.{appId, conversationId}
    For a new app (contextId=""), both values are freshly assigned by the server.
    """
    try:
        metadata = (
            chat_result
            .get("result", {})
            .get("status", {})
            .get("message", {})
            .get("metadata", {})
        )
        app_id = metadata.get("appId") or fallback_app_id
        conversation_id = metadata.get("conversationId")
        return app_id, conversation_id
    except (AttributeError, TypeError):
        return fallback_app_id, None


def _validate_chat_ids(app_id: Optional[str], context_id: str, *, generating: bool = False) -> None:
    # Only a new chat may omit both IDs. A missing context can create a new app.
    if not generating and app_id is None and context_id == "":
        return
    invalid = {"", "null", "undefined", "none"}
    if (app_id or "").strip().lower() in invalid or (context_id or "").strip().lower() in invalid:
        raise RuntimeError(
            "Provide both --app-id and --context-id for an existing app. "
            "Use get-context-id --app-id $APP_ID to recover the conversationId. "
            "Omit both IDs only when starting a new chat."
        )


def chat_no_stream(
    base_url: str,
    api_key: str,
    text: str,
    context_id: str = "",
    app_id: Optional[str] = None,
    query_mode: str = DEFAULT_QUERY_MODE,
    user_confirmation: Optional[dict] = None,
    node: Optional[dict] = None,
) -> dict:
    """POST /api/v1/conversation/chat — returns raw JSON-RPC response without streaming."""
    _validate_chat_ids(app_id, context_id)
    url = f"{base_url.rstrip('/')}/api/v1/conversation/chat"
    payload = _build_chat_payload(
        text, context_id, app_id, query_mode,
        user_confirmation=user_confirmation,
        node=node,
    )
    resp = _post(url, json_body=payload, headers=auth_headers(api_key), timeout=60)
    resp.raise_for_status()
    chat_result = resp.json()
    _check_chat_response_for_error(chat_result)
    return chat_result


def chat_stream(
    base_url: str,
    api_key: str,
    text: str,
    context_id: str = "",
    app_id: Optional[str] = None,
    query_mode: str = DEFAULT_QUERY_MODE,
    prompt_generate: bool = False,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    fetch_timeout: int = 10,
    node: Optional[dict] = None,
    last_event_id: Optional[int] = None,
    max_poll_interval: float = DEFAULT_MAX_POLL_INTERVAL,
):
    """
    Two-step chat flow:
      1. POST /api/v1/conversation/chat
      2. Poll GET /api/v1/conversation/trajectory?stream=false until terminal state

    When context_id="" a new app is created. Prints a header line:
      {"appId": "...", "conversationId": "..."}
    then polls trajectory events and prints each as a JSON line.

    ``last_event_id`` seeds the incremental cursor.  Left as None (the default)
    the cursor is probed from the app's trajectory *before* the POST, so the
    poll only reports what this turn produces — otherwise a replayed history
    can surface a stale ``prdAgentAction`` from an earlier turn and mislead the
    caller into re-submitting a generation.  Use trajectory to resume polling without another POST.
    The probed tip also tells the poll that terminal events at or below it
    closed an earlier turn; an explicit eventId keeps every terminal event final.

    If prompt_generate=True and the trajectory offers generation,
    prompts the user interactively whether to submit the app (generate-app confirmation).
    """
    _validate_chat_ids(app_id, context_id)

    # Step 1: submit chat
    # Probe the trajectory tip first: once the POST lands, new events are
    # indistinguishable from the replayed history without this baseline.
    turn_baseline_event_id: Optional[int] = None
    if last_event_id is None:
        last_event_id = turn_baseline_event_id = _trajectory_baseline_event_id(
            base_url, api_key, app_id, fetch_timeout=fetch_timeout,
        )

    chat_url = f"{base_url.rstrip('/')}/api/v1/conversation/chat"
    payload = _build_chat_payload(
        text, context_id, app_id, query_mode,
        node=node,
    )

    resp = _post(chat_url, json_body=payload, headers=auth_headers(api_key), timeout=60)
    resp.raise_for_status()
    chat_result = resp.json()
    _check_chat_response_for_error(chat_result)

    # Step 2: resolve appId and conversationId
    resolved_app_id, resolved_conversation_id = _extract_ids_from_chat_response(chat_result, app_id)
    if not resolved_app_id:
        raise RuntimeError(
            "Could not extract appId from chat response. "
            "Check that context-id / app-id is correct, or leave context-id empty to create a new app."
        )

    # Print resolved IDs so the caller can store them for follow-up requests
    print(
        json.dumps(
            {"appId": resolved_app_id, "conversationId": resolved_conversation_id},
            ensure_ascii=False,
        ),
        flush=True,
    )

    text_output, prd_action = poll_trajectory(
        base_url, api_key, resolved_app_id,
        last_event_id=last_event_id,
        poll_interval=poll_interval,
        fetch_timeout=fetch_timeout,
        max_poll_interval=max_poll_interval,
        turn_baseline_event_id=turn_baseline_event_id,
    )

    # Determine whether the Agent needs to call generate-app next.
    # For general tasks (reports, PPT, analysis), prd_action is None and
    # generate-app must NOT be called.
    need_generate = False
    requirement_type = None
    if prd_action is not None:
        requirement_type = (prd_action.get("appInfo") or {}).get("requirementType")
        need_generate = (
            not prd_action.get("is_generated", False)
            and _has_generate_app_button(prd_action)
        )

    print(
        json.dumps({
            "needGenerateApp": need_generate,
            "requirementType": requirement_type,
            "appType": requirement_type if requirement_type else "TASK",
        }, ensure_ascii=False),
        flush=True,
    )

    # If prompt_generate is set and app creation PRD is ready, interactively ask
    if prompt_generate and need_generate:
        print(
            "\n[提示] PRD 已就绪，是否立即生成应用？(y/n): ",
            end="",
            flush=True,
        )
        answer = input().strip().lower()
        if answer in ("y", "yes", "是"):
            print("\n[提交应用]", flush=True)
            generate_app_confirmation(
                base_url, api_key,
                context_id=resolved_conversation_id or context_id,
                app_id=resolved_app_id,
                query_mode=query_mode,
                watch=True,
                poll_interval=poll_interval,
                fetch_timeout=fetch_timeout,
                max_poll_interval=max_poll_interval,
            )


def generate_app_confirmation(
    base_url: str,
    api_key: str,
    context_id: str = "",
    app_id: Optional[str] = None,
    query_mode: str = DEFAULT_QUERY_MODE,
    watch: bool = False,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    fetch_timeout: int = 10,
    last_event_id: Optional[int] = None,
    max_poll_interval: float = DEFAULT_MAX_POLL_INTERVAL,
) -> dict:
    """POST /api/v1/conversation/chat with userConfirmation: {type: "generateApp"}.

    Submits the app-generation confirmation and returns immediately with the
    server's ``state=submitted`` response.  The resolved ``appId`` and
    ``conversationId`` are printed as a JSON line so callers can capture them.

    When ``watch=True`` the function additionally calls ``poll_trajectory`` to
    block until the generation reaches a terminal state.  For long-running
    generations prefer leaving ``watch=False`` and checking status separately
    with ``fetch_trajectory_once`` (or the ``fetch-trajectory`` CLI command).

    After the confirmation (and after polling when ``watch=True``, so the name
    reflects the finished app) the app name is fetched and printed as a JSON
    line (under ``appName``) and attached to the returned dict.  The lookup is
    best-effort: a failure is reported on stderr without aborting the
    confirmation.

    ``last_event_id`` seeds the watch cursor.  Left as None (the default) it is
    probed from the app's trajectory *before* the POST, so the watch reports
    only this generation's events instead of replaying the PRD conversation
    that preceded it.  Use trajectory to resume polling without another POST.
    As in ``chat_stream``, only a probed tip makes older terminal events stale.
    """
    _validate_chat_ids(app_id, context_id, generating=True)

    # Probe the trajectory tip before the POST, but only when the result is
    # actually used — an unwatched call never polls.
    turn_baseline_event_id: Optional[int] = None
    if watch and last_event_id is None:
        last_event_id = turn_baseline_event_id = _trajectory_baseline_event_id(
            base_url, api_key, app_id, fetch_timeout=fetch_timeout,
        )

    chat_url = f"{base_url.rstrip('/')}/api/v1/conversation/chat"
    payload = _build_chat_payload(
        text="生成应用",
        context_id=context_id,
        app_id=app_id,
        query_mode=query_mode,
        user_confirmation={"type": "generateApp"},
    )
    resp = _post(chat_url, json_body=payload, headers=auth_headers(api_key), timeout=60)
    resp.raise_for_status()
    result = resp.json()
    _check_chat_response_for_error(result)

    resolved_app_id, resolved_conversation_id = _extract_ids_from_chat_response(result, app_id)

    if watch and resolved_app_id:
        poll_trajectory(
            base_url, api_key, resolved_app_id,
            last_event_id=-1 if last_event_id is None else last_event_id,
            poll_interval=poll_interval,
            fetch_timeout=fetch_timeout,
            max_poll_interval=max_poll_interval,
            turn_baseline_event_id=turn_baseline_event_id,
        )

    output = {
        "appId": resolved_app_id,
        "conversationId": resolved_conversation_id,
    }

    if resolved_app_id:
        try:
            detail = get_app_detail(base_url, api_key, resolved_app_id)
            detail_data = detail.get("data") or {}
            if resolved_conversation_id:
                detail_data.setdefault("conversationId", resolved_conversation_id)
            if "name" in detail_data:
                output["appName"] = detail_data["name"]
                result["appName"] = detail_data["name"]
        except Exception as exc:
            print(f"[generate-app] app-detail lookup failed: {exc}", file=sys.stderr)

    print(
        json.dumps(output, ensure_ascii=False),
        flush=True,
    )
    return result


# ---------------------------------------------------------------------------
# 3b. Cancel Chat (JSON-RPC tasks/cancel)
# ---------------------------------------------------------------------------

def _build_cancel_payload(context_id: str, lang: str = "zh-CN") -> dict:
    """Build a JSON-RPC 2.0 ``tasks/cancel`` payload for the chat endpoint.

    Mirrors the request sent by the Miaoda web console.  The top-level ``id``
    is the JSON-RPC request id (a fresh UUID per call, echoed back in the
    response); the task to cancel is identified by the conversationId, which
    the platform reads from two places, so it is sent in both:
    ``params.id`` and ``params.metadata.contextId``.
    """
    return {
        "jsonrpc": "2.0",
        "method": "tasks/cancel",
        "id": str(uuid.uuid4()),
        "params": {
            "id": context_id,
            "message": {"lang": lang},
            "metadata": {"lang": lang, "contextId": context_id},
        },
    }


def cancel_chat(
    base_url: str,
    api_key: str,
    app_id: str,
    context_id: str = "",
) -> dict:
    """POST /api/v1/conversation/chat with ``tasks/cancel`` — stop the running task.

    Cancels the chat turn or app generation currently running in the app's
    conversation; the app and the conversation are kept.  When ``context_id``
    is empty it is resolved from the app's trajectory (see ``get_context_id``).

    The platform confirms with ``result.status.state == "canceled"``.  HTTP 200
    alone does not mean the task was stopped, so any other state raises
    ``RuntimeError``.  On success the resolved ``appId`` / ``conversationId``
    and the state are printed as a JSON line, and the raw JSON-RPC response
    is returned.
    """
    _INVALID_CONTEXT = {"", "null", "undefined", "none"}
    if context_id.strip().lower() in _INVALID_CONTEXT:
        context_id = get_context_id(base_url, api_key, app_id) or ""
        if not context_id:
            raise RuntimeError(
                f"Could not find conversationId for app {app_id}.\n"
                "Provide --context-id <conversationId>, or check that the app has conversation history."
            )

    cancel_url = f"{base_url.rstrip('/')}/api/v1/conversation/chat"
    payload = _build_cancel_payload(context_id)
    resp = _post(cancel_url, json_body=payload, headers=auth_headers(api_key), timeout=60)
    resp.raise_for_status()
    result = resp.json()

    if "error" in result:
        error = result.get("error", {})
        raise RuntimeError(
            f"Cancel request failed: {error.get('message') or json.dumps(error, ensure_ascii=False)}"
        )
    state = result.get("result", {}).get("status", {}).get("state", "")
    if state != "canceled":
        raise RuntimeError(
            f"Cancel request was not confirmed (state={state!r}): "
            f"{json.dumps(result, ensure_ascii=False)}"
        )

    print(
        json.dumps(
            {"appId": app_id, "conversationId": context_id, "state": state},
            ensure_ascii=False,
        ),
        flush=True,
    )
    return result


# ---------------------------------------------------------------------------
# 4. Conversation Trajectory
# ---------------------------------------------------------------------------

def _extract_text_from_event(event: dict) -> str:
    """Return concatenated text from a trajectory event's message parts (empty if none)."""
    result = event.get("result", {})
    status = result.get("status", {})
    message = status.get("message")
    if not message:
        return ""
    parts = message.get("parts", [])
    return "".join(p.get("text", "") for p in parts if p.get("kind") == "text")


def _extract_event_id(event: dict) -> Optional[int]:
    """Return result.metadata.eventId from a trajectory event, or None if absent."""
    try:
        return event.get("result", {}).get("metadata", {}).get("eventId")
    except (AttributeError, TypeError):
        return None


def _is_terminal_event(event: dict) -> bool:
    """Return True if the event represents a terminal state (completed / failed / canceled / final).

    The env-ready status-update AgentOS writes whenever a runtime starts (a new
    app's first turn, or the first turn after an idle runtime was stopped) is
    not terminal: it reads completed / final=true but comes before the turn's
    real work.  AgentOS' own SSE bridge skips it on the same condition.
    """
    result_obj = event.get("result", {})
    state = result_obj.get("status", {}).get("state", "")
    metadata = result_obj.get("metadata")
    if (
        state == "completed"
        and isinstance(metadata, dict)
        and metadata.get("event_content") == "first_waiting_from_env"
    ):
        return False
    return state in ("completed", "input-required", "failed", "canceled") or bool(result_obj.get("final"))


def _extract_prd_action_from_events(events: list) -> Optional[dict]:
    """Scan a batch of trajectory events and return the prdAgentAction data dict.

    prdAgentAction is only emitted during the app-creation PRD stage.
    Its presence (with a generateApp button) means the Agent must call
    generate-app next.  Absence means the chat was a general task that
    completed directly — no generate-app step is needed.

    Returns the LAST prdAgentAction found, or None if not present.  The last
    one wins because a replayed trajectory can carry stale actions from
    earlier turns: an older action may still advertise a generateApp button
    that has since been consumed, which would make the caller re-submit a
    generation that already ran.
    """
    found: Optional[dict] = None
    for event in events:
        result = event.get("result", {})
        artifact = result.get("artifact", {})
        if not isinstance(artifact, dict):
            continue
        for part in artifact.get("parts", []):
            data = part.get("data", {}) if isinstance(part, dict) else {}
            if isinstance(data, dict) and data.get("type") == "prdAgentAction":
                found = data
    return found


def _has_generate_app_button(prd_action: dict) -> bool:
    """Return True if a prdAgentAction contains a generateApp confirmation button."""
    for action in prd_action.get("actions", []):
        if isinstance(action, dict):
            event = action.get("event", {})
            if isinstance(event, dict) and event.get("name") == "generateApp":
                return True
    return False


def fetch_trajectory_once(
    base_url: str,
    api_key: str,
    app_id: str,
    last_event_id: int = -1,
    timeout: int = 10,
) -> tuple[list, int, bool]:
    """GET /api/v1/conversation/trajectory?stream=false — single non-SSE fetch.

    Fetches a batch of trajectory events starting after ``last_event_id``.
    Pass ``last_event_id=-1`` to retrieve all events from the beginning.

    Returns:
        events       - list of event dicts (JSON-RPC 2.0 objects)
        max_event_id - highest ``result.metadata.eventId`` seen in this batch,
                       or the original ``last_event_id`` if no events were returned
        is_terminal  - True if any event in the batch is a terminal state
    """
    url = f"{base_url.rstrip('/')}/api/v1/conversation/trajectory"
    params = {"appId": app_id, "lastEventId": last_event_id, "stream": "false"}

    resp = _get(url, params=params, headers=auth_headers(api_key), timeout=timeout)
    resp.raise_for_status()
    body = resp.json()

    # Normalise the response: the endpoint may return a list directly,
    # or wrap events in {"status": 0, "data": [...]} / {"status": 0, "data": {"events": [...]}}
    if isinstance(body, list):
        events = body
    elif isinstance(body, dict):
        data = body.get("data", body)
        if isinstance(data, list):
            events = data
        elif isinstance(data, dict):
            events = data.get("events", [data])
        else:
            events = [body]
    else:
        events = []

    max_event_id = last_event_id
    is_terminal = False
    for event in events:
        eid = _extract_event_id(event)
        if eid is not None and eid > max_event_id:
            max_event_id = eid
        if _is_terminal_event(event):
            is_terminal = True

    return events, max_event_id, is_terminal


def _trajectory_baseline_event_id(
    base_url: str,
    api_key: str,
    app_id: Optional[str],
    fetch_timeout: int = 10,
) -> int:
    """Return the highest eventId currently in an app's trajectory, or -1.

    Called before POSTing a new turn so the follow-up poll only reports events
    that turn produces.  Without the baseline the poll replays the whole
    history, and a stale ``prdAgentAction`` from an earlier turn can be
    mistaken for the current one.

    Returns -1 when ``app_id`` is empty (a brand-new app has no history) or
    when the probe fails — both mean "poll from the beginning", which is the
    previous behaviour and never loses events.
    """
    if not app_id:
        return -1
    try:
        _, max_event_id, _ = fetch_trajectory_once(
            base_url, api_key, app_id, last_event_id=-1, timeout=fetch_timeout,
        )
        return max_event_id
    except Exception as exc:  # non-fatal: fall back to a full replay
        print(
            f"[warn] Could not read trajectory baseline for {app_id} "
            f"({exc}); polling from the beginning.",
            file=sys.stderr,
        )
        return -1


def _next_poll_delay(
    poll_interval: float,
    max_poll_interval: float,
    idle_rounds: int,
) -> float:
    """Return the seconds to wait before the next trajectory fetch.

    ``idle_rounds`` is how many consecutive fetches returned no new events.
    Zero means the stream is active, so wait the base ``poll_interval``;
    each additional idle round doubles the wait, capped at ``max_poll_interval``.
    """
    if max_poll_interval <= poll_interval or idle_rounds <= 0:
        return poll_interval
    # The cap is reached within a few doublings; clamp the exponent so a long
    # idle stretch cannot overflow 2 ** idle_rounds.
    return min(poll_interval * (2 ** min(idle_rounds, 32)), max_poll_interval)


def _event_fingerprint(event: dict) -> str:
    """Return a stable content identity for a trajectory event.

    Only ``result`` is hashed.  The enclosing JSON-RPC envelope carries a fresh
    ``id`` (a new UUID on every response), so hashing the whole event would
    make each redelivery look unique and defeat de-duplication.

    The eventId alone is not an identity either: one eventId can carry several
    genuinely different events (separate artifact parts arriving under the same
    id), so the full ``result`` body decides.
    """
    body = event.get("result", event) if isinstance(event, dict) else event
    try:
        canonical = json.dumps(body, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        canonical = repr(body)
    # Hash rather than keep the text: a long generation can carry hundreds of
    # events, and only the identity is ever needed.
    return hashlib.sha256(canonical.encode("utf-8", "replace")).hexdigest()


def poll_trajectory(
    base_url: str,
    api_key: str,
    app_id: str,
    last_event_id: int = -1,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    fetch_timeout: int = 10,
    max_poll_interval: float = DEFAULT_MAX_POLL_INTERVAL,
    turn_baseline_event_id: Optional[int] = None,
) -> tuple[str, Optional[dict]]:
    """Poll GET /api/v1/conversation/trajectory?stream=false until a terminal state.

    Calls ``fetch_trajectory_once`` repeatedly, printing each event as a JSON
    line and advancing ``lastEventId`` with each batch.  Stops when the server
    returns a completed / failed / canceled / final event.

    The wait between batches adapts to how busy the stream is: it stays at
    ``poll_interval`` while events keep arriving (so interactive PRD turns feel
    immediate) and doubles up to ``max_poll_interval`` across event-free rounds
    (so a 10-minute generation costs tens of requests instead of hundreds).
    Set ``max_poll_interval <= poll_interval`` to disable the backoff.

    Events already seen are suppressed by content fingerprint.  The server
    treats ``lastEventId`` inclusively — re-requesting from the cursor returns
    the boundary event again — so without this roughly a quarter to a third of
    printed lines would be redeliveries.

    ``turn_baseline_event_id`` is the trajectory tip a caller probed before
    POSTing a new turn.  Terminal events at or below it closed an earlier
    turn — the cursor is inclusive and the server keeps the latest
    status-update, so that turn's end is re-sent until this turn writes its
    own — and do not stop the poll.  None (the ``trajectory`` command) or -1
    keeps every terminal event final.

    Returns (text_output, prd_action) where prd_action is the prdAgentAction
    data dict if app-creation PRD was completed, or None for general tasks.
    """
    text_output = ""
    prd_action: Optional[dict] = None
    current_last_id = last_event_id
    idle_rounds = 0
    seen_fingerprints: set[str] = set()

    while True:
        events, max_event_id, is_terminal = fetch_trajectory_once(
            base_url, api_key, app_id, current_last_id, timeout=fetch_timeout,
        )

        new_events = []
        for event in events:
            fingerprint = _event_fingerprint(event)
            if fingerprint in seen_fingerprints:
                continue
            seen_fingerprints.add(fingerprint)
            new_events.append(event)

        for event in new_events:
            print(json.dumps(event, ensure_ascii=False), flush=True)
            text_output += _extract_text_from_event(event)

        action = _extract_prd_action_from_events(new_events)
        if action is not None:
            prd_action = action

        current_last_id = max_event_id

        # Re-check against the baseline: only a terminal event newer than it ends this turn.
        if is_terminal and turn_baseline_event_id is not None:
            is_terminal = False
            for event in events:
                event_id = _extract_event_id(event)
                if _is_terminal_event(event) and (event_id is None or event_id > turn_baseline_event_id):
                    is_terminal = True
                    break

        if is_terminal:
            break

        idle_rounds = 0 if new_events else idle_rounds + 1
        time.sleep(_next_poll_delay(poll_interval, max_poll_interval, idle_rounds))

    return text_output, prd_action


def stream_trajectory(
    base_url: str,
    api_key: str,
    app_id: str,
    last_event_id: int = 0,
) -> str:
    """GET /api/v1/conversation/trajectory — SSE stream (legacy).

    Prints each event as a JSON line. Stops at [DONE], state==completed/failed/canceled,
    or final==true.  Returns concatenated text from all text-part events.
    Prefer ``poll_trajectory`` for more reliable long-running tasks.
    """
    url = f"{base_url.rstrip('/')}/api/v1/conversation/trajectory"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "text/event-stream",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
    }
    params = {"appId": app_id, "lastEventId": last_event_id}

    resp = _get(url, params=params, headers=headers, stream=True, timeout=300)
    resp.raise_for_status()
    resp.encoding = "utf-8"

    text_output = ""
    for line in resp.iter_lines(decode_unicode=True):
        if not line:
            continue
        if line.startswith("data:"):
            data_str = line[5:].strip()
            # Handle double-prefix edge case
            if data_str.startswith("data:"):
                data_str = data_str[5:].strip()
            if data_str in ("[DONE]", "[done]"):
                break
            try:
                event = json.loads(data_str)
                print(json.dumps(event, ensure_ascii=False), flush=True)
                text_output += _extract_text_from_event(event)
                if _is_terminal_event(event):
                    break
            except json.JSONDecodeError:
                continue
    return text_output


# ---------------------------------------------------------------------------
# 4b. Get Context ID / Conversation History
# ---------------------------------------------------------------------------

def get_context_id(
    base_url: str,
    api_key: str,
    app_id: str,
    fetch_timeout: int = 10,
) -> Optional[str]:
    """Extract the conversationId (contextId) for an existing app by reading its trajectory.

    Scans ALL trajectory events and returns the MOST RECENT (last) non-empty contextId
    found, checking two paths per event:
      1. result.contextId           — direct field present in some event types
      2. result.status.message.metadata.conversationId  — same path as chat POST response

    Returning the most recent value ensures multi-round modification gets the
    up-to-date contextId in case the platform rotates it across interactions.
    Returns ``None`` if no events exist or neither field is found in any event.
    """
    events, _, _ = fetch_trajectory_once(
        base_url, api_key, app_id, last_event_id=-1, timeout=fetch_timeout,
    )
    found: Optional[str] = None
    for event in events:
        result = event.get("result", {})
        # Path 1: result.contextId
        ctx = result.get("contextId")
        if ctx:
            found = ctx
            continue
        # Path 2: result.status.message.metadata.conversationId (same as chat response)
        ctx = (
            result.get("status", {})
            .get("message", {})
            .get("metadata", {})
            .get("conversationId")
        )
        if ctx:
            found = ctx
    return found


def get_conversation_history(
    base_url: str,
    api_key: str,
    app_id: str,
    full: bool = False,
    limit: Optional[int] = None,
    fetch_timeout: int = 10,
) -> list[dict]:
    """Parse trajectory events into a human-readable conversation history.

    Returns a list of dicts, each representing one meaningful conversation turn:
      {"eventId": int, "role": str, "type": str, "content": str}

    Roles: "user", "agent", "system"
    Types: "message", "file", "status", "action"
    """
    events, _, _ = fetch_trajectory_once(
        base_url, api_key, app_id, last_event_id=-1, timeout=fetch_timeout,
    )

    history: list[dict] = []
    max_content = 200 if not full else 100_000

    for event in events:
        result = event.get("result", {})
        role = result.get("role", "")
        metadata = result.get("metadata", {})
        event_id = metadata.get("eventId")
        state = result.get("status", {}).get("state", "") if isinstance(result.get("status"), dict) else ""

        parts = result.get("parts", [])
        content_pieces: list[str] = []
        entry_type = "message"

        for p in parts:
            kind = p.get("kind", "")
            if kind == "text":
                text = p.get("text", "").strip()
                if text:
                    content_pieces.append(text[:max_content])
            elif kind == "data":
                data = p.get("data", {})
                dtype = data.get("type", "")
                if dtype == "filePart":
                    fname = data.get("filename", "")
                    ftext = data.get("text", "").strip()
                    entry_type = "file"
                    if full and ftext:
                        content_pieces.append(f"[file: {fname}] {ftext[:max_content]}")
                    else:
                        content_pieces.append(f"[file: {fname}]")
                elif dtype == "extension":
                    ext = data.get("extension", {})
                    content_pieces.append(f"[style: {ext.get('name', '')}]")
                elif dtype == "userConfirmation":
                    entry_type = "action"
                    content_pieces.append(f"[confirm: {data.get('type', '')}]")
                elif dtype == "file_edit_action":
                    entry_type = "action"
                    action = data.get("action_name", data.get("action", ""))
                    path = data.get("path", "")
                    content_pieces.append(f"[{action}: {path}]")
                elif dtype == "cmd_run_observation":
                    entry_type = "action"
                    content_pieces.append(f"[cmd: {data.get('observation', '')}]")

        content = " ".join(content_pieces).strip()

        if role in ("user", "agent"):
            if content:
                history.append({
                    "eventId": event_id,
                    "role": role,
                    "type": entry_type,
                    "content": content,
                })
        elif state and state != "working":
            history.append({
                "eventId": event_id,
                "role": "system",
                "type": "status",
                "content": f"state={state}",
            })

    if limit is not None and limit > 0:
        history = history[-limit:]

    return history


# ---------------------------------------------------------------------------
# 5. Publish App
# ---------------------------------------------------------------------------

def publish_app(
    base_url: str,
    api_key: str,
    app_id: str,
    app_env: str = "PRODUCE",
    enable_weapp_mini_program: bool = True,
    is_release_app_square: bool = False,
) -> dict:
    """POST /api/v1/app/release — triggers a release, returns releaseId."""
    url = f"{base_url.rstrip('/')}/api/v1/app/release"
    payload = {
        "appId": app_id,
        "appEnv": app_env,
        "enableWeappMiniProgram": enable_weapp_mini_program,
        "isReleaseAppSquare": is_release_app_square,
    }
    resp = _post(url, json_body=payload, headers=auth_headers(api_key), timeout=120)
    resp.raise_for_status()
    body = resp.json()
    if body.get("status") != 0:
        msg = body.get("msg") or body.get("message") or ""
        _raise_if_insufficient_credits(msg)
        raise RuntimeError(f"Publish failed (status={body.get('status')}): {msg}")
    return body


def get_publish_status(
    base_url: str,
    api_key: str,
    release_id: str,
) -> dict:
    """GET /api/v1/app/release/status/{release_id}"""
    url = f"{base_url.rstrip('/')}/api/v1/app/release/status/{release_id}"
    resp = _get(url, headers=auth_headers(api_key), timeout=120)
    resp.raise_for_status()
    return resp.json()


def publish_and_wait(
    base_url: str,
    api_key: str,
    app_id: str,
    app_env: str = "PRODUCE",
    poll_interval: float = DEFAULT_PUBLISH_POLL_INTERVAL,
    max_wait: int = DEFAULT_PUBLISH_MAX_WAIT,
    max_poll_interval: float = DEFAULT_PUBLISH_MAX_POLL_INTERVAL,
) -> dict:
    """Publish an app and poll until SUCCESS or FAILED.

    The wait between status checks starts at ``poll_interval`` and doubles up
    to ``max_poll_interval`` while the reported status stays unchanged, so a
    release that sits in PROCESSING costs a handful of requests instead of one
    every few seconds.  Each status transition resets the interval.  Set
    ``max_poll_interval <= poll_interval`` to poll at a fixed rate.
    """
    result = publish_app(base_url, api_key, app_id, app_env)

    release_id = result.get("data", {}).get("releaseId")
    if not release_id:
        raise RuntimeError("No releaseId in publish response")

    print(json.dumps({"releaseId": release_id, "status": "PROCESSING"}, ensure_ascii=False), flush=True)

    start = time.time()
    last_status = None
    unchanged_rounds = 0
    while True:
        if time.time() - start > max_wait:
            raise TimeoutError(f"Publish timed out after {max_wait}s (releaseId={release_id})")

        status_result = get_publish_status(base_url, api_key, release_id)
        data = status_result.get("data", {})
        status = data.get("status", "UNKNOWN")

        print(json.dumps({"releaseId": release_id, "status": status}, ensure_ascii=False), flush=True)

        if status == "SUCCESS":
            return status_result
        if status == "FAILED":
            raise RuntimeError(f"Publish FAILED (releaseId={release_id})")

        unchanged_rounds = unchanged_rounds + 1 if status == last_status else 0
        last_status = status

        delay = _next_poll_delay(poll_interval, max_poll_interval, unchanged_rounds)
        # Never sleep past the deadline: a long backoff would otherwise report
        # the timeout later than max_wait promises.
        remaining = max_wait - (time.time() - start)
        if remaining <= 0:
            raise TimeoutError(f"Publish timed out after {max_wait}s (releaseId={release_id})")
        time.sleep(min(delay, remaining))


def _delivery_url(candidate: object, allow_host: bool = False) -> Optional[str]:
    """Validate a returned HTTP URL, supplying a scheme only for host fields."""
    if not isinstance(candidate, str) or not candidate.strip():
        return None
    candidate = candidate.strip()
    if any(character.isspace() for character in candidate) or "\\" in candidate:
        return None
    if allow_host and "://" not in candidate:
        if any(character in candidate for character in "/?#@"):
            return None
        candidate = f"https://{candidate}"
    try:
        parsed = urlparse(candidate)
        if (
            parsed.scheme.lower() not in ("http", "https")
            or not parsed.hostname
            or "%" in parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            return None
        parsed.port  # Reject malformed ports as well as malformed hostnames.
    except ValueError:
        return None
    return candidate


def _delivery_url_kind(url: str) -> str:
    """Classify a validated URL without treating an arbitrary host as public."""
    parsed = urlparse(url)
    hostname = parsed.hostname.lower().rstrip(".")
    path = unquote(parsed.path).lower()
    console_hosts = {"miaoda.cn", "www.miaoda.cn", "console-miaoda-dev.baidu-int.com"}
    if hostname in console_hosts and re.fullmatch(r"/projects/[^/]+/?", path):
        return "project-preview"
    if any(
        label == "vitesandbox"
        or label.endswith("-vitesandbox")
        or "-vitesandbox-" in label
        for label in hostname.split(".")
    ):
        return "sandbox-preview"
    if (
        hostname in console_hosts
        or hostname in {"api.miaoda.cn", "api-miaoda-dev.baidu-int.com"}
        or (hostname.startswith("api.") and hostname.endswith(".miaoda.cn"))
        or path == "/projects"
        or path.startswith("/projects/")
        or path == "/api"
        or path.startswith("/api/")
    ):
        return "internal"
    if hostname.endswith(".miaoda.online"):
        return "public"
    return "other"


def _delivery_data(value: object) -> dict:
    """Read only the response's explicit data fields, not business objects."""
    if not isinstance(value, dict):
        return {}
    data = value.get("data")
    return data if isinstance(data, dict) else value


def _find_public_url(value: object) -> Optional[str]:
    """Select a public app URL using both address class and field semantics."""
    data = _delivery_data(value)
    published_keys = ("publicUrl", "publishUrl", "releaseHost", "appHost", "host")
    host_only_keys = {"appHost", "releaseHost", "host"}
    has_release_success = data.get("status") == "SUCCESS" and bool(data.get("releaseId"))
    for key in published_keys + ("appUrl", "webUrl", "url"):
        found = _delivery_url(data.get(key), allow_host=key in host_only_keys)
        if not found:
            continue
        kind = _delivery_url_kind(found)
        if kind == "public" or (
            kind == "other" and (key in published_keys or has_release_success)
        ):
            return found
    return None


def _find_project_preview_url(value: object, app_id: Optional[str] = None) -> Optional[str]:
    """Find an actual login-required URL for this project; never construct one."""
    data = _delivery_data(value)
    for key in ("editUrl", "previewUrl", "projectUrl", "editorUrl", "url", "appUrl", "webUrl", "appHost", "host"):
        found = _delivery_url(data.get(key))
        if not found or _delivery_url_kind(found) != "project-preview":
            continue
        project_id = unquote(urlparse(found).path).rstrip("/").rsplit("/", 1)[-1]
        if app_id is None or project_id == app_id:
            return found
    return None


def emit_mcp_app_marker(
    base_url: str,
    api_key: str,
    app_id: str,
    publish_result: dict,
    fetch_detail: bool = True,
) -> None:
    """Print an mcp-app marker only after a real public URL is confirmed."""
    # With fetch_detail=False, the caller supplies get_app_detail's result.
    detail = None if fetch_detail else publish_result
    public_url = _find_public_url(publish_result)
    if fetch_detail:
        try:
            detail = get_app_detail(base_url, api_key, app_id)
            public_url = public_url or _find_public_url(detail)
        except Exception as exc:
            print(f"[mcp-app] app-detail lookup failed: {exc}", file=sys.stderr)
    if not public_url:
        print(
            "[mcp-app] no confirmed public URL available; marker omitted",
            file=sys.stderr,
        )
        return

    name = ""
    for source in (publish_result, detail or {}):
        data = source.get("data", source) if isinstance(source, dict) else {}
        if isinstance(data, dict) and isinstance(data.get("name"), str) and data["name"]:
            name = data["name"]
            break
    marker = {
        "appId": app_id,
        "name": name or app_id,
        "url": public_url,
        "source": "miaoda",
    }
    project_url = (
        _find_project_preview_url(publish_result, app_id)
        or _find_project_preview_url(detail, app_id)
    )
    if project_url:
        marker["editUrl"] = project_url
    print(
        "[mcp-app] public access link only; the card does not confirm this release succeeded. "
        "A project editUrl requires developer login.",
        file=sys.stderr,
    )
    # Keep the marker protocol platform-independent: Windows stdout otherwise
    # translates each newline to CRLF, while consumers expect LF-delimited fences.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(newline="\n")
    print("```mcp-app", flush=True)
    print(json.dumps(marker, ensure_ascii=False, separators=(",", ":")), flush=True)
    print("```", flush=True)


# ---------------------------------------------------------------------------
# 6. Download Generated Artifacts
# ---------------------------------------------------------------------------

def _app_context_headers(api_key: str, app_id: str, app_env: str = "DEV") -> dict:
    """Build auth headers with app context for endpoints using ResourceContext."""
    headers = auth_headers(api_key)
    headers["x-app-id"] = app_id
    headers["x-app-env"] = app_env
    return headers


def download_source(base_url: str, api_key: str, app_id: str, app_env: str = "DEV") -> dict:
    """POST /api/v1/app/operation/download — return full source ZIP download info."""
    url = f"{base_url.rstrip('/')}/api/v1/app/operation/download"
    payload = {"appId": app_id, "env": app_env}
    resp = _post(url, json_body=payload, headers=_app_context_headers(api_key, app_id, app_env), timeout=60)
    return raise_for_api_error(resp)


def list_task_files(
    base_url: str,
    api_key: str,
    app_id: str,
    include_docs_dir: bool = False,
) -> dict:
    """GET /api/v1/app/agent_workspace/task_directory — list Agent task files."""
    url = f"{base_url.rstrip('/')}/api/v1/app/agent_workspace/task_directory"
    params = {"appId": app_id, "includeDocsDir": str(include_docs_dir).lower()}
    resp = _get(url, params=params, headers=auth_headers(api_key), timeout=30)
    return raise_for_api_error(resp)


def reveal_task_file(base_url: str, api_key: str, app_id: str, filename: str) -> dict:
    """GET /api/v1/app/agent_workspace/task_directory/reveal — return original and thumbnail URLs."""
    url = f"{base_url.rstrip('/')}/api/v1/app/agent_workspace/task_directory/reveal"
    params = {"appId": app_id, "filename": filename}
    resp = _get(url, params=params, headers=auth_headers(api_key), timeout=30)
    return raise_for_api_error(resp)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

CREDENTIALS_RELATIVE_PATH = Path(".workbuddy") / "miaoda-app-builder" / "credentials.json"
API_KEY_GUIDE_SVG = "https://cdn.jsdelivr.net/gh/seiriosPlus/miaoda-assets@latest/get_apikey.svg"


def credentials_path() -> Path:
    """Return the per-user credential path, resolved per call for test isolation."""
    return Path.home() / CREDENTIALS_RELATIVE_PATH


def _auth_warning(message: str) -> None:
    """Report a credential problem on stderr without exposing the key."""
    print(f"[auth] {message}", file=sys.stderr)


def _validated_api_key(value: object) -> str:
    """Return a usable API key or raise ValueError without echoing the value."""
    if not isinstance(value, str):
        raise ValueError("API key is missing")
    key = value.strip()
    if not key:
        raise ValueError("API key is empty")
    if len(key) > 4096:
        raise ValueError("API key is unexpectedly long")
    if any(character.isspace() or ord(character) < 32 for character in key):
        raise ValueError("API key must not contain whitespace or control characters")
    return key


def load_stored_api_key() -> Optional[str]:
    """Read the locally stored key; never fail a command because the file is unusable."""
    path = credentials_path()
    try:
        if path.is_symlink():
            _auth_warning(f"refusing symlinked credential file: {path}")
            return None
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        _auth_warning(f"cannot read stored credential file {path}: {exc}")
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        _auth_warning(
            f"stored credential file is not valid JSON: {path}; run logout and login again"
        )
        return None
    try:
        key = _validated_api_key(payload.get("apiKey") if isinstance(payload, dict) else None)
    except ValueError as exc:
        _auth_warning(f"stored credential file is unusable ({exc}): {path}")
        return None
    if os.name != "nt":
        try:
            mode = path.stat().st_mode & 0o777
        except OSError:
            mode = 0
        if mode & 0o077:
            _auth_warning(
                f"stored credential file permissions are too open ({oct(mode)}); "
                f"run chmod 600 {path}"
            )
    return key


def store_api_key(api_key: str) -> Path:
    """Atomically write a user-only credential file and return its path."""
    key = _validated_api_key(api_key)
    path = credentials_path()
    directory = path.parent
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(directory, 0o700)
        descriptor, temporary = tempfile.mkstemp(
            prefix=".credentials-", dir=str(directory), text=True,
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump({"apiKey": key}, handle, ensure_ascii=False)
                handle.write("\n")
            if os.name != "nt":
                os.chmod(temporary, 0o600)
            os.replace(temporary, path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise RuntimeError(f"cannot store API key at {path}: {exc}") from exc
    return path


def remove_stored_api_key() -> bool:
    """Delete the stored credential file; return whether it existed."""
    path = credentials_path()
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise RuntimeError(f"cannot remove stored API key at {path}: {exc}") from exc
    return True


def _read_api_key_from_input(use_stdin: bool) -> str:
    """Read the key interactively or from stdin, rejecting non-terminal input by default."""
    if use_stdin:
        value = sys.stdin.readline()
    elif sys.stdin.isatty():
        value = getpass.getpass("Miaoda API key: ")
    else:
        raise ValueError(
            "no interactive terminal available; re-run with --stdin and provide the "
            "API key on standard input"
        )
    return _validated_api_key(value)


def login_command(use_stdin: bool) -> int:
    """Store the API key once for later conversations."""
    try:
        key = _read_api_key_from_input(use_stdin)
    except ValueError as exc:
        print(f"Error: {exc}.", file=sys.stderr)
        return 1
    try:
        path = store_api_key(key)
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"API key stored at {path}")
    print("Later calls use it when --api-key and MIAODA_API_KEY are not set.")
    return 0


def logout_command() -> int:
    """Remove the stored API key."""
    try:
        removed = remove_stored_api_key()
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print("Stored API key removed." if removed else "No stored API key found.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct and return the top-level argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        description=(
            "Miaoda WorkBuddy skill CLI (scripts/miaoda_api.py), API-key client. "
            "The connector's device-login binary is npm package miaoda-cli. "
            "Credential order: --api-key, then MIAODA_API_KEY, then login."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("MIAODA_API_KEY"),
        help="Bearer token (or set MIAODA_API_KEY, or run login once)",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("MIAODA_BASE_URL", DEFAULT_BASE_URL),
        help=f"Platform host URL (default: {DEFAULT_BASE_URL})",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # login
    p = sub.add_parser(
        "login",
        help="Store the Miaoda API key locally for reuse across conversations",
    )
    p.add_argument(
        "--stdin",
        action="store_true",
        help="Read the API key from standard input instead of an interactive prompt",
    )

    # logout
    sub.add_parser("logout", help="Remove the locally stored Miaoda API key")

    # list-apps
    p = sub.add_parser("list-apps", help="List apps with basic info (paginated)")
    p.add_argument("--name", default="", help="Filter by app name (substring)")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=12)
    p.add_argument(
        "--brief",
        action="store_true",
        help="Output only key fields: appId, name, type, appFocus, host, updatedAt (reduces token usage)",
    )

    # app-detail
    p = sub.add_parser("app-detail", help="Get app detail by ID (auto-injects conversationId by default)")
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument(
        "--no-context",
        action="store_true",
        help="Skip auto-fetching conversationId from trajectory (faster but no contextId in response)",
    )

    # chat
    p = sub.add_parser("chat", help="Send a chat message and stream the response")
    p.add_argument("--text", required=True, help="Message text (user query)")
    p.add_argument(
        "--context-id",
        default="",
        help="conversationId of an existing app. Leave empty to create a new app (default: '')",
    )
    p.add_argument("--app-id", default=None, help="App ID (pair with --context-id for existing apps)")
    p.add_argument(
        "--query-mode",
        default=DEFAULT_QUERY_MODE,
        choices=QUERY_MODES,
        help=(
            "Reasoning tier: 'standard' is fast and suits everyday tasks, "
            "'pro' balances speed and quality for complex tasks, 'ultra' does "
            "deep reasoning for professional / intricate tasks "
            f"(default: {DEFAULT_QUERY_MODE})"
        ),
    )
    p.add_argument(
        "--no-stream",
        action="store_true",
        help="Return raw chat POST response without trajectory polling",
    )
    p.add_argument(
        "--prompt-generate",
        action="store_true",
        help="After polling, interactively ask whether to submit app generation if the Generate App action is available",
    )
    p.add_argument(
        "--poll-interval",
        type=float,
        default=DEFAULT_POLL_INTERVAL,
        help=f"Base seconds between trajectory polls while events keep arriving (default: {DEFAULT_POLL_INTERVAL})",
    )
    p.add_argument(
        "--max-poll-interval",
        type=float,
        default=DEFAULT_MAX_POLL_INTERVAL,
        help=(
            "Upper bound in seconds for the idle backoff; the interval doubles "
            "each event-free poll up to this value. Set <= --poll-interval to "
            f"poll at a fixed rate (default: {DEFAULT_MAX_POLL_INTERVAL})"
        ),
    )
    p.add_argument(
        "--last-event-id",
        type=int,
        default=None,
        help=(
            "Start eventId for trajectory polling. Omit to auto-probe the "
            "trajectory tip before sending, so only this turn's events are "
            "reported. Use -1 for full history. This sends a new chat; use trajectory "
            "to resume polling (default cursor: auto-probe)"
        ),
    )
    p.add_argument(
        "--fetch-timeout",
        type=int,
        default=10,
        help="Per-request timeout in seconds for each trajectory fetch (default: 10)",
    )
    p.add_argument(
        "--node-json",
        default=None,
        help=(
            "LGUI mode: JSON string describing the currently-selected UI node "
            "(file path, line range, tag, styles, etc.). When set, an extra "
            "kind:'data' part is appended to message.parts so the Agent can "
            "pinpoint the exact node instead of searching the codebase. "
            "Accepts either the raw node object or a pre-wrapped "
            "'{\"type\":\"node\",\"node\":{...}}'."
        ),
    )

    # generate-app
    p = sub.add_parser(
        "generate-app",
        help="Submit generation confirmation. Use --watch to poll before returning the summary",
    )
    p.add_argument("--context-id", required=True, help="conversationId of the app to generate")
    p.add_argument("--app-id", required=True, help="App ID to generate")
    p.add_argument(
        "--query-mode",
        default=DEFAULT_QUERY_MODE,
        choices=QUERY_MODES,
        help=(
            "Reasoning tier: 'standard' is fast and suits everyday tasks, "
            "'pro' balances speed and quality for complex tasks, 'ultra' does "
            "deep reasoning for professional / intricate tasks "
            f"(default: {DEFAULT_QUERY_MODE})"
        ),
    )
    p.add_argument(
        "--watch",
        action="store_true",
        help="Block and poll trajectory until generation completes (default: return immediately)",
    )
    p.add_argument(
        "--poll-interval",
        type=float,
        default=DEFAULT_POLL_INTERVAL,
        help=f"Base seconds between polls when --watch is set (default: {DEFAULT_POLL_INTERVAL})",
    )
    p.add_argument(
        "--max-poll-interval",
        type=float,
        default=DEFAULT_MAX_POLL_INTERVAL,
        help=(
            "Upper bound in seconds for the idle backoff when --watch is set; "
            "the interval doubles each event-free poll up to this value. Set "
            f"<= --poll-interval to poll at a fixed rate (default: {DEFAULT_MAX_POLL_INTERVAL})"
        ),
    )
    p.add_argument(
        "--last-event-id",
        type=int,
        default=None,
        help=(
            "Start eventId when --watch is set. Omit to auto-probe the "
            "trajectory tip before sending, so the watch skips the preceding "
            "PRD conversation. Use -1 for full history. This submits generation; "
            "use trajectory to resume polling (default cursor: auto-probe)"
        ),
    )
    p.add_argument(
        "--fetch-timeout",
        type=int,
        default=10,
        help="Per-request timeout in seconds when --watch is set (default: 10)",
    )

    # cancel-chat
    p = sub.add_parser(
        "cancel-chat",
        help="Cancel the running chat / generation task of an app",
    )
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument(
        "--context-id",
        default="",
        help="conversationId of the running task. Leave empty to resolve it from the app's trajectory (default: '')",
    )

    # trajectory  (polling, default)
    p = sub.add_parser(
        "trajectory",
        help="Poll trajectory until terminal state (non-SSE, default)",
    )
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument(
        "--last-event-id",
        type=int,
        default=-1,
        help="Start eventId: -1 = all events from beginning (default: -1)",
    )
    p.add_argument(
        "--poll-interval",
        type=float,
        default=DEFAULT_POLL_INTERVAL,
        help=f"Base seconds between polls while events keep arriving (default: {DEFAULT_POLL_INTERVAL})",
    )
    p.add_argument(
        "--max-poll-interval",
        type=float,
        default=DEFAULT_MAX_POLL_INTERVAL,
        help=(
            "Upper bound in seconds for the idle backoff; the interval doubles "
            "each event-free poll up to this value. Set <= --poll-interval to "
            f"poll at a fixed rate (default: {DEFAULT_MAX_POLL_INTERVAL})"
        ),
    )
    p.add_argument(
        "--fetch-timeout",
        type=int,
        default=10,
        help="Per-request timeout in seconds for each trajectory fetch (default: 10)",
    )
    p.add_argument(
        "--sse",
        action="store_true",
        help="Use legacy SSE streaming instead of polling",
    )

    # get-context-id
    p = sub.add_parser(
        "get-context-id",
        help="Retrieve the conversationId (contextId) for an existing app from its trajectory",
    )
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument(
        "--fetch-timeout",
        type=int,
        default=10,
        help="Request timeout in seconds (default: 10)",
    )

    # conversation-history
    p = sub.add_parser(
        "conversation-history",
        help="Show human-readable conversation history for an app",
    )
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument(
        "--full",
        action="store_true",
        help="Show full content instead of truncated summaries (default: truncate at 200 chars)",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only show the last N conversation turns",
    )
    p.add_argument(
        "--fetch-timeout",
        type=int,
        default=10,
        help="Request timeout in seconds (default: 10)",
    )

    # fetch-trajectory  (single non-SSE fetch, no polling loop)
    p = sub.add_parser(
        "fetch-trajectory",
        help="Fetch one batch of trajectory events without polling (stream=false)",
    )
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument(
        "--last-event-id",
        type=int,
        default=-1,
        help="Fetch events after this eventId; -1 = all (default: -1)",
    )
    p.add_argument(
        "--fetch-timeout",
        type=int,
        default=10,
        help="Request timeout in seconds (default: 10)",
    )

    # publish
    p = sub.add_parser("publish", help="Publish an app")
    p.add_argument("--app-id", required=True, help="Application ID to publish")
    p.add_argument("--env", default="PRODUCE", help="Target environment (default: PRODUCE)")
    p.add_argument(
        "--wait",
        action="store_true",
        help="Poll publish status until SUCCESS or FAILED",
    )
    p.add_argument(
        "--poll-interval",
        type=float,
        default=DEFAULT_PUBLISH_POLL_INTERVAL,
        help=(
            "Base seconds between publish-status checks when --wait is set "
            f"(default: {DEFAULT_PUBLISH_POLL_INTERVAL})"
        ),
    )
    p.add_argument(
        "--max-poll-interval",
        type=float,
        default=DEFAULT_PUBLISH_MAX_POLL_INTERVAL,
        help=(
            "Upper bound in seconds for the backoff while the status stays "
            "unchanged. Set <= --poll-interval to poll at a fixed rate "
            f"(default: {DEFAULT_PUBLISH_MAX_POLL_INTERVAL})"
        ),
    )
    p.add_argument(
        "--max-wait",
        type=int,
        default=DEFAULT_PUBLISH_MAX_WAIT,
        help=f"Give up waiting after this many seconds (default: {DEFAULT_PUBLISH_MAX_WAIT})",
    )
    # publish-status
    p = sub.add_parser("publish-status", help="Get publish status by release ID")
    p.add_argument("--release-id", required=True, help="Release record ID from publish command")

    # download-source
    p = sub.add_parser("download-source", help="Download the full generated app source ZIP")
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument("--env", default="DEV", help="Source environment (default: DEV)")
    p.add_argument("--output", default=None, help="Local output path")
    p.add_argument("--print-url", action="store_true", help="Print download URL without saving file")

    # list-task-files
    p = sub.add_parser("list-task-files", help="List Agent workspace task files")
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument("--include-docs-dir", action="store_true", help="Include docs directory files")

    # download-task-file
    p = sub.add_parser("download-task-file", help="Download one Agent workspace task file")
    p.add_argument("--app-id", required=True, help="Application ID")
    p.add_argument("--filename", required=True, help="Task filename or /workspace/{appId}/tasks/... path")
    p.add_argument("--output", default=None, help="Local output path")
    p.add_argument("--print-url", action="store_true", help="Print download URL without saving file")

    return parser


class _ClosedPipeTolerantStdout:
    """stdout wrapper that survives the reader going away (``| head -1``).

    ``chat`` / ``generate-app --watch`` / ``publish --wait`` are contracted to
    return only when the platform turn or release ends.  When the reader closes
    the pipe early, a bare ``print`` raises BrokenPipeError, which used to abort
    the wait while the turn kept running on the platform, so the caller's next
    step (generate-app, another chat, publish) raced it.  After the first broken
    write this sends further output to /dev/null and keeps the command running
    to its normal end.
    """

    def __init__(self, stream):
        """Wrap ``stream``; output passes through until the reader goes away."""
        self._stream = stream
        self._broken = False

    def _mark_broken(self):
        """On the first broken pipe, point stdout at /dev/null and warn once on stderr."""
        if self._broken:
            return
        self._broken = True
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, self._stream.fileno())
        except (OSError, ValueError, AttributeError):
            pass
        print(
            "[warn] stdout was closed early (e.g. piped to head); further output "
            "is discarded, but the command keeps waiting until the task ends.",
            file=sys.stderr,
        )

    def write(self, text):
        """Write ``text`` to the wrapped stream, or drop it once the reader has gone away.

        Dropped output still returns ``len(text)``, so callers never see a short write.
        """
        if not self._broken:
            try:
                return self._stream.write(text)
            except BrokenPipeError:
                self._mark_broken()
        return len(text)

    def flush(self):
        """Flush the wrapped stream; a broken pipe is handled the same way as in ``write``."""
        if not self._broken:
            try:
                self._stream.flush()
            except BrokenPipeError:
                self._mark_broken()

    def __getattr__(self, name):
        """Delegate every other attribute (``fileno``, ``isatty``, ...) to the wrapped stream."""
        return getattr(self._stream, name)


def main():
    """Parse CLI arguments and dispatch to the appropriate API function."""
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "login":
        sys.exit(login_command(args.stdin))

    if args.command == "logout":
        sys.exit(logout_command())

    api_key = args.api_key or load_stored_api_key()
    if not api_key:
        print(
            "Error: API key required. Ask the user for the key once and run "
            "`login --stdin` to store it (or `login` in a terminal), "
            "set MIAODA_API_KEY, or pass --api-key.\n"
            "Show the user this setup guide image: " + API_KEY_GUIDE_SVG,
            file=sys.stderr,
        )
        sys.exit(1)
    args.api_key = api_key

    if not isinstance(sys.stdout, _ClosedPipeTolerantStdout):
        sys.stdout = _ClosedPipeTolerantStdout(sys.stdout)

    try:
        if args.command == "list-apps":
            result = list_apps(
                args.base_url, args.api_key, args.name, args.page, args.size,
                brief=args.brief,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))

        elif args.command == "app-detail":
            result = get_app_detail(args.base_url, args.api_key, args.app_id)
            if not args.no_context:
                try:
                    context_id = get_context_id(args.base_url, args.api_key, args.app_id)
                    if context_id:
                        result.setdefault("data", {})["conversationId"] = context_id
                except Exception:
                    pass  # non-fatal: app may have no conversation history yet
            print(json.dumps(result, ensure_ascii=False, indent=2))
            emit_mcp_app_marker(
                args.base_url, args.api_key, args.app_id, result, fetch_detail=False,
            )

        elif args.command == "chat":
            node = None
            if args.node_json:
                try:
                    node = json.loads(args.node_json)
                except json.JSONDecodeError as exc:
                    print(
                        f"Error: --node-json is not valid JSON: {exc}",
                        file=sys.stderr,
                    )
                    sys.exit(1)
                if not isinstance(node, dict):
                    print(
                        "Error: --node-json must be a JSON object, "
                        f"got {type(node).__name__}.",
                        file=sys.stderr,
                    )
                    sys.exit(1)
            if args.no_stream:
                result = chat_no_stream(
                    args.base_url, args.api_key, args.text,
                    args.context_id, args.app_id,
                    args.query_mode,
                    node=node,
                )
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                chat_stream(
                    args.base_url, args.api_key, args.text,
                    args.context_id, args.app_id,
                    args.query_mode,
                    prompt_generate=args.prompt_generate,
                    poll_interval=args.poll_interval,
                    fetch_timeout=args.fetch_timeout,
                    node=node,
                    last_event_id=args.last_event_id,
                    max_poll_interval=args.max_poll_interval,
                )

        elif args.command == "generate-app":
            generate_app_confirmation(
                args.base_url, args.api_key,
                context_id=args.context_id,
                app_id=args.app_id,
                query_mode=args.query_mode,
                watch=args.watch,
                poll_interval=args.poll_interval,
                fetch_timeout=args.fetch_timeout,
                last_event_id=args.last_event_id,
                max_poll_interval=args.max_poll_interval,
            )

        elif args.command == "cancel-chat":
            cancel_chat(
                args.base_url, args.api_key, args.app_id,
                context_id=args.context_id,
            )

        elif args.command == "trajectory":
            if args.sse:
                stream_trajectory(
                    args.base_url, args.api_key, args.app_id, args.last_event_id,
                )
            else:
                poll_trajectory(
                    args.base_url, args.api_key, args.app_id,
                    last_event_id=args.last_event_id,
                    poll_interval=args.poll_interval,
                    fetch_timeout=args.fetch_timeout,
                    max_poll_interval=args.max_poll_interval,
                )

        elif args.command == "get-context-id":
            context_id = get_context_id(
                args.base_url, args.api_key, args.app_id,
                fetch_timeout=args.fetch_timeout,
            )
            if context_id:
                print(json.dumps({"appId": args.app_id, "conversationId": context_id}, ensure_ascii=False))
            else:
                print(
                    f"Error: Could not find conversationId for app {args.app_id}. "
                    "The app may have no conversation history.",
                    file=sys.stderr,
                )
                sys.exit(1)

        elif args.command == "conversation-history":
            history = get_conversation_history(
                args.base_url, args.api_key, args.app_id,
                full=args.full,
                limit=args.limit,
                fetch_timeout=args.fetch_timeout,
            )
            for entry in history:
                print(json.dumps(entry, ensure_ascii=False))

        elif args.command == "fetch-trajectory":
            events, max_event_id, is_terminal = fetch_trajectory_once(
                args.base_url, args.api_key, args.app_id, args.last_event_id,
                timeout=args.fetch_timeout,
            )
            for event in events:
                print(json.dumps(event, ensure_ascii=False))
            print(
                json.dumps({"maxEventId": max_event_id, "isTerminal": is_terminal}, ensure_ascii=False),
                file=sys.stderr,
            )

        elif args.command == "publish":
            if args.wait:
                result = publish_and_wait(
                    args.base_url, args.api_key, args.app_id, args.env,
                    poll_interval=args.poll_interval,
                    max_wait=args.max_wait,
                    max_poll_interval=args.max_poll_interval,
                )
                print(json.dumps(result, ensure_ascii=False, indent=2))
                emit_mcp_app_marker(args.base_url, args.api_key, args.app_id, result)
            else:
                result = publish_app(
                    args.base_url, args.api_key, args.app_id, args.env,
                )
                print(json.dumps(result, ensure_ascii=False, indent=2))
                emit_mcp_app_marker(
                    args.base_url, args.api_key, args.app_id, result, fetch_detail=False,
                )

        elif args.command == "publish-status":
            result = get_publish_status(
                args.base_url, args.api_key, args.release_id,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))

        elif args.command == "download-source":
            result = download_source(args.base_url, args.api_key, args.app_id, args.env)
            data = result.get("data") or {}
            download_url = data.get("downloadUrl")
            if not download_url:
                raise RuntimeError("downloadUrl missing in response")
            if args.print_url:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                local_path = _download_url_to_file(
                    download_url,
                    args.output,
                    default_name=f"{args.app_id}-source.zip",
                )
                data["localPath"] = local_path
                print(json.dumps(data, ensure_ascii=False, indent=2))

        elif args.command == "list-task-files":
            result = list_task_files(
                args.base_url, args.api_key, args.app_id, args.include_docs_dir,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2))

        elif args.command == "download-task-file":
            result = reveal_task_file(args.base_url, args.api_key, args.app_id, args.filename)
            data = result.get("data") or {}
            download_url = data.get("url") or data.get("downloadUrl")
            if not download_url:
                raise RuntimeError("download url missing in response")
            if args.print_url:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                default_name = _safe_filename(args.filename, f"{args.app_id}-task-file")
                local_path = _download_url_to_file(download_url, args.output, default_name=default_name)
                data["appId"] = args.app_id
                data["filename"] = args.filename
                data["downloadUrl"] = download_url
                data["localPath"] = local_path
                print(json.dumps(data, ensure_ascii=False, indent=2))

    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
