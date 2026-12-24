"""Stage private Google sign-in files from one Web client. Never start or publish."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
from tempfile import TemporaryDirectory

HOME = Path.home()
DEST = HOME / '.config/agenthub-google'
SCOPES = ['operator.read', 'operator.write', 'operator.approvals', 'operator.questions']


def gateway_batch(origin, owner, *, session_admin=False):
    proxy = dict(userHeader='x-forwarded-email', allowLoopback=True, allowUsers=[owner],
                 requiredHeaders=['x-forwarded-proto', 'x-forwarded-for'],
                 deviceAutoApprove=dict(enabled=True, scopes=SCOPES))
    # Setting gateway.auth.mode separately removes the CLI password reference.
    template = Path(__file__).resolve().parents[1] / 'templates/tailscale-funnel-auth.batch.json'
    auth = json.loads(template.read_text())[1]['value']
    auth.update(mode='trusted-proxy', trustedProxy=proxy)
    if session_admin:
        auth['identityScopes'] = {owner: ['operator.admin']}
    values = {
        'gateway.tailscale.mode': 'off',
        'gateway.publicOrigin': origin,
        'gateway.controlUi.allowedOrigins': [origin, 'http://127.0.0.1:47357',
                                             'http://localhost:47357', 'http://[::1]:47357'],
        'gateway.trustedProxies': ['127.0.0.1'],
        'gateway.auth': auth,
    }
    return [{'path': k, 'value': v} for k, v in values.items()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('client', type=Path)
    parser.add_argument('--email', required=True, help='One verified primary Google email')
    parser.add_argument('--session-admin', action='store_true',
                        help='Grant administrator access to the single verified Google identity on connect')
    args = parser.parse_args()
    os.umask(0o077)
    if DEST.exists() or DEST.is_symlink():
        raise SystemExit('Preserving existing configuration')
    if (args.client.is_symlink() or not args.client.is_file()
            or args.client.stat().st_uid != os.getuid() or args.client.stat().st_mode & 0o077):
        raise SystemExit('Expected a private Web client JSON file (chmod 600)')
    owner = args.email.lower()
    if not re.fullmatch(r'[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]{2,}', owner):
        raise SystemExit('Expected a single email address')
    status = json.loads(subprocess.check_output([HOME / '.local/bin/agenthub-ts', 'status', '--json']))
    host = status['Self']['DNSName'].rstrip('.')
    if not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.ts\.net', host) or not status['Self']['Online']:
        raise SystemExit('Expected one online Tailscale host')
    origin = 'https://' + host
    callback = origin + '/oauth2/callback'
    client = json.loads(args.client.read_bytes()).get('web', {})
    if (client.get('redirect_uris') != [callback] or client.get('javascript_origins')
            or not re.fullmatch(r'[a-zA-Z0-9_-]+\.apps\.googleusercontent\.com', client.get('client_id', ''))
            or not re.fullmatch(r'[a-zA-Z0-9_-]{16,}', client.get('client_secret', ''))):
        raise SystemExit('Expected a dedicated Google Web client with this host as its only callback')
    with TemporaryDirectory(dir=DEST.parent) as folder:
        base = Path(folder) / 'staging'
        base.mkdir()
        batch = base / 'gateway.batch.json'
        operations = gateway_batch(origin, owner, session_admin=args.session_admin)
        batch.write_text(json.dumps(operations, indent=2) + '\n')
        subprocess.run(['openclaw', '--profile', 'agenthub', 'config', 'set',
                        '--batch-file', str(batch), '--dry-run'], check=True)
        (base / 'client.env').write_text(
            f"OAUTH2_PROXY_CLIENT_ID={client['client_id']}\nOAUTH2_PROXY_REDIRECT_URL={callback}\n")
        (base / 'emails').write_text(owner + '\n')
        (base / 'client-secret').write_text(client['client_secret'])
        (base / 'cookie-secret').write_bytes(secrets.token_bytes(32))
        base.rename(DEST)
    print('Private configuration ready. Gateway and Funnel unchanged.')


if __name__ == '__main__':
    main()
