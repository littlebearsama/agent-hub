"""Generate a locally managed, Access-only Cloudflare Tunnel for AgentHub."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import uuid

import yaml

HOME = Path.home()
ROOT = HOME / '.config/agenthub-cloudflare'
CREDENTIALS = ROOT / 'tunnel.json'
CONFIG = ROOT / 'config.yml'
LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
ORIGIN = 'http://127.0.0.1:47357'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def private(path, directory=False):
    meta = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(meta.st_mode) and meta.st_uid == os.getuid()
            and not meta.st_mode & 0o077 and (directory or meta.st_nlink == 1),
            '需要独立、仅本人可访问的配置目录与文件')


def ingress(host, team, aud, tunnel_id):
    require(len(host) <= 253 and re.fullmatch(rf'(?:{LABEL}\.){{2,}}[a-z]{{2,63}}', host),
            '请指定单个完整子域名')
    require(re.fullmatch(LABEL, team), '需要 Access 团队短名')
    require(re.fullmatch(r'[a-f0-9]{64}', aud), '需要 Access 应用的完整 AUD')
    require(str(uuid.UUID(tunnel_id)) == tunnel_id, '隧道 ID 格式有误')
    access = dict(required=True, teamName=team, audTag=[aud])
    route = dict(hostname=host, service=ORIGIN, originRequest={'access': access})
    return {'tunnel': tunnel_id, 'credentials-file': str(CREDENTIALS),
            'ingress': [route, {'service': 'http_status:404'}]}


def check_gateway(g, host):
    require(g.get('mode') == 'local' and g.get('bind') == 'loopback'
            and g['auth'].get('mode') == 'token' and g['auth'].get('token'),
            '请保留本机回环地址与网关令牌认证')
    ui = g.get('controlUi', {})
    require(not any(ui.get(flag) for flag in ('dangerouslyDisableDeviceAuth',
                'allowInsecureAuth', 'dangerouslyAllowHostHeaderOriginFallback')),
            '不允许弱化设备认证或来源检查')
    origin = 'https://' + host
    allowed = ui.get('allowedOrigins', [g.get('publicOrigin')])
    require(isinstance(allowed, list) and origin in allowed and set(allowed) <= {
        origin, ORIGIN, 'http://localhost:47357', 'http://[::1]:47357'},
        '请检查 OpenClaw 对外来源和本机来源白名单')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    new = commands.add_parser('create')
    for name in ('host', 'team', 'aud'):
        new.add_argument(name)
    commands.add_parser('check')
    args = parser.parse_args()
    private(ROOT, True)
    private(CREDENTIALS)
    identity = json.loads(CREDENTIALS.read_text())
    require(identity.get('TunnelSecret') and identity.get('AccountTag'), '隧道凭据不完整')
    tunnel = identity['TunnelID']
    if args.action == 'create':
        cfg = ingress(args.host, args.team, args.aud, tunnel)
        with CONFIG.open('x') as output:
            yaml.safe_dump(cfg, output, sort_keys=False)
        print('已生成仅限已验证 Access 应用的本机配置，未启动隧道')
        return
    private(CONFIG)
    raw = CONFIG.read_text()
    cfg = yaml.safe_load(raw)
    route = cfg['ingress'][0]
    access = route['originRequest']['access']
    approved = ingress(route['hostname'], access['teamName'], access['audTag'][0], tunnel)
    # Match the generator byte-for-byte, including boolean types and duplicate keys.
    require(raw == yaml.safe_dump(approved, sort_keys=False), '隧道配置不匹配，停止启动')
    g = json.loads((HOME / '.openclaw-agenthub/openclaw.json').read_text())['gateway']
    check_gateway(g, route['hostname'])
    print('本地路由、JWT 要求和网关配置检查通过，云端策略需独立核对')


if __name__ == '__main__':
    os.umask(0o077)
    try:
        main()
    except (OSError, KeyError, AttributeError, TypeError, IndexError, ValueError, yaml.YAMLError) as exc:
        if type(exc) is ValueError and str(exc).startswith(('请', '需要', '不允许', '隧道')):
            raise SystemExit(str(exc)) from None
        raise SystemExit('缺少有效的本机配置或文件已存在，未继续') from None
