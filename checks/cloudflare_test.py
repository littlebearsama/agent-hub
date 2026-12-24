"""Offline acceptance checks for the local tunnel, without a Cloudflare login."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
HOST = 'hub.example.com'
ORIGIN = 'http://127.0.0.1:47357'


class Tunnel(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(os.environ, HOME=str(self.home))
        folder = self.home / '.config/agenthub-cloudflare'
        folder.mkdir(mode=0o700, parents=True)
        self.cfg = folder / 'config.yml'
        self.credentials = folder / 'tunnel.json'
        self.credentials.write_text(json.dumps(dict(AccountTag='test', TunnelSecret='dummy',
            TunnelID='11111111-1111-4111-8111-111111111111')))
        self.credentials.chmod(0o600)
        self.gateway = self.home / '.openclaw-agenthub/openclaw.json'
        self.gateway.parent.mkdir()
        self.g = dict(mode='local', bind='loopback', auth=dict(mode='token', token='dummy'),
                      controlUi=dict(allowedOrigins=[ORIGIN, 'https://' + HOST]))
        self.gateway.write_text(json.dumps({'gateway': self.g}))

    def invoke(self, *args, ok=True):
        cmd = ['/usr/bin/python3', ROOT / 'scripts/cloudflare.py', *args]
        p = subprocess.run(cmd, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, ok, p.stderr)

    def create(self):
        self.invoke('create', HOST, 'team', 'a'*64)

    def test_routes(self):
        self.create()
        self.invoke('check')
        self.assertEqual(self.cfg.stat().st_mode & 0o777, 0o600)
        cfg = yaml.safe_load(self.cfg.read_text())
        self.assertEqual(cfg['ingress'][0]['originRequest']['access'],
                         dict(required=True, teamName='team', audTag=['a'*64]))
        def ingress(*args):
            return subprocess.check_output(['cloudflared', 'tunnel', '--config', self.cfg,
                'ingress', *args], env=self.env, stderr=subprocess.STDOUT, text=True)
        ingress('validate')
        self.assertIn(ORIGIN, ingress('rule', 'https://' + HOST + '/chat/main/agenthub-check'))
        self.assertIn('http_status:404', ingress('rule', 'https://else.example.com/'))
        self.invoke('create', HOST, 'other', 'b'*64, ok=False)

    def test_missing_or_weak_access(self):
        self.invoke('check', ok=False)
        self.create()
        data = self.cfg.read_text()
        for changed in [data.replace('required: true', 'required: false'),
                        data.replace('http_status:404', ORIGIN), data.replace('teamName:', 'other:')]:
            self.cfg.write_text(changed)
            self.invoke('check', ok=False)

    def test_allowlist(self):
        self.create()
        for shape in [dict(bind='lan'), dict(auth={'mode': 'none'}),
                      dict(controlUi={'allowedOrigins':['*']}), dict(controlUi={})]:
            self.gateway.write_text(json.dumps(dict(gateway={**self.g, **shape})))
            self.invoke('check', ok=False)

    def test_invalid_inputs(self):
        for host in ['*.example.com', 'https://hub.example.com', 'hub.example.com/a']:
            self.invoke('create', host, 'team', 'a'*64, ok=False)
        self.invoke('create', HOST, 'team', '', ok=False)
        self.credentials.chmod(0o644)
        self.invoke('create', HOST, 'team', 'a'*64, ok=False)
        self.assertFalse(self.cfg.exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
