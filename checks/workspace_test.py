"""Offline integration tests. All writes and approvals are synthetic."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import workspace as w


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.repo = self.home / 'agent-hub-workspace'
        self.target = self.home / '.openclaw-agenthub/workspace/USER.md'
        self.target.parent.mkdir(parents=True)
        self.repo.mkdir(mode=0o700)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'user.name', 'Workspace test')
        for src in ['manifest.yaml', 'context.json', 'gitignore']:
            name = '.gitignore' if src == 'gitignore' else src
            (self.repo / name).write_bytes((ROOT / 'templates/workspace' / src).read_bytes())
        (self.repo / 'knowledge').mkdir()
        self.local = self.repo / 'local'
        self.local.mkdir(mode=0o700)
        (self.local / 'proposals').mkdir(mode=0o700)
        self.note = self.local / 'proposals/check.md'
        self.note.write_text('fixture knowledge')
        self.commit()
        self.before = w.head(self.repo)

    def git(self, *args):
        return w.git(self.repo, *args)

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'fixture')

    def select(self, *names):
        (self.repo / 'context.json').write_text(json.dumps(names))
        self.commit()

    def current(self):
        return w.snapshot(self.repo, w.head(self.repo))[0]

    def review(self):
        w.draft(self.repo, self.target, 'check', True)

    def test_allow(self):
        with patch.object(w, 'request_approval', return_value=True):
            self.review()
        self.assertNotEqual(w.head(self.repo), self.before)
        self.assertEqual(self.git('status', '--porcelain'), b'')
        self.assertFalse(self.note.exists())
        self.assertEqual(self.target.read_bytes(), self.current())
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        self.assertIn(b'fixture knowledge', self.current())
        with self.assertRaises(ValueError):
            self.review()

    def test_deny_timeout(self):
        with patch.object(w, 'request_approval', return_value=False):
            with self.assertRaises(ValueError):
                self.review()
        with patch.object(w, 'request_approval', side_effect=subprocess.TimeoutExpired('gateway', 1)):
            with self.assertRaises(subprocess.TimeoutExpired):
                self.review()
        self.assertEqual(w.head(self.repo), self.before)
        self.assertTrue(self.note.exists())
        self.assertFalse(self.target.exists())

    def test_approval_response(self):
        for answer in [{'decision': 'allow-always'}, {'decision': None}, {'decision': 'deny'}]:
            with patch.object(subprocess, 'check_output', return_value=json.dumps(answer)):
                self.assertFalse(w.request_approval('example'))
        answer = {'id':'fixture', 'decision':'allow-once'}
        receipt = dict(answer, status='allowed', reason='user', presentation={'kind':'plugin'})
        for change, expected in [({}, True), ({'id': 'other'}, False), ({'reason':'timeout'}, False)]:
            responses = [json.dumps(answer), json.dumps({'approval': dict(receipt, **change)})]
            with patch.object(subprocess, 'check_output', side_effect=responses):
                self.assertEqual(w.request_approval('example'), expected)

    def test_changed_during_review(self):
        def change(_):
            self.note.write_text('changed after request')
            return True
        with patch.object(w, 'request_approval', side_effect=change):
            with self.assertRaises(ValueError):
                self.review()
        self.assertEqual(w.head(self.repo), self.before)
        self.assertFalse(self.target.exists())

    def test_dirty_index(self):
        (self.repo / 'unrelated.md').write_text('do not include')
        self.git('add', 'unrelated.md')
        with patch.object(w, 'request_approval') as request:
            with self.assertRaises(ValueError):
                self.review()
            request.assert_not_called()
        self.assertEqual(self.git('diff','--cached','--name-only').strip(), b'unrelated.md')

    def test_committed_sources_only(self):
        path = self.repo / 'knowledge/demo.md'
        path.write_text('committed')
        self.select('knowledge/demo.md')
        path.write_text('uncommitted')
        (self.local / 'private.md').write_text('excluded')
        data = self.current()
        self.assertIn(b'committed', data)
        self.assertNotIn(b'uncommitted', data)
        self.assertNotIn(b'excluded', data)

    def test_private_or_invalid_sources(self):
        for name in ['local/private.md', '../knowledge/note.md', '/etc/hosts',
                     'memory/.env', 'docs/private.md', 'knowledge/unknown.md']:
            self.select(name)
            with self.assertRaises(ValueError):
                self.current()
        path = self.repo / 'knowledge/demo.md'
        path.symlink_to('../local/proposals/check.md')
        self.select('knowledge/demo.md')
        with self.assertRaises(ValueError):
            self.current()

    def test_refuse_user_content_and_symlink(self):
        self.target.write_text('personal notes')
        with self.assertRaises(ValueError):
            w.publish(self.target, b'')
        self.assertEqual(self.target.read_text(), 'personal notes')
        self.target.unlink()
        self.target.symlink_to(self.note)
        with self.assertRaises(ValueError):
            w.publish(self.target, b'')
        self.assertTrue(self.note.exists())

    def test_invalid_directories(self):
        path = self.repo / 'manifest.yaml'
        manifest = path.read_text().split('directories:')[0]
        path.write_text(manifest + 'directories: []\n')
        self.commit()
        with self.assertRaisesRegex(ValueError, '清单不兼容'):
            self.current()

    def test_incompatible_and_sensitive(self):
        self.note.write_text('password=example')
        with self.assertRaises(ValueError):
            self.review()
        (self.repo / 'manifest.yaml').write_text('schema_version: 999')
        self.commit()
        with self.assertRaises(ValueError):
            self.current()


if __name__ == '__main__':
    os.umask(0o077)
    unittest.main(verbosity=2)
