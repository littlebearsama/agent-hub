"""Disposable HTTPS portal, Authelia database and dummy Office, no owner credentials."""
from contextlib import ExitStack
import base64
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import tempfile
import time

from office_routes import office_routes

ROOT = Path(__file__).resolve().parents[1]
HOST = 'login.example.test'
BIN = Path.home()/'.local/opt/agenthub'
NODE = (Path.home()/'.local/bin/openclaw').resolve().parent/'bin/node'


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def launch(stack, folder, address, command):
    env = dict(os.environ, HUB_HOST=HOST, HUB_WEB=str(folder/'www'))
    process = subprocess.Popen(command, cwd=folder, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    stack.callback(process.wait, timeout=8)
    stack.callback(process.terminate)
    for _ in range(100):
        assert process.poll() is None, 'Test service exited'
        try:
            socket.create_connection(('127.0.0.1', address), timeout=.2).close()
            return
        except OSError:
            time.sleep(.1)
    raise TimeoutError('Test service did not start')


class TestGoogle(BaseHTTPRequestHandler):
    """Test the proxy contract locally without sending a request to Google."""
    def do_GET(self):
        if self.path == '/oauth2/auth':
            self.send_response(202 if '__Host-agenthub=test-valid' in self.headers.get('Cookie', '') else 401)
            self.end_headers()
        else:
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'TEST_GOOGLE_OFFICE')

    def log_message(self, *args):
        pass


def test():
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        folder = Path(tmp)
        portal = runpy.run_path(str(ROOT/'scripts/prepare-portal.py'))
        portal['prepare'](folder, HOST)
        google = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), TestGoogle))
        Thread(target=google.serve_forever, daemon=True).start()
        stack.callback(google.shutdown)
        auth, web = port(), port()
        config = folder/'configuration.yml'
        config.write_text(config.read_text().replace(':47445/', f':{auth}/'))
        # The test account exists only in the newly generated disposable database.
        assert json.loads(config.read_text())['storage']['local']['path'] == './db.sqlite3'
        uri = subprocess.check_output([portal['AUTHELIA'], 'storage','user','totp','export','uri',
                                      '-c','configuration.yml'], cwd=folder, text=True, stderr=subprocess.STDOUT)
        secret = re.search(r'secret=([A-Z2-7]+)', uri).group(1)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN='+HOST,
                        '-keyout','tmp.key','-out','tmp.crt'],cwd=folder, stderr=subprocess.DEVNULL,check=True)
        path = folder/'Caddyfile'
        routes = office_routes(path.read_text()).replace('http://:47444 {',f'https://:{web} {{\n\ttls tmp.crt tmp.key')
        routes = routes.replace('127.0.0.1:47445', f'127.0.0.1:{auth}').replace('127.0.0.1:47443', f'127.0.0.1:{google.server_port}')
        routes = re.sub(r'reverse_proxy @verified [^{]+\{.*?\n\s*\}', 'respond @verified "TEST_OFFICE" 200', routes, flags=re.S)
        assert '47357' not in routes
        path.write_text(routes)
        launch(stack, folder, auth, [portal['AUTHELIA'],'-c','configuration.yml'])
        launch(stack, folder, web, [BIN/'caddy-2.11.9','run','--config',path])
        fixture = dict(port=web, password=(folder/'password').read_text().strip(),
                       key=base64.b32decode(secret+'='*(-len(secret)%8)).hex())
        subprocess.run([NODE, ROOT/'checks/portal_browser.cjs'], cwd=folder, input=json.dumps(fixture),
                       text=True, check=True, timeout=75)


if __name__ == '__main__':
    test()
