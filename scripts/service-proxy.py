"""Save only the current shell's unauthenticated loopback proxies for AgentHub."""
import os
from pathlib import Path
from urllib.parse import urlsplit

values = {}
for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY'):
    value = os.environ.get(name) or os.environ.get(name.lower())
    if not value:
        continue
    if any(ch in value for ch in "'\n\r\0"):
        raise SystemExit(f'Unsupported characters in {name}')
    if name != 'NO_PROXY':
        url = urlsplit(value)
        if (url.scheme not in ('http', 'https', 'socks', 'socks5', 'socks5h')
                or url.hostname not in ('127.0.0.1', 'localhost', '::1')
                or not url.port or url.username is not None or url.password is not None
                or url.path not in ('', '/') or url.query or url.fragment):
            raise SystemExit(f'Expected a local proxy without credentials for {name}')
    values[name] = value

if 'HTTPS_PROXY' not in values:
    raise SystemExit('HTTPS_PROXY required')
path = Path.home() / '.openclaw-agenthub' / 'agenthub-proxy.env'
with path.open('x', encoding='utf-8') as output:
    os.fchmod(output.fileno(), 0o600)
    for name, value in values.items():
        for key in (name, name.lower()):
            print(f"{key}='{value}'", file=output)
print(f'Created {path.name} for the current user')
