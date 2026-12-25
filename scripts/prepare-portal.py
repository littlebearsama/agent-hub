"""Prepare an isolated local login beside the existing single-user Google proxy."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile

HOME = Path.home()
ROOT = Path(__file__).resolve().parents[1]
PORTAL = ROOT / 'templates/portal'
DEST = HOME / '.config/agenthub-portal'
BIN = HOME / '.local/opt/agenthub'
AUTHELIA = BIN / 'authelia-4.39.28'


def prepare(base, host):
    # Authelia reads JSON as YAML. Use relative paths under its private working directory.
    def write(name, payload):
        (base / name).write_text(json.dumps(payload, indent=2) + '\n')

    output = subprocess.check_output([AUTHELIA, 'crypto', 'hash', 'generate', 'argon2',
                                      '--random', '--random.length', '32'], text=True)
    data = dict(line.split(': ', 1) for line in output.splitlines() if ': ' in line)
    if not data['Digest'].startswith('$argon2id$') or len(data['Random Password']) != 32:
        raise SystemExit('Unexpected password generator output')
    (base / 'password').write_text(data['Random Password'] + '\n')
    write('users.yml', {'users': {'agenthub': {
        'displayname': 'AgentHub', 'password': data['Digest'],
        'email': 'agenthub@localhost.invalid', 'groups': ['operators']}}})
    origin = 'https://' + host
    write('configuration.yml', {
        'theme': 'light',
        'server': {'address': 'tcp://127.0.0.1:47445/authelia'},
        'log': {'level': 'warn'},
        'identity_validation': {'reset_password': {'jwt_secret': secrets.token_hex(48)}},
        'authentication_backend': {'file': {'path': './users.yml'},
                                   'password_reset': {'disable': True}},
        'totp': {'issuer': 'AgentHub'},
        'webauthn': {'disable': True},
        'access_control': {'default_policy': 'deny', 'rules': [
            {'domain': host, 'subject': ['user:agenthub'], 'policy': 'two_factor'}]},
        'session': {'secret': secrets.token_hex(48), 'name': 'ah_authelia',
                    'inactivity': '30m', 'expiration': '1h', 'remember_me': -1,
                    'cookies': [{'domain': host, 'authelia_url': origin + '/authelia',
                                 'default_redirection_url': origin + '/chat/main'}]},
        'regulation': {'modes': ['user', 'ip'], 'max_retries': 5,
                       'find_time': '2m', 'ban_time': '10m'},
        'storage': {'encryption_key': secrets.token_hex(48), 'local': {'path': './db.sqlite3'}},
        'notifier': {'filesystem': {'filename': './notifications.txt'}},
    })
    subprocess.run([AUTHELIA, 'config', 'validate', '-c', 'configuration.yml'], cwd=base, check=True)
    subprocess.run([AUTHELIA, 'storage', 'migrate', 'up', '-c', 'configuration.yml'],
                   cwd=base, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([AUTHELIA, 'storage', 'user', 'totp', 'generate', 'agenthub',
                    '--issuer', 'AgentHub', '-c', 'configuration.yml', '--path', 'enroll.png'],
                   cwd=base, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not (base / 'enroll.png').is_file():
        raise SystemExit('Could not create private TOTP enrollment image')
    (base / 'www').mkdir()
    for name in ('index.html', 'login-nav.js', 'login-nav.css'):
        shutil.copyfile(PORTAL / name, base / 'www' / name)
    shutil.copyfile(PORTAL / 'Caddyfile', base / 'Caddyfile')
    env = dict(HUB_HOST=host, HUB_WEB=str(DEST / 'www'))
    (base / 'portal.env').write_text(''.join(f'{k}={v}\n' for k, v in env.items()))
    subprocess.run([BIN / 'caddy-2.11.9', 'validate', '--config', 'Caddyfile',
                    '--adapter', 'caddyfile'], cwd=base, env={**os.environ, **env}, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    os.umask(0o077)
    if DEST.exists() or DEST.is_symlink():
        raise SystemExit('Preserving existing portal and credentials')
    cfg = json.loads((HOME / '.openclaw-agenthub/openclaw.json').read_bytes())['gateway']
    google = (HOME / '.config/agenthub-google/emails').read_text().splitlines()
    auth = cfg['auth']
    host = cfg['publicOrigin'].removeprefix('https://')
    if (not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.ts\.net', host) or len(google) != 1
            or auth['mode'] != 'trusted-proxy' or auth['trustedProxy']['allowUsers'] != google
            or auth['trustedProxy']['userHeader'] != 'x-forwarded-email'
            or auth.get('identityScopes', {}) not in ({}, {google[0]: ['operator.admin']})):
        raise SystemExit('Check Google configuration and account grants first')
    with tempfile.TemporaryDirectory(dir=DEST.parent) as tmp:
        base = Path(tmp) / 'portal'
        base.mkdir()
        prepare(base, host)
        for name, allowed in [('enable', google + ['agenthub-local']), ('rollback', google)]:
            batch = base / (name + '.json')
            batch.write_text(json.dumps([dict(path='gateway.auth.trustedProxy.allowUsers',
                                              value=allowed)]) + '\n')
        subprocess.run(['openclaw', '--profile', 'agenthub', 'config', 'set', '--batch-file',
                        str(base / 'enable.json'), '--dry-run'], check=True)
        base.rename(DEST)
    print('Private portal staged. No route or gateway changes.')


if __name__ == '__main__':
    main()
