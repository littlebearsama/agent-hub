"""Install or roll back the read-only office on a single-owner dual-login AgentHub."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from office_ui import build, REVISION
from workboard import TASKS, TEAM, cli, rpc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'checks'))
from google_sso import check_local_return, check_portal
from office_routes import CHAT, OFFICE, office_routes

HOME = Path.home()
PROFILE = HOME / '.openclaw-agenthub'
PORTAL = HOME / '.config/agenthub-portal'
PLUGIN = PROFILE / 'extensions/hub-office'
SOURCE = ROOT / 'templates/hub-office'
BACKUPS = HOME / '.local/state/agenthub-office'
CONFIG = PROFILE / 'openclaw.json'
CADDY = PORTAL / 'Caddyfile'
AUTH = PORTAL / 'configuration.yml'
GATEWAY = 'openclaw-gateway-agenthub.service'


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        file.write(data)
    os.replace(file.name, path)


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2)+'\n').encode()


def restart(*units):
    subprocess.run(['systemctl', '--user', 'restart', *units], check=True, timeout=100)


def ready():
    for _ in range(100):
        try:
            with urlopen('http://127.0.0.1:47357/readyz', timeout=2) as r:
                if r.status == 200:
                    return
        except OSError:
            time.sleep(.5)
    raise RuntimeError('Gateway not ready')


def toggle_retry(backup, enable):
    require(backup.resolve().parent == BACKUPS.resolve(), 'Unknown backup')
    stock = (backup / 'openclaw.json.installed').read_bytes()
    config = json.loads(stock)
    gateway = config['gateway']
    require(gateway['auth']['mode'] == 'trusted-proxy' and 'root' not in gateway['controlUi']
            and config['plugins']['entries']['hub-office']['enabled'], 'Unexpected UI configuration')
    ui = BACKUPS / ('ui-' + backup.name)
    gateway['controlUi']['root'] = str(ui)
    custom = encode(config)
    before, after = (stock, custom) if enable else (custom, stock)
    require(CONFIG.read_bytes() == before, 'Configuration changed. Review before switching UI.')
    if enable:
        source = (HOME / '.local/bin/openclaw').resolve().parent / 'lib/node_modules/openclaw/dist/control-ui'
        if not ui.exists():
            build(source, ui)
        require((ui / 'assets' / REVISION).is_file(), 'UI copy incomplete')
        (backup / 'openclaw.json.retry').write_bytes(custom)
    try:
        replace(CONFIG, after)
        cli('config', 'validate', read_json=False)
        restart(GATEWAY)
        ready()
        with urlopen('http://127.0.0.1:47357/', timeout=5) as response:
            require((REVISION.encode() in response.read()) == enable, 'Unexpected active UI')
    except BaseException:
        replace(CONFIG, before)
        restart(GATEWAY)
        ready()
        raise
    print('Using', 'one-retry Control UI' if enable else 'stock Control UI')


def restore(backup):
    require(backup.resolve().parent == BACKUPS.resolve(), 'Unknown backup')
    for path in (CONFIG, CADDY, AUTH):
        require((backup / path.name).is_file(), 'Incomplete backup')
        known = [backup / path.name, backup / (path.name+'.installed')]
        if path == CONFIG and (backup / 'openclaw.json.retry').exists():
            known.append(backup / 'openclaw.json.retry')
        require(path.read_bytes() in [file.read_bytes() for file in known],
                'Configuration changed since installation. Review '+path.name+' before restoring.')
    for path in (CADDY, AUTH, CONFIG):
        replace(path, (backup / path.name).read_bytes())
    if PLUGIN.exists():
        shutil.move(PLUGIN, backup / 'removed-plugin')
    restart('agenthub-authelia', 'agenthub-caddy', GATEWAY)
    ready()
    print('Restored previous login routes and Gateway configuration')


def install(keys, apply):
    require(not PLUGIN.exists() and not PLUGIN.is_symlink(), 'Office plugin path already in use')
    config = json.loads(CONFIG.read_bytes())
    portal = json.loads(AUTH.read_bytes())
    gateway = config['gateway']
    origin = gateway['publicOrigin']
    host = origin.removeprefix('https://')
    users = (HOME / '.config/agenthub-google/emails').read_text().splitlines()
    require(len(users) == 1 and gateway['auth']['mode'] == 'trusted-proxy'
            and set(gateway['auth']['trustedProxy']['allowUsers']) == {users[0], 'agenthub-local'}
            and gateway['bind'] == 'loopback', 'Requires a single-owner dual login')
    require(check_portal(host) == CHAT, 'Expected chat landing')
    require(keys and all(key.startswith('agent:') for key in keys), 'Specify authorized session keys')
    available = rpc('workboard.sessionsBoard.read', {'boardId': TEAM})['sessions']
    require(set(keys) <= {row['key'] for row in available if not row.get('archived')},
            'A selected session is unavailable')
    cards = rpc('workboard.cards.list', {'boardId': TASKS})['cards']
    require(all(c.get('metadata',{}).get('automation',{}).get('boardId') == TASKS for c in cards),
            'Check project card bindings')
    plugins = config['plugins']
    require('hub-office' not in plugins['entries'], 'Office already configured')
    plugins.setdefault('load', {}).setdefault('paths', []).append(str(PLUGIN))
    if plugins.get('allow') and 'hub-office' not in plugins['allow']:
        plugins['allow'].append('hub-office')
    plugins['entries']['hub-office'] = {'enabled': True, 'config': {
        'cards': TASKS, 'team': TEAM, 'sessions': sorted(set(keys))}}
    portal['session']['cookies'][0]['default_redirection_url'] = origin + OFFICE
    plan = {CONFIG: encode(config), AUTH: encode(portal), CADDY: office_routes(CADDY.read_text()).encode()}
    subprocess.run([sys.executable, ROOT / 'checks/office_routes_test.py'], check=True)
    print('Eligible sessions', len(set(keys)), 'project cards', len(cards), flush=True)
    if not apply:
        return
    BACKUPS.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = Path(tempfile.mkdtemp(prefix='before-', dir=BACKUPS))
    for path, data in plan.items():
        (backup / path.name).write_bytes(path.read_bytes())
        (backup / (path.name+'.installed')).write_bytes(data)
    print('Rollback directory', backup, flush=True)
    try:
        shutil.copytree(SOURCE, PLUGIN)
        PLUGIN.chmod(0o700)
        replace(CONFIG, plan[CONFIG])
        cli('config', 'validate', read_json=False)
        restart(GATEWAY)
        ready()
        report = cli('plugins', 'inspect', 'hub-office', '--runtime')
        require('hub-office.snapshot' in json.dumps(report), 'Office RPC not registered')
        print('Gateway ready and Office registered', flush=True)
        for path in (AUTH, CADDY):
            replace(path, plan[path])
        restart('agenthub-authelia', 'agenthub-caddy')
        for _ in range(25):
            try:
                require(check_portal(host) == OFFICE, 'Office shortcut')
                check_local_return(host, 47444, OFFICE)
                print('Office landing active. Both routes still use trusted proxy authentication.')
                return
            except (OSError, RuntimeError, SystemExit):
                time.sleep(.4)
        raise RuntimeError('Login routes not ready')
    except BaseException:
        restore(backup)
        raise


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true')
    mode.add_argument('--rollback', type=Path)
    mode.add_argument('--enable-retry', type=Path)
    mode.add_argument('--disable-retry', type=Path)
    parser.add_argument('--session', action='append', help='Exact approved session key. Repeat for each session.')
    args = parser.parse_args()
    if args.enable_retry or args.disable_retry:
        toggle_retry(args.enable_retry or args.disable_retry, bool(args.enable_retry))
    elif args.rollback:
        restore(args.rollback)
    else:
        install(args.session, args.apply)
