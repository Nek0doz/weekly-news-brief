import io
import json
import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import notify
from export_word import save_docx
from render import render
from test_format2 import v2_fixture


class PublicationTests(unittest.TestCase):
    @patch('notify.subprocess.check_output')
    @patch('notify.subprocess.run')
    def test_only_new_latest_issue_qualifies(self, run, history):
        run.return_value.returncode = 0
        paths = [Path('digests/2026-12-05.json'), Path('digests/2026-11-28.json')]
        with patch.object(Path, 'glob', return_value=paths):
            history.return_value = b''
            self.assertTrue(notify.is_new_issue('before-push'))
            history.return_value = b'prior-commit\n'
            self.assertFalse(notify.is_new_issue('before-push'))
            self.assertEqual(history.call_args.args[0][-3:], ['before-push', '--', paths[0].as_posix()])
            run.return_value.returncode = 1
            history.reset_mock()
            self.assertFalse(notify.is_new_issue('unknown-history'))
            history.assert_not_called()


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.data = v2_fixture()
        self.generated = datetime.fromisoformat(self.data['generated_at'])
        self.clock = self.enterContext(patch('notify.datetime', wraps=datetime))
        self.clock.now.return_value = self.generated
        self.open = self.enterContext(patch('notify.urllib.request.urlopen'))
        self.sleep = self.enterContext(patch('notify.time.sleep'))
        digest = self.enterContext(patch('notify.latest_digest'))
        digest.return_value.read_text.return_value = json.dumps(self.data)
        self.enterContext(patch.dict(os.environ, {
            'WECHAT_APP_ID': 'app', 'WECHAT_APP_SECRET': 'secret',
            'WECHAT_OPEN_ID': 'recipient', 'WECHAT_TEMPLATE_ID': 'template',
            'PAGES_URL': 'https://example.github.io/news/',
        }))

    def test_transient_pages_errors_then_one_send_attempt(self):
        html = render(self.data).encode()
        word = io.BytesIO()
        save_docx(self.data, word)
        word.seek(0)
        self.open.side_effect = [
            TimeoutError(), io.BytesIO(html), io.BytesIO(b'PK\x03\x04truncated'),
            io.BytesIO(html), word, io.BytesIO(b'{"access_token":"private-token"}'),
            TimeoutError('private-token'),
        ]
        with self.assertRaisesRegex(RuntimeError, 'delivery may be uncertain') as raised:
            notify.main()
        self.assertNotIn('private-token', str(raised.exception))
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual(self.open.call_count, 7)
        self.assertEqual(self.open.call_args.args[0].get_method(), 'POST')

    def test_wrong_issue_never_reaches_wechat(self):
        self.open.side_effect = lambda url, **kw: io.BytesIO(b'old.docx')
        with self.assertRaisesRegex(RuntimeError, 'No notification sent'):
            notify.main()
        self.assertEqual(self.open.call_count, 4)
        for call in self.open.call_args_list:
            self.assertEqual(call.args[0], 'https://example.github.io/news/2026-09-16.html')

    def test_rejects_stale_or_future_before_any_request(self):
        for delta in (timedelta(seconds=-1), timedelta(hours=6, seconds=1)):
            self.clock.now.return_value = self.generated + delta
            with self.assertRaisesRegex(ValueError, 'old or future'):
                notify.main()
        self.open.assert_not_called()

    def test_stop_if_digest_expired_while_waiting_for_pages(self):
        self.clock.now.side_effect = [self.generated, self.generated + timedelta(hours=6, seconds=1)]
        with patch('notify.wait_for_pages'), self.assertRaisesRegex(ValueError, 'old or future'):
            notify.main()
        self.open.assert_not_called()
