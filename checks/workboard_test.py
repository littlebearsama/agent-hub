"""Exercise native Workboard provisioning without a running gateway."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import workboard as wb


class WorkboardTest(unittest.TestCase):
    def setUp(self):
        self.boards = []
        self.widgets = []
        self.writes = []

    def gateway(self, method, params=None):
        if method == 'workboard.boards.list':
            return {'boards': self.boards}
        if method == 'board.get':
            return {'widgets': self.widgets}
        if method == 'workboard.cards.list':
            self.assertEqual(params, {'boardId': wb.TASKS})
            return {'cards': []}
        if method == 'workboard.sessionsBoard.read':
            self.assertEqual(params, {'boardId': wb.TEAM})
            return {'sessions': []}
        self.writes.append(method)
        if method == 'workboard.boards.upsert':
            board = dict(params)
            if board['kind'] == 'sessions':
                board['sessions'] = {'scope': board.pop('scope')}
            self.boards.append(board)
        elif method == 'board.widget.put':
            self.assertEqual(params['content']['pluginKind'], 'workboard:board')
            self.assertNotIn('declared', params)
            self.widgets.append({'name': params['name'], **params['content']})
        else:
            self.fail(method)

    def run_setup(self, apply=False, origin='bundled', enabled=True):
        plugin = {'plugin': {'origin': origin, 'enabled': enabled}}
        with patch.object(wb, 'cli', return_value=plugin) as cli, \
                patch.object(wb, 'rpc', side_effect=self.gateway), \
                contextlib.redirect_stdout(io.StringIO()):
            wb.setup(apply)
            return cli.call_args_list

    def test_install_twice(self):
        calls = self.run_setup(True, enabled=False)
        self.assertEqual(calls[1].args, ('plugins', 'enable', 'workboard'))
        self.assertEqual(self.writes, ['workboard.boards.upsert'] * 2 + ['board.widget.put'])
        self.writes.clear()
        self.run_setup()
        self.run_setup(True)
        self.assertFalse(self.writes)

    def test_read_only_and_foreign_plugin(self):
        with self.assertRaises(RuntimeError):
            self.run_setup()
        with self.assertRaises(RuntimeError):
            self.run_setup(True, origin='other')
        self.assertFalse(self.writes)

    def test_conflicts_leave_existing_data_intact(self):
        self.widgets.append({'name': wb.TASKS, 'pluginKind': 'other'})
        with self.assertRaises(RuntimeError):
            self.run_setup(True)
        self.widgets.clear()
        self.boards.append({'id': wb.TEAM, 'kind': 'cards'})
        with self.assertRaises(RuntimeError):
            self.run_setup(True)
        self.assertFalse(self.writes)


if __name__ == '__main__':
    unittest.main()
