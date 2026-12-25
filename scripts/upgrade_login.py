"""Upgrade only the stock P2.2 Office sign-in routes and public assets."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import time

from office import BACKUPS, PORTAL, ROOT, replace, require, restart
from google_sso import check_local_return, check_portal
from tailscale_policy import query
from office_routes import OFFICE, office_routes

SOURCE = ROOT/'templates/portal'
FILES = ('www/login-nav.js', 'www/login-nav.css', 'www/index.html', 'Caddyfile')
PREVIOUS = {
    'www/index.html':'b33f2ad91c73cad3d5ff747d29e85d4f382bc4f47d7158827530343d3cf9c1e8',
    'Caddyfile':'a5631c32d2b048357d1db8693ba63862d649f642f5bcd4f3304f2a407f128bf9',
}


CHOOSER = {
    'Caddyfile':'07c740a04d8dcd42ec77a8557bcac0036f55d9efec95d6ead51de7e0a41dd8e0',
    'www/index.html':'6ded067f9706c57b4583410d1c62884d003e7e5ebd92779c71b7ff5825682ee9',
    'www/login-nav.css':'8154e2b9fac95299a73900522fa9f55220797b59489cd31e12ecd61f6a70e928',
    'www/login-nav.js':'c77b3636f5d99519fe20912a572d5c4d87b4b00ef26ffa97f04c315938e974e6',
}


def read():
    require(not PORTAL.is_symlink() and not (PORTAL/'www').is_symlink(), 'Review portal directory')
    out = {}
    for name in FILES:
        path = PORTAL/name
        require(not path.is_symlink(), 'Review portal assets')
        out[name] = path.read_bytes() if path.exists() else None
    return out


def original(data):
    return {n:hashlib.sha256(v).hexdigest() for n,v in data.items() if v is not None} in (PREVIOUS, CHOOSER)


def proposed():
    return {n:office_routes((SOURCE/n).read_text()).encode() if n=='Caddyfile'
            else (SOURCE/Path(n).name).read_bytes() for n in FILES}


def install(data, host):
    for name, content in data.items():
        if content is None:
            (PORTAL/name).unlink(missing_ok=True)
        else:
            replace(PORTAL/name, content)
    restart('agenthub-caddy')
    for _ in range(50):
        try:
            check_local_return(host, 47444, OFFICE)
            # The foreground Funnel service restarts with Caddy.
            routes = query('funnel', 'status', '--json').get('Foreground', {})
            if len(routes) == 1:
                web = next(iter(routes.values())).get('Web', {})
                if web.get(host+':443', {}).get('Handlers', {}).get('/', {}).get('Proxy') == 'http://127.0.0.1:47444':
                    return
            time.sleep(.3)
        except OSError:
            time.sleep(.2)
    raise RuntimeError('Login proxy unavailable')


def upgrade(apply, rollback):
    env = dict(line.split('=',1) for line in (PORTAL/'portal.env').read_text().splitlines())
    current = read()
    changes = proposed()
    if rollback:
        require(rollback.resolve().parent == BACKUPS.resolve() and rollback.name.startswith('login-')
                and current == changes, 'Check for later edits before rollback')
        changes = {n:(rollback/Path(n).name).read_bytes() if (rollback/Path(n).name).is_file() else None
                   for n in FILES}
        require(original(changes), 'Unexpected backup')
    else:
        if current == changes:
            require(check_portal(env['HUB_HOST']) == OFFICE, 'Unexpected Office landing')
            print('Login chooser already installed')
            return
        require(original(current), 'Review customized portal before changing routes')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'Caddyfile'
        path.write_bytes(changes['Caddyfile'])
        subprocess.run([Path.home()/'.local/opt/agenthub/caddy-2.11.9','validate','--config',path],
                       env={**os.environ, **env}, check=True)
    if not apply:
        return
    if not rollback:
        folder = Path(tempfile.mkdtemp(dir=BACKUPS,prefix='login-'))
        for name, content in current.items():
            if content is not None:
                (folder/Path(name).name).write_bytes(content)
        print('Rollback directory',folder,flush=True)
    require(read()==current, 'Portal changed during validation')
    try:
        install(changes, env['HUB_HOST'])
        if not rollback:
            require(check_portal(env['HUB_HOST']) == OFFICE, 'Unexpected Office landing')
    except BaseException:
        install(current, env['HUB_HOST'])
        raise


if __name__=='__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--rollback', type=Path)
    args = parser.parse_args()
    upgrade(args.apply, args.rollback)
