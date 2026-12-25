"""Run one explicitly confirmed, read-only Worker request for an Office role."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

from model_team import CONFIG, PROFILE, TEAM, key, require, rpc, team
from sync_models import SETTINGS


def reference(row):
    raw = json.dumps([row['key'], row['sessionId']], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(raw.encode()).hexdigest()


def choice(dbfile, ref):
    if not dbfile.exists():
        return 'codex'
    require(dbfile.is_file() and not dbfile.is_symlink(), 'Invalid Office database')
    db = sqlite3.connect(dbfile.as_uri()+'?mode=ro', uri=True)
    try:
        if not db.execute("select 1 from sqlite_master where type='table' and name='workers'").fetchone():
            return 'codex'
        row = db.execute('select backend from workers where ref=?', (ref,)).fetchone()
        value = row[0] if row else 'codex'
        require(value in ('codex', 'cursor'), 'Unknown worker')
        return value
    finally:
        db.close()


def current(agent):
    cfg = json.loads(CONFIG.read_bytes())
    plugin = cfg['plugins']['entries']['hub-office']
    office = plugin['config']
    target = key(agent)
    require(plugin['enabled'] and target in office['sessions'] and target in office.get('workers', [])
            and office['team'] == TEAM, 'Unbound worker')
    rows = rpc('workboard.sessionsBoard.read', {'boardId': TEAM})['sessions']
    match = [s for s in rows if s['key'] == target and not s.get('archived')]
    require(len(match) == 1 and match[0]['agentId'] == agent and match[0].get('sessionId'), 'Session unavailable')
    defaults = cfg['agents']['defaults']
    entry = cfg['agents']['entries'][agent]
    model = defaults['model']
    require(entry.get('newSessionPermissionMode') == 'read-only' and 'model' not in entry and
            not model.get('fallbacks') and defaults['models'][model['primary']]['agentRuntime']['id'] == 'codex'
            and cfg['plugins']['entries']['codex']['config']['appServer']['sandbox'] == 'read-only',
            'Review role model and sandbox settings')
    ref = reference(match[0])
    return choice(PROFILE/'hub-office.sqlite', ref), ref


def cursor_command():
    require(SETTINGS.is_file() and not SETTINGS.is_symlink() and not SETTINGS.stat().st_mode & 0o077,
            'Expected private server settings')
    host = json.loads(SETTINGS.read_bytes())['host']
    require(re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*', host), 'Invalid host')
    # Trust only an empty, freshly-created directory. Never trust the training repo implicitly.
    command = """set -eu
umask 077
unset CURSOR_API_KEY OPENAI_API_KEY
d=$(mktemp -d)
trap 'rmdir "$d" 2>/dev/null || true' EXIT
cd "$d"
test -z "$(ls -A)"
timeout 150 ~/.local/bin/cursor-agent --workspace "$d" --trust --mode ask --sandbox enabled --print --output-format text"""
    return ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ForwardAgent=no',
            '-o', 'ClearAllForwardings=yes', '-o', 'ForwardX11=no', '-o', 'ConnectTimeout=8', host, command]


def dispatch(agent, approved, prompt):
    backend, ref = current(agent)
    require(approved == backend, 'Worker changed. Review Office before confirming.')
    require(0 < len(prompt.strip()) <= 8000, 'Provide a non-empty brief of at most 8000 characters')
    env = {k:v for k,v in os.environ.items() if k not in ('OPENAI_API_KEY','CODEX_API_KEY','CURSOR_API_KEY')}
    if backend == 'cursor':
        cmd = cursor_command()
        role = team()[agent]
        prompt = f"只读建议，禁止调用工具。角色为{role['name']}。{role['mission']}\n只根据以下简报回答，缺证据请列明。\n{prompt}"
    else:
        status = subprocess.run(['codex','login','status'],capture_output=True,text=True,env=env,timeout=12)
        require(status.returncode == 0 and 'ChatGPT' in status.stdout+status.stderr,'Check ChatGPT login')
        cmd = [Path.home()/'.local/bin/openclaw','--profile','agenthub','agent','--agent',agent,
               '--session-key',key(agent),'--message-file','-','--timeout','150']
    require(current(agent) == (backend,ref),'Session or backend changed')
    subprocess.run(cmd,input=prompt,text=True,env=env,timeout=180,check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('agent', choices=team())
    parser.add_argument('--confirm', choices=('codex','cursor'), help='Run using the selected backend and stdin')
    args = parser.parse_args()
    if args.confirm:
        dispatch(args.agent,args.confirm,sys.stdin.read(8001))
    else:
        print(args.agent,current(args.agent)[0],'仅检查，未运行')
