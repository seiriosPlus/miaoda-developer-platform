"""Offline delivery regressions; run with ``python3 -B tests/test_delivery_rules.py``.

The URL helpers are explicitly agreed test seams. Flow tests execute the real
chat/generation/CLI functions, replacing only HTTP responses and local saving.
No platform credentials, network requests, downloads, or releases are used.
"""

import copy
import importlib.util
import io
import json
import os
import socket
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "miaoda_api.py"
spec = importlib.util.spec_from_file_location("miaoda_api_delivery_tests", SCRIPT)
miaoda = importlib.util.module_from_spec(spec)
with patch.dict(os.environ, {}, clear=True):
    spec.loader.exec_module(miaoda)

BASE_URL = "https://api.example.test"
API_KEY = "offline-test-key"
APP_ID = "app-test-1"
CONTEXT_ID = "conversation-test-1"
PUBLIC_URL = "https://demo.miaoda.online/view?theme=light&x=1#section"
PROJECT_URL = "https://www.miaoda.cn/projects/app-test-1/?mode=edit#panel"
SANDBOX_URL = "https://app-test-1-vitesandbox.preview.example.test"
DOWNLOAD_URL = "https://files.example.test/signed?token=offline-only"
HTML_TEXT = "请生成一个网页 HTML，包含 <html><body>离线示例</body></html>"


class JsonResponse:
    """Minimal in-memory response at the HTTP boundary."""

    def __init__(self, body):
        self.body = copy.deepcopy(body)

    def raise_for_status(self):
        pass

    def json(self):
        return copy.deepcopy(self.body)


def chat_response():
    return {
        "jsonrpc": "2.0",
        "result": {
            "status": {
                "state": "submitted",
                "message": {"metadata": {"appId": APP_ID, "conversationId": CONTEXT_ID}},
            }
        },
    }


def terminal_event(prd_action=None):
    result = {
        "metadata": {"eventId": 1},
        "status": {
            "state": "completed",
            "message": {"parts": [{"kind": "text", "text": "<html>网页已生成</html>"}]},
        },
    }
    if prd_action is not None:
        result["artifact"] = {"parts": [{"kind": "data", "data": prd_action}]}
    return {"jsonrpc": "2.0", "result": result}


def split_output(text):
    """Parse JSON before the optional card and the card's unchanged protocol."""
    if "```mcp-app" not in text:
        return text.strip(), None
    prefix, fenced = text.split("```mcp-app\n", 1)
    payload, closing = fenced.split("\n```", 1)
    if closing.strip():
        raise AssertionError("unexpected stdout after mcp-app card")
    return prefix.strip(), json.loads(payload)


class OfflineCase(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        home = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.stack.enter_context(
            patch.dict(
                os.environ,
                {"HOME": home, "USERPROFILE": home},
                clear=True,
            )
        )
        # Any unmocked route fails locally instead of reaching the platform.
        self.stack.enter_context(patch.object(miaoda, "urlopen", side_effect=AssertionError("network forbidden")))
        self.stack.enter_context(patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")))
        self.stack.enter_context(patch.object(socket, "create_connection", side_effect=AssertionError("network forbidden")))
        self.stack.enter_context(patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")))

    def capture(self, function, *args, **kwargs):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = function(*args, **kwargs)
        return result, stdout.getvalue(), stderr.getvalue()

    def run_main(self, arguments):
        argv = [str(SCRIPT), "--api-key", API_KEY, "--base-url", BASE_URL, *arguments]
        with patch.object(sys, "argv", argv):
            return self.capture(miaoda.main)

    def forbid_delivery_actions(self):
        guards = {}
        for name in (
            "download_source", "_download_url_to_file", "reveal_task_file",
            "publish_app", "publish_and_wait", "get_publish_status",
        ):
            guards[name] = self.stack.enter_context(
                patch.object(miaoda, name, side_effect=AssertionError(f"unrequested action: {name}"))
            )
        return guards

    def assert_no_actions(self, guards):
        for guard in guards.values():
            guard.assert_not_called()

    def install_chat_http(self, prd_action=None, detail=None):
        if detail is None:
            detail = {"status": 0, "data": {"name": "离线网页", "host": PUBLIC_URL, "editUrl": PROJECT_URL}}

        def post(url, **kwargs):
            if urlparse(url).path != "/api/v1/conversation/chat":
                raise AssertionError(f"unexpected POST: {url}")
            return JsonResponse(chat_response())

        def get(url, **kwargs):
            path = urlparse(url).path
            if path == "/api/v1/conversation/trajectory":
                return JsonResponse({"status": 0, "data": [terminal_event(prd_action)]})
            if path == f"/api/v1/app/bootstrap/{APP_ID}":
                return JsonResponse(detail)
            raise AssertionError(f"unexpected GET: {url}")

        post_mock = self.stack.enter_context(patch.object(miaoda, "_post", side_effect=post))
        get_mock = self.stack.enter_context(patch.object(miaoda, "_get", side_effect=get))
        return post_mock, get_mock


class DeliveryUrlTests(OfflineCase):
    def test_valid_http_urls_preserve_query_fragment_and_case(self):
        for url in (PUBLIC_URL, "HTTP://DEMO.MIAODA.ONLINE:8080/a?x=%2F#中文", "https://custom.example.test:443"):
            with self.subTest(url=url):
                self.assertEqual(miaoda._delivery_url(url), url)
        self.assertEqual(miaoda._delivery_url("  " + PUBLIC_URL + "\n"), PUBLIC_URL)

    def test_invalid_urls_and_non_http_are_rejected(self):
        invalid = (
            None, {}, [], 7, "", " \t", "//demo.miaoda.online",
            "https:///path", "https://", "http://[broken", "https://demo.miaoda.online:abc",
            "https://demo.miaoda.online:-1", "https://demo.miaoda.online:65536",
            "https://user@demo.miaoda.online", "https://user:password@demo.miaoda.online",
            "https://@demo.miaoda.online", "https://demo.miaoda.online/a b",
            "https://demo.miaoda.online/a\tb", "https://demo.miaoda.online/a\nb",
            "https://demo.miaoda.online\\evil.test", "ftp://demo.miaoda.online",
            "file:///tmp/index.html", "javascript:alert(1)", "data:text/html,test",
        )
        for candidate in invalid:
            with self.subTest(candidate=candidate):
                self.assertIsNone(miaoda._delivery_url(candidate))
                self.assertIsNone(miaoda._delivery_url(candidate, allow_host=True))

    def test_encoded_hostname_cannot_disguise_sandbox_as_public(self):
        encoded = "https://app-a%2dvitesandbox.miaoda.cn"
        self.assertIsNone(miaoda._delivery_url(encoded))
        self.assertIsNone(miaoda._find_public_url({"publicUrl": encoded}))
        self.assertIsNone(miaoda._delivery_url("app-a%2dvitesandbox.miaoda.cn", allow_host=True))
        self.assertEqual(miaoda._find_public_url({"publicUrl": encoded, "url": PUBLIC_URL}), PUBLIC_URL)

    def test_bare_hosts_are_allowed_only_at_explicit_host_seam(self):
        for host in ("custom.example.test", "demo.miaoda.online", "localhost:8080", "example.test:443"):
            with self.subTest(host=host):
                self.assertIsNone(miaoda._delivery_url(host))
                self.assertEqual(miaoda._delivery_url(host, allow_host=True), "https://" + host)
        for host in ("example.test/path", "example.test?x=1", "example.test#frag", "user@example.test"):
            with self.subTest(host=host):
                self.assertIsNone(miaoda._delivery_url(host, allow_host=True))

    def test_url_classes_use_normalized_host_and_decoded_project_path(self):
        cases = (
            (PROJECT_URL, "project-preview"),
            ("HTTPS://WWW.MIAODA.CN./PROJECTS/OneId", "project-preview"),
            ("https://console-miaoda-dev.baidu-int.com/projects/OneId/", "project-preview"),
            ("https://www.miaoda.cn/%70rojects/One%49d?x=1#edit", "project-preview"),
            ("https://www.miaoda.cn/projects/a%2Fb", "internal"),
            ("https://www.miaoda.cn/projects/", "internal"),
            ("https://www.miaoda.cn/projects/a/child", "internal"),
            (SANDBOX_URL, "sandbox-preview"),
            ("https://app-g85rrtzht2pt-vitesandbox-bj-4.miaoda.cn/", "sandbox-preview"),
            ("https://APP-G1-VITESANDBOX-BJ-4.MIAODA.CN./", "sandbox-preview"),
            ("https://VITESANDBOX.preview.example.test./", "sandbox-preview"),
            ("https://APP-VITESANDBOX.preview.example.test./", "sandbox-preview"),
            ("https://vitesandbox-fake.example.test/", "other"),
            ("https://notvitesandbox.example.test/", "other"),
            ("https://custom.example.test/vitesandbox", "other"),
            ("https://api.miaoda.cn/", "internal"),
            ("https://api-miaoda-dev.baidu-int.com/", "internal"),
            ("https://www.miaoda.cn/", "internal"),
            ("https://custom.example.test/%70rojects/id", "internal"),
            ("https://custom.example.test/api/v1", "internal"),
            ("https://custom.example.test/api", "internal"),
            (PUBLIC_URL, "public"),
            ("https://SUB.DEMO.MIAODA.ONLINE./?x=1#f", "public"),
            ("https://miaoda.online/", "other"),
            ("https://fake-miaoda.online/", "other"),
            ("https://demo.miaoda.online.evil.test/", "other"),
            ("https://custom.example.test/", "other"),
        )
        for url, expected in cases:
            with self.subTest(url=url):
                validated = miaoda._delivery_url(url)
                self.assertIsNotNone(validated)
                self.assertEqual(miaoda._delivery_url_kind(validated), expected)

    def test_known_public_urls_are_accepted_in_all_candidate_fields_unchanged(self):
        for key in ("publicUrl", "publishUrl", "releaseHost", "appHost", "host", "appUrl", "webUrl", "url"):
            with self.subTest(key=key):
                self.assertEqual(miaoda._find_public_url({"data": {key: PUBLIC_URL}}), PUBLIC_URL)
        dotted = "HTTPS://DEMO.MIAODA.ONLINE./a?encoded=%2F#Frag"
        self.assertEqual(miaoda._find_public_url({"url": dotted}), dotted)

    def test_public_field_priority_and_invalid_high_priority_fallback(self):
        self.assertEqual(miaoda._find_public_url({"data": {
            "url": "https://fallback.miaoda.online", "host": "host.example.test",
            "releaseHost": "release.example.test", "publishUrl": "https://publish.example.test",
            "publicUrl": "https://public.example.test",
        }}), "https://public.example.test")
        self.assertEqual(miaoda._find_public_url({"data": {
            "publicUrl": "https://user:pass@demo.miaoda.online",
            "publishUrl": "ftp://demo.miaoda.online", "appUrl": PUBLIC_URL,
        }}), PUBLIC_URL)

    def test_preview_and_internal_candidates_cannot_hide_same_response_public(self):
        for rejected in (SANDBOX_URL, PROJECT_URL, "https://api.miaoda.cn", "https://custom.example.test/api/v1"):
            with self.subTest(rejected=rejected):
                self.assertEqual(miaoda._find_public_url({"data": {"publicUrl": rejected, "url": PUBLIC_URL}}), PUBLIC_URL)
                self.assertIsNone(miaoda._find_public_url({"data": {"publicUrl": rejected, "status": "SUCCESS", "releaseId": "r1"}}))

    def test_host_fields_support_custom_and_test_domains_without_scheme(self):
        for key in ("releaseHost", "appHost", "host"):
            for host in ("custom.example.test", "demo.miaoda.online", "preview.testing.invalid:8080"):
                with self.subTest(key=key, host=host):
                    self.assertEqual(miaoda._find_public_url({key: host}), "https://" + host)
        for key in ("publicUrl", "publishUrl", "appUrl", "webUrl", "url"):
            with self.subTest(key=key):
                self.assertIsNone(miaoda._find_public_url({key: "custom.example.test"}))

    def test_generic_custom_http_requires_explicit_field_or_same_release_success(self):
        custom = "https://custom.example.test/index.html?x=1#body"
        for key in ("publicUrl", "publishUrl", "releaseHost", "appHost", "host"):
            with self.subTest(explicit_key=key):
                self.assertEqual(miaoda._find_public_url({key: custom}), custom)
        for key in ("appUrl", "webUrl", "url"):
            with self.subTest(generic_key=key):
                self.assertIsNone(miaoda._find_public_url({key: custom}))
                self.assertEqual(miaoda._find_public_url({"data": {key: custom, "status": "SUCCESS", "releaseId": "r1"}}), custom)
                for incomplete in ({"status": "PROCESSING", "releaseId": "r1"}, {"status": "SUCCESS"}, {"releaseId": "r1"}):
                    self.assertIsNone(miaoda._find_public_url({"data": {key: custom, **incomplete}}))
                self.assertIsNone(miaoda._find_public_url({"status": "SUCCESS", "releaseId": "r1", "data": {key: custom}}))
                self.assertIsNone(miaoda._find_public_url({key: custom, "business": {"status": "SUCCESS", "releaseId": "r1"}}))

    def test_only_top_level_or_single_data_wrapper_is_read(self):
        self.assertEqual(miaoda._delivery_data({"url": PUBLIC_URL}), {"url": PUBLIC_URL})
        self.assertEqual(miaoda._delivery_data({"status": 0, "data": {"url": PUBLIC_URL}}), {"url": PUBLIC_URL})
        for value in (None, [], "text", {"business": {"publicUrl": PUBLIC_URL}},
                      {"data": {"business": {"host": PUBLIC_URL}}},
                      {"data": {"data": {"publicUrl": PUBLIC_URL}}},
                      {"result": {"publicUrl": PUBLIC_URL}}, {"data": [{"publicUrl": PUBLIC_URL}]}):
            with self.subTest(value=value):
                self.assertIsNone(miaoda._find_public_url(value))
        self.assertIsNone(miaoda._find_public_url({"publicUrl": PUBLIC_URL, "data": {"name": "no address"}}))

    def test_real_project_preview_fields_preserve_original_url(self):
        for key in ("editUrl", "previewUrl", "projectUrl", "editorUrl", "url", "appUrl", "webUrl", "appHost", "host"):
            with self.subTest(key=key):
                self.assertEqual(miaoda._find_project_preview_url({"data": {key: PROJECT_URL}}), PROJECT_URL)
        dev = "https://console-miaoda-dev.baidu-int.com/projects/OneId/"
        self.assertEqual(miaoda._find_project_preview_url({"editUrl": dev}), dev)
        self.assertEqual(miaoda._find_project_preview_url({"editUrl": SANDBOX_URL, "url": PROJECT_URL}), PROJECT_URL)

    def test_project_preview_is_never_invented_from_app_id_host_or_nested_fields(self):
        for value in ({"appId": APP_ID}, {"host": "www.miaoda.cn"}, {"host": "www.miaoda.cn/projects/" + APP_ID},
                      {"editUrl": SANDBOX_URL}, {"previewUrl": PUBLIC_URL}, {"url": "https://custom.example.test/projects/one"},
                      {"business": {"editUrl": PROJECT_URL}}, {"data": {"data": {"editUrl": PROJECT_URL}}}):
            with self.subTest(value=value):
                self.assertIsNone(miaoda._find_project_preview_url(value))


class AppDetailFieldTests(OfflineCase):
    def detail(self, data):
        with patch.object(miaoda, "_get", return_value=JsonResponse({"status": 0, "data": data})):
            return miaoda.get_app_detail(BASE_URL, API_KEY, APP_ID)["data"]

    def test_unpublished_app_gets_generated_preview_and_empty_publish_url(self):
        data = self.detail({
            "appId": APP_ID, "name": "网页",
            "hasAppHost": False, "hasBackend": False, "sandboxUrl": SANDBOX_URL,
        })
        self.assertEqual(data["previewUrl"], f"https://www.miaoda.cn/projects/{APP_ID}/")
        self.assertEqual(data["publishUrl"], "")
        for key in ("hasAppHost", "hasBackend", "sandboxUrl"):
            self.assertNotIn(key, data)

    def test_published_app_publish_url_uses_only_the_platform_host(self):
        for host, expected in (
            ("app-test-1.miaoda.online", "https://app-test-1.miaoda.online"),
            ("app-test-1.appmiaoda.com", "https://app-test-1.appmiaoda.com"),
            ("https://app-test-1.miaoda.online/", "https://app-test-1.miaoda.online/"),
        ):
            with self.subTest(host=host):
                data = self.detail({"appId": APP_ID, "hasAppHost": True, "host": host})
                self.assertEqual(data["publishUrl"], expected)
                self.assertEqual(data["previewUrl"], f"https://www.miaoda.cn/projects/{APP_ID}/")

    def test_publish_url_rejects_sandbox_internal_or_missing_host(self):
        for extra in (
            {"hasAppHost": True, "host": SANDBOX_URL},
            {"hasAppHost": True, "host": "https://app-test-1-vitesandbox-bj-4.miaoda.cn/"},
            {"hasAppHost": True, "host": "www.miaoda.cn"},
            {"hasAppHost": True, "host": "https://www.miaoda.cn/projects/" + APP_ID},
            {"hasAppHost": True},
            {"hasAppHost": False, "host": "app-test-1.miaoda.online"},
        ):
            with self.subTest(extra=extra):
                self.assertEqual(self.detail({"appId": APP_ID, **extra})["publishUrl"], "")

    def test_preview_url_falls_back_to_requested_app_id_and_encodes_it(self):
        self.assertEqual(
            self.detail({"name": "无 appId 响应"})["previewUrl"],
            f"https://www.miaoda.cn/projects/{APP_ID}/",
        )
        weird = "app id/../x?y#z"
        with patch.object(miaoda, "_get", return_value=JsonResponse({"status": 0, "data": {}})):
            data = miaoda.get_app_detail(BASE_URL, API_KEY, weird)["data"]
        self.assertEqual(data["previewUrl"], "https://www.miaoda.cn/projects/app%20id%2F..%2Fx%3Fy%23z/")


class MarkerTests(OfflineCase):
    def emit(self, result, **kwargs):
        return self.capture(miaoda.emit_mcp_app_marker, BASE_URL, API_KEY, APP_ID, result, **kwargs)

    def test_public_marker_keeps_protocol_and_only_actual_optional_edit_url(self):
        result = {"status": 0, "data": {"name": "网页", "publicUrl": PUBLIC_URL, "editUrl": PROJECT_URL}}
        before = copy.deepcopy(result)
        _, stdout, stderr = self.emit(result, fetch_detail=False)
        prefix, marker = split_output(stdout)
        self.assertEqual(prefix, "")
        self.assertEqual(marker, {"appId": APP_ID, "name": "网页", "url": PUBLIC_URL, "editUrl": PROJECT_URL, "source": "miaoda"})
        self.assertNotIn("previewUrl", marker)
        self.assertEqual(result, before)
        self.assertIn("does not confirm this release succeeded", stderr)
        self.assertIn("requires developer login", stderr)

    def test_no_project_url_omits_edit_url_instead_of_constructing_it(self):
        for extra in ({}, {"editUrl": "https://www.miaoda.cn/projects/another-app"}):
            with self.subTest(extra=extra):
                _, stdout, _ = self.emit({"data": {"url": PUBLIC_URL, **extra}}, fetch_detail=False)
                _, marker = split_output(stdout)
                self.assertEqual(marker, {"appId": APP_ID, "name": APP_ID, "url": PUBLIC_URL, "source": "miaoda"})

    def test_mismatched_response_project_falls_back_to_correct_detail_project(self):
        self.install_chat_http(detail={"status": 0, "data": {"editUrl": PROJECT_URL}})
        _, stdout, _ = self.emit({"data": {"publicUrl": PUBLIC_URL, "editUrl": "https://www.miaoda.cn/projects/another-app"}})
        _, marker = split_output(stdout)
        self.assertEqual(marker["editUrl"], PROJECT_URL)
        self.assertEqual(marker["appId"], APP_ID)
        self.assertEqual(marker["url"], PUBLIC_URL)

    def test_success_without_public_has_neutral_stderr_and_no_stdout(self):
        for extra in ({}, {"url": PROJECT_URL}, {"publicUrl": SANDBOX_URL}):
            with self.subTest(extra=extra):
                result = {"status": 0, "data": {"status": "SUCCESS", "releaseId": "r1", **extra}}
                _, stdout, stderr = self.emit(result, fetch_detail=False)
                self.assertEqual(stdout, "")
                self.assertIn("no confirmed public URL", stderr)
                self.assertNotRegex(stderr.lower(), r"publish failed|release failed|发布失败")

    def test_sandbox_response_cannot_hide_detail_public_and_actual_edit_url(self):
        detail = {"status": 0, "data": {"name": "详情网页", "host": PUBLIC_URL, "editUrl": PROJECT_URL}}
        post, get = self.install_chat_http(detail=detail)
        _, stdout, _ = self.emit({"data": {"publicUrl": SANDBOX_URL}})
        _, marker = split_output(stdout)
        self.assertEqual(marker["url"], PUBLIC_URL)
        self.assertEqual(marker["editUrl"], PROJECT_URL)
        self.assertEqual(marker["name"], "详情网页")
        get.assert_called_once()
        post.assert_not_called()

    def test_response_public_has_priority_over_detail_public(self):
        self.install_chat_http(detail={"status": 0, "data": {"publicUrl": "https://old.miaoda.online", "editUrl": PROJECT_URL}})
        _, stdout, _ = self.emit({"data": {"publicUrl": PUBLIC_URL}})
        _, marker = split_output(stdout)
        self.assertEqual(marker["url"], PUBLIC_URL)
        self.assertEqual(marker["editUrl"], PROJECT_URL)

    def test_no_url_detail_and_lookup_error_do_not_add_stdout(self):
        for detail in ({"status": 0, "data": {"name": "网页", "editUrl": PROJECT_URL}}, RuntimeError("offline lookup error")):
            with self.subTest(detail=detail):
                with patch.object(miaoda, "_get", side_effect=detail if isinstance(detail, Exception) else None,
                                  return_value=JsonResponse(detail)):
                    _, stdout, stderr = self.emit({"data": {"releaseId": "r1"}})
                self.assertEqual(stdout, "")
                self.assertIn("no confirmed public URL", stderr)

    def test_old_detail_public_does_not_turn_processing_into_success(self):
        result = {"status": 0, "data": {"releaseId": "new-release", "status": "PROCESSING"}}
        before = copy.deepcopy(result)
        self.install_chat_http()
        _, stdout, stderr = self.emit(result)
        _, marker = split_output(stdout)
        self.assertEqual(marker["url"], PUBLIC_URL)
        self.assertEqual(result, before)
        self.assertEqual(result["data"]["status"], "PROCESSING")
        self.assertNotIn("SUCCESS", stdout)
        self.assertIn("does not confirm this release succeeded", stderr)


class ChatAndGenerationTests(OfflineCase):
    def test_invalid_ids_fail_before_any_request(self):
        commands = (
            ["chat", "--text", "edit"],
            ["chat", "--text", "edit", "--no-stream"],
            ["generate-app", "--watch"],
        )
        invalid_pairs = (
            ["--app-id", APP_ID],
            ["--context-id", CONTEXT_ID],
            ["--app-id", APP_ID, "--context-id", "null"],
            ["--app-id", "", "--context-id", CONTEXT_ID],
        )
        for command in commands:
            for ids in invalid_pairs:
                with self.subTest(args=command + ids), patch.object(miaoda, "_get") as get, \
                     patch.object(miaoda, "_post") as post:
                    with self.assertRaises(SystemExit) as error:
                        self.run_main(command + ids)
                    self.assertNotEqual(error.exception.code, 0)
                    get.assert_not_called()
                    post.assert_not_called()

    def test_interrupted_poll_does_not_report_success(self):
        with patch.object(miaoda, "poll_trajectory", side_effect=KeyboardInterrupt), self.assertRaises(SystemExit) as error:
            self.run_main(["trajectory", "--app-id", APP_ID])
        self.assertEqual(error.exception.code, 130)

    def test_chat_no_stream_html_does_not_download_or_publish(self):
        guards = self.forbid_delivery_actions()
        post, get = self.install_chat_http()
        result, stdout, _ = self.capture(miaoda.chat_no_stream, BASE_URL, API_KEY, HTML_TEXT)
        self.assertEqual(result, chat_response())
        self.assertEqual(stdout, "")
        self.assertEqual(post.call_args.kwargs["json_body"]["params"]["message"]["parts"][0]["text"], HTML_TEXT)
        get.assert_not_called()
        self.assert_no_actions(guards)

    def test_chat_stream_html_general_task_does_not_download_publish_or_generate(self):
        guards = self.forbid_delivery_actions()
        post, get = self.install_chat_http()
        _, stdout, _ = self.capture(miaoda.chat_stream, BASE_URL, API_KEY, HTML_TEXT,
                                   last_event_id=-1, prompt_generate=True)
        lines = [json.loads(line) for line in stdout.splitlines()]
        self.assertEqual(lines[0], {"appId": APP_ID, "conversationId": CONTEXT_ID})
        self.assertEqual(lines[-1], {"needGenerateApp": False, "requirementType": None, "appType": "TASK"})
        self.assertIn("<html>", stdout)
        self.assertNotIn("mcp-app", stdout)
        post.assert_called_once()
        self.assertEqual(urlparse(get.call_args.args[0]).path, "/api/v1/conversation/trajectory")
        self.assert_no_actions(guards)

    def test_chat_stream_web_prd_only_reports_need_generate_without_auto_delivery(self):
        guards = self.forbid_delivery_actions()
        prd = {"type": "prdAgentAction", "appInfo": {"requirementType": "web"},
               "actions": [{"event": {"name": "generateApp"}}], "is_generated": False}
        post, _ = self.install_chat_http(prd_action=prd)
        _, stdout, _ = self.capture(miaoda.chat_stream, BASE_URL, API_KEY, HTML_TEXT, last_event_id=-1)
        summary = json.loads(stdout.splitlines()[-1])
        self.assertEqual(summary, {"needGenerateApp": True, "requirementType": "web", "appType": "web"})
        post.assert_called_once()
        self.assert_no_actions(guards)

    def test_generate_app_watch_and_nonwatch_do_not_download_or_publish(self):
        guards = self.forbid_delivery_actions()
        post, get = self.install_chat_http()
        for watch in (False, True):
            with self.subTest(watch=watch):
                post.reset_mock()
                get.reset_mock()
                result, stdout, _ = self.capture(miaoda.generate_app_confirmation, BASE_URL, API_KEY,
                                                context_id=CONTEXT_ID, app_id=APP_ID, watch=watch, last_event_id=-1)
                payload = post.call_args.kwargs["json_body"]
                self.assertEqual(payload["params"]["metadata"]["userConfirmation"], {"type": "generateApp"})
                self.assertEqual(result["appName"], "离线网页")
                summary = json.loads(stdout.splitlines()[-1])
                self.assertEqual(summary, {"appId": APP_ID, "conversationId": CONTEXT_ID, "appName": "离线网页"})
                paths = [urlparse(call.args[0]).path for call in get.call_args_list]
                self.assertEqual(paths.count("/api/v1/conversation/trajectory"), int(watch))
                self.assertEqual(paths.count(f"/api/v1/app/bootstrap/{APP_ID}"), 1)
                self.assertNotIn("SUCCESS", stdout)
                self.assert_no_actions(guards)

    def test_cli_chat_and_generation_execute_real_flows_without_auto_delivery(self):
        for arguments in (
            ["chat", "--text", HTML_TEXT, "--no-stream"],
            ["chat", "--text", HTML_TEXT, "--last-event-id", "-1"],
            ["generate-app", "--app-id", APP_ID, "--context-id", CONTEXT_ID],
            ["generate-app", "--app-id", APP_ID, "--context-id", CONTEXT_ID, "--watch", "--last-event-id", "-1"],
        ):
            with self.subTest(arguments=arguments):
                guards = self.forbid_delivery_actions()
                post, _ = self.install_chat_http()
                _, stdout, stderr = self.run_main(arguments)
                self.assertNotIn("Error:", stderr)
                self.assertNotIn("mcp-app", stdout)
                post.assert_called_once()
                self.assert_no_actions(guards)


class CliDeliveryTests(OfflineCase):
    def test_nonwaiting_publish_keeps_processing_and_never_claims_success(self):
        for with_public in (False, True):
            with self.subTest(with_public=with_public):
                data = {"releaseId": "new-release", "status": "PROCESSING"}
                if with_public:
                    data["publicUrl"] = PUBLIC_URL
                response = {"status": 0, "data": data}
                with patch.object(miaoda, "_post", return_value=JsonResponse(response)) as post, \
                     patch.object(miaoda, "_get", side_effect=AssertionError("nonwait must not fetch detail/status")) as get:
                    _, stdout, stderr = self.run_main(["publish", "--app-id", APP_ID])
                prefix, marker = split_output(stdout)
                self.assertEqual(json.loads(prefix), response)
                self.assertNotIn("SUCCESS", stdout)
                self.assertEqual(marker is not None, with_public)
                if with_public:
                    self.assertEqual(marker["url"], PUBLIC_URL)
                    self.assertIn("does not confirm this release succeeded", stderr)
                else:
                    self.assertIn("no confirmed public URL", stderr)
                post.assert_called_once()
                get.assert_not_called()

    def test_app_detail_old_public_keeps_processing_and_real_optional_edit_url(self):
        response = {"status": 0, "data": {"name": "旧公开网页", "status": "PROCESSING", "host": PUBLIC_URL, "editUrl": PROJECT_URL}}
        with patch.object(miaoda, "_get", return_value=JsonResponse(response)) as get:
            _, stdout, stderr = self.run_main(["app-detail", "--app-id", APP_ID, "--no-context"])
        prefix, marker = split_output(stdout)
        self.assertEqual(json.loads(prefix)["data"]["status"], "PROCESSING")
        self.assertEqual(marker["url"], PUBLIC_URL)
        self.assertEqual(marker["editUrl"], PROJECT_URL)
        self.assertNotIn("SUCCESS", stdout)
        self.assertIn("does not confirm this release succeeded", stderr)
        get.assert_called_once()

    def test_waiting_publish_success_without_public_is_not_reported_as_failure(self):
        def get(url, **kwargs):
            if "/release/status/" in url:
                return JsonResponse({"status": 0, "data": {"status": "SUCCESS", "releaseId": "r1"}})
            if "/bootstrap/" in url:
                return JsonResponse({"status": 0, "data": {"name": "网页", "editUrl": PROJECT_URL}})
            raise AssertionError(f"unexpected GET: {url}")

        with patch.object(miaoda, "_post", return_value=JsonResponse({"status": 0, "data": {"releaseId": "r1"}})), \
             patch.object(miaoda, "_get", side_effect=get):
            _, stdout, stderr = self.run_main(["publish", "--app-id", APP_ID, "--wait"])
        self.assertIn('"SUCCESS"', stdout)
        self.assertNotIn("mcp-app", stdout)
        self.assertIn("no confirmed public URL", stderr)
        self.assertNotRegex(stderr.lower(), r"error:|publish failed|release failed|发布失败")

    def test_explicit_source_download_saves_only_when_print_url_is_absent(self):
        for print_url in (False, True):
            with self.subTest(print_url=print_url):
                response = {"status": 0, "data": {"downloadUrl": DOWNLOAD_URL}}
                args = ["download-source", "--app-id", APP_ID, "--env", "DEV", "--output", "/offline/source.zip"]
                if print_url:
                    args.append("--print-url")
                with patch.object(miaoda, "_post", return_value=JsonResponse(response)) as post, \
                     patch.object(miaoda, "download_source", wraps=miaoda.download_source) as source, \
                     patch.object(miaoda, "_download_url_to_file", return_value="/offline/source.zip") as save, \
                     patch.object(miaoda, "publish_app", side_effect=AssertionError("publish forbidden")) as publish:
                    _, stdout, stderr = self.run_main(args)
                self.assertEqual(stderr, "")
                self.assertNotIn("mcp-app", stdout)
                source.assert_called_once_with(BASE_URL, API_KEY, APP_ID, "DEV")
                self.assertEqual(urlparse(post.call_args.args[0]).path, "/api/v1/app/operation/download")
                self.assertEqual(post.call_args.kwargs["json_body"], {"appId": APP_ID, "env": "DEV"})
                if print_url:
                    save.assert_not_called()
                    self.assertEqual(json.loads(stdout), response)
                else:
                    save.assert_called_once_with(DOWNLOAD_URL, "/offline/source.zip", default_name=f"{APP_ID}-source.zip")
                    self.assertEqual(json.loads(stdout), {"downloadUrl": DOWNLOAD_URL, "localPath": "/offline/source.zip"})
                publish.assert_not_called()

    def test_explicit_task_file_download_and_print_url_keep_original_url(self):
        for print_url in (False, True):
            for url_field in ("url", "downloadUrl"):
                with self.subTest(print_url=print_url, url_field=url_field):
                    response = {"status": 0, "data": {url_field: DOWNLOAD_URL, "thumbnailUrl": "https://files.example.test/thumb"}}
                    filename = f"/workspace/{APP_ID}/tasks/page.html"
                    args = ["download-task-file", "--app-id", APP_ID, "--filename", filename, "--output", "/offline/page.html"]
                    if print_url:
                        args.append("--print-url")
                    with patch.object(miaoda, "_get", return_value=JsonResponse(response)) as get, \
                         patch.object(miaoda, "_download_url_to_file", return_value="/offline/page.html") as save, \
                         patch.object(miaoda, "download_source", side_effect=AssertionError("source download forbidden")) as source, \
                         patch.object(miaoda, "publish_app", side_effect=AssertionError("publish forbidden")) as publish:
                        _, stdout, stderr = self.run_main(args)
                    self.assertEqual(stderr, "")
                    self.assertEqual(urlparse(get.call_args.args[0]).path, "/api/v1/app/agent_workspace/task_directory/reveal")
                    self.assertEqual(get.call_args.kwargs["params"], {"appId": APP_ID, "filename": filename})
                    if print_url:
                        save.assert_not_called()
                        self.assertEqual(json.loads(stdout), response)
                    else:
                        save.assert_called_once_with(DOWNLOAD_URL, "/offline/page.html", default_name="page.html")
                        data = json.loads(stdout)
                        self.assertEqual(data["downloadUrl"], DOWNLOAD_URL)
                        self.assertEqual(data["localPath"], "/offline/page.html")
                        self.assertEqual(data["filename"], filename)
                        self.assertEqual(data["appId"], APP_ID)
                    source.assert_not_called()
                    publish.assert_not_called()

    def test_missing_download_url_fails_without_saving(self):
        for arguments in (["download-source", "--app-id", APP_ID],
                          ["download-task-file", "--app-id", APP_ID, "--filename", "page.html"]):
            with self.subTest(arguments=arguments):
                with patch.object(miaoda, "_post", return_value=JsonResponse({"status": 0, "data": {}})), \
                     patch.object(miaoda, "_get", return_value=JsonResponse({"status": 0, "data": {}})), \
                     patch.object(miaoda, "_download_url_to_file") as save:
                    with self.assertRaises(SystemExit) as exit_status:
                        self.run_main(arguments)
                self.assertEqual(exit_status.exception.code, 1)
                save.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
