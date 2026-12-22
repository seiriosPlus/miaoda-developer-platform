"""Offline channel regressions; no access to a user account or network."""

import contextlib
import importlib.util
from email.message import Message
import io
import json
import os
import shlex
from tempfile import TemporaryDirectory
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "miaoda_api.py"
spec = importlib.util.spec_from_file_location("miaoda_qwenwork", SCRIPT)
m = importlib.util.module_from_spec(spec)
with patch.dict(os.environ, {}, clear=True):
    spec.loader.exec_module(m)


def evt(n, state='working', act=None, **meta):
    result = {'contextId': 'c', 'metadata': {'eventId': n, **meta}, 'status': {'state': state}}
    if act is not None:
        result['artifact'] = {'parts': [{'data': {'type': 'prdAgentAction', 'is_generated': act, 'actions': [{'event': {'name': 'generateApp'}}]}}]}
    return {'result': result}

def ok(d):
    return {'status': 0, 'data': d}

def resp(data):
    r = Mock()
    r.json.return_value = data
    r.status_code = 200
    r.raise_for_status.return_value = None
    return r

class QwenWorkFlowTests(unittest.TestCase):

    def setUp(self):
        self.c = contextlib.ExitStack()
        self.addCleanup(self.c.close)
        self.c.enter_context(patch('socket.socket.connect', side_effect=AssertionError('offline')))
        self.c.enter_context(patch.dict(os.environ, {}, clear=True))
        self.stdout = self.c.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.c.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.get = self.c.enter_context(patch.object(m._API, 'get'))
        self.post = self.c.enter_context(patch.object(m._API, 'post'))
        self.post.return_value = resp({'result': {'status': {'message': {'metadata': {'appId': 'a', 'conversationId': 'c'}}}}})

    def test_history_limit(self):
        """Limit meaningful conversation turns without truncating unlimited history."""
        events = [evt(i) for i in range(4)]
        for i, event in enumerate(events[:3]):
            event['result'].update(role='agent', parts=[{'kind': 'text', 'text': str(i)}])
        with patch.object(m, 'fetch_trajectory_once', return_value=(events, 3, None)) as fetch:
            for limit, expected in [(None, [0, 1, 2]), (0, [0, 1, 2]), (-1, [0, 1, 2]),
                                    (1, [2]), (2, [1, 2]), (3, [0, 1, 2]), (4, [0, 1, 2])]:
                with self.subTest(limit=limit):
                    items = m.get_conversation_history('k', 'a', limit=limit)
                    self.assertEqual([item['eventId'] for item in items], expected)
            fetch.return_value = ([], -1, None)
            self.assertEqual(m.get_conversation_history('k', 'a', limit=1), [])

    def test_empty(self):
        for k in ['list', 'items']:
            self.post.return_value = resp(ok({k: []}))
            self.assertEqual(m.list_apps('k', brief=True)['data'][k], [])
        self.post.return_value = resp(ok({}))
        with self.assertRaises(RuntimeError):
            m.list_apps('k')

    def test_invalid_id(self):
        for fn in [m.chat_no_stream, m.chat_stream]:
            for kwargs in [dict(app_id='a'), dict(context_id='c'), dict(app_id='a', context_id='null')]:
                with self.assertRaises(RuntimeError):
                    fn('k', 'q', **kwargs)
        with self.assertRaises(RuntimeError):
            m.generate_app_confirmation('k')
        self.post.assert_not_called()

    def test_cancel(self):
        self.get.return_value = resp([evt(10)])
        self.post.return_value = resp({'result': {'status': {'state': 'canceled'}}})
        self.assertEqual(m.cancel_chat('k', 'a', 'c')['state'], 'canceled')
        self.assertEqual(self.post.call_args.kwargs['json']['method'], 'tasks/cancel')
        self.assertTrue(m._is_terminal_event(evt(1, 'canceled')))

    def test_cancel_mismatch(self):
        self.get.return_value = resp([evt(10)])
        with self.assertRaises(RuntimeError):
            m.cancel_chat('k', 'a', 'old')
        self.post.assert_not_called()

    def test_stop_not_confirmed(self):
        self.get.return_value = resp([evt(10)])
        with self.assertRaises(RuntimeError):
            m.cancel_chat('k', 'a', 'c')

    def test_current(self):
        old = evt(1, 'completed', False)
        ready = evt(2, 'completed', event_content='first_waiting_from_env')
        self.get.side_effect = [resp([old]), resp([old, ready]), resp([evt(3), evt(3), evt(4, 'completed')])]
        with patch.object(m.time, 'sleep'):
            m.chat_stream('k', 'x', app_id='a', context_id='c')
        v = list(map(json.loads, self.stdout.getvalue().splitlines()))
        self.assertFalse(v[-1]['needGenerateApp'])
        self.assertEqual([e['result']['metadata']['eventId'] for e in v[1:-1]], [2, 3, 4])
        self.assertEqual(self.get.call_args_list[1].kwargs['params']['lastEventId'], 1)
        self.post.assert_called_once()

    def test_task(self):
        self.get.return_value = resp([evt(1, 'completed')])
        m.chat_stream('k', 'report')
        self.assertFalse(json.loads(self.stdout.getvalue().splitlines()[-1])['needGenerateApp'])
        self.post.assert_called_once()

    def test_ready(self):
        self.get.return_value = resp([evt(1, 'completed', False)])
        m.chat_stream('k', 'web')
        self.assertTrue(json.loads(self.stdout.getvalue().splitlines()[-1])['needGenerateApp'])
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.kwargs['json']['params']['metadata']['queryMode'], 'standard')

    def run_waiting(self, events, expected):
        self.get.return_value = resp(events)
        m.chat_stream('k', 'web')
        self.assertEqual(json.loads(self.stdout.getvalue().splitlines()[-1])['needGenerateApp'], expected)
        self.post.assert_called_once()

    def test_input_ready(self):
        self.run_waiting([evt(42, 'input-required', False)], True)

    def test_input_plain(self):
        self.run_waiting([evt(42, 'input-required')], False)

    def test_input_already_consumed(self):
        self.run_waiting([evt(42, 'input-required', True)], False)

    def test_input_split_prd(self):
        self.run_waiting([evt(41, act=False), evt(42, 'input-required')], True)

    def test_input_ordinary_message(self):
        question = evt(42, 'input-required')
        question['result']['status']['message'] = {'parts': [{'text': '请补充'}]}
        self.run_waiting([evt(41, act=False), question], False)

    def test_canceled_no_generate(self):
        self.run_waiting([evt(42, 'canceled', False)], False)

    def test_wrong_release(self):
        self.post.return_value = resp(ok({'releaseId': 'a'}))
        self.get.return_value = resp(ok({'releaseId': 'b', 'status': 'SUCCESS'}))
        with self.assertRaises(RuntimeError):
            m.publish_and_wait('k', 'a')

    def test_generated(self):
        self.assertTrue(m._extract_prd_action_from_events([evt(1, act=False), evt(2, act=True)])['is_generated'])

    def test_generate(self):
        self.get.side_effect = [resp([evt(11)]), resp([evt(12, 'completed')])]
        m.generate_app_confirmation('k', app_id='a', context_id='c', watch=True)
        self.post.assert_called_once()
        self.assertEqual(self.get.call_args.kwargs['params']['lastEventId'], 11)

    def test_failed(self):
        self.get.return_value = resp([evt(1, 'failed', False)])
        m.chat_stream('k', 'web')
        self.assertFalse(json.loads(self.stdout.getvalue().splitlines()[-1])['needGenerateApp'])

    def test_publish(self):
        for enabled in [False, True]:
            self.post.return_value = resp(ok({'releaseId': 'r'}))
            self.get.return_value = resp(ok({'releaseId': 'r', 'status': 'SUCCESS'}))
            m.publish_and_wait('k', 'a', **{'enable_weapp_mini_program': True} if enabled else {})
            self.assertIs(self.post.call_args.kwargs['json']['enableWeappMiniProgram'], enabled)

    def test_links(self):
        for enabled in [False, True]:
            self.get.return_value = resp(ok({'appId': 'a', 'host': 'demo.miaoda.online', 'hasAppHost': enabled, 'sandboxUrl': 'dev'}))
            data = m.get_app_detail('k', 'a')['data']
            self.assertEqual(data['previewUrl'], 'https://www.miaoda.cn/projects/a/')
            self.assertNotIn('sandboxUrl', data)
            self.assertEqual(data['publishUrl'], 'https://demo.miaoda.online' if enabled else '')
            self.assertEqual(bool(m._find_public_url(data)), enabled)

    def test_download(self):
        m._validate_download_url('https://files.bcebos.com/s.xlsx')
        for p in ['.hidden', '../a', '/a', 'x/a']:
            with self.assertRaises(RuntimeError):
                m._validate_output_name(p)
        with self.assertRaises(RuntimeError):
            m._validate_download_url('https://example.invalid/')

    def test_command_table(self):
        skill = (SCRIPT.parents[1] / 'SKILL.md').read_text(encoding='utf-8')
        self.assertIn(f'version: "{m.VERSION}"', skill)
        parser = m.build_parser()
        commands = set()
        for line in skill.splitlines():
            if '| `python3 "$MIAODA_API" ' in line:
                args = shlex.split(line.split('`')[1].replace('$EVENT_ID', '42'))
                commands.add(parser.parse_args(args[2:]).command)
        self.assertEqual(commands, set(parser._subparsers._group_actions[0].choices))

    def test_fixed(self):
        self.assertEqual(m.auth_headers('k')['User-Agent'], 'miaoda-app-builder/qwenwork-1.1.6')
        with self.assertRaises(RuntimeError):
            m._API.request('GET', 'https://example.invalid/')
        headers = Message()
        headers['Location'] = 'https://example.invalid/'
        redirect = m.UrllibHTTPError(m.API_BASE_URL, 302, 'Found', headers, io.BytesIO())
        with patch.object(m._API_OPENER, 'open', side_effect=redirect) as http:
            with self.assertRaisesRegex(RuntimeError, 'Blocked redirect'):
                m._API.request('GET', m.API_BASE_URL, headers=m.auth_headers('dummy'))
            http.assert_called_once()
            self.assertEqual(http.call_args.args[0].get_header('Authorization'), 'Bearer dummy')
            self.assertTrue(redirect.closed)
        for opener in (m._API_OPENER, m._DOWNLOAD_OPENER):
            self.assertTrue(any(isinstance(h, m._NoRedirect) for h in opener.handlers))

    def test_http_json(self):
        raw = self.raw_response(b'{"status":0}')
        with patch.object(m._API_OPENER, 'open', return_value=raw) as http:
            response = m._API.request('POST', m.API_BASE_URL, params={'q': 'a b'},
                                      json_body={'text': '需求'}, timeout=30)
            request = http.call_args.args[0]
            self.assertEqual(request.full_url, m.API_BASE_URL + '?q=a+b')
            self.assertEqual(json.loads(request.data), {'text': '需求'})
            self.assertEqual(response.json(), {'status': 0})
            self.assertTrue(raw.closed)

    @staticmethod
    def raw_response(data=b'', location=None):
        raw = io.BytesIO(data)
        raw.headers = Message()
        if location:
            raw.headers['Location'] = location
        raw.getcode = lambda: 302 if location else 200
        return raw

    def test_download_redirects(self):
        url = 'https://files.bcebos.com/a'
        with patch.dict(os.environ, {'https_proxy': 'http://example.invalid'}):
            opener = m._build_opener(trust_env=False)
            self.assertFalse(any(isinstance(h, m.ProxyHandler) and h.proxies for h in opener.handlers))
        for target, count in [('http://files.bcebos.com/a', 1), ('https://example.invalid/', 1), (url, 4)]:
            with patch.object(m._DOWNLOAD_OPENER, 'open',
                              side_effect=lambda *a, **kw: self.raw_response(location=target)) as http:
                with self.assertRaises(RuntimeError):
                    m._download_url_to_file(url)
                self.assertEqual(http.call_count, count)

    def test_truncated_download(self):
        raw = self.raw_response(b'abc')
        raw.headers['Content-Length'] = '4'
        with TemporaryDirectory() as tmp, patch.object(os, 'getcwd', return_value=tmp), \
                patch.object(m._DOWNLOAD_OPENER, 'open', return_value=raw):
            with self.assertRaisesRegex(RuntimeError, 'Incomplete download'):
                m._download_url_to_file('https://files.bcebos.com/a')
            self.assertEqual(list((Path(tmp) / 'miaoda-downloads').iterdir()), [])

    def test_download_limits_and_destination(self):
        url = 'https://files.bcebos.com/a'
        with TemporaryDirectory() as tmp, patch.object(os, 'getcwd', return_value=tmp), \
                patch.object(m._DOWNLOAD_OPENER, 'open') as http:
            http.side_effect = [self.raw_response(b'abc'), self.raw_response(b'abc'),
                                self.raw_response(location='/b'), self.raw_response(b'abc'),
                                self.raw_response(b'other')]
            with patch.object(m, 'DOWNLOAD_MAX_BYTES', 2), self.assertRaises(RuntimeError):
                m._download_url_to_file(url)
            with patch.object(m.time, 'monotonic', side_effect=[0, 1, 601]), self.assertRaises(TimeoutError):
                m._download_url_to_file(url)
            directory = Path(tmp) / 'miaoda-downloads'
            self.assertEqual(list(directory.iterdir()), [])
            path = Path(m._download_url_to_file(url))
            self.assertEqual(path, directory / 'b')
            with self.assertRaises(RuntimeError):
                m._download_url_to_file(url, output='b')
            self.assertEqual(path.read_bytes(), b'abc')
            for call in http.call_args_list:
                self.assertFalse(call.args[0].has_header('Authorization'))

    def test_status(self):
        with self.assertRaises(RuntimeError):
            self.get.return_value = resp({'status': 1001})
            m.fetch_trajectory_once('k', 'a')


if __name__ == "__main__":
    unittest.main()
