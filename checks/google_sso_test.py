"""Check the installed proxy with an isolated callback, no real credentials or sign-in."""
from http.client import HTTPConnection
import os
from pathlib import Path
import secrets
import shlex
import socket
import subprocess
import tempfile
import time
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
EXE = Path.home() / '.local/opt/agenthub/oauth2-proxy-7.15.6'
HOST = 'hub.example.com'
CALLBACK = 'https://' + HOST + '/oauth2/callback'


def command(folder, port):
    unit = (ROOT / 'templates/agenthub-google.service').read_text()
    line = unit.replace('\\\n', ' ').split('ExecStart=', 1)[1].splitlines()[0]
    args = shlex.split(line.replace('%h/.config/agenthub-google', str(folder)))
    assert Path(args[0]).name == EXE.name
    return [str(EXE)] + [arg.replace(':47443', ':' + str(port)).replace(
        'http://127.0.0.1:47357', 'static://200') for arg in args[1:]]


def test():
    with tempfile.TemporaryDirectory() as d, socket.socket() as sock:
        base = Path(d)
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        sock.close()
        (base / 'client-secret').write_text('fixture')
        (base / 'cookie-secret').write_bytes(secrets.token_bytes(32))
        (base / 'emails').write_text('owner@example.com\n')
        env = {k: v for k, v in os.environ.items() if not k.startswith('OAUTH2_PROXY_')}
        env.update(OAUTH2_PROXY_REDIRECT_URL=CALLBACK,
                   OAUTH2_PROXY_CLIENT_ID='fixture.apps.googleusercontent.com')
        args = command(base, port)
        subprocess.run(args + ['--config-test'], check=True, env=env)
        def get(path):
            conn = HTTPConnection('127.0.0.1', port, timeout=4)
            try:
                conn.request('GET', path, headers={'Host': HOST, 'X-Forwarded-Proto': 'https'})
                response = conn.getresponse()
                return response.status, response.headers, response.read()
            finally:
                conn.close()
        with subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL) as proc:
            try:
                for _ in range(75):
                    if proc.poll() is not None:
                        raise RuntimeError('Proxy stopped')
                    try:
                        if get('/ready')[0] == 200:
                            break
                    except OSError:
                        pass
                    time.sleep(0.2)
                else:
                    raise RuntimeError('OIDC discovery or proxy startup failed')
                for path in ('/', '/chat', '/oauth2/auth'):
                    code, _, _ = get(path)
                    assert code in (302, 401, 403), (path, code)
                status, headers, _ = get('/oauth2/start?rd=%2F')
                auth = urlsplit(headers.get('Location', ''))
                q = parse_qs(auth.query)
                assert status == 302 and auth.hostname == 'accounts.google.com'
                assert q['redirect_uri'] == [CALLBACK]
                assert set(q['scope'][0].split()) == {'openid', 'email'}
                assert q['code_challenge_method'] == ['S256'] and q['state'] and q['nonce']
                cookie = headers.get('Set-Cookie', '').lower()
                assert 'secure' in cookie and 'httponly' in cookie and 'samesite=lax' in cookie
                print('Google discovery OK, login required, callback, scopes, PKCE, nonce and cookie OK')
            finally:
                if proc.poll() is None:
                    proc.terminate()


if __name__ == '__main__':
    test()
