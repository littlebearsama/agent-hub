"""Check office routing on loopback without sending login credentials."""
from http.client import HTTPConnection
from pathlib import Path
import os
import socket
import subprocess
import tempfile
import time

from google_sso import check_local_return
from office_routes import OFFICE, google_start, office_routes

base = Path.home() / '.config/agenthub-portal'
env = dict(line.split('=', 1) for line in (base / 'portal.env').read_text().splitlines())
host = env['HUB_HOST']
template = Path(__file__).resolve().parents[1] / 'templates/portal/Caddyfile'
binary = Path.home() / '.local/opt/agenthub/caddy-2.11.9'
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env['HUB_WEB'] = str(template.parent)
    path = Path(tmp) / 'Caddyfile'
    path.write_text(office_routes(template.read_text()).replace(':47444', ':'+str(port)))
    proc = subprocess.Popen([binary, 'run', '--config', path], cwd=tmp,
                            env={**os.environ, **env}, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            assert proc.poll() is None
            try:
                socket.create_connection(('127.0.0.1', port), timeout=1).close()
                break
            except OSError:
                time.sleep(.1)

        def check(uri, status, target=None, cookie='', domain=host):
            conn = HTTPConnection('127.0.0.1', port, timeout=4)
            try:
                conn.request('GET', uri, headers={'Host': domain, 'Cookie': cookie, 'Accept': 'text/html'})
                res = conn.getresponse()
                assert (res.status, res.getheader('location')) == (status, target), (uri, res.status)
            finally:
                conn.close()

        check('/', 200)
        check('/', 303, 'https://'+host+'/login/resume', domain='127.0.0.1')
        check('/login/resume', 303, '/login')
        check('/login/resume?rd=https://example.org', 303, '/login')
        check('/login/resume', 303, '/login', '__Host-ah-route=local; ah_authelia=fixture')
        check('/login/resume', 303, '/login', '__Host-ah-route=google; __Host-agenthub=fixture')
        check('/', 200, cookie='__Host-ah-route=local; ah_authelia=fixture')
        check('/', 200, cookie='__Host-agenthub=fixture')
        check('/login', 200, cookie='__Host-agenthub=fixture')
        check('/login/', 200, cookie='__Host-ah-route=local; ah_authelia=fixture')
        check('/login-nav.css', 200)
        check('/authelia/static/js/index.CH9gMMud.js', 200)
        check('/authelia/static/js/index.CH9gMMud.js?native=1', 200)
        check('/login/local', 303, OFFICE)
        check('/login/google', 303, google_start(OFFICE))
        check(OFFICE, 303, '/login')
        check('/chat/main', 303, '/login')
        check_local_return(host, port, OFFICE)
        check_local_return(host, port, '/chat/main/agenthub-check')
        print('Office login targets, shortcut, chooser with cookies, anonymous denial and Authelia return OK')
    finally:
        proc.terminate()
        proc.wait(timeout=5)
