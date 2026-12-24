"""Verify native Funnel on the one configured host. Do not send gateway credentials."""
import argparse
import base64
import http.client
import ipaddress
import json
from pathlib import Path
import re
import secrets
import socket
import ssl

from tailscale_policy import main as policy, query
from tailscale_serve import require

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = Path.home() / '.config/agenthub-funnel'


def check_config(config, routes, name):
    g = config['gateway']
    provider, auth = json.loads((ROOT / 'templates/tailscale-funnel-auth.batch.json').read_text())
    require(config['secrets']['providers']['agenthub'] == provider['value']
            and g['auth'] == auth['value'], 'Check the password reference and rate limits')
    require(g['bind'] == 'loopback' and g['tailscale']['mode'] == 'funnel'
            and not any(g.get('controlUi', {}).get(flag) for flag in (
                'dangerouslyDisableDeviceAuth', 'allowInsecureAuth',
                'dangerouslyAllowHostHeaderOriginFallback')), 'Check device auth and loopback')
    require(set(routes) == {'Foreground'} and len(routes['Foreground']) == 1,
            'Expected just one managed foreground route')
    route = next(iter(routes['Foreground'].values()))
    host = name + ':443'
    require(route.get('AllowFunnel') == {host: True}
            and route.get('TCP') == {'443': {'HTTPS': True}}
            and set(route['Web']) == {host}, 'Expected public HTTPS only on port 443')
    handlers = route['Web'][host]['Handlers']
    require(set(handlers) == {'/'} and re.fullmatch(r'http://127\.0\.0\.1:\d+', handlers['/']['Proxy']),
            'Expected a loopback proxy')


def public_check(name, address, upgrade):
    # Dial the public relay through the regular OS network. Keep TLS SNI and
    # hostname verification even when testing with a fresh public DNS answer.
    with socket.create_connection((address, 443), timeout=20) as raw:
        with ssl.create_default_context().wrap_socket(raw, server_hostname=name) as tls:
            req = http.client.HTTPConnection(name)
            req.sock = tls
            headers = {'Connection': 'close'}
            if upgrade:
                headers.update({'Origin': 'https://' + name, 'Connection': 'Upgrade',
                                'Upgrade': 'websocket', 'Sec-WebSocket-Version': '13',
                                'Sec-WebSocket-Key': base64.b64encode(secrets.token_bytes(16)).decode()})
            req.request('GET', '/', headers=headers)
            with req.getresponse() as resp:
                if upgrade:
                    require(resp.status == 101 and resp.getheader('Upgrade', '').lower() == 'websocket',
                            'WebSocket upgrade failed')
                    print('WSS 101')
                else:
                    require(resp.status == 200 and b'data-openclaw-control-ui' in resp.read(),
                            'Unexpected Control UI response')
                    print('HTTPS 200 Control UI')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--relay-ip', type=ipaddress.ip_address,
                        help='One current public DNS answer for this hostname, never a stored IP')
    args = parser.parse_args()
    policy()
    status = query('status', '--json')
    host = status['Self']['DNSName'].rstrip('.')
    require(host.endswith('.ts.net'), 'Expected a Tailscale hostname')
    config = json.loads((Path.home() / '.openclaw-agenthub/openclaw.json').read_text())
    check_config(config, query('funnel', 'status', '--json'), host)
    password = PRIVATE / 'password'
    require(not password.is_symlink() and password.is_file()
            and password.stat().st_mode & 0o077 == 0, 'Password file permissions')
    print('Funnel: only HTTPS 443, password reference, device checks and rate limits')
    if args.relay_ip:
        require(args.relay_ip.is_global, 'Expected a public relay address')
        print('Using supplied DNS answer. System resolver not tested.')
    address = str(args.relay_ip) if args.relay_ip else host
    for upgrade in (False, True):
        public_check(host, address, upgrade)


if __name__ == '__main__':
    try:
        main()
    except (OSError, http.client.HTTPException) as err:
        raise SystemExit(f'Public endpoint check failed: {err}') from None
