"""Read-only checks of the dedicated AgentHub daemon. Never print the login URL."""
import json
import subprocess
import sys
from pathlib import Path

CLI = Path.home() / '.local/bin/agenthub-ts'


def read(*args):
    return json.loads(subprocess.check_output([CLI, *args], timeout=12))


def check(status, prefs, serve):
    if status['TUN'] or not prefs.get('ShieldsUp'):
        raise ValueError('预检阶段应使用用户态网络并保持入站关闭')
    if (prefs.get('Hostname') != 'agenthub' or prefs.get('CorpDNS')
            or prefs.get('RouteAll') or prefs.get('AdvertiseRoutes')
            or prefs.get('ExitNodeID') or prefs.get('RunSSH')):
        raise ValueError('节点设置偏离专用主机基线')
    if serve:
        raise ValueError('此节点已有转发规则，先核对，勿覆盖')
    return status['BackendState']


if __name__ == '__main__':
    state = check(read('status', '--json'), read('debug', 'prefs'), read('serve', 'status', '--json'))
    print('agenthub:', state, '用户态、禁止入站、无转发规则')
    sys.exit(0 if state == 'Running' else 2)
