"""Provision AgentHub's native Workboard views without creating tasks or dispatching."""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

TASKS = 'agenthub-tasks'
TEAM = 'agenthub-team'
SESSION = {'sessionKey': 'agent:main:main'}
BOARDS = [
    {'id': TASKS, 'name': 'AgentHub · 任务管理', 'kind': 'cards'},
    {'id': TEAM, 'name': 'AgentHub · 协作会话', 'kind': 'sessions',
     'scope': {'titleContains': 'AgentHub', 'includeSubagents': True,
               'includeArchived': False, 'maxAgeHours': 720}},
]
CONTENT = {'kind': 'plugin', 'pluginKind': 'workboard:board', 'props': {'boardId': TASKS}}


def cli(*args, read_json=True):
    binary = Path.home() / '.local/bin/openclaw'
    cmd = [str(binary) if binary.is_file() else shutil.which('openclaw') or 'openclaw',
           '--profile', 'agenthub', *args]
    if read_json:
        cmd.append('--json')
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
    if result.returncode:
        raise RuntimeError('OpenClaw 命令失败，请核对本机 agenthub 网关与权限 ' + ' '.join(args[:3]))
    if read_json:
        return json.loads(result.stdout)


def rpc(method, params=None):
    return cli('gateway', 'call', method, '--params', json.dumps(params or {}))


def setup(apply=False):
    plugin = cli('plugins', 'inspect', 'workboard')['plugin']
    if plugin['origin'] != 'bundled':
        raise RuntimeError('仅支持 OpenClaw 随附的 Workboard')
    if not plugin['enabled']:
        if not apply:
            raise RuntimeError('Workboard 未启用')
        cli('plugins', 'enable', 'workboard', read_json=False)
        cli('config', 'validate', read_json=False)
    for attempt in range(5):
        try:
            boards = {b['id']: b for b in rpc('workboard.boards.list')['boards']}
            break
        except RuntimeError:
            if not apply or attempt == 4:
                raise
            time.sleep(2)
    missing = []
    for spec in BOARDS:
        existing = boards.get(spec['id'])
        if existing is None:
            missing.append(spec)
        elif (existing.get('kind', 'cards') != spec['kind']
              or existing['name'] != spec['name']
              or ('scope' in spec and existing['sessions']['scope'] != spec['scope'])):
            raise RuntimeError('保留已有同名看板，请人工核对 ' + spec['id'])
    widgets = rpc('board.get', SESSION)['widgets']
    widget = next((w for w in widgets if w['name'] == TASKS), None)
    if widget and (widget.get('pluginKind') != CONTENT['pluginKind']
                   or widget.get('props') != CONTENT['props']):
        raise RuntimeError('保留已有同名仪表盘组件，请先核对')
    if not apply and (missing or not widget):
        raise RuntimeError('原生看板或组件尚未创建，可使用 --apply')
    for spec in missing:
        rpc('workboard.boards.upsert', spec)
    if not widget:
        rpc('board.widget.put', {**SESSION, 'name': TASKS, 'title': BOARDS[0]['name'],
                                 'content': CONTENT, 'placement': {'size': 'full', 'tabId': 'main'}})
        saved = rpc('board.get', SESSION)['widgets']
        if not any(w['name'] == TASKS and w.get('props') == CONTENT['props'] for w in saved):
            raise RuntimeError('组件写入后未找到')
    cards = rpc('workboard.cards.list', {'boardId': TASKS})['cards']
    sessions = rpc('workboard.sessionsBoard.read', {'boardId': TEAM})['sessions']
    print(f'任务卡 {len(cards)}，匹配会话 {len(sessions)}（本次返回）。主会话任务组件已配置。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='启用内置插件并补齐缺少的原生看板')
    try:
        setup(parser.parse_args().apply)
    except (OSError, RuntimeError, KeyError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
