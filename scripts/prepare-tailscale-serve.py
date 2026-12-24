"""Wire the dedicated CLI into the gateway after enrollment. No daemon restart."""
from pathlib import Path
import os
import re
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
UNIT = 'openclaw-gateway-agenthub.service'
CLI = HOME / '.local/bin/agenthub-ts'
BIN = HOME / '.local/opt/agenthub/serve-bin'
DROP = HOME / '.config/systemd/user' / (UNIT + '.d') / '30-agenthub-serve.conf'


def main():
    os.umask(0o077)
    for filename in ('web_gateway.py', 'tailscale_ready.py', 'tailscale_policy.py'):
        subprocess.run(['python3', ROOT / 'checks' / filename], check=True)
    env = subprocess.check_output(['systemctl', '--user', 'show', UNIT,
                                   '--property=Environment', '--value'], text=True)
    paths = [var[5:] for var in shlex.split(env) if var.startswith('PATH=')]
    if len(paths) != 1 or not re.fullmatch(r'[a-zA-Z0-9_./:+-]+', paths[0] + str(BIN)):
        raise SystemExit('网关 PATH 需单独核对')
    if DROP.exists() or DROP.is_symlink():
        raise SystemExit('已有 Serve 配置，保留原状')
    BIN.mkdir(exist_ok=True, parents=True)
    if BIN.is_symlink() or BIN.stat().st_mode & 0o077:
        raise SystemExit('请检查专用命令目录权限')
    alias = BIN / 'tailscale'
    if not alias.is_symlink():
        alias.symlink_to(CLI)
    if alias.resolve(strict=True) != CLI:
        raise SystemExit('已有不同的 tailscale 命令')
    DROP.parent.mkdir(exist_ok=True, parents=True)
    with DROP.open('x') as conf:
        conf.write('[Unit]\nWants=agenthub-tailscaled.service\nAfter=agenthub-tailscaled.service\n'
                   f'[Service]\nEnvironment="PATH={BIN}:{paths[0]}"\n')
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    print('已为网关配置专用命令。未重启或开放入站。')


if __name__ == '__main__':
    main()
