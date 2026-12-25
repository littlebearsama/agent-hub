"""Refresh one authorized model project snapshot. No SSH access from the web plugin."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

from workboard import TEAM, TASKS, rpc

SETTINGS = Path.home() / '.config/agenthub-office/models.json'
DEST = Path.home() / '.openclaw-agenthub/hub-office-models.json'
COLLECTOR = Path(__file__).with_name('collect_models.py')


def verify(settings):
    key = settings['sessionKey']
    cards = rpc('workboard.cards.list', {'boardId': TASKS})['cards']
    sessions = rpc('workboard.sessionsBoard.read', {'boardId': TEAM})['sessions']
    rows = [s for s in sessions if s['key'] == key and not s.get('archived')]
    selected = [t for t in cards if t['id'] == settings['taskId'] and
                t.get('metadata', {}).get('automation', {}).get('boardId') == TASKS and
                not t.get('metadata', {}).get('archivedAt')]
    if (len(rows) != 1 or len(selected) != 1 or rows[0]['sessionId'] != settings['sessionId'] or
            selected[0].get('sessionKey') != key or selected[0].get('agentId') != rows[0]['agentId']):
        raise ValueError('Project binding unavailable. Verify the board and session before refreshing.')


def sync():
    os.umask(0o077)
    if SETTINGS.is_symlink() or SETTINGS.stat().st_mode & 0o077:
        raise ValueError('Use a private regular settings file')
    settings = json.loads(SETTINGS.read_text())
    host, root = settings['host'], settings['root']
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*', host) or not Path(root).is_absolute():
        raise ValueError('Expected user@host and an absolute project path')
    verify(settings)
    result = subprocess.run(['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                             '-o', 'ForwardAgent=no', '-o', 'ClearAllForwardings=yes',
                             '-o', 'ForwardX11=no', '-o', 'ConnectTimeout=8', host,
                             'cd ' + shlex.quote(root) + ' && python3 -I -B -'],
                            input=COLLECTOR.read_bytes(), capture_output=True, timeout=45)
    if result.returncode or len(result.stdout) > 240000:
        raise RuntimeError('SSH or metrics collection failed. Previous snapshot retained.')
    report = json.loads(result.stdout)
    binding = {k: settings[k] for k in ('taskId', 'sessionId', 'sessionKey')}
    with tempfile.NamedTemporaryFile(dir=DEST.parent, delete=False) as out:
        tmp = Path(out.name)
    try:
        tmp.write_text(json.dumps(dict(binding, report=report), allow_nan=False))
        # Use the exact projection and guard checks the installed plugin will use.
        node = (Path.home()/'.local/bin/openclaw').resolve().parent/'bin/node'
        subprocess.run([node, '--input-type=module', '-e', """
import {readFileSync} from 'node:fs';
import {readModels} from './models.mjs';
import {reference} from './links.mjs';
const path=process.argv[1];
const {taskId,sessionKey,sessionId}=JSON.parse(readFileSync(path,'utf8'));
const row={key:sessionKey,sessionId};
if(!readModels(path,[{id:taskId,sessionRef:reference(row)}],[row])) process.exit(1);
""", tmp], check=True, cwd=COLLECTOR.resolve().parents[1]/'templates/hub-office')
        os.replace(tmp, DEST)
    finally:
        tmp.unlink(missing_ok=True)
    print('Read-only model snapshot refreshed. Projects',len(report['projects']),
          'runs',len(report['runs']),'test samples',report['samples'])


if __name__ == '__main__':
    sync()
