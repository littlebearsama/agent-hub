"""Local Serve smoke test via the dedicated Tailscale daemon, without credentials."""
import base64
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess

from tailscale_policy import CLI, main as check_policy, query


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def request(name, ip, upgrade=False):
    # The userspace node has no kernel interface. Use its own dialer and verify TLS.
    local, remote = socket.socketpair()
    with local, remote, subprocess.Popen([CLI, 'nc', ip, '443'], stdin=remote, stdout=remote) as proc:
        remote.close()
        local.settimeout(25)
        try:
            with ssl.create_default_context().wrap_socket(local, server_hostname=name) as tls:
                version = tls.version()
                req = http.client.HTTPConnection(name)
                req.sock = tls
                headers = {'Connection': 'close'}
                if upgrade:
                    headers = {
                        'Origin': 'https://' + name,
                        'Connection': 'Upgrade',
                        'Upgrade': 'websocket',
                        'Sec-WebSocket-Version': '13',
                        'Sec-WebSocket-Key': base64.b64encode(os.urandom(16)).decode(),
                    }
                req.request('GET', '/', headers=headers)
                with req.getresponse() as resp:
                    if upgrade:
                        require(resp.status == 101 and resp.getheader('Upgrade', '').lower() == 'websocket',
                                f'WebSocket upgrade failed: {resp.status}')
                        print('WSS 101')
                    else:
                        require(resp.status == 200 and b'data-openclaw-control-ui' in resp.read(),
                                f'Control UI failed: {resp.status}')
                        print(version, 'HTTPS 200 Control UI')
        finally:
            if proc.poll() is None:
                proc.terminate()


def main():
    check_policy()
    status = query('status', '--json')
    name = status['Self']['DNSName'].rstrip('.')
    cfg = json.loads((Path.home() / '.openclaw-agenthub/openclaw.json').read_text())['gateway']
    auth = cfg['auth']
    require(cfg['bind'] == 'loopback' and auth['mode'] in ('token', 'password') and auth.get(auth['mode'])
            and cfg['auth']['allowTailscale'] is False and cfg['tailscale']['mode'] == 'serve',
            'Expected authenticated loopback and managed Serve')
    serve = query('serve', 'status', '--json')
    require(set(serve) == {'Foreground'}, 'Unexpected background route')
    targets = []
    for route in serve['Foreground'].values():
        require(not route.get('AllowFunnel'), 'Unexpected Funnel')
        if route.get('TCP', {}).get('443', {}).get('HTTPS'):
            targets.append(route['Web'][name + ':443']['Handlers']['/']['Proxy'])
    require(len(targets) == 1 and re.fullmatch(r'http://127\.0\.0\.1:\d+', targets[0]),
            'Expected exactly one private loopback proxy on 443')
    ip = next(addr for addr in status['TailscaleIPs'] if ':' not in addr)
    request(name, ip)
    request(name, ip, upgrade=True)
    print('主机自测通过。跨设备配对与审批需另行验证。')


if __name__ == '__main__':
    main()
