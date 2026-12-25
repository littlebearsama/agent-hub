"""Offline checks of worker routing, revision export and specialist admission."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import model_team as team
import team_worker as worker


class Routing(unittest.TestCase):
    def test_ui_selection(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d)/'hub-office.sqlite'
            row = dict(key='agent:model-example:agenthub-models', sessionId='example')
            ref = worker.reference(row)
            js = "import {reference} from './links.mjs'; console.log(reference(JSON.parse(process.argv[1])))"
            actual = subprocess.check_output(['node','--input-type=module','-e',js,json.dumps(row)],
                                             cwd=ROOT/'templates/hub-office',text=True).strip()
            self.assertEqual(actual,ref)
            self.assertEqual(worker.choice(db,ref),'codex')
            connection = sqlite3.connect(db)
            connection.execute('create table workers (ref text primary key, backend text not null)')
            connection.execute('insert into workers values (?,?)',(actual,'cursor'))
            connection.commit()
            connection.close()
            self.assertEqual(worker.choice(db,ref),'cursor')
            self.assertEqual(worker.choice(db,worker.reference(dict(row,sessionId='replaced'))),'codex')

    def test_no_fallback_or_stale_launch(self):
        with patch.object(worker,'current',return_value=('codex','a')) as current, \
             patch.object(worker.subprocess,'run') as run:
            with self.assertRaises(RuntimeError):
                worker.dispatch('model-training','cursor','test')
            run.assert_not_called()
            run.return_value=subprocess.CompletedProcess([],0,'ChatGPT','')
            current.side_effect=[('codex','a'),('codex','b')]
            with self.assertRaises(RuntimeError):
                worker.dispatch('model-training','codex','test')
            self.assertEqual(run.call_count,1)
            current.side_effect=None
            worker.dispatch('model-training','codex','test')
            cmd=run.call_args.args[0]
            self.assertIn('agent:model-training:agenthub-models',cmd)
            self.assertNotIn('test',cmd)

    def test_cursor_uses_stdin_and_empty_workspace(self):
        with tempfile.TemporaryDirectory() as d:
            settings=Path(d)/'settings.json'
            settings.write_text('{"host":"unit@example.org"}')
            settings.chmod(0o600)
            with patch.object(worker,'SETTINGS',settings), patch.object(worker,'current',return_value=('cursor','a')), \
                 patch.object(worker,'team',return_value={'model-training':{'name':'test','mission':'test'}}), \
                 patch.object(worker.subprocess,'run') as run:
                worker.dispatch('model-training','cursor','private-brief')
                cmd=run.call_args.args[0]
                self.assertIn('private-brief',run.call_args.kwargs['input'])
                self.assertNotIn('private-brief',str(cmd))
                self.assertIn('mktemp -d',cmd[-1])
                self.assertIn('--mode ask --sandbox enabled',cmd[-1])
                self.assertIn('StrictHostKeyChecking=yes',cmd)
                self.assertNotIn('--force',cmd[-1])

    def test_expert_approval(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            config=folder/'cfg'
            roster=folder/'roles'
            entries={'main':{},team.LEAD:{'workspace':str(folder/'team-workspaces-demo'/team.LEAD)}}
            config.write_text(json.dumps({'agents':{'entries':entries}, 'tools':{},
                'gateway':{'auth':{'mode':'trusted-proxy'},'bind':'loopback'},
                'plugins':{'entries':{'hub-office':{'enabled':True}}}}))
            new='model-expert-example'
            roster.write_text(json.dumps({team.LEAD:{'skills':['a'],'send':['main',new]},
                                           new:{'skills':['a'],'send':[team.LEAD]}}))
            with patch.multiple(team,ROSTER=roster,CONFIG=config,PROFILE=folder,GUIDE=folder/'guide'), \
                 patch.object(team,'git',return_value=b'rev'):
                with self.assertRaises(RuntimeError):
                    team.deploy('rev',False)
                team.deploy('rev',False,new)
                with self.assertRaises(RuntimeError):
                    team.deploy('rev',False,'model-expert-other')


if __name__=='__main__':
    unittest.main()
